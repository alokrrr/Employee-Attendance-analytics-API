"""MongoDB aggregation pipeline builders."""

from datetime import date, datetime, time, timedelta, timezone
from typing import Any, Optional

from app.core.attendance import month_bounds

UTC = timezone.utc

def month_date_strings(month: str) -> tuple[str, str]:
    start, end = month_bounds(month)
    return start.isoformat(), end.isoformat()


def employee_monthly_pipeline(emp_code: str, month: str) -> list[dict[str, Any]]:
    month_start, month_end = month_date_strings(month)
    weekday = {
        "$in": [
            {"$dayOfWeek": {"$dateFromString": {"dateString": "$date"}}},
            [2, 3, 4, 5, 6],
        ]
    }
    present = {"$in": ["$status", ["PRESENT", "WFH", "ON_DUTY"]]}
    return [
        {"$match": {"emp_code": emp_code}},
        {
            "$set": {
                "_joined_date": {"$dateFromString": {"dateString": "$joined_on"}},
                "_month_start": {"$dateFromString": {"dateString": month_start}},
                "_month_end": {"$dateFromString": {"dateString": month_end}},
            }
        },
        {
            "$set": {
                "_working_start": {
                    "$cond": [
                        {"$gt": ["$_joined_date", "$_month_start"]},
                        "$_joined_date",
                        "$_month_start",
                    ]
                }
            }
        },
        {
            "$set": {
                "working_days": {
                    "$cond": [
                        {"$gt": ["$_joined_date", "$_month_end"]},
                        0,
                        {
                            "$size": {
                                "$filter": {
                                    "input": {
                                        "$map": {
                                            "input": {
                                                "$range": [
                                                    0,
                                                    {
                                                        "$add": [
                                                            {
                                                                "$dateDiff": {
                                                                    "startDate": "$_working_start",
                                                                    "endDate": "$_month_end",
                                                                    "unit": "day",
                                                                }
                                                            },
                                                            1,
                                                        ]
                                                    },
                                                ]
                                            },
                                            "as": "offset",
                                            "in": {
                                                "$dateAdd": {
                                                    "startDate": "$_working_start",
                                                    "unit": "day",
                                                    "amount": "$$offset",
                                                }
                                            },
                                        }
                                    },
                                    "as": "workday",
                                    "cond": {
                                        "$in": [
                                            {"$dayOfWeek": "$$workday"},
                                            [2, 3, 4, 5, 6],
                                        ]
                                    },
                                }
                            }
                        },
                    ]
                }
            }
        },
        {
            "$lookup": {
                "from": "attendance_logs",
                "let": {
                    "code": "$emp_code",
                    "month_start": month_start,
                    "month_end": month_end,
                },
                "pipeline": [
                    {
                        "$match": {
                            "$expr": {
                                "$and": [
                                    {"$eq": ["$emp_code", "$$code"]},
                                    {"$gte": ["$date", "$$month_start"]},
                                    {"$lte": ["$date", "$$month_end"]},
                                ]
                            }
                        }
                    },
                    {
                        "$group": {
                            "_id": None,
                            "present_days": {
                                "$sum": {
                                    "$cond": [
                                        {"$and": [present, weekday]},
                                        {
                                            "$cond": [
                                                {"$ifNull": ["$half_day", False]},
                                                0.5,
                                                1,
                                            ]
                                        },
                                        0,
                                    ]
                                }
                            },
                            "leave_days": {
                                "$sum": {"$cond": [{"$eq": ["$status", "LEAVE"]}, 1, 0]}
                            },
                            "late_count": {
                                "$sum": {"$cond": [{"$gt": ["$late_minutes", 0]}, 1, 0]}
                            },
                            "total_late_minutes": {
                                "$sum": {
                                    "$cond": [
                                        {"$gt": ["$late_minutes", 0]},
                                        "$late_minutes",
                                        0,
                                    ]
                                }
                            },
                            "total_overtime_minutes": {
                                "$sum": {"$ifNull": ["$overtime_minutes", 0]}
                            },
                        }
                    },
                ],
                "as": "_monthly",
            }
        },
        {"$set": {"_totals": {"$ifNull": [{"$arrayElemAt": ["$_monthly", 0]}, {}]}}},
        {
            "$set": {
                "present_days": {"$ifNull": ["$_totals.present_days", 0]},
                "attendance_pct": {
                    "$cond": [
                        {"$gt": ["$working_days", 0]},
                        {
                            "$divide": [
                                {
                                    "$floor": {
                                        "$add": [
                                            {
                                                "$multiply": [
                                                    {
                                                        "$divide": [
                                                            {
                                                                "$ifNull": [
                                                                    "$_totals.present_days",
                                                                    0,
                                                                ]
                                                            },
                                                            "$working_days",
                                                        ]
                                                    },
                                                    10000,
                                                ]
                                            },
                                            0.5,
                                        ]
                                    }
                                },
                                100,
                            ]
                        },
                        None,
                    ]
                },
            }
        },
        {
            "$project": {
                "_id": 0,
                "emp_code": 1,
                "working_days": 1,
                "present_days": 1,
                "leave_days": {"$ifNull": ["$_totals.leave_days", 0]},
                "late_count": {"$ifNull": ["$_totals.late_count", 0]},
                "total_late_minutes": {"$ifNull": ["$_totals.total_late_minutes", 0]},
                "total_overtime_minutes": {
                    "$ifNull": ["$_totals.total_overtime_minutes", 0]
                },
                "attendance_pct": 1,
            }
        },
    ]


def department_summary_pipeline(
    month: str, department: Optional[str]
) -> list[dict[str, Any]]:
    month_start, month_end = month_date_strings(month)
    employee_match: dict[str, Any] = {"joined_on": {"$lte": month_end}}
    if department is not None:
        employee_match["department"] = department
    present = {"$in": ["$status", ["PRESENT", "WFH", "ON_DUTY"]]}
    weekday = {
        "$in": [
            {"$dayOfWeek": {"$dateFromString": {"dateString": "$date"}}},
            [2, 3, 4, 5, 6],
        ]
    }
    return [
        {"$match": employee_match},
        {
            "$lookup": {
                "from": "attendance_logs",
                "let": {"code": "$emp_code"},
                "pipeline": [
                    {
                        "$match": {
                            "$expr": {
                                "$and": [
                                    {"$eq": ["$emp_code", "$$code"]},
                                    {"$gte": ["$date", month_start]},
                                    {"$lte": ["$date", month_end]},
                                ]
                            }
                        }
                    },
                    {
                        "$group": {
                            "_id": None,
                            "present_days": {
                                "$sum": {
                                    "$cond": [
                                        {"$and": [present, weekday]},
                                        {
                                            "$cond": [
                                                {"$ifNull": ["$half_day", False]},
                                                0.5,
                                                1,
                                            ]
                                        },
                                        0,
                                    ]
                                }
                            },
                            "work_hours_total": {
                                "$sum": {
                                    "$cond": [
                                        {
                                            "$and": [
                                                present,
                                                {"$isNumber": "$work_hours"},
                                            ]
                                        },
                                        "$work_hours",
                                        0,
                                    ]
                                }
                            },
                            "work_hours_count": {
                                "$sum": {
                                    "$cond": [
                                        {
                                            "$and": [
                                                present,
                                                {"$isNumber": "$work_hours"},
                                            ]
                                        },
                                        1,
                                        0,
                                    ]
                                }
                            },
                            "late_count": {
                                "$sum": {"$cond": [{"$gt": ["$late_minutes", 0]}, 1, 0]}
                            },
                            "total_late_minutes": {
                                "$sum": {
                                    "$cond": [
                                        {"$gt": ["$late_minutes", 0]},
                                        "$late_minutes",
                                        0,
                                    ]
                                }
                            },
                            "leave_count": {
                                "$sum": {"$cond": [{"$eq": ["$status", "LEAVE"]}, 1, 0]}
                            },
                            "on_duty_count": {
                                "$sum": {
                                    "$cond": [{"$eq": ["$status", "ON_DUTY"]}, 1, 0]
                                }
                            },
                        }
                    },
                ],
                "as": "_monthly",
            }
        },
        {"$set": {"_totals": {"$ifNull": [{"$arrayElemAt": ["$_monthly", 0]}, {}]}}},
        {
            "$group": {
                "_id": "$department",
                "headcount": {"$sum": 1},
                "present_days": {"$sum": {"$ifNull": ["$_totals.present_days", 0]}},
                "work_hours_total": {
                    "$sum": {"$ifNull": ["$_totals.work_hours_total", 0]}
                },
                "work_hours_count": {
                    "$sum": {"$ifNull": ["$_totals.work_hours_count", 0]}
                },
                "late_count": {"$sum": {"$ifNull": ["$_totals.late_count", 0]}},
                "total_late_minutes": {
                    "$sum": {"$ifNull": ["$_totals.total_late_minutes", 0]}
                },
                "leave_count": {"$sum": {"$ifNull": ["$_totals.leave_count", 0]}},
                "on_duty_count": {"$sum": {"$ifNull": ["$_totals.on_duty_count", 0]}},
            }
        },
        {
            "$set": {
                "avg_work_hours": {
                    "$cond": [
                        {"$gt": ["$work_hours_count", 0]},
                        {
                            "$divide": [
                                {
                                    "$floor": {
                                        "$add": [
                                            {
                                                "$multiply": [
                                                    {
                                                        "$divide": [
                                                            "$work_hours_total",
                                                            "$work_hours_count",
                                                        ]
                                                    },
                                                    100,
                                                ]
                                            },
                                            0.5,
                                        ]
                                    }
                                },
                                100,
                            ]
                        },
                        None,
                    ]
                }
            }
        },
        {"$sort": {"_id": 1}},
        {
            "$project": {
                "_id": 0,
                "department": "$_id",
                "headcount": 1,
                "present_days": 1,
                "avg_work_hours": 1,
                "late_count": 1,
                "total_late_minutes": 1,
                "leave_count": 1,
                "on_duty_count": 1,
            }
        },
    ]


def leaderboard_pipeline(month: str, department: Optional[str]) -> list[dict[str, Any]]:
    month_start, month_end = month_date_strings(month)
    employee_pipeline: list[dict[str, Any]] = [
        {"$match": {"$expr": {"$eq": ["$emp_code", "$$code"]}}},
    ]
    if department is not None:
        employee_pipeline.append({"$match": {"department": department}})
    employee_pipeline.append({"$project": {"_id": 0, "name": 1, "department": 1}})
    return [
        {"$match": {"date": {"$gte": month_start, "$lte": month_end}}},
        {
            "$lookup": {
                "from": "employees",
                "let": {"code": "$emp_code"},
                "pipeline": employee_pipeline,
                "as": "_employee",
            }
        },
        {"$unwind": "$_employee"},
        {
            "$group": {
                "_id": "$emp_code",
                "name": {"$first": "$_employee.name"},
                "department": {"$first": "$_employee.department"},
                "total_late_minutes": {
                    "$sum": {
                        "$cond": [
                            {"$gt": ["$late_minutes", 0]},
                            "$late_minutes",
                            0,
                        ]
                    }
                },
                "late_count": {
                    "$sum": {"$cond": [{"$gt": ["$late_minutes", 0]}, 1, 0]}
                },
            }
        },
        {"$match": {"total_late_minutes": {"$gt": 0}}},
        {
            "$setWindowFields": {
                "sortBy": {"total_late_minutes": -1},
                "output": {"rank": {"$rank": {}}},
            }
        },
        {"$sort": {"total_late_minutes": -1, "_id": 1}},
        {
            "$project": {
                "_id": 0,
                "rank": 1,
                "emp_code": "$_id",
                "name": 1,
                "department": 1,
                "total_late_minutes": 1,
                "late_count": 1,
            }
        },
    ]


def department_trend_pipeline(
    department: str, from_date: str, to_date: str
) -> list[dict[str, Any]]:
    start_day = date.fromisoformat(from_date)
    end_day = date.fromisoformat(to_date)
    start_dt = datetime.combine(start_day, time.min, tzinfo=UTC)
    end_exclusive = datetime.combine(end_day + timedelta(days=1), time.min, tzinfo=UTC)
    return [
        {"$documents": [{"date": start_dt}]},
        {
            "$densify": {
                "field": "date",
                "range": {
                    "step": 1,
                    "unit": "day",
                    "bounds": [start_dt, end_exclusive],
                },
            }
        },
        {
            "$set": {
                "date_key": {
                    "$dateToString": {
                        "date": "$date",
                        "format": "%Y-%m-%d",
                        "timezone": "UTC",
                    }
                }
            }
        },
        {
            "$lookup": {
                "from": "employees",
                "let": {"day": "$date_key"},
                "pipeline": [
                    {"$match": {"department": department}},
                    {"$match": {"$expr": {"$lte": ["$joined_on", "$$day"]}}},
                    {"$count": "count"},
                ],
                "as": "_headcount",
            }
        },
        {
            "$lookup": {
                "from": "attendance_logs",
                "let": {"day": "$date_key"},
                "pipeline": [
                    {"$match": {"$expr": {"$eq": ["$date", "$$day"]}}},
                    {
                        "$lookup": {
                            "from": "employees",
                            "let": {"code": "$emp_code", "day": "$$day"},
                            "pipeline": [
                                {"$match": {"department": department}},
                                {
                                    "$match": {
                                        "$expr": {
                                            "$and": [
                                                {"$eq": ["$emp_code", "$$code"]},
                                                {"$lte": ["$joined_on", "$$day"]},
                                            ]
                                        }
                                    }
                                },
                                {"$project": {"_id": 0, "emp_code": 1}},
                            ],
                            "as": "_employee",
                        }
                    },
                    {"$unwind": "$_employee"},
                    {
                        "$group": {
                            "_id": None,
                            "present_count": {
                                "$sum": {
                                    "$cond": [
                                        {
                                            "$in": [
                                                "$status",
                                                ["PRESENT", "WFH", "ON_DUTY"],
                                            ]
                                        },
                                        {
                                            "$cond": [
                                                {"$ifNull": ["$half_day", False]},
                                                0.5,
                                                1,
                                            ]
                                        },
                                        0,
                                    ]
                                }
                            },
                            "late_count": {
                                "$sum": {"$cond": [{"$gt": ["$late_minutes", 0]}, 1, 0]}
                            },
                        }
                    },
                ],
                "as": "_attendance",
            }
        },
        {
            "$set": {
                "headcount": {
                    "$ifNull": [{"$arrayElemAt": ["$_headcount.count", 0]}, 0]
                },
                "present_count": {
                    "$ifNull": [{"$arrayElemAt": ["$_attendance.present_count", 0]}, 0]
                },
                "late_count": {
                    "$ifNull": [{"$arrayElemAt": ["$_attendance.late_count", 0]}, 0]
                },
                "is_working_day": {"$in": [{"$dayOfWeek": "$date"}, [2, 3, 4, 5, 6]]},
            }
        },
        {
            "$set": {
                "attendance_rate": {
                    "$cond": [
                        {"$and": ["$is_working_day", {"$gt": ["$headcount", 0]}]},
                        {
                            "$divide": [
                                {
                                    "$floor": {
                                        "$add": [
                                            {
                                                "$multiply": [
                                                    {
                                                        "$divide": [
                                                            "$present_count",
                                                            "$headcount",
                                                        ]
                                                    },
                                                    10000,
                                                ]
                                            },
                                            0.5,
                                        ]
                                    }
                                },
                                10000,
                            ]
                        },
                        None,
                    ]
                }
            }
        },
        {
            "$setWindowFields": {
                "sortBy": {"date": 1},
                "output": {
                    "_moving_avg": {
                        "$avg": "$attendance_rate",
                        "window": {"documents": [-6, 0]},
                    }
                },
            }
        },
        {
            "$set": {
                "moving_avg_7d": {
                    "$cond": [
                        {"$ne": ["$_moving_avg", None]},
                        {
                            "$divide": [
                                {
                                    "$floor": {
                                        "$add": [
                                            {"$multiply": ["$_moving_avg", 10000]},
                                            0.5,
                                        ]
                                    }
                                },
                                10000,
                            ]
                        },
                        None,
                    ]
                }
            }
        },
        {"$sort": {"date": 1}},
        {
            "$project": {
                "_id": 0,
                "date": "$date_key",
                "is_working_day": 1,
                "headcount": 1,
                "present_count": 1,
                "late_count": 1,
                "attendance_rate": 1,
                "moving_avg_7d": 1,
            }
        },
    ]


