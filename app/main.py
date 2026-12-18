"""Employee Attendance & Analytics API."""

from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.v1.routes.admin import router as admin_router
from app.api.v1.routes.analytics import router as analytics_router
from app.api.v1.routes.attendance import router as attendance_router
from app.api.v1.routes.auth import router as auth_router
from app.api.v1.routes.employees import router as employees_router
from app.core.attendance import *  # noqa: F403
from app.core.config import cors_origins
from app.core.logging import configure_logging
from app.database.mongodb import close_database, ensure_indexes, get_database
from app.pipelines.analytics import *  # noqa: F403
from app.routes.legacy import router as legacy_router
from app.schemas.attendance import *  # noqa: F403

configure_logging()
db = get_database()


@asynccontextmanager
async def lifespan(_app: FastAPI):
    ensure_indexes(globals()["db"])
    yield
    close_database()


app = FastAPI(
    title="Employee Attendance & Analytics API",
    version="2.0.0",
    lifespan=lifespan,
)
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
