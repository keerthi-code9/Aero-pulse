"""Runtime activation, recovery and lookup for fault specifications."""

from __future__ import annotations

from typing import Iterable, List, Optional, Sequence

from failure.fault_library import validate_fault_spec
from failure.fault_models import FaultEvent, FaultSpec, FaultState


class FaultManager:
    """Manage activation and recovery of multiple simultaneous faults."""

    def __init__(self, specs: Sequence[FaultSpec] | None = None):
        self.states: List[FaultState] = []
        self.events: List[FaultEvent] = []
        self._event_keys = set()
        for spec in specs or []:
            self.add(spec)

    @classmethod
    def from_specs(cls, specs: Iterable[FaultSpec]) -> "FaultManager":
        return cls(list(specs))

    def add(self, spec: FaultSpec) -> None:
        validate_fault_spec(spec)
        if any(state.spec.fault_id == spec.fault_id for state in self.states):
            raise ValueError(f"Duplicate fault_id {spec.fault_id!r}")
        self.states.append(FaultState(spec=spec))

    def update(self, time_s: float, mission_phase: str) -> List[FaultEvent]:
        """Activate/recover faults at the current time and phase."""

        new_events: List[FaultEvent] = []
        for state in self.states:
            spec = state.spec
            phase_matches = spec.mission_phase is None or spec.mission_phase.lower() == mission_phase.lower()
            time_matches = spec.activation_time_s is None or time_s >= spec.activation_time_s

            if (
                not state.active
                and state.recovered_at is None
                and phase_matches
                and time_matches
            ):
                state.active = True
                state.activated_at = time_s
                event = FaultEvent(
                    event="activated",
                    time_s=time_s,
                    mission_phase=mission_phase,
                    fault_id=spec.fault_id,
                    component_type=spec.component_type,
                    component_id=spec.component_id,
                    fault_type=spec.fault_type,
                    detail=f"{spec.fault_type} activated",
                )
                self._record(event)
                new_events.append(event)

            if (
                state.active
                and spec.transient
                and spec.duration_s is not None
                and state.activated_at is not None
                and time_s - state.activated_at >= spec.duration_s
            ):
                state.active = False
                state.recovered_at = time_s
                event = FaultEvent(
                    event="recovered",
                    time_s=time_s,
                    mission_phase=mission_phase,
                    fault_id=spec.fault_id,
                    component_type=spec.component_type,
                    component_id=spec.component_id,
                    fault_type=spec.fault_type,
                    detail=f"{spec.fault_type} recovered after {spec.duration_s:.1f} s",
                )
                self._record(event)
                new_events.append(event)
        return new_events

    def _record(self, event: FaultEvent) -> None:
        key = (
            event.event,
            event.fault_id,
            event.time_s,
            event.mission_phase,
        )
        if key not in self._event_keys:
            self.events.append(event)
            self._event_keys.add(key)

    def active_faults(self) -> List[FaultSpec]:
        return [state.spec for state in self.states if state.active]

    def active_fault_ids(self) -> List[str]:
        return [spec.fault_id for spec in self.active_faults()]

    def faults_for(
        self,
        component_type: str,
        component_id: Optional[str] = None,
    ) -> List[FaultSpec]:
        return [
            spec
            for spec in self.active_faults()
            if spec.component_type == component_type
            and (component_id is None or spec.component_id in {None, component_id})
        ]

    def fault_for(
        self,
        component_type: str,
        fault_type: str,
        component_id: Optional[str] = None,
    ) -> Optional[FaultSpec]:
        for spec in self.active_faults():
            if (
                spec.component_type == component_type
                and spec.fault_type == fault_type
                and (component_id is None or spec.component_id in {None, component_id})
            ):
                return spec
        return None

    def elapsed_for(self, fault_id: str, time_s: float) -> float:
        for state in self.states:
            if state.spec.fault_id == fault_id and state.activated_at is not None:
                return max(0.0, time_s - state.activated_at)
        return 0.0
