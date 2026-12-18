"""Pydantic schemas for attendance anomaly results."""

from pydantic import BaseModel


class TriggeredAnomalyRule(BaseModel):
    category: str
    rule: str
    explanation: str


class AttendanceAnomalyFinding(BaseModel):
    anomaly_detected: bool
    attendance_reference: str
    category: str
    detection_method: list[str]
    anomaly_score: float | None = None
    triggered_rules: list[TriggeredAnomalyRule]
    severity: str
    explanation: str
    recommended_action: str
    ml_model_available: bool = False


class AttendanceAnomalyResponse(BaseModel):
    department: str | None
    start_date: str
    end_date: str
    total_flagged: int
    items: list[AttendanceAnomalyFinding]
    ml_model_available: bool = False
