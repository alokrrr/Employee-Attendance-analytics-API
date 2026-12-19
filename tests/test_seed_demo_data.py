import sys
from datetime import UTC, date, datetime

import mongomock
import pytest

from app.core.attendance import (
    PRESENCE_STATUSES,
    compute_attendance_date,
    compute_late_minutes,
    compute_overtime,
    compute_work_hours,
)
from app.database import mongodb
from app.database.mongodb import ensure_indexes
from scripts.seed_demo_data import (
    DEFAULT_SEED,
    SUPPORTED_STATUSES,
    SeedSafetyError,
    _confirm_apply,
    build_synthetic_attendance,
    build_synthetic_employees,
    main,
    seed_demo_data,
    validate_target,
)

AS_OF = date(2026, 12, 19)
CREATED_AT = datetime(2026, 12, 19, 8, 0, tzinfo=UTC)


@pytest.fixture
def demo_database():
    client = mongomock.MongoClient()
    database = client["attendance_demo_test"]
    ensure_indexes(database)
    database.users.insert_one(
        {
            "username": "alok-admin",
            "role": "ADMIN",
            "active": True,
            "password_hash": "unchanged-test-hash",
        }
    )
    yield database
    client.close()


def test_dry_run_plans_data_without_writing_to_any_collection(demo_database):
    admin_before = demo_database.users.find_one({"username": "alok-admin"})

    result = seed_demo_data(
        demo_database,
        employee_count=5,
        attendance_days=14,
        seed=DEFAULT_SEED,
        today=AS_OF,
        apply=False,
    )

    assert result.applied is False
    assert len(result.plan.employees_to_insert) == 5
    assert result.plan.attendance_to_insert
    assert demo_database.employees.count_documents({}) == 0
    assert demo_database.attendance_logs.count_documents({}) == 0
    assert demo_database.users.find_one({"username": "alok-admin"}) == admin_before


def test_duplicate_employee_codes_and_attendance_are_skipped(demo_database):
    candidates = build_synthetic_employees(2, DEFAULT_SEED, AS_OF, CREATED_AT)
    demo_database.employees.insert_one(candidates[0])
    existing_attendance = build_synthetic_attendance(
        [candidates[0]], 14, DEFAULT_SEED, AS_OF
    )
    demo_database.attendance_logs.insert_one(existing_attendance[0])

    result = seed_demo_data(
        demo_database,
        employee_count=2,
        attendance_days=14,
        seed=DEFAULT_SEED,
        today=AS_OF,
    )

    assert result.plan.existing_employees_skipped == 1
    assert len(result.plan.employees_to_insert) == 1
    assert result.duplicate_attendance_skipped == 1
    assert all(
        (record["emp_code"], record["date"])
        != (existing_attendance[0]["emp_code"], existing_attendance[0]["date"])
        for record in result.plan.attendance_to_insert
    )


def test_existing_non_demo_employee_is_never_overwritten_or_given_seed_attendance(
    demo_database,
):
    candidate = build_synthetic_employees(2, DEFAULT_SEED, AS_OF, CREATED_AT)[0]
    original_employee = {
        **candidate,
        "name": "Existing employee",
        "email": "existing@example.test",
        "department": "Finance",
    }
    demo_database.employees.insert_one(original_employee)

    result = seed_demo_data(
        demo_database,
        employee_count=2,
        attendance_days=14,
        seed=DEFAULT_SEED,
        today=AS_OF,
    )

    assert result.plan.existing_employees_skipped == 1
    assert len(result.plan.employees_to_insert) == 1
    assert all(
        item["emp_code"] != candidate["emp_code"]
        for item in result.plan.attendance_to_insert
    )
    stored = demo_database.employees.find_one({"emp_code": candidate["emp_code"]})
    assert stored["name"] == "Existing employee"
    assert stored["department"] == "Finance"


def test_repeated_apply_is_idempotent_and_preserves_admin(demo_database):
    admin_before = demo_database.users.find_one({"username": "alok-admin"})

    first = seed_demo_data(
        demo_database,
        employee_count=6,
        attendance_days=14,
        seed=71,
        today=AS_OF,
        apply=True,
    )
    employee_count_after_first = demo_database.employees.count_documents({})
    attendance_count_after_first = demo_database.attendance_logs.count_documents({})
    second = seed_demo_data(
        demo_database,
        employee_count=6,
        attendance_days=14,
        seed=71,
        today=AS_OF,
        apply=True,
    )

    assert first.employees_inserted == 6
    assert first.attendance_inserted > 0
    assert second.employees_inserted == 0
    assert second.existing_employees_skipped == 6
    assert second.attendance_inserted == 0
    assert second.duplicate_attendance_skipped == attendance_count_after_first
    assert demo_database.employees.count_documents({}) == employee_count_after_first
    assert (
        demo_database.attendance_logs.count_documents({})
        == attendance_count_after_first
    )
    assert demo_database.users.find_one({"username": "alok-admin"}) == admin_before
    assert second.verification.admin_active is True


def test_inactive_admin_prevents_even_demo_insertion(demo_database):
    demo_database.users.update_one(
        {"username": "alok-admin"},
        {"$set": {"active": False}},
    )

    with pytest.raises(SeedSafetyError, match="Admin account"):
        seed_demo_data(
            demo_database,
            employee_count=2,
            attendance_days=5,
            today=AS_OF,
            apply=True,
        )

    assert demo_database.employees.count_documents({}) == 0
    assert demo_database.attendance_logs.count_documents({}) == 0


@pytest.mark.parametrize(
    ("environment", "database_name", "mongo_uri"),
    [
        ("production", "attendance_db", "mongodb://localhost:27017"),
        ("development", "attendance-production", "mongodb://localhost:27017"),
        ("development", "attendance_db", "mongodb://prod.example.com:27017"),
        (None, "attendance_db", "mongodb://localhost:27017"),
    ],
)
def test_production_and_unconfigured_targets_are_refused(
    environment,
    database_name,
    mongo_uri,
):
    with pytest.raises(SeedSafetyError):
        validate_target(environment, database_name, mongo_uri)


def test_local_compose_target_is_allowed():
    validate_target("development", "attendance_db", "mongodb://mongo:27017")


def test_production_environment_is_rejected_before_database_connection(monkeypatch):
    monkeypatch.setenv("ENVIRONMENT", "production")
    monkeypatch.setenv("MONGO_DB", "attendance_db")
    monkeypatch.setenv("MONGO_URI", "mongodb://localhost:27017")
    monkeypatch.setattr(sys, "argv", ["seed_demo_data"])
    monkeypatch.setattr(
        mongodb,
        "get_database",
        lambda: pytest.fail("database must not be accessed in production"),
    )

    with pytest.raises(SystemExit) as error:
        main()

    assert error.value.code == 2


def test_apply_confirmation_requires_exact_database_name(monkeypatch):
    monkeypatch.setattr("builtins.input", lambda _prompt: "wrong-name")
    assert _confirm_apply("attendance_db") is False
    monkeypatch.setattr("builtins.input", lambda _prompt: "attendance_db")
    assert _confirm_apply("attendance_db") is True


def test_generated_documents_are_reproducible_and_use_attendance_rules():
    employees = build_synthetic_employees(20, 109, AS_OF, CREATED_AT)
    repeated_employees = build_synthetic_employees(20, 109, AS_OF, CREATED_AT)
    attendance = build_synthetic_attendance(employees, 30, 109, AS_OF)
    repeated_attendance = build_synthetic_attendance(employees, 30, 109, AS_OF)

    assert employees == repeated_employees
    assert attendance == repeated_attendance
    assert all(item["email"].endswith("@example.test") for item in employees)
    assert all(item["name"].startswith("Demo Synthetic ") for item in employees)
    assert all(item["status"] in SUPPORTED_STATUSES for item in attendance)
    assert all(date.fromisoformat(item["date"]).weekday() < 5 for item in attendance)

    for record in attendance:
        employee = next(
            item for item in employees if item["emp_code"] == record["emp_code"]
        )
        if record["status"] in PRESENCE_STATUSES:
            assert (
                compute_attendance_date(
                    record["punch_in"], employee["shift_start"], employee["shift_end"]
                )
                == record["date"]
            )
            assert record["work_hours"] == compute_work_hours(
                record["punch_in"], record["punch_out"]
            )
            assert record["late_minutes"] == compute_late_minutes(
                record["punch_in"], employee["shift_start"], employee["shift_end"]
            )
            assert record["overtime_minutes"] == compute_overtime(
                record["punch_out"],
                employee["shift_start"],
                employee["shift_end"],
                record["date"],
            )
        else:
            assert record["punch_in"] is None
            assert record["punch_out"] is None
            assert record["work_hours"] is None
            assert record["late_minutes"] == 0
            assert record["overtime_minutes"] == 0
