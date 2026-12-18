from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.v1.router import api_router
from app.core.config import get_settings
from app.core.exceptions import register_exception_handlers
from app.core.scheduler import monitoring_scheduler
from app.db.session import check_db_connection
from app.schemas.common import APIResponse, HealthData
from app.services.processing_worker import processing_worker

settings = get_settings()


@asynccontextmanager
async def lifespan(_: FastAPI):
    monitoring_scheduler.start()
    processing_worker.start()
    try:
        yield
    finally:
        processing_worker.shutdown()
        monitoring_scheduler.shutdown()


app = FastAPI(
    title=settings.APP_NAME,
    version=settings.APP_VERSION,
    debug=settings.DEBUG,
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

register_exception_handlers(app)


@app.get("/health", response_model=APIResponse[HealthData], tags=["Health"])
def health_check() -> APIResponse[HealthData]:
    db_ok, db_detail = check_db_connection()
    return APIResponse(
        success=True,
        message="Service is healthy" if db_ok else "Service running, database unavailable",
        data=HealthData(
            status="ok" if db_ok else "degraded",
            service=settings.APP_NAME,
            version=settings.APP_VERSION,
            environment=settings.APP_ENV,
            database="connected" if db_ok else f"disconnected: {db_detail}",
        ),
    )


app.include_router(api_router, prefix="/api/v1")
