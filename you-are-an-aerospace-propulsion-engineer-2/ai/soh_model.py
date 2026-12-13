"""Transparent capacity and resistance based SOH estimates."""


def capacity_soh(measured_capacity_ah: float, rated_capacity_ah: float) -> float:
    if measured_capacity_ah < 0 or rated_capacity_ah <= 0:
        raise ValueError("Capacities must be nonnegative and rated capacity positive")
    return min(max(measured_capacity_ah / rated_capacity_ah, 0.0), 1.0)


def resistance_soh(reference_ohm: float, measured_ohm: float) -> float:
    if reference_ohm <= 0 or measured_ohm <= 0:
        raise ValueError("Resistances must be positive")
    return min(max(reference_ohm / measured_ohm, 0.0), 1.0)
