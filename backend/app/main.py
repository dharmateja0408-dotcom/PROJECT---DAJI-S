from fastapi import FastAPI

from app.api.routes.auth import router as auth_router
from app.api.routes.businesses import router as businesses_router
from app.api.routes.health import router as health_router

app = FastAPI(
    title="DAJIS API",
    description="AI-powered Retail Business Intelligence Platform",
    version="0.3.0",
)

app.include_router(health_router)
app.include_router(auth_router)
app.include_router(businesses_router)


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
