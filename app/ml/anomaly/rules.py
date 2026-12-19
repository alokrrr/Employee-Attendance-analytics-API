"""Deterministic attendance anomaly rules."""

from __future__ import annotations

import os
from datetime import datetime, time
from typing import Any

PRESENCE_STATUSES = {"PRESENT", "WFH", "ON_DUTY"}
ABSENCE_STATUSES = {"ABSENT", "LEAVE"}


def int_setting(name: str, default: int) -> int:
    try:
        return int(os.getenv(name, str(default)))
    except ValueError:
        return default


def parse_hm(value: str | None) -> time | None:
    if not value:
        return None
    try:
        hour, minute = map(int, value.split(":"))
        return time(hour=hour, minute=minute)
    except (ValueError, AttributeError):
        return None


def minutes_from_midnight(value: time) -> int:
    return value.hour * 60 + value.minute


def datetime_from_value(value: Any) -> datetime | None:
    if value is None:
        return None
    if isinstance(value, datetime):
        return value
    if isinstance(value, str):
        try:
            normalized = value[:-1] + "+00:00" if value.endswith("Z") else value
            parsed = datetime.fromisoformat(normalized)
            if parsed.tzinfo is not None:
                parsed = parsed.replace(tzinfo=None)
            return parsed
        except ValueError:
            return None
    return None


def rule_findings(record: dict[str, Any]) -> list[dict[str, str]]:
    findings: list[dict[str, str]] = []
    status = record.get("status")
    punch_in = datetime_from_value(record.get("punch_in"))
    punch_out = datetime_from_value(record.get("punch_out"))
    work_hours = record.get("work_hours")
    overtime_minutes = record.get("overtime_minutes")

    if status in PRESENCE_STATUSES and punch_in is None:
        findings.append(
            {
                "category": "MISSING_PUNCH_IN",
                "rule": "presence_status_requires_punch_in",
                "explanation": (
                    "A presence status is stored without a punch-in timestamp."
                ),
            }
        )
    if status in ABSENCE_STATUSES and (punch_in is not None or punch_out is not None):
        findings.append(
            {
                "category": "INCONSISTENT_STATUS_TIMES",
                "rule": "absence_status_has_punch_times",
                "explanation": ("An ABSENT or LEAVE record contains punch timestamps."),
            }
        )
    if punch_in is not None and punch_out is not None and punch_out <= punch_in:
        findings.append(
            {
                "category": "INVALID_TIMESTAMP_ORDER",
                "rule": "punch_out_must_follow_punch_in",
                "explanation": "Punch-out is not later than punch-in.",
            }
        )

    if status in PRESENCE_STATUSES and punch_in is not None and punch_out is None:
        findings.append(
            {
                "category": "MISSING_PUNCH_OUT",
                "rule": "presence_record_requires_punch_out",
                "explanation": ("A presence record has a punch-in but no punch-out."),
            }
        )

    if isinstance(work_hours, (int, float)):
        if work_hours < 0:
            findings.append(
                {
                    "category": "INVALID_WORK_DURATION",
                    "rule": "negative_work_hours",
                    "explanation": "Recorded work hours are negative.",
                }
            )
        maximum_hours = int_setting(
            "ANOMALY_MAX_WORK_HOURS",
            16,
        )
        minimum_hours = int_setting(
            "ANOMALY_MIN_WORK_HOURS",
            2,
        )
        if work_hours > maximum_hours:
            findings.append(
                {
                    "category": "UNUSUAL_LONG_WORK_DURATION",
                    "rule": "long_work_hours",
                    "explanation": (
                        f"Recorded work hours exceed {maximum_hours:.1f} hours."
                    ),
                }
            )
        if punch_out is not None and work_hours < minimum_hours:
            findings.append(
                {
                    "category": "UNUSUAL_SHORT_WORK_DURATION",
                    "rule": "short_work_hours",
                    "explanation": (
                        f"Recorded work hours are below {minimum_hours:.1f} hours."
                    ),
                }
            )

    if isinstance(overtime_minutes, (int, float)):
        large_overtime = int_setting(
            "ANOMALY_LARGE_OVERTIME_MINUTES",
            120,
        )
        if overtime_minutes > large_overtime:
            findings.append(
                {
                    "category": "UNUSUAL_OVERTIME",
                    "rule": "large_overtime",
                    "explanation": (
                        f"Recorded overtime exceeds {large_overtime} minutes."
                    ),
                }
            )
        if overtime_minutes < 0:
            findings.append(
                {
                    "category": "INVALID_OVERTIME",
                    "rule": "negative_overtime",
                    "explanation": "Recorded overtime is negative.",
                }
            )

    return findings
