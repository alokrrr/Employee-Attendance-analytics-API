"""Pydantic schemas for attendance forecasting."""

from pydantic import BaseModel


class AttendanceForecastDay(BaseModel):
    date: str
    predicted_count: int


class AttendanceForecastResponse(BaseModel):
    department: str
    target: str
    forecast_horizon_days: int
    model_name: str
    data_cutoff_date: str
    forecast: list[AttendanceForecastDay]
