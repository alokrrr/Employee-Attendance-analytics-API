import os
import uuid
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta, timezone
from threading import Barrier

import pytest
from fastapi.testclient import TestClient
from pymongo import MongoClient
from pymongo.errors import DuplicateKeyError, PyMongoError
from pymongo.uri_parser import parse_uri

from app import main
from app.api.dependencies import get_current_user
from app.database.mongodb import get_database, set_database


@pytest.fixture
def mongo_api():
    uri = os.getenv("MONGO_TEST_URI")
    if not uri or os.getenv("MONGO_TEST_ALLOW_DROP") != "1":
        pytest.skip(
            "set MONGO_TEST_URI and MONGO_TEST_ALLOW_DROP=1 "
            "to run isolated MongoDB integration tests"
        )

    try:
        parsed = parse_uri(uri)
    except Exception as exc:
        pytest.fail(f"invalid MONGO_TEST_URI: {exc}")

    allowed_hosts = {"localhost", "127.0.0.1", "::1"}
    nodes = parsed.get("nodelist", [])
    if not nodes or any(host not in allowed_hosts for host, _ in nodes):
        pytest.fail(
            "MONGO_TEST_URI must point to an isolated local MongoDB "
            "host; refusing destructive test setup"
        )

    database_name_hint = parsed.get("database")
    if database_name_hint and not (
        database_name_hint == "attendance_test"
        or database_name_hint.startswith("attendance_test_")
    ):
        pytest.fail(
            "MONGO_TEST_URI database name must start with "
            "'attendance_test'; refusing destructive test setup"
        )

    mongo = MongoClient(uri, serverSelectionTimeoutMS=3000)
    try:
        mongo.admin.command("ping")
    except PyMongoError as exc:
        mongo.close()
        pytest.fail(f"configured MongoDB integration server unavailable: {exc}")

    database_name = f"attendance_test_{uuid.uuid4().hex}"
    database = mongo[database_name]
    previous_db = main.db
    previous_database = get_database()
    main.db = database
    set_database(database)
    try:
        main.app.dependency_overrides[get_current_user] = lambda: {
            "username": "integration-hr",
            "role": "HR",
            "emp_code": None,
            "departments": [],
            "password_hash": None,
        }
        with TestClient(main.app) as api:
            yield api, database
    finally:
        main.app.dependency_overrides.pop(get_current_user, None)
        mongo.drop_database(database_name)
        main.db = previous_db
        set_database(previous_database)
        mongo.close()


def employee(code, department, joined_on):
    return {
        "emp_code": code,
        "name": code,
        "email": f"{code.lower()}@example.com",
        "department": department,
        "shift_start": "09:30",
        "shift_end": "18:30",
        "joined_on": joined_on,
        "created_at": datetime(2026, 1, 1, tzinfo=UTC),
    }


def log(code, day, status, late=0, overtime=0, hours=8.0, half_day=False):
    return {
        "emp_code": code,
        "date": day,
        "status": status,
        "punch_in": None,
        "punch_out": None,
        "work_hours": hours,
        "late_minutes": late,
        "overtime_minutes": overtime,
        "half_day": half_day,
    }


def epoch_ms(year, month, day, hour, minute):
    return int(datetime(year, month, day, hour, minute, tzinfo=UTC).timestamp() * 1000)


def ist_epoch_ms(year, month, day, hour, minute):
    ist = timezone(timedelta(hours=5, minutes=30))
    return int(
        datetime(year, month, day, hour, minute, tzinfo=ist).astimezone(UTC).timestamp()
        * 1000
    )


def test_mongodb_overnight_and_invalid_punchout_states(mongo_api):
    api, database = mongo_api
    created = api.post(
        "/employees",
        json={
            "emp_code": "EMP9001",
            "name": "Night Shift",
            "email": "night@example.com",
            "department": "Operations",
            "shift_start": "22:00",
            "shift_end": "06:00",
            "joined_on": "2026-01-01",
        },
    )
    assert created.status_code == 201

    punch_in_ms = ist_epoch_ms(2026, 1, 5, 23, 30)
    punch_in = api.post(
        "/attendance/punch-in",
        json={"emp_code": "EMP9001", "punched_at": punch_in_ms},
    )
    assert punch_in.status_code == 201, punch_in.text
    assert punch_in.json()["date"] == "2026-01-05"
    assert punch_in.json()["late_minutes"] == 90

    punch_out = api.post(
        "/attendance/punch-out",
        json={
            "emp_code": "EMP9001",
            "punched_at": ist_epoch_ms(2026, 1, 6, 6, 30),
        },
    )
    assert punch_out.status_code == 200, punch_out.text
    record = punch_out.json()
    assert record["work_hours"] == 7.0
    assert record["overtime_minutes"] == 30
    assert record["half_day"] is False

    repeated = api.post(
        "/attendance/punch-out",
        json={
            "emp_code": "EMP9001",
            "punched_at": ist_epoch_ms(2026, 1, 6, 6, 31),
        },
    )
    assert repeated.status_code == 409

    no_punch_in = api.post(
        "/employees",
        json={
            "emp_code": "EMP9002",
            "name": "No Punch",
            "email": "nopunch@example.com",
            "department": "Operations",
            "shift_start": "22:00",
            "shift_end": "06:00",
            "joined_on": "2026-01-01",
        },
    )
    assert no_punch_in.status_code == 201
    missing = api.post(
        "/attendance/punch-out",
        json={
            "emp_code": "EMP9002",
            "punched_at": ist_epoch_ms(2026, 1, 6, 6, 30),
        },
    )
    assert missing.status_code == 404

    before_start = api.post(
        "/attendance/punch-in",
        json={
            "emp_code": "EMP9002",
            "punched_at": ist_epoch_ms(2026, 1, 6, 22, 5),
        },
    )
    assert before_start.status_code == 201
    before_start_record = before_start.json()
    assert before_start_record["date"] == "2026-01-06"
    assert before_start_record["late_minutes"] == 0

    invalid_out = api.post(
        "/attendance/punch-out",
        json={
            "emp_code": "EMP9002",
            "punched_at": ist_epoch_ms(2026, 1, 6, 22, 4),
        },
    )
    assert invalid_out.status_code == 422

    stored = database.attendance_logs.find_one({"emp_code": "EMP9001"})
    assert stored["date"] == "2026-01-05"
    assert stored["work_hours"] == 7.0
    assert stored["overtime_minutes"] == 30
    assert stored["history"] == []


def test_mongodb_real_compound_index_uniqueness(mongo_api):
    api, database = mongo_api

    database.employees.insert_one(
        {
            "emp_code": "EMP101",
            "name": "EMP101",
            "email": "emp101@example.com",
            "department": "QA",
            "shift_start": "09:30",
            "shift_end": "18:30",
            "joined_on": "2026-01-01",
        }
    )
    with pytest.raises(DuplicateKeyError):
        database.employees.insert_one(
            {
                "emp_code": "EMP101",
                "name": "Duplicate",
                "email": "duplicate@example.com",
                "department": "QA",
                "shift_start": "09:30",
                "shift_end": "18:30",
                "joined_on": "2026-01-01",
            }
        )

    employee_indexes = database.employees.index_information()
    assert employee_indexes["emp_code_1"]["unique"] is True

    first = database.attendance_logs.insert_one(
        {
            "emp_code": "EMP101",
            "date": "2026-12-19",
            "status": "PRESENT",
        }
    )
    assert first.inserted_id is not None

    with pytest.raises(DuplicateKeyError):
        database.attendance_logs.insert_one(
            {
                "emp_code": "EMP101",
                "date": "2026-12-19",
                "status": "PRESENT",
            }
        )

    database.attendance_logs.insert_one(
        {"emp_code": "EMP102", "date": "2026-12-19", "status": "PRESENT"}
    )
    database.attendance_logs.insert_one(
        {"emp_code": "EMP101", "date": "2026-12-20", "status": "PRESENT"}
    )

    indexes = database.attendance_logs.index_information()
    compound = indexes["emp_code_1_date_1"]
    assert compound["unique"] is True
    assert compound["key"] == [("emp_code", 1), ("date", 1)]
    assert database.attendance_logs.count_documents({"emp_code": "EMP101"}) == 2
    assert database.attendance_logs.count_documents({"emp_code": "EMP102"}) == 1


def test_mongodb_ten_way_regularization_history(mongo_api):
    api, database = mongo_api
    created = api.post(
        "/employees",
        json={
            "emp_code": "EMP8801",
            "name": "Concurrent Corrections",
            "email": "corrections@example.com",
            "department": "QA",
            "joined_on": "2026-01-01",
        },
    )
    assert created.status_code == 201
    punch = api.post(
        "/attendance/punch-in",
        json={
            "emp_code": "EMP8801",
            "punched_at": ist_epoch_ms(2026, 1, 5, 9, 30),
        },
    )
    assert punch.status_code == 201

    barrier = Barrier(10)
    statuses = [
        "WFH",
        "ON_DUTY",
        "PRESENT",
        "WFH",
        "ON_DUTY",
        "PRESENT",
        "WFH",
        "ON_DUTY",
        "PRESENT",
        "WFH",
    ]

    def regularize(status, index):
        barrier.wait()
        return api.patch(
            "/attendance/EMP8801/2026-01-05",
            json={
                "status": status,
                "reason": f"Concurrent correction {index}",
                "regularized_by": f"caller-{index}",
            },
        ).status_code

    with ThreadPoolExecutor(max_workers=10) as pool:
        statuses_result = list(
            pool.map(
                lambda values: regularize(*values),
                [(status, index) for index, status in enumerate(statuses)],
            )
        )

    success_count = statuses_result.count(200)
    conflict_count = statuses_result.count(409)
    unchanged_count = statuses_result.count(422)
    print(
        "ten_way_regularization "
        f"success={success_count} conflict={conflict_count} "
        f"unchanged={unchanged_count}"
    )
    assert sum((success_count, conflict_count, unchanged_count)) == 10
    assert success_count >= 1

    record = database.attendance_logs.find_one({"emp_code": "EMP8801"})
    history = record["history"]
    assert len(history) == success_count
    assert all(entry["by"] == "integration-hr" for entry in history)
    assert all(entry["changes"] for entry in history)
    assert record["status"] in {"PRESENT", "WFH", "ON_DUTY"}
    assert record["punch_in"] is not None
    assert record["punch_out"] is None
    assert record["work_hours"] is None
    assert record["overtime_minutes"] == 0
    assert record["half_day"] is False


def test_mongodb_analytics_explain_at_100k(mongo_api):
    api, database = mongo_api
    employees = []
    for i in range(1000):
        employees.append(
            employee(
                f"EMP{9000 + i:04d}",
                "Engineering" if i % 2 == 0 else "Sales",
                "2026-01-01",
            )
        )
    database.employees.insert_many(employees)

    attendance_docs = []
    start = datetime(2026, 1, 1, tzinfo=UTC)
    for i in range(1000):
        code = f"EMP{9000 + i:04d}"
        for day_offset in range(100):
            day = (start + timedelta(days=day_offset)).date().isoformat()
            status = "PRESENT" if day_offset % 10 else ("WFH" if i % 3 else "ON_DUTY")
            attendance_docs.append(
                {
                    "emp_code": code,
                    "date": day,
                    "status": status,
                    "punch_in": None,
                    "punch_out": None,
                    "work_hours": 8.0,
                    "late_minutes": 10 if (i + day_offset) % 11 == 0 else 0,
                    "overtime_minutes": 30 if (i + day_offset) % 17 == 0 else 0,
                    "half_day": False,
                    "history": [],
                }
            )
            if len(attendance_docs) == 5000:
                database.attendance_logs.insert_many(attendance_docs)
                attendance_docs = []
    if attendance_docs:
        database.attendance_logs.insert_many(attendance_docs)

    assert database.attendance_logs.count_documents({}) == 100000

    queries = [
        (
            "employee_monthly",
            "/admin/explain/employee_monthly?emp_code=EMP9500&month=2026-01",
        ),
        (
            "department_summary",
            "/admin/explain/department_summary?month=2026-01&department=Engineering",
        ),
        (
            "late_leaderboard",
            "/admin/explain/late_leaderboard"
            "?month=2026-01&department=Engineering&limit=10",
        ),
        (
            "department_trend",
            "/admin/explain/department_trend"
            "?department=Engineering&from=2026-01-01&to=2026-04-02",
        ),
    ]

    def summarize(value):
        stats = []
        winning = []
        stages = []

        def walk(item):
            if isinstance(item, dict):
                if "executionStats" in item:
                    stats.append(item["executionStats"])
                if "winningPlan" in item:
                    winning.append(item["winningPlan"])
                for key in item:
                    if key.startswith("$") or key.startswith("_internal"):
                        stages.append(key)
                for child in item.values():
                    walk(child)
            elif isinstance(item, list):
                for child in item:
                    walk(child)

        walk(value)
        execution = stats[0] if stats else {}
        return {
            "winningPlan": winning[0] if winning else None,
            "stages": list(dict.fromkeys(stages)),
            "nReturned": execution.get("nReturned"),
            "totalKeysExamined": execution.get("totalKeysExamined"),
            "totalDocsExamined": execution.get("totalDocsExamined"),
            "executionTimeMillis": execution.get("executionTimeMillis"),
        }

    for name, url in queries:
        response = api.get(url)
        assert response.status_code == 200, response.text
        print(f"{name}_explain={summarize(response.json()['explain'])}")


def test_mongodb_atomic_punchout_and_regularization_history(mongo_api):
    api, database = mongo_api
    created = api.post(
        "/employees",
        json={
            "emp_code": "EMP8001",
            "name": "Concurrency",
            "email": "concurrency@example.com",
            "department": "QA",
            "joined_on": "2026-01-01",
        },
    )
    assert created.status_code == 201

    created = api.post(
        "/employees",
        json={
            "emp_code": "EMP8002",
            "name": "Punch-in race",
            "email": "punch-in-race@example.com",
            "department": "QA",
            "joined_on": "2026-01-01",
        },
    )
    assert created.status_code == 201
    punch_in_barrier = Barrier(10)

    def punch_in():
        punch_in_barrier.wait()
        return api.post(
            "/attendance/punch-in",
            json={
                "emp_code": "EMP8002",
                "punched_at": epoch_ms(2026, 1, 5, 4, 0),
            },
        ).status_code

    with ThreadPoolExecutor(max_workers=10) as pool:
        punch_in_statuses = list(pool.map(lambda _: punch_in(), range(10)))
    assert punch_in_statuses.count(201) == 1
    assert punch_in_statuses.count(409) == 9
    assert database.attendance_logs.count_documents({"emp_code": "EMP8002"}) == 1
    assert database.attendance_logs.find_one({"emp_code": "EMP8002"})["history"] == []

    punch_in_epoch = epoch_ms(2026, 1, 5, 4, 0)
    assert (
        api.post(
            "/attendance/punch-in",
            json={"emp_code": "EMP8001", "punched_at": punch_in_epoch},
        ).status_code
        == 201
    )

    barrier = Barrier(10)

    def punch_out():
        barrier.wait()
        return api.post(
            "/attendance/punch-out",
            json={"emp_code": "EMP8001", "punched_at": epoch_ms(2026, 1, 5, 13, 0)},
        ).status_code

    with ThreadPoolExecutor(max_workers=10) as pool:
        punch_out_statuses = list(pool.map(lambda _: punch_out(), range(10)))
    assert punch_out_statuses.count(200) == 1
    assert punch_out_statuses.count(409) == 9
    assert database.attendance_logs.find_one({"emp_code": "EMP8001"})["history"] == []

    regularization_barrier = Barrier(2)

    def regularize(status, actor):
        regularization_barrier.wait()
        return api.patch(
            "/attendance/EMP8001/2026-01-05",
            json={
                "status": status,
                "reason": f"Correction by {actor}",
                "regularized_by": actor,
            },
        )

    with ThreadPoolExecutor(max_workers=2) as pool:
        corrections = list(
            pool.map(
                lambda values: regularize(*values),
                [("WFH", "hr.one"), ("ON_DUTY", "hr.two")],
            )
        )
    assert [response.status_code for response in corrections] == [200, 200]

    record = database.attendance_logs.find_one({"emp_code": "EMP8001"})
    assert len(record["history"]) == 2
    assert {entry["by"] for entry in record["history"]} == {"integration-hr"}
    assert all(isinstance(entry["at"], datetime) for entry in record["history"])
    assert record["history"][0]["changes"]["status"]["from"] == "PRESENT"
    assert record["history"][1]["changes"]["status"]["from"] in {"WFH", "ON_DUTY"}


def test_mongodb_monthly_and_department_summary_edge_cases(mongo_api):
    api, database = mongo_api
    database.employees.insert_many(
        [
            employee("EMP8101", "Ops", "2026-07-06"),
            employee("EMP8102", "Ops", "2026-07-06"),
            employee("EMP8103", "Ops", "2026-08-01"),
            employee("EMP8104", "Idle", "2026-07-01"),
        ]
    )
    database.attendance_logs.insert_many(
        [
            log("EMP8101", "2026-07-06", "PRESENT", late=20, overtime=30, hours=8.0),
            log("EMP8101", "2026-07-04", "PRESENT", late=10, overtime=40, hours=6.0),
            log("EMP8102", "2026-07-07", "WFH", hours=4.49, half_day=True),
        ]
    )

    monthly = api.get("/analytics/employees/EMP8101/monthly?month=2026-07")
    assert monthly.status_code == 200, monthly.text
    assert monthly.json() == {
        "emp_code": "EMP8101",
        "month": "2026-07",
        "working_days": 20,
        "present_days": 1,
        "leave_days": 0,
        "late_count": 2,
        "total_late_minutes": 30,
        "total_overtime_minutes": 70,
        "attendance_pct": 5.0,
    }

    summary = api.get("/analytics/departments/summary?month=2026-07")
    assert summary.status_code == 200, summary.text
    rows = {item["department"]: item for item in summary.json()["items"]}
    assert rows["Ops"] == {
        "department": "Ops",
        "headcount": 2,
        "present_days": 1.5,
        "avg_work_hours": 6.16,
        "late_count": 2,
        "total_late_minutes": 30,
        "leave_count": 0,
        "on_duty_count": 0,
    }
    assert rows["Idle"] == {
        "department": "Idle",
        "headcount": 1,
        "present_days": 0,
        "avg_work_hours": None,
        "late_count": 0,
        "total_late_minutes": 0,
        "leave_count": 0,
        "on_duty_count": 0,
    }


def test_mongodb_leaderboard_competition_ties_and_cutoff(mongo_api):
    api, database = mongo_api
    database.employees.insert_many(
        [employee(f"EMP82{number:02d}", "Rank", "2026-01-01") for number in range(1, 5)]
    )
    database.attendance_logs.insert_many(
        [
            log("EMP8201", "2026-07-06", "PRESENT", late=100),
            log("EMP8202", "2026-07-06", "PRESENT", late=90),
            log("EMP8203", "2026-07-06", "PRESENT", late=90),
            log("EMP8204", "2026-07-06", "PRESENT", late=50),
        ]
    )

    response = api.get("/analytics/leaderboard/late?month=2026-07&limit=2")
    assert response.status_code == 200, response.text
    assert [
        (item["rank"], item["emp_code"], item["total_late_minutes"])
        for item in response.json()["items"]
    ] == [
        (1, "EMP8201", 100),
        (2, "EMP8202", 90),
        (2, "EMP8203", 90),
    ]


def test_mongodb_trend_gap_fill_moving_average_and_explain(mongo_api):
    api, database = mongo_api
    database.employees.insert_many(
        [
            employee("EMP8301", "Trend", "2026-07-06"),
            employee("EMP8302", "Trend", "2026-07-08"),
            *[
                employee(f"EMP84{number:02d}", "Round", "2026-07-01")
                for number in range(1, 33)
            ],
        ]
    )
    database.attendance_logs.insert_many(
        [
            log("EMP8301", "2026-07-06", "PRESENT"),
            log("EMP8301", "2026-07-08", "PRESENT"),
            log("EMP8302", "2026-07-13", "WFH", half_day=True),
            log("EMP8401", "2026-07-06", "PRESENT"),
        ]
    )

    response = api.get(
        "/analytics/departments/Trend/trend?from=2026-07-06&to=2026-07-13"
    )
    assert response.status_code == 200, response.text
    items = response.json()["items"]
    assert len(items) == 8
    assert items[0]["date"] == "2026-07-06"
    assert items[1]["attendance_rate"] == 0.0
    assert items[2]["headcount"] == 2
    assert items[2]["attendance_rate"] == 0.5
    assert items[5]["attendance_rate"] is None
    assert items[5]["moving_avg_7d"] == 0.3
    assert items[7]["attendance_rate"] == 0.25
    assert items[7]["moving_avg_7d"] == 0.15

    explain = api.get("/admin/explain/employee_monthly?emp_code=EMP8301&month=2026-07")
    assert explain.status_code == 200, explain.text
    explanation = explain.json()["explain"]
    cursor_explain = explanation["stages"][0]["$cursor"]
    assert cursor_explain["executionStats"]["nReturned"] == 1

    def has_stage(value, stage):
        if isinstance(value, dict):
            return value.get("stage") == stage or any(
                has_stage(child, stage) for child in value.values()
            )
        if isinstance(value, list):
            return any(has_stage(child, stage) for child in value)
        return False

    assert has_stage(explanation, "IXSCAN")
    assert not has_stage(explanation, "COLLSCAN")

    attendance_explain = api.get(
        "/admin/explain/attendance_list"
        "?emp_code=EMP8301&date_from=2026-07-06&date_to=2026-07-13"
    )
    assert attendance_explain.status_code == 200, attendance_explain.text
    attendance_plan = attendance_explain.json()["explain"]
    assert has_stage(attendance_plan, "IXSCAN")
    assert not has_stage(attendance_plan, "COLLSCAN")

    explain_trend = api.get(
        "/admin/explain/department_trend?department=Trend&from=2026-07-06&to=2026-07-13"
    )
    assert explain_trend.status_code == 200, explain_trend.text
    trend_explanation = explain_trend.json()["explain"]
    densify_explain = next(
        stage for stage in trend_explanation["stages"] if "$_internalDensify" in stage
    )
    assert densify_explain["nReturned"] == 8
    assert "executionTimeMillisEstimate" in densify_explain

    rounded = api.get(
        "/analytics/departments/Round/trend?from=2026-07-06&to=2026-07-06"
    )
    assert rounded.status_code == 200, rounded.text
    assert rounded.json()["items"][0]["attendance_rate"] == 0.0313
