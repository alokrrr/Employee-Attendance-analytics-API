"""Attendance anomaly detection orchestration."""

from __future__ import annotations

from datetime import date

from fastapi import HTTPException
from pymongo.database import Database

from app.ml.anomaly.dataset import build_anomaly_frame
from app.ml.anomaly.prediction import predict_attendance_anomalies
from app.ml.anomaly.schemas import AttendanceAnomalyResponse
from app.repositories.attendance_repository import AttendanceRepository
from app.repositories.employee_repository import EmployeeRepository


class AttendanceAnomalyService:
    def __init__(self, database: Database, registry=None) -> None:
        self.attendance = AttendanceRepository(database)
        self.employees = EmployeeRepository(database)
        self.registry = registry

    def find_anomalies(
        self,
        department: str | None,
        start_date: date,
        end_date: date,
        anomaly_type: str | None,
        limit: int,
        user: dict,
    ) -> dict:
        if end_date < start_date:
            raise HTTPException(422, "end_date must be on or after start_date")
        if user["role"] == "EMPLOYEE":
            raise HTTPException(
                403,
                "department anomalies are not available to employees",
            )
        if (
            user["role"] == "MANAGER"
            and department
            and department not in user.get("departments", [])
        ):
            raise HTTPException(
                403,
                "department is outside manager authorization",
            )
        if user["role"] == "MANAGER" and department is None:
            raise HTTPException(
                422,
                "managers must select an authorized department",
            )
        if user["role"] not in {"MANAGER", "HR", "ADMIN"}:
            raise HTTPException(403, "insufficient permissions")

        loaded = (
            self.registry.get_model("attendance_anomaly")
            if self.registry is not None
            else None
        )
        artifact = loaded["artifact"] if loaded else None

        records = self.attendance.find_by_date_range(
            start_date.isoformat(),
            end_date.isoformat(),
            limit,
        )
        enriched_records = []
        for record in records:
            employee = self.employees.find_by_code(record.get("emp_code"))
            if employee is None:
                continue
            if department is not None and employee.get("department") != department:
                continue
            enriched_records = enriched_records + [
                {
                    **record,
                    "department": employee.get("department"),
                    "shift_start": employee.get("shift_start"),
                    "shift_end": employee.get("shift_end"),
                }
            ]
        records = enriched_records
        if user["role"] == "MANAGER":
            records = [
                record
                for record in records
                if record.get("department") in user.get("departments", [])
            ]
        frame = build_anomaly_frame(records)
        if frame.empty:
            return AttendanceAnomalyResponse(
                department=department,
                start_date=start_date.isoformat(),
                end_date=end_date.isoformat(),
                total_flagged=0,
                items=[],
                ml_model_available=artifact is not None,
            ).model_dump()

        if artifact is None:
            findings = []
            for _, row in frame.iterrows():
                from app.ml.anomaly.rules import rule_findings

                rules = rule_findings(row.to_dict())
                if not rules:
                    continue
                findings.append(
                    {
                        "anomaly_detected": True,
                        "attendance_reference": (
                            f"{row.get('emp_code')}@{row.get('date')}"
                        ),
                        "category": rules[0]["category"],
                        "detection_method": ["RULE_BASED"],
                        "anomaly_score": None,
                        "triggered_rules": rules,
                        "severity": "REVIEW_REQUIRED",
                        "explanation": rules[0]["explanation"],
                        "recommended_action": (
                            "Review the underlying attendance record and "
                            "approved schedule or overtime context."
                        ),
                        "ml_model_available": False,
                    }
                )
        else:
            findings = predict_attendance_anomalies(frame, artifact)
            for finding in findings:
                finding["ml_model_available"] = True
        if anomaly_type:
            findings = [
                finding for finding in findings if finding["category"] == anomaly_type
            ]
        return AttendanceAnomalyResponse(
            department=department,
            start_date=start_date.isoformat(),
            end_date=end_date.isoformat(),
            total_flagged=len(findings),
            items=findings,
            ml_model_available=artifact is not None,
        ).model_dump()
