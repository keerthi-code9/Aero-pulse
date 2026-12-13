"""Simplified conceptual icing penalties."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class IcingEffects:
    propeller_effectiveness_factor: float
    aerodynamic_drag_factor: float


def icing_effects(severity: float) -> IcingEffects:
    """Return conceptual icing penalties.

    This model does not represent accretion, stall or flight-control response.
    It only applies transparent propeller and drag scaling factors.
    """

    severity = min(max(float(severity), 0.0), 1.0)
    return IcingEffects(
        propeller_effectiveness_factor=max(0.0, 1.0 - 0.35 * severity),
        aerodynamic_drag_factor=1.0 + 0.25 * severity,
    )
