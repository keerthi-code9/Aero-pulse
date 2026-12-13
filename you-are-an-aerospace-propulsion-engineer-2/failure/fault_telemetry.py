"""Telemetry helpers for fault and response reporting."""

from __future__ import annotations

from typing import Any, Dict, List

from failure.fault_manager import FaultManager


def fault_telemetry(
    fault_manager: FaultManager,
    *,
    component_status: Dict[str, str],
    response_status: List[str],
    sensor_status: List[str],
) -> Dict[str, Any]:
    """Return serializable fault telemetry for mission history."""

    return {
        "active_fault_ids": fault_manager.active_fault_ids(),
        "component_status": component_status,
        "response_status": response_status,
        "sensor_status": sensor_status,
        "events": [event.to_dict() for event in fault_manager.events],
    }
