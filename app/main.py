"""Employee Attendance & Analytics API."""

import uuid
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from pymongo.errors import PyMongoError

from app.api.v1.routes.admin import router as admin_router
from app.api.v1.routes.analytics import router as analytics_router
from app.api.v1.routes.anomaly import router as anomaly_router
from app.api.v1.routes.attendance import router as attendance_router
from app.api.v1.routes.auth import router as auth_router
from app.api.v1.routes.employees import router as employees_router
from app.api.v1.routes.ml import router as ml_router
from app.core.attendance import *  # noqa: F403
from app.core.config import cors_origins
from app.core.logging import configure_logging, request_id_var
from app.database.mongodb import close_database, ensure_indexes, get_database
from app.ml.registry.model_registry import ModelRegistry
from app.pipelines.analytics import *  # noqa: F403
from app.routes.legacy import router as legacy_router
from app.schemas.attendance import *  # noqa: F403

configure_logging()
db = get_database()
model_registry = ModelRegistry()


@asynccontextmanager
async def lifespan(_app: FastAPI):
    try:
        db.command("ping")
        ensure_indexes(db)
    except PyMongoError:
        import logging

        logging.getLogger(__name__).warning(
            "MongoDB unavailable during startup; health remains degraded",
        )
    if hasattr(model_registry, "load_all"):
        model_registry.load_all()
    yield
    close_database()


app = FastAPI(
    title="Employee Attendance & Analytics API",
    version="2.0.0",
    lifespan=lifespan,
)


@app.exception_handler(Exception)
async def unexpected_error_handler(request: Request, exc: Exception):
    import logging

    logging.getLogger(__name__).exception(
        "Unhandled request error",
        extra={"request_id": request_id_var.get()},
    )
    return JSONResponse(
        status_code=500,
        content={"detail": "Internal server error"},
    )


@app.middleware("http")
async def request_context_middleware(request: Request, call_next):
    request_id = request.headers.get("X-Request-ID") or str(uuid.uuid4())
    request_id_var.set(request_id)
    response = await call_next(request)
    response.headers["X-Request-ID"] = request_id
    return response


app.add_middleware(
    CORSMiddleware,
    allow_origins=cors_origins(),
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(legacy_router)
app.include_router(auth_router, prefix="/api/v1")
app.include_router(attendance_router, prefix="/api/v1")
app.include_router(employees_router, prefix="/api/v1")
app.include_router(analytics_router, prefix="/api/v1")
app.include_router(admin_router, prefix="/api/v1")
app.include_router(ml_router, prefix="/api/v1")
app.include_router(anomaly_router, prefix="/api/v1")
