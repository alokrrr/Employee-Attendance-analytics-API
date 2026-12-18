"""Employee Attendance & Analytics API."""

import os

from dotenv import load_dotenv
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from pymongo import MongoClient

from app.core.config import cors_origins
from app.core.logging import configure_logging
from app.core.attendance import *
from app.schemas.attendance import *
from app.pipelines.analytics import *
from app.api.dependencies import get_current_user

load_dotenv()
configure_logging()

client = MongoClient(os.getenv("MONGO_URI", "mongodb://localhost:27017"))
db = client[os.getenv("MONGO_DB", "attendance_db")]

app = FastAPI(title="Employee Attendance & Analytics API", version="2.0.0")
app.add_middleware(
    CORSMiddleware,
    allow_origins=cors_origins(),
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

def ensure_indexes() -> None:
    db.employees.create_index("emp_code", unique=True)
    db.employees.create_index([("department", 1), ("joined_on", 1), ("emp_code", 1)])
    db.employees.create_index("joined_on")
    db.attendance_logs.create_index([("emp_code", 1), ("date", 1)], unique=True)
    db.attendance_logs.create_index([("date", -1), ("emp_code", 1)])
    db.attendance_logs.create_index([("status", 1), ("date", -1), ("emp_code", 1)])
    db.users.create_index("username", unique=True)
    db.users.create_index("emp_code")

@app.on_event("startup")
def startup() -> None:
    ensure_indexes()

# Route registrations
from app.routes.legacy import router as legacy_router
from app.api.v1.routes.auth import router as auth_router
from app.api.v1.routes.attendance import router as attendance_router
from app.api.v1.routes.analytics import router as analytics_router
from app.api.v1.routes.admin import router as admin_router

from app.routes.legacy import (
    punch_in,
    punch_out,
    regularize_attendance,
    explain_endpoint,
)

app.include_router(legacy_router)
app.include_router(auth_router, prefix="/api/v1")
app.include_router(attendance_router, prefix="/api/v1")
app.include_router(analytics_router, prefix="/api/v1")
app.include_router(admin_router, prefix="/api/v1")
