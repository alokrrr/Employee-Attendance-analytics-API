"""MongoDB client and index setup."""

import os

from dotenv import load_dotenv
from pymongo import MongoClient
from pymongo.database import Database

load_dotenv()

client = MongoClient(os.getenv("MONGO_URI", "mongodb://localhost:27017"))
db: Database = client[os.getenv("MONGO_DB", "attendance_db")]


def get_database() -> Database:
    return db


def set_database(database: Database) -> None:
    global db
    db = database


def close_database() -> None:
    client.close()


def ensure_indexes(database: Database | None = None) -> None:
    target = database if database is not None else db
    target.employees.create_index("emp_code", unique=True)
    target.employees.create_index(
        [("department", 1), ("joined_on", 1), ("emp_code", 1)]
    )
    target.employees.create_index("joined_on")
    target.attendance_logs.create_index([("emp_code", 1), ("date", 1)], unique=True)
    target.attendance_logs.create_index([("date", -1), ("emp_code", 1)])
    target.attendance_logs.create_index([("status", 1), ("date", -1), ("emp_code", 1)])
    target.users.create_index("username", unique=True)
    target.users.create_index("emp_code")
