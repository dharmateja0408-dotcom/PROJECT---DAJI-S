import asyncio
import logging
import time
import uuid
from collections import defaultdict
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.api.routes.alerts_monitoring import router as alerts_monitoring_router
from app.api.routes.assistant import router as assistant_router
from app.api.routes.auth import RECOVERY_RESPONSES, router as auth_router
from app.api.routes.businesses import router as businesses_router
from app.api.routes.collaboration_voice import router as collaboration_voice_router
from app.api.routes.competitor_discovery import router as competitor_discovery_router
from app.api.routes.customer_intelligence import router as customer_intelligence_router
from app.api.routes.customer_v2 import router as customer_v2_router
from app.api.routes.decision_context import router as decision_context_router
from app.api.routes.decision_recommendations import router as decision_recommendations_router
from app.api.routes.decision_tracking import router as decision_tracking_router
from app.api.routes.forecasting_v2 import router as forecasting_v2_router
from app.api.routes.health import router as health_router
from app.api.routes.imports import router as imports_router
from app.api.routes.integrations import router as integrations_router
from app.api.routes.inventory import router as inventory_router
from app.api.routes.inventory_v2 import router as inventory_v2_router
from app.api.routes.market_advanced_insights import router as market_advanced_insights_router
from app.api.routes.market_analytics import router as market_analytics_router
from app.api.routes.market_intelligence import router as market_intelligence_router
from app.api.routes.memberships import router as memberships_router
from app.api.routes.organization import router as organization_router
from app.api.routes.predictive import router as predictive_router
from app.api.routes.predictive_forecasting import router as predictive_forecasting_router
from app.api.routes.pricing import router as pricing_router
from app.api.routes.product_availability import router as product_availability_router
from app.api.routes.reports import router as reports_router
from app.api.routes.sales import router as sales_router
from app.api.routes.sales_coverage import router as sales_coverage_router
from app.api.routes.sentiment import router as sentiment_router
from app.core.config import settings
from app.services.monitoring_worker import get_monitoring_status, monitoring_loop

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s [%(name)s] %(message)s",
)
logger = logging.getLogger("dajis.api")

_rate_buckets: dict[str, list[float]] = defaultdict(list)


def reset_rate_limits() -> None:
    """Clear in-memory rate-limit buckets (used by automated test isolation)."""
    _rate_buckets.clear()


@asynccontextmanager
async def lifespan(app: FastAPI):
    stop_event = asyncio.Event()
    worker_task = None
    if settings.ENABLE_MONITORING_WORKER:
        worker_task = asyncio.create_task(monitoring_loop(stop_event))
    try:
        yield
    finally:
        stop_event.set()
        if worker_task is not None:
            try:
                await asyncio.wait_for(worker_task, timeout=5.0)
            except asyncio.TimeoutError:
                worker_task.cancel()


app = FastAPI(
    title="DAJIS 2.0 API",
    description="Autonomous AI Retail Business Intelligence & Decision Support Platform",
    version="2.0.0",
    lifespan=lifespan,
)

@app.middleware("http")
async def security_and_observability_middleware(request: Request, call_next):
    request_id = request.headers.get("X-Request-ID") or uuid.uuid4().hex[:16]
    start = time.perf_counter()

    def early_response(status_code, content):
        return JSONResponse(status_code=status_code, content=content, headers={
            "X-Request-ID": request_id,
            "X-Content-Type-Options": "nosniff",
            "X-Frame-Options": "DENY",
            "Referrer-Policy": "strict-origin-when-cross-origin",
        })

    # Lightweight per-IP rate limiting for API routes (skips health checks)
    path = request.url.path
    if path.startswith("/api/v1/") and not path.startswith("/api/v1/health"):
        client_ip = request.client.host if request.client else "unknown"
        now_ts = time.time()
        window = _rate_buckets[client_ip]
        cutoff = now_ts - 60.0
        if len(_rate_buckets) > 1024:
            stale_ips = [ip for ip, ts in _rate_buckets.items() if not ts or ts[-1] <= cutoff]
            for ip in stale_ips:
                _rate_buckets.pop(ip, None)
        _rate_buckets[client_ip] = [t for t in window if t > cutoff]
        if len(_rate_buckets[client_ip]) >= settings.API_RATE_LIMIT_PER_MINUTE:
            if request.method == "POST" and path in RECOVERY_RESPONSES:
                return early_response(200, RECOVERY_RESPONSES[path])
            return early_response(429, {"detail": "Rate limit exceeded. Please retry shortly.", "request_id": request_id})
        _rate_buckets[client_ip].append(now_ts)
        if path in {"/api/v1/auth/register", "/api/v1/auth/login", "/api/v1/auth/resend-verification",
                    "/api/v1/auth/forgot-password", "/api/v1/auth/verify-email", "/api/v1/auth/reset-password"}:
            key = f"auth:{client_ip}"
            attempts = [t for t in _rate_buckets[key] if t > cutoff]
            if len(attempts) >= 15:
                if request.method == "POST" and path in RECOVERY_RESPONSES:
                    return early_response(200, RECOVERY_RESPONSES[path])
                return early_response(429, {"detail": "Too many authentication requests. Please retry shortly."})
            _rate_buckets[key] = [*attempts, now_ts]

    try:
        response = await call_next(request)
    except Exception:
        logger.exception("Unhandled error request_id=%s method=%s path=%s", request_id, request.method, path)
        return early_response(500, {"detail": "An internal error occurred.", "request_id": request_id})

    duration_ms = round((time.perf_counter() - start) * 1000, 1)
    response.headers["X-Request-ID"] = request_id
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
    response.headers["X-Response-Time-Ms"] = str(duration_ms)
    return response


# Wrap the rate limiter so early responses also receive CORS headers.
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


# Existing routes (100% preserved)
app.include_router(health_router)
app.include_router(assistant_router)
app.include_router(reports_router)
app.include_router(auth_router)
app.include_router(businesses_router)
app.include_router(customer_intelligence_router)
app.include_router(decision_context_router)
app.include_router(decision_recommendations_router)
app.include_router(decision_tracking_router)
app.include_router(memberships_router)
app.include_router(market_intelligence_router)
app.include_router(market_analytics_router)
app.include_router(market_advanced_insights_router)
app.include_router(imports_router)
app.include_router(inventory_router)
app.include_router(sales_router)
app.include_router(predictive_router)
app.include_router(predictive_forecasting_router)
app.include_router(product_availability_router)
app.include_router(sales_coverage_router)
app.include_router(sentiment_router)

# DAJIS 2.0 routes
app.include_router(integrations_router)
app.include_router(inventory_v2_router)
app.include_router(forecasting_v2_router)
app.include_router(customer_v2_router)
app.include_router(pricing_router)
app.include_router(competitor_discovery_router)
app.include_router(alerts_monitoring_router)
app.include_router(collaboration_voice_router)
app.include_router(organization_router)


@app.get("/", tags=["Root"])
async def root():
    return {
        "message": "Welcome to DAJIS",
        "version": "2.0.0",
        "status": "running",
    }


@app.get("/api/v1/health", tags=["Health"])
async def health_check():
    return {
        "status": "ok",
        "service": "dajis-api",
    }


@app.get("/api/v1/health/monitoring", tags=["Health"])
async def monitoring_health():
    return get_monitoring_status()
