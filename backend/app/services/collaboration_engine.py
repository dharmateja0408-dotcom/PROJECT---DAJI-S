"""Upgrade 9 — Live Multi-Intelligence Collaboration Engine.

Plans, dispatches, executes, reconciles, and persists real specialist tasks.
Emits genuine CollaborationEvent records that can be streamed live via SSE or
WebSockets and inspected historically. Never fabricates agent progress.
"""

import time
import uuid
from datetime import datetime, timezone
from typing import Any

from sqlalchemy import asc, desc, select
from sqlalchemy.orm import Session

from app.db.models import (
    Business,
    CollaborationEvent,
    IntelligenceRun,
    IntelligenceTask,
)
from app.services.specialists import SPECIALISTS


def classify_intent_and_plan(question: str) -> tuple[str, list[dict[str, Any]]]:
    """Build a real dependency-aware execution plan based on the business question."""
    q = question.lower()
    selected: list[str] = ["data_quality"]

    if any(w in q for w in ("profit", "margin", "losing money", "cost", "expense")):
        intent = "profitability_diagnosis"
        selected += ["sales", "financial", "inventory", "pricing", "market", "predictive"]
    elif any(w in q for w in ("sale", "revenue", "decreasing", "drop", "growth", "trending")):
        intent = "sales_diagnosis"
        selected += ["sales", "inventory", "pricing", "market", "customer", "predictive"]
    elif any(w in q for w in ("inventory", "stock", "reorder", "replenish", "expiry", "wastage", "dead")):
        intent = "inventory_analysis"
        selected += ["inventory", "sales", "predictive", "financial"]
    elif any(w in q for w in ("price", "discount", "promo", "competitor", "market")):
        intent = "pricing_and_market"
        selected += ["pricing", "market", "sales", "financial"]
    elif any(w in q for w in ("customer", "churn", "inactive", "loyal", "retention", "basket", "rfm")):
        intent = "customer_analysis"
        selected += ["customer", "sales", "pricing"]
    elif any(w in q for w in ("forecast", "predict", "next", "future", "demand")):
        intent = "forecast_analysis"
        selected += ["predictive", "sales", "inventory"]
    else:
        intent = "comprehensive_business_review"
        selected += ["sales", "inventory", "financial", "pricing", "customer", "market", "predictive"]

    # Always finish with advisory synthesis depending on all selected specialists
    unique_upstream = list(dict.fromkeys(selected))
    plan: list[dict[str, Any]] = []
    for key in unique_upstream:
        sp = SPECIALISTS[key]
        plan.append({
            "specialist_key": key,
            "task_title": f"{sp.name}: analyze business evidence",
            "depends_on": [] if key == "data_quality" else ["data_quality"],
        })
    plan.append({
        "specialist_key": "advisory",
        "task_title": "Business Advisory: reconcile findings & prioritize actions",
        "depends_on": unique_upstream,
    })
    return intent, plan


def _emit_event(
    db: Session,
    *,
    business_id: uuid.UUID,
    run_id: uuid.UUID,
    seq: int,
    event_type: str,
    specialist_key: str | None = None,
    payload: dict[str, Any] | None = None,
) -> CollaborationEvent:
    ev = CollaborationEvent(
        business_id=business_id,
        run_id=run_id,
        sequence_number=seq,
        event_type=event_type,
        specialist_key=specialist_key,
        payload_json=payload or {},
    )
    db.add(ev)
    db.commit()
    return ev


def _detect_conflicts(outputs: dict[str, dict[str, Any]]) -> list[dict[str, Any]]:
    conflicts: list[dict[str, Any]] = []
    sales_flags = set(outputs.get("sales", {}).get("flags", []))
    inv_flags = set(outputs.get("inventory", {}).get("flags", []))
    market_flags = set(outputs.get("market", {}).get("flags", []))
    pricing_flags = set(outputs.get("pricing", {}).get("flags", []))

    if "sales_growing" in sales_flags and "inventory_stockout_risk" in inv_flags:
        conflicts.append({
            "type": "growth_vs_supply_risk",
            "modules": ["sales", "inventory"],
            "description": "Sales are growing, but stockout risks threaten to cap future revenue unless replenished.",
        })
    if "low_margin_detected" in pricing_flags and "competitor_price_pressure" in market_flags:
        conflicts.append({
            "type": "margin_vs_competitiveness",
            "modules": ["pricing", "market"],
            "description": "Margins are below target while competitors price lower — raising prices blindly may erode volume; investigate supplier costs or bundling.",
        })
    if "sales_declining" in sales_flags and "inventory_dead_stock" in inv_flags:
        conflicts.append({
            "type": "demand_vs_inventory_buildup",
            "modules": ["sales", "inventory"],
            "description": "Declining revenue coincides with dead-stock accumulation; consider markdowns before purchasing new stock.",
        })
    return conflicts


def _build_structured_answer(
    question: str,
    intent: str,
    outputs: dict[str, dict[str, Any]],
    conflicts: list[dict[str, Any]],
    limitations: list[str],
) -> dict[str, Any]:
    advisory_actions = outputs.get("advisory", {}).get("recommended_actions", [])
    dq_score = outputs.get("data_quality", {}).get("metrics", {}).get("score", 50)
    confidence = "high" if dq_score >= 85 else ("medium" if dq_score >= 55 else "low")

    what_happened = " | ".join(
        f"[{SPECIALISTS[k].name}] {v['summary']}"
        for k, v in outputs.items()
        if k in ("sales", "financial", "inventory", "customer")
    ) or "Insufficient recorded business data to establish a trend."

    why_parts = []
    if conflicts:
        why_parts.extend(c["description"] for c in conflicts)
    if "market" in outputs:
        why_parts.append(outputs["market"]["summary"])
    if "pricing" in outputs:
        why_parts.append(outputs["pricing"]["summary"])
    why_happened = " ".join(why_parts) or "Review underlying evidence and fill any data-quality gaps to isolate root causes."

    what_next = (
        outputs["predictive"]["summary"]
        if "predictive" in outputs
        else "Forecast evidence was not available in this run."
    )

    evidence_refs = []
    for k, v in outputs.items():
        for ev in v.get("evidence", []):
            evidence_refs.append({"specialist": k, **ev})

    actions_text = [f"[{a['priority'].upper()}] {a['action']}" for a in advisory_actions]
    impact_parts = []
    if "inventory" in outputs and outputs["inventory"].get("metrics", {}).get("recommended_replenishment_cost"):
        impact_parts.append(f"Est. replenishment outlay: ₹{float(outputs['inventory']['metrics']['recommended_replenishment_cost']):,.2f}")
    if "financial" in outputs and outputs["financial"].get("metrics", {}).get("wastage_value"):
        wv = float(outputs["financial"]["metrics"]["wastage_value"])
        if wv > 0:
            impact_parts.append(f"Recorded wastage cost: ₹{wv:,.2f}")

    return {
        "question": question,
        "intent": intent,
        "1_what_happened": what_happened,
        "2_why_might_it_have_happened": why_happened,
        "3_supporting_evidence": evidence_refs,
        "4_what_could_happen_next": what_next,
        "5_recommended_actions": actions_text,
        "6_estimated_business_impact": "; ".join(impact_parts) if impact_parts else "Quantitative impact requires complete cost and sales history.",
        "7_confidence_level": confidence,
        "8_data_limitations": list(dict.fromkeys(limitations)),
    }


def execute_collaboration_run(
    db: Session,
    *,
    business_id: uuid.UUID,
    user_id: uuid.UUID | None,
    question: str,
    user_role: str = "owner",
) -> IntelligenceRun:
    """Execute a genuine multi-intelligence collaboration run with persisted events."""
    business = db.get(Business, business_id)
    if business is None:
        raise LookupError("Business not found.")

    intent, plan = classify_intent_and_plan(question)
    now = datetime.now(timezone.utc)

    run = IntelligenceRun(
        business_id=business_id,
        user_id=user_id,
        question=question.strip(),
        intent=intent,
        execution_plan_json=plan,
        status="running",
        started_at=now,
    )
    db.add(run)
    db.commit()
    db.refresh(run)

    seq = 1
    _emit_event(
        db,
        business_id=business_id,
        run_id=run.id,
        seq=seq,
        event_type="plan_created",
        payload={"intent": intent, "task_count": len(plan), "specialists": [p["specialist_key"] for p in plan]},
    )

    tasks_by_key: dict[str, IntelligenceTask] = {}
    for step in plan:
        t = IntelligenceTask(
            business_id=business_id,
            run_id=run.id,
            specialist_key=step["specialist_key"],
            task_title=step["task_title"],
            status="pending",
            depends_on_json=step["depends_on"],
        )
        db.add(t)
        tasks_by_key[step["specialist_key"]] = t
    db.commit()

    outputs: dict[str, dict[str, Any]] = {}
    limitations: list[str] = []
    any_failed = False

    for step in plan:
        key = step["specialist_key"]
        sp = SPECIALISTS[key]
        task = tasks_by_key[key]

        # Enforce specialist-level RBAC
        if user_role not in sp.required_roles:
            task.status = "skipped"
            task.error_message = f"Role '{user_role}' does not have permission for {sp.name}."
            task.completed_at = datetime.now(timezone.utc)
            db.commit()
            seq += 1
            _emit_event(db, business_id=business_id, run_id=run.id, seq=seq, event_type="task_skipped", specialist_key=key, payload={"reason": task.error_message})
            continue

        task.status = "running"
        task.started_at = datetime.now(timezone.utc)
        db.commit()
        seq += 1
        _emit_event(db, business_id=business_id, run_id=run.id, seq=seq, event_type="task_started", specialist_key=key, payload={"title": task.task_title})

        t0 = time.perf_counter()
        try:
            ctx = {"question": question, "intent": intent, "upstream_outputs": outputs}
            out = sp.executor(db, business_id, business, ctx)
            elapsed_ms = int((time.perf_counter() - t0) * 1000)

            task.status = "completed"
            task.outputs_json = out
            task.evidence_json = out.get("evidence", [])
            task.duration_ms = elapsed_ms
            task.completed_at = datetime.now(timezone.utc)
            db.commit()

            outputs[key] = out
            limitations.extend(out.get("limitations", []))

            seq += 1
            _emit_event(
                db,
                business_id=business_id,
                run_id=run.id,
                seq=seq,
                event_type="task_completed",
                specialist_key=key,
                payload={"duration_ms": elapsed_ms, "summary": out.get("summary"), "flags": out.get("flags", [])},
            )
        except Exception as exc:
            db.rollback()
            any_failed = True
            elapsed_ms = int((time.perf_counter() - t0) * 1000)
            task = db.get(IntelligenceTask, task.id)
            if task is not None:
                task.status = "failed"
                task.error_message = str(exc)[:400]
                task.duration_ms = elapsed_ms
                task.completed_at = datetime.now(timezone.utc)
                db.commit()
            seq += 1
            _emit_event(db, business_id=business_id, run_id=run.id, seq=seq, event_type="task_failed", specialist_key=key, payload={"error": str(exc)[:250]})

    conflicts = _detect_conflicts(outputs)
    if conflicts:
        seq += 1
        _emit_event(db, business_id=business_id, run_id=run.id, seq=seq, event_type="conflicts_detected", payload={"conflicts": conflicts})

    structured = _build_structured_answer(question, intent, outputs, conflicts, limitations)
    unified_lines = [
        f"**What happened:** {structured['1_what_happened']}",
        f"**Why:** {structured['2_why_might_it_have_happened']}",
        f"**What could happen next:** {structured['4_what_could_happen_next']}",
        "**Recommended actions:** " + ("; ".join(structured["5_recommended_actions"]) if structured["5_recommended_actions"] else "None triggered."),
        f"**Estimated impact:** {structured['6_estimated_business_impact']}",
        f"**Confidence:** {structured['7_confidence_level'].upper()}",
    ]
    if structured["8_data_limitations"]:
        unified_lines.append("**Data limitations:** " + " ".join(structured["8_data_limitations"]))

    run = db.get(IntelligenceRun, run.id)
    run.status = "partial" if any_failed else "completed"
    run.unified_answer = "\n\n".join(unified_lines)
    run.structured_answer_json = structured
    run.conflicts_json = conflicts
    run.data_limitations_json = structured["8_data_limitations"]
    run.confidence_label = structured["7_confidence_level"]
    run.completed_at = datetime.now(timezone.utc)
    db.commit()
    db.refresh(run)

    seq += 1
    _emit_event(db, business_id=business_id, run_id=run.id, seq=seq, event_type="run_completed", payload={"status": run.status, "confidence": run.confidence_label})
    return run


def get_collaboration_run_detail(db: Session, *, business_id: uuid.UUID, run_id: uuid.UUID) -> dict[str, Any]:
    run = db.execute(
        select(IntelligenceRun).where(IntelligenceRun.id == run_id, IntelligenceRun.business_id == business_id)
    ).scalar_one_or_none()
    if run is None:
        raise LookupError("Collaboration run not found.")
    tasks = db.execute(
        select(IntelligenceTask).where(IntelligenceTask.run_id == run.id)
    ).scalars().all()
    order = {step["specialist_key"]: index for index, step in enumerate(run.execution_plan_json or [])}
    tasks.sort(key=lambda task: (order.get(task.specialist_key, len(order)), str(task.id)))
    events = db.execute(
        select(CollaborationEvent)
        .where(CollaborationEvent.run_id == run.id)
        .order_by(asc(CollaborationEvent.sequence_number))
    ).scalars().all()
    return {
        "id": str(run.id),
        "question": run.question,
        "intent": run.intent,
        "status": run.status,
        "execution_plan": run.execution_plan_json or [],
        "unified_answer": run.unified_answer,
        "structured_answer": run.structured_answer_json,
        "conflicts": run.conflicts_json or [],
        "data_limitations": run.data_limitations_json or [],
        "confidence_label": run.confidence_label,
        "started_at": run.started_at.isoformat() if run.started_at else None,
        "completed_at": run.completed_at.isoformat() if run.completed_at else None,
        "created_at": run.created_at.isoformat(),
        "tasks": [
            {
                "id": str(t.id),
                "specialist_key": t.specialist_key,
                "specialist_name": SPECIALISTS[t.specialist_key].name if t.specialist_key in SPECIALISTS else t.specialist_key,
                "task_title": t.task_title,
                "status": t.status,
                "depends_on": t.depends_on_json or [],
                "outputs": t.outputs_json,
                "evidence": t.evidence_json or [],
                "error_message": t.error_message,
                "duration_ms": t.duration_ms,
                "started_at": t.started_at.isoformat() if t.started_at else None,
                "completed_at": t.completed_at.isoformat() if t.completed_at else None,
            }
            for t in tasks
        ],
        "events": [
            {
                "sequence_number": e.sequence_number,
                "event_type": e.event_type,
                "specialist_key": e.specialist_key,
                "payload": e.payload_json or {},
                "created_at": e.created_at.isoformat(),
            }
            for e in events
        ],
    }


def list_collaboration_runs(db: Session, *, business_id: uuid.UUID, limit: int = 20) -> list[dict[str, Any]]:
    rows = db.execute(
        select(IntelligenceRun)
        .where(IntelligenceRun.business_id == business_id)
        .order_by(desc(IntelligenceRun.created_at))
        .limit(min(max(limit, 1), 100))
    ).scalars().all()
    return [
        {
            "id": str(r.id),
            "question": r.question,
            "intent": r.intent,
            "status": r.status,
            "confidence_label": r.confidence_label,
            "created_at": r.created_at.isoformat(),
            "completed_at": r.completed_at.isoformat() if r.completed_at else None,
        }
        for r in rows
    ]
