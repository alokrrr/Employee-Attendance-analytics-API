"""Safely seed deterministic synthetic employees and attendance for local demos."""

from __future__ import annotations

import argparse
import hashlib
import os
import random
import re
import sys
from collections import Counter
from dataclasses import dataclass
from datetime import UTC, date, datetime, time, timedelta
from pathlib import Path
from typing import Any

from dotenv import load_dotenv
from pydantic import ValidationError
from pymongo.database import Database
from pymongo.errors import BulkWriteError, PyMongoError
from pymongo.uri_parser import parse_uri

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.core.attendance import (
    IST,
    PRESENCE_STATUSES,
    compute_attendance_date,
    compute_late_minutes,
    compute_overtime,
    compute_work_hours,
)  # noqa: E402 - direct script execution adds the repository root to sys.path.
from app.schemas.attendance import EmployeeIn  # noqa: E402

MAX_EMPLOYEES = 1_000
MAX_ATTENDANCE_DAYS = 90
FIRST_EMPLOYEE_NUMBER = 900_000
DEFAULT_SEED = 20_261_219
DEFAULT_ADMIN_USERNAME = "alok-admin"
ALLOWED_ENVIRONMENTS = {"dev", "development", "local", "test"}
ALLOWED_MONGO_HOSTS = {"localhost", "127.0.0.1", "::1", "mongo"}
DEPARTMENTS = ("Engineering", "HR", "Sales", "Finance", "Operations", "IT")
DEPARTMENT_WEIGHTS = (0.32, 0.10, 0.20, 0.12, 0.16, 0.10)
SHIFTS = (("09:00", "17:30"), ("09:30", "18:30"), ("08:00", "16:30"))
FIRST_NAMES = ("Avery", "Jordan", "Morgan", "Riley", "Casey", "Taylor")
LAST_NAMES = ("Sample", "Example", "Demo", "Test")
EXPLICIT_NON_PRESENCE_STATUSES = ("ABSENT", "LEAVE")
SUPPORTED_STATUSES = PRESENCE_STATUSES | set(EXPLICIT_NON_PRESENCE_STATUSES)

EmployeeDocument = dict[str, Any]
AttendanceDocument = dict[str, Any]


class SeedSafetyError(ValueError):
    """Raised when the configured target is not safe for demo data."""


@dataclass
class SeedPlan:
    database_name: str
    employees_to_insert: list[EmployeeDocument]
    attendance_to_insert: list[AttendanceDocument]
    existing_employees_skipped: int
    duplicate_attendance_skipped: int
    eligible_codes: list[str]
    start_date: str
    end_date: str


@dataclass
class Verification:
    total_employee_count: int
    synthetic_employee_count: int
    attendance_record_count: int
    department_distribution: dict[str, int]
    attendance_status_distribution: dict[str, int]
    admin_active: bool


@dataclass
class SeedResult:
    plan: SeedPlan
    employees_inserted: int
    existing_employees_skipped: int
    attendance_inserted: int
    duplicate_attendance_skipped: int
    verification: Verification
    applied: bool


def validate_target(
    environment: str | None, database_name: str, mongo_uri: str
) -> None:
    """Fail closed unless the configured runtime and MongoDB host are local/dev."""
    normalized_environment = (environment or "").strip().lower()
    if normalized_environment not in ALLOWED_ENVIRONMENTS:
        raise SeedSafetyError(
            "ENVIRONMENT must explicitly be development, local, or test."
        )

    if not database_name.strip():
        raise SeedSafetyError("MongoDB database name is empty; refusing to run.")
    if re.search(
        r"(^|[^a-z0-9])(prod|production|live)([^a-z0-9]|$)",
        database_name.lower(),
    ):
        raise SeedSafetyError("Production-like database names are not allowed.")

    try:
        hosts = {
            host.lower().strip("[]") for host, _port in parse_uri(mongo_uri)["nodelist"]
        }
    except (KeyError, TypeError, ValueError, PyMongoError):
        raise SeedSafetyError("MongoDB URI is invalid; refusing to run.") from None
    if not hosts or not hosts.issubset(ALLOWED_MONGO_HOSTS):
        raise SeedSafetyError(
            "MongoDB must be a local host or the Docker Compose 'mongo' service."
        )


def build_synthetic_employees(
    employee_count: int,
    seed: int,
    today: date,
    created_at: datetime,
) -> list[EmployeeDocument]:
    if not 1 <= employee_count <= MAX_EMPLOYEES:
        raise ValueError(f"employees must be between 1 and {MAX_EMPLOYEES}")

    rng = random.Random(seed)
    employees: list[EmployeeDocument] = []
    for index in range(1, employee_count + 1):
        department = rng.choices(DEPARTMENTS, weights=DEPARTMENT_WEIGHTS, k=1)[0]
        if department == "Operations" and rng.random() < 0.18:
            shift_start, shift_end = "22:00", "06:00"
        else:
            shift_start, shift_end = rng.choice(SHIFTS)

        payload = EmployeeIn.model_validate(
            {
                "emp_code": f"EMP{FIRST_EMPLOYEE_NUMBER + index - 1:06d}",
                "name": (
                    f"Demo Synthetic {rng.choice(FIRST_NAMES)} "
                    f"{rng.choice(LAST_NAMES)} {index:04d}"
                ),
                "email": f"demo.synthetic.{index:04d}@example.test",
                "department": department,
                "shift_start": shift_start,
                "shift_end": shift_end,
                "joined_on": (
                    today - timedelta(days=rng.randint(365, 1095))
                ).isoformat(),
            }
        )
        document = payload.model_dump()
        document["created_at"] = created_at
        employees.append(document)
    return employees


def build_synthetic_attendance(
    employees: list[EmployeeDocument],
    attendance_days: int,
    seed: int,
    today: date,
) -> list[AttendanceDocument]:
    if not 1 <= attendance_days <= MAX_ATTENDANCE_DAYS:
        raise ValueError(f"attendance-days must be between 1 and {MAX_ATTENDANCE_DAYS}")

    end_day = today - timedelta(days=1)
    start_day = end_day - timedelta(days=attendance_days - 1)
    records: list[AttendanceDocument] = []

    for employee in sorted(employees, key=lambda item: item["emp_code"]):
        joined_on = date.fromisoformat(employee["joined_on"])
        for day_offset in range(attendance_days):
            attendance_day = start_day + timedelta(days=day_offset)
            if attendance_day < joined_on or attendance_day.weekday() >= 5:
                continue

            rng = _record_rng(seed, employee["emp_code"], attendance_day)
            status = _choose_status(rng.random())
            if status in EXPLICIT_NON_PRESENCE_STATUSES:
                records.append(
                    _empty_attendance_record(employee, attendance_day, status)
                )
                continue

            punch_in = _punch_in(employee, attendance_day, rng.randint(-7, 45))
            punch_out = _punch_out(
                employee,
                attendance_day,
                rng.randint(-20, 75),
            )
            attendance_date = compute_attendance_date(
                punch_in, employee["shift_start"], employee["shift_end"]
            )
            if attendance_date != attendance_day.isoformat():
                raise ValueError(
                    "Generated punch-in does not match the attendance date."
                )

            work_hours = compute_work_hours(punch_in, punch_out)
            records.append(
                {
                    "emp_code": employee["emp_code"],
                    "date": attendance_date,
                    "status": status,
                    "punch_in": punch_in,
                    "punch_out": punch_out,
                    "work_hours": work_hours,
                    "late_minutes": compute_late_minutes(
                        punch_in, employee["shift_start"], employee["shift_end"]
                    ),
                    "overtime_minutes": compute_overtime(
                        punch_out,
                        employee["shift_start"],
                        employee["shift_end"],
                        attendance_date,
                    ),
                    "half_day": work_hours < 4.50,
                    "history": [],
                }
            )
    return records


def _record_rng(seed: int, emp_code: str, attendance_day: date) -> random.Random:
    key = f"{seed}:{emp_code}:{attendance_day.isoformat()}".encode("ascii")
    stable_seed = int.from_bytes(hashlib.sha256(key).digest()[:8], "big")
    return random.Random(stable_seed)


def _choose_status(draw: float) -> str:
    if draw < 0.015:
        return "ABSENT"
    if draw < 0.04:
        return "LEAVE"
    if draw < 0.08:
        return "WFH"
    if draw < 0.11:
        return "ON_DUTY"
    return "PRESENT"


def _punch_in(
    employee: EmployeeDocument, attendance_day: date, jitter: int
) -> datetime:
    local_time = time.fromisoformat(employee["shift_start"])
    local_punch = datetime.combine(attendance_day, local_time, tzinfo=IST)
    return (local_punch + timedelta(minutes=jitter)).astimezone(UTC)


def _punch_out(
    employee: EmployeeDocument, attendance_day: date, jitter: int
) -> datetime:
    shift_start = time.fromisoformat(employee["shift_start"])
    shift_end = time.fromisoformat(employee["shift_end"])
    end_day = (
        attendance_day + timedelta(days=1)
        if shift_end <= shift_start
        else attendance_day
    )
    local_punch = datetime.combine(end_day, shift_end, tzinfo=IST)
    return (local_punch + timedelta(minutes=jitter)).astimezone(UTC)


def _empty_attendance_record(
    employee: EmployeeDocument,
    attendance_day: date,
    status: str,
) -> AttendanceDocument:
    return {
        "emp_code": employee["emp_code"],
        "date": attendance_day.isoformat(),
        "status": status,
        "punch_in": None,
        "punch_out": None,
        "work_hours": None,
        "late_minutes": 0,
        "overtime_minutes": 0,
        "half_day": False,
        "history": [],
    }


def has_required_unique_indexes(database: Database) -> bool:
    required = (
        (database.employees, (("emp_code", 1),)),
        (database.attendance_logs, (("emp_code", 1), ("date", 1))),
    )
    for collection, required_keys in required:
        indexes = collection.index_information().values()
        if not any(
            index.get("unique") is True and tuple(index.get("key", ())) == required_keys
            for index in indexes
        ):
            return False
    return True


def _require_safe_indexes(database: Database) -> None:
    if not has_required_unique_indexes(database):
        raise SeedSafetyError(
            "Required unique employee and attendance indexes are missing. "
            "Start the API to initialize its indexes, then retry."
        )


def _require_active_admin(database: Database, username: str) -> bool:
    admin = database.users.find_one(
        {"username": username},
        {"_id": 0, "role": 1, "active": 1},
    )
    if (
        not admin
        or admin.get("role") != "ADMIN"
        or admin.get("active", True) is not True
    ):
        raise SeedSafetyError(
            "The configured Admin account must exist, have ADMIN role, and be active."
        )
    return True


def _existing_employee_is_synthetic(
    existing: EmployeeDocument,
    expected: EmployeeDocument,
) -> bool:
    identity_fields = (
        "emp_code",
        "name",
        "email",
        "department",
        "shift_start",
        "shift_end",
    )
    if any(existing.get(field) != expected[field] for field in identity_fields):
        return False
    if not existing.get("name", "").startswith("Demo Synthetic "):
        return False
    if not existing.get("email", "").endswith("@example.test"):
        return False
    try:
        EmployeeIn.model_validate(
            {
                field: existing[field]
                for field in (
                    "emp_code",
                    "name",
                    "email",
                    "department",
                    "shift_start",
                    "shift_end",
                    "joined_on",
                )
            }
        )
    except (KeyError, ValidationError):
        return False
    return True


def build_seed_plan(
    database: Database,
    employee_count: int = 100,
    attendance_days: int = 30,
    seed: int = DEFAULT_SEED,
    today: date | None = None,
    created_at: datetime | None = None,
) -> SeedPlan:
    as_of = today or datetime.now(IST).date()
    inserted_at = created_at or datetime.now(UTC).replace(microsecond=0)
    candidates = build_synthetic_employees(employee_count, seed, as_of, inserted_at)
    candidate_codes = [item["emp_code"] for item in candidates]
    existing_documents = {
        item["emp_code"]: item
        for item in database.employees.find({"emp_code": {"$in": candidate_codes}})
    }

    eligible_employees: list[EmployeeDocument] = []
    employees_to_insert: list[EmployeeDocument] = []
    for candidate in candidates:
        existing = existing_documents.get(candidate["emp_code"])
        if existing is None:
            employees_to_insert.append(candidate)
            eligible_employees.append(candidate)
        elif _existing_employee_is_synthetic(existing, candidate):
            eligible_employees.append(existing)

    attendance_candidates = build_synthetic_attendance(
        eligible_employees,
        attendance_days,
        seed,
        as_of,
    )
    start_day = as_of - timedelta(days=attendance_days)
    end_day = as_of - timedelta(days=1)
    eligible_codes = [item["emp_code"] for item in eligible_employees]
    existing_attendance = (
        {
            (item["emp_code"], item["date"])
            for item in database.attendance_logs.find(
                {
                    "emp_code": {"$in": eligible_codes},
                    "date": {
                        "$gte": start_day.isoformat(),
                        "$lte": end_day.isoformat(),
                    },
                },
                {"_id": 0, "emp_code": 1, "date": 1},
            )
        }
        if eligible_codes
        else set()
    )

    attendance_to_insert = [
        item
        for item in attendance_candidates
        if (item["emp_code"], item["date"]) not in existing_attendance
    ]

    return SeedPlan(
        database_name=database.name,
        employees_to_insert=employees_to_insert,
        attendance_to_insert=attendance_to_insert,
        existing_employees_skipped=len(existing_documents),
        duplicate_attendance_skipped=len(attendance_candidates)
        - len(attendance_to_insert),
        eligible_codes=eligible_codes,
        start_date=start_day.isoformat(),
        end_date=end_day.isoformat(),
    )


def _insert_many(collection: Any, documents: list[dict[str, Any]]) -> tuple[int, int]:
    if not documents:
        return 0, 0
    try:
        result = collection.insert_many(documents, ordered=False)
        return len(result.inserted_ids), 0
    except BulkWriteError as exc:
        details = exc.details or {}
        write_errors = details.get("writeErrors", [])
        if (
            not write_errors
            or any(error.get("code") != 11000 for error in write_errors)
            or details.get("writeConcernErrors")
        ):
            raise RuntimeError(
                "MongoDB bulk insert failed for a non-duplicate reason."
            ) from None
        return int(details.get("nInserted", 0)), len(write_errors)


def _verification(
    database: Database,
    eligible_codes: list[str],
    start_date: str,
    end_date: str,
    admin_username: str,
) -> Verification:
    employee_documents = (
        list(
            database.employees.find(
                {"emp_code": {"$in": eligible_codes}},
                {"_id": 0, "emp_code": 1, "name": 1, "email": 1, "department": 1},
            )
        )
        if eligible_codes
        else []
    )
    synthetic_documents = [
        item
        for item in employee_documents
        if item.get("name", "").startswith("Demo Synthetic ")
        and item.get("email", "").endswith("@example.test")
    ]
    synthetic_codes = [item["emp_code"] for item in synthetic_documents]
    attendance_documents = (
        list(
            database.attendance_logs.find(
                {
                    "emp_code": {"$in": synthetic_codes},
                    "date": {"$gte": start_date, "$lte": end_date},
                },
                {"_id": 0, "status": 1},
            )
        )
        if synthetic_codes
        else []
    )
    return Verification(
        total_employee_count=database.employees.count_documents({}),
        synthetic_employee_count=len(synthetic_documents),
        attendance_record_count=len(attendance_documents),
        department_distribution=dict(
            sorted(Counter(item["department"] for item in synthetic_documents).items())
        ),
        attendance_status_distribution=dict(
            sorted(Counter(item["status"] for item in attendance_documents).items())
        ),
        admin_active=_require_active_admin(database, admin_username),
    )


def seed_demo_data(
    database: Database,
    employee_count: int = 100,
    attendance_days: int = 30,
    seed: int = DEFAULT_SEED,
    apply: bool = False,
    today: date | None = None,
) -> SeedResult:
    _require_safe_indexes(database)
    _require_active_admin(database, DEFAULT_ADMIN_USERNAME)
    plan = build_seed_plan(
        database,
        employee_count=employee_count,
        attendance_days=attendance_days,
        seed=seed,
        today=today,
    )

    employees_inserted = 0
    employee_race_duplicates = 0
    attendance_inserted = 0
    attendance_race_duplicates = 0
    duplicate_attendance_skipped = plan.duplicate_attendance_skipped
    existing_employees_skipped = plan.existing_employees_skipped

    if apply:
        employees_inserted, employee_race_duplicates = _insert_many(
            database.employees,
            plan.employees_to_insert,
        )
        existing_employees_skipped += employee_race_duplicates

        refreshed_plan = build_seed_plan(
            database,
            employee_count=employee_count,
            attendance_days=attendance_days,
            seed=seed,
            today=today,
        )
        attendance_inserted, attendance_race_duplicates = _insert_many(
            database.attendance_logs,
            refreshed_plan.attendance_to_insert,
        )
        duplicate_attendance_skipped = (
            refreshed_plan.duplicate_attendance_skipped + attendance_race_duplicates
        )
        eligible_codes = refreshed_plan.eligible_codes
        start_date = refreshed_plan.start_date
        end_date = refreshed_plan.end_date
    else:
        eligible_codes = plan.eligible_codes
        start_date = plan.start_date
        end_date = plan.end_date

    verification = _verification(
        database,
        eligible_codes,
        start_date,
        end_date,
        DEFAULT_ADMIN_USERNAME,
    )
    return SeedResult(
        plan=plan,
        employees_inserted=employees_inserted,
        existing_employees_skipped=existing_employees_skipped,
        attendance_inserted=attendance_inserted,
        duplicate_attendance_skipped=duplicate_attendance_skipped,
        verification=verification,
        applied=apply,
    )


def _bounded_int(value: str, name: str, maximum: int) -> int:
    try:
        parsed = int(value)
    except ValueError as exc:
        raise argparse.ArgumentTypeError(f"{name} must be an integer") from exc
    if not 1 <= parsed <= maximum:
        raise argparse.ArgumentTypeError(f"{name} must be between 1 and {maximum}")
    return parsed


def _employee_count_arg(value: str) -> int:
    return _bounded_int(value, "--employees", MAX_EMPLOYEES)


def _attendance_days_arg(value: str) -> int:
    return _bounded_int(value, "--attendance-days", MAX_ATTENDANCE_DAYS)


def _confirm_apply(database_name: str) -> bool:
    try:
        confirmation = input(
            f"Type '{database_name}' to confirm synthetic data insertion: "
        )
    except EOFError:
        return False
    return confirmation == database_name


def _print_result(result: SeedResult) -> None:
    plan = result.plan
    mode = "APPLY" if result.applied else "DRY RUN — no database writes"
    print(f"Mode: {mode}")
    print(f"MongoDB database: {plan.database_name}")
    print(f"Employees to insert: {len(plan.employees_to_insert)}")
    print(f"Existing employees skipped: {result.existing_employees_skipped}")
    print(f"Attendance records to insert: {len(plan.attendance_to_insert)}")
    print(
        f"Duplicate attendance records skipped: {result.duplicate_attendance_skipped}"
    )

    if result.applied:
        print(f"Employees inserted: {result.employees_inserted}")
        print(f"Attendance records inserted: {result.attendance_inserted}")
    verification = result.verification
    print(f"Employee count after verification: {verification.total_employee_count}")
    print(f"Synthetic employees verified: {verification.synthetic_employee_count}")
    print(
        "Attendance records verified in seed period: "
        f"{verification.attendance_record_count}"
    )
    print(f"Department distribution: {verification.department_distribution or 'none'}")
    print(
        "Attendance status distribution: "
        f"{verification.attendance_status_distribution or 'none'}"
    )
    print(f"Existing Admin account present and active: {verification.admin_active}")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--apply", action="store_true", help="insert records after confirmation"
    )
    parser.add_argument("--employees", type=_employee_count_arg, default=100)
    parser.add_argument("--attendance-days", type=_attendance_days_arg, default=30)
    parser.add_argument("--seed", type=int, default=DEFAULT_SEED)
    args = parser.parse_args()

    load_dotenv()
    mongo_uri = os.getenv("MONGO_URI", "mongodb://localhost:27017")
    database_name = os.getenv("MONGO_DB", "attendance_db")
    try:
        validate_target(os.getenv("ENVIRONMENT"), database_name, mongo_uri)
    except SeedSafetyError as exc:
        parser.error(str(exc))

    from app.database.mongodb import close_database, get_database

    database = get_database()
    try:
        if not args.apply:
            _print_result(
                seed_demo_data(
                    database,
                    employee_count=args.employees,
                    attendance_days=args.attendance_days,
                    seed=args.seed,
                )
            )
            print("Dry run complete. No database records were written.")
            return

        dry_run = seed_demo_data(
            database,
            employee_count=args.employees,
            attendance_days=args.attendance_days,
            seed=args.seed,
        )
        _print_result(dry_run)
        if not _confirm_apply(database.name):
            print("Confirmation not accepted. No database records were written.")
            return

        applied = seed_demo_data(
            database,
            employee_count=args.employees,
            attendance_days=args.attendance_days,
            seed=args.seed,
            apply=True,
        )
        _print_result(applied)
    except SeedSafetyError as exc:
        raise SystemExit(str(exc)) from None
    except PyMongoError:
        raise SystemExit(
            "MongoDB operation failed. Check database availability and permissions."
        ) from None
    finally:
        close_database()


if __name__ == "__main__":
    main()
