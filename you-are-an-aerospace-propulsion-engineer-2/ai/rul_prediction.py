"""Simple throughput-based RUL estimate with explicit empirical assumptions."""


def estimate_remaining_full_cycles(soh: float, end_of_life_soh: float = 0.8, cycles_at_end_of_life: float = 1000.0) -> float:
    if not 0 <= end_of_life_soh < 1 or cycles_at_end_of_life <= 0:
        raise ValueError("Invalid end-of-life assumptions")
    return max(0.0, soh - end_of_life_soh) / (1.0 - end_of_life_soh) * cycles_at_end_of_life
