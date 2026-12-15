from fastapi import FastAPI

from app.api.routes.health import router as health_router

app = FastAPI(
    title="DAJIS API",
    description="AI-powered Retail Business Intelligence Platform",
    version="0.1.0",
)

app.include_router(health_router)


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
