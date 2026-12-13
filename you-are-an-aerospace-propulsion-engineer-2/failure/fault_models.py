"""Data models for configurable fault injection."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Dict, Optional


@dataclass(frozen=True)
class FaultSpec:
    """One configurable fault event.

    ``activation_time_s`` and ``mission_phase`` may be used together. A phase
    activation is evaluated when the named phase begins, and an activation time
    is an additional lower bound.
    """

    fault_id: str
    component_type: str
    fault_type: str
    component_id: Optional[str] = None
    activation_time_s: Optional[float] = None
    mission_phase: Optional[str] = None
    duration_s: Optional[float] = None
    severity: float = 1.0
    transient: bool = False
    parameters: Dict[str, float] = field(default_factory=dict)

    def __post_init__(self) -> None:
        if not self.fault_id.strip():
            raise ValueError("fault_id must not be empty")
        if not self.component_type.strip():
            raise ValueError("component_type must not be empty")
        if not self.fault_type.strip():
            raise ValueError("fault_type must not be empty")
        if self.activation_time_s is not None and self.activation_time_s < 0:
            raise ValueError("activation_time_s cannot be negative")
        if self.duration_s is not None and self.duration_s <= 0:
            raise ValueError("duration_s must be positive")
        if not 0.0 <= self.severity <= 1.0:
            raise ValueError("severity must be in [0, 1]")
        if self.transient and self.duration_s is None:
            raise ValueError("transient faults require duration_s")
        if not self.transient and self.duration_s is not None:
            raise ValueError("duration_s is only supported for transient faults")
        for key, value in self.parameters.items():
            if not isinstance(key, str) or not isinstance(value, (int, float)):
                raise ValueError("fault parameters must be numeric values keyed by strings")


@dataclass(frozen=True)
class FaultEvent:
    """A fault activation or recovery event for telemetry."""

    event: str
    time_s: float
    mission_phase: str
    fault_id: str
    component_type: str
    component_id: Optional[str]
    fault_type: str
    detail: str

    def to_dict(self) -> Dict[str, Any]:
        return {
            "event": self.event,
            "time_s": self.time_s,
            "mission_phase": self.mission_phase,
            "fault_id": self.fault_id,
            "component_type": self.component_type,
            "component_id": self.component_id,
            "fault_type": self.fault_type,
            "detail": self.detail,
        }


@dataclass
class FaultState:
    """Runtime state for one fault specification."""

    spec: FaultSpec
    active: bool = False
    activated_at: Optional[float] = None
    recovered_at: Optional[float] = None
    frozen_observations: Dict[str, float] = field(default_factory=dict)

    @property
    def elapsed_s(self) -> float:
        if self.activated_at is None:
            return 0.0
        return max(0.0, float(self.activated_at))
