from fastapi import FastAPI

from app.api.routes.assistant import router as assistant_router
from app.api.routes.reports import router as reports_router
from app.api.routes.auth import router as auth_router
from app.api.routes.businesses import router as businesses_router
from app.api.routes.customer_intelligence import router as customer_intelligence_router
from app.api.routes.decision_context import router as decision_context_router
from app.api.routes.decision_recommendations import router as decision_recommendations_router
from app.api.routes.decision_tracking import router as decision_tracking_router
from app.api.routes.health import router as health_router
from app.api.routes.imports import router as imports_router
from app.api.routes.inventory import router as inventory_router
from app.api.routes.memberships import router as memberships_router
from app.api.routes.market_intelligence import router as market_intelligence_router
from app.api.routes.market_analytics import router as market_analytics_router
from app.api.routes.market_advanced_insights import router as market_advanced_insights_router
from app.api.routes.sales import router as sales_router
from app.api.routes.predictive import router as predictive_router
from app.api.routes.predictive_forecasting import router as predictive_forecasting_router
from app.api.routes.product_availability import router as product_availability_router
from app.api.routes.sales_coverage import router as sales_coverage_router
from app.api.routes.sentiment import router as sentiment_router

app = FastAPI(
    title="DAJIS API",
    description="AI-powered Retail Business Intelligence Platform",
    version="0.4.0",
)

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


@app.get("/", tags=["Root"])
async def root():
    return {
        "message": "Welcome to DAJIS",
        "status": "running",
    }


@app.get("/api/v1/health", tags=["Health"])
async def health_check():
    return {
        "status": "ok",
        "service": "dajis-api",
    }
