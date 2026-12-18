"""Cache and status management for production ML artifacts."""

from __future__ import annotations

import logging
import os
from pathlib import Path
from typing import Any

from app.ml.registry.artifact_validator import validate_production_artifact
from app.ml.registry.model_status import ModelStatus, RegistryStatus

LOGGER = logging.getLogger(__name__)


class ModelRegistry:
    def __init__(self, model_dir: str | None = None) -> None:
        self.model_dir = Path(
            model_dir or os.getenv("ML_MODEL_DIR", "artifacts/ml")
        ).resolve()
        self._models: dict[str, dict[str, Any] | None] = {}
        self._metadata: dict[str, dict[str, Any]] = {}
        self._statuses: dict[str, ModelStatus] = {}

    def load_all(self) -> None:
        for model_type in (
            "attendance_forecast",
            "attendance_anomaly",
        ):
            self.load_model(model_type)

    def load_model(self, model_type: str) -> dict[str, Any] | None:
        if model_type in self._models:
            return self._models[model_type]

        directory = self.model_dir / model_type
        try:
            artifact, metadata, checksum = validate_production_artifact(
                model_type,
                directory,
            )
        except FileNotFoundError:
            self._statuses[model_type] = ModelStatus.NOT_READY
            self._models[model_type] = None
            return None
        except ValueError as exc:
            message = str(exc)
            if (
                "incompatible" in message
                or "feature" in message
                or "version" in message
            ):
                self._statuses[model_type] = ModelStatus.INCOMPATIBLE
            else:
                self._statuses[model_type] = ModelStatus.INVALID
            LOGGER.warning(
                "Production ML artifact rejected",
                extra={"model_type": model_type},
            )
            self._models[model_type] = None
            return None

        self._models[model_type] = {
            "artifact": artifact,
            "metadata": metadata,
            "checksum": checksum,
        }
        self._statuses[model_type] = ModelStatus.READY
        return self._models[model_type]

    def get_model(self, model_type: str) -> dict[str, Any] | None:
        return self.load_model(model_type)

    def status(self) -> dict[str, Any]:
        models = {}
        for model_type in (
            "attendance_forecast",
            "attendance_anomaly",
        ):
            state = self._statuses.get(model_type)
            if state is None:
                self.load_model(model_type)
                state = self._statuses.get(model_type)
            entry = self._models.get(model_type)
            metadata = entry["metadata"] if entry else None
            detail = None
            if state == ModelStatus.NOT_READY:
                detail = "Approved production artifact is not available"
            elif state in {ModelStatus.INVALID, ModelStatus.INCOMPATIBLE}:
                detail = "Production artifact validation failed"
            models[model_type] = {
                "status": str(state or ModelStatus.NOT_READY),
                "model_version": (metadata.get("model_version") if metadata else None),
                "training_data_source": (
                    metadata.get("training_data_source")
                    or metadata.get("dataset_source")
                    if metadata
                    else None
                ),
                "detail": detail,
            }

        ready_count = sum(
            state == ModelStatus.READY for state in self._statuses.values()
        )
        if ready_count == 2:
            overall = RegistryStatus.READY
        elif ready_count == 1:
            overall = RegistryStatus.PARTIALLY_READY
        else:
            overall = RegistryStatus.NOT_READY
        return {"status": str(overall), "models": models}
