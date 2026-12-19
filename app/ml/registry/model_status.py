"""Model status values and overall registry status."""

from enum import StrEnum


class ModelStatus(StrEnum):
    READY = "READY"
    NOT_READY = "NOT_READY"
    INVALID = "INVALID"
    INCOMPATIBLE = "INCOMPATIBLE"


class RegistryStatus(StrEnum):
    READY = "READY"
    PARTIALLY_READY = "PARTIALLY_READY"
    NOT_READY = "NOT_READY"
