"""Pydantic schemas for ML model registry status."""

from pydantic import BaseModel


class ModelStatus(BaseModel):
    status: str
    model_version: str | None = None
    training_data_source: str | None = None
    detail: str | None = None


class ModelRegistryStatus(BaseModel):
    status: str
    models: dict[str, ModelStatus]
