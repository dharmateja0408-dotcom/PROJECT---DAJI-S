"""Upgrade 10 — Continuous Proactive Monitoring Worker.

Operates independently of any open browser dashboard. Tracks explicit worker
state/heartbeat so the UI never hides when background monitoring is paused.
"""

import asyncio
import logging
import uuid
from datetime import datetime, timezone
from typing import Any

from sqlalchemy import desc, select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.db.models import Business, MonitoringRun
from app.db.session import SessionLocal
from app.services.alerts_engine import evaluate_business_alerts
from app.services.briefing_service import generate_owner_briefing

logger = logging.getLogger("dajis.monitoring")

WORKER_STATE: dict[str, Any] = {
    "enabled": settings.ENABLE_MONITORING_WORKER,
    "running": False,
    "interval_seconds": settings.MONITORING_INTERVAL_SECONDS,
    "last_heartbeat_at": None,
    "last_cycle_status": "idle",
    "cycles_completed": 0,
    "last_error": None,
}


def run_monitoring_cycle_for_business(
    db: Session,
    *,
    business_id: uuid.UUID,
    run_type: str = "manual",
    generate_briefing: bool = False,
) -> MonitoringRun:
    """Execute one proactive monitoring pass for a business and record MonitoringRun."""
    run = MonitoringRun(
        business_id=business_id,
        run_type=run_type,
        status="running",
        started_at=datetime.now(timezone.utc),
    )
    db.add(run)
    db.commit()
    db.refresh(run)

    try:
        alert_result = evaluate_business_alerts(db, business_id=business_id)
        briefing_id = None
        if generate_briefing:
            b = generate_owner_briefing(db, business_id=business_id, generated_by=f"monitoring_{run_type}")
            briefing_id = str(b.id)

        run.status = "completed"
        run.checks_executed = alert_result["checks_executed"]
        run.alerts_created = alert_result["alerts_created"]
        run.alerts_updated = alert_result["alerts_updated"]
        run.findings_json = {**alert_result, "briefing_id": briefing_id}
        run.finished_at = datetime.now(timezone.utc)
        db.commit()
        db.refresh(run)
        return run
    except Exception as exc:
        db.rollback()
        run = db.get(MonitoringRun, run.id)
        if run is not None:
            run.status = "failed"
            run.error_message = str(exc)[:500]
            run.finished_at = datetime.now(timezone.utc)
            db.commit()
            db.refresh(run)
        raise


def list_monitoring_runs(db: Session, *, business_id: uuid.UUID, limit: int = 30) -> list[MonitoringRun]:
    return list(
        db.execute(
            select(MonitoringRun)
            .where(MonitoringRun.business_id == business_id)
            .order_by(desc(MonitoringRun.started_at))
            .limit(min(max(limit, 1), 100))
        ).scalars().all()
    )


def get_monitoring_status() -> dict[str, Any]:
    heartbeat = WORKER_STATE["last_heartbeat_at"]
    age = (datetime.now(timezone.utc) - datetime.fromisoformat(heartbeat)).total_seconds() if heartbeat else None
    healthy = bool(WORKER_STATE["running"] and age is not None
                   and age <= 2 * WORKER_STATE["interval_seconds"] + 60
                   and WORKER_STATE["last_cycle_status"] != "failed")
    return {
        **WORKER_STATE,
        "healthy": healthy,
        "process_scope": "current process",
        "paused_reason": (
            None
            if WORKER_STATE["running"]
            else "No scheduled worker is running in this API process. Manual scans remain available."
        ),
    }


def _run_scheduled_cycle() -> None:
    failures = []
    with SessionLocal() as db:
        business_ids = db.execute(select(Business.id)).scalars().all()
        for bid in business_ids:
            try:
                run_monitoring_cycle_for_business(db, business_id=bid, run_type="scheduled")
            except Exception as exc:
                db.rollback()
                failures.append(str(exc)[:200])
                logger.exception("Monitoring failed for business %s", bid)
    if failures:
        raise RuntimeError(f"{len(failures)} business monitoring cycle(s) failed.")


async def monitoring_loop(stop_event: asyncio.Event) -> None:
    """Async background loop run inside FastAPI lifespan or standalone worker CLI."""
    WORKER_STATE["running"] = True
    WORKER_STATE["enabled"] = True
    logger.info("DAJIS proactive monitoring worker started (interval=%ss)", settings.MONITORING_INTERVAL_SECONDS)
    try:
        while not stop_event.is_set():
            WORKER_STATE["last_heartbeat_at"] = datetime.now(timezone.utc).isoformat()
            try:
                await asyncio.to_thread(_run_scheduled_cycle)
                WORKER_STATE["last_heartbeat_at"] = datetime.now(timezone.utc).isoformat()
                WORKER_STATE["cycles_completed"] += 1
                WORKER_STATE["last_cycle_status"] = "completed"
                WORKER_STATE["last_error"] = None
            except Exception as exc:
                WORKER_STATE["last_cycle_status"] = "failed"
                WORKER_STATE["last_error"] = str(exc)[:300]
                logger.exception("Monitoring cycle error: %s", exc)
            try:
                await asyncio.wait_for(stop_event.wait(), timeout=settings.MONITORING_INTERVAL_SECONDS)
            except asyncio.TimeoutError:
                continue
    finally:
        WORKER_STATE["running"] = False
        logger.info("DAJIS proactive monitoring worker stopped.")
