"""Deterministic battery monitor, estimator and independent protection logic."""

from __future__ import annotations

from dataclasses import dataclass, field

from battery.chemistry import cell_voltage_v
from battery.degradation import AgeingState, update_ageing
from battery.balancing import passive_balance
from battery.pack import BatteryPackConfig, size_pack
from battery.soc_estimator import SOCState
from battery.thermal import ThermalState, resistance_at_temperature, thermal_step
from battery.charging import charging_current_a


@dataclass
class BMSState:
    soc: SOCState = field(default_factory=SOCState)
    ageing: AgeingState = field(default_factory=AgeingState)
    thermal: ThermalState = field(default_factory=ThermalState)
    cell_soc_offsets: list[float] = field(default_factory=list)
    protection_events: int = 0
    balancing_energy_j: float = 0.0


@dataclass(frozen=True)
class BMSReading:
    soc: float
    soh: float
    current_a: float
    pack_voltage_v: float
    cell_voltage_min_v: float
    cell_voltage_max_v: float
    cell_voltages_v: tuple[float, ...]
    cell_voltage_imbalance_v: float
    temperature_c: float
    available_discharge_power_kw: float
    available_charge_power_kw: float
    protection_status: str
    protection_events: int
    balancing_loss_w: float


class BatteryManagementSystem:
    """Reduced-order BMS; hard protection is deterministic and never AI-controlled."""

    def __init__(self, config: BatteryPackConfig):
        self.config = config
        self.pack = size_pack(config)
        resistance_growth = config.initial_resistance_growth
        if resistance_growth is None:
            resistance_growth = 2.0 * (1.0 - config.initial_soh)
        self.state = BMSState(
            ageing=AgeingState(capacity_fade=1.0 - config.initial_soh, resistance_growth=resistance_growth),
            thermal=ThermalState(config.ambient_temperature_c),
        )

    def _temperature_factor(self) -> float:
        t = self.state.thermal.temperature_c
        cell = self.pack.profile
        if t <= cell.min_temperature_c or t >= cell.max_temperature_c:
            return 0.0
        margin = min(t - cell.min_temperature_c, cell.max_temperature_c - t)
        operating_factor = min(1.0, margin / 10.0)
        capacity_factor = min(max(1.0 + cell.capacity_temp_coefficient_per_c * (t - 25.0), 0.4), 1.0)
        return operating_factor * capacity_factor

    def _limits(self) -> tuple[float, float]:
        tf = self._temperature_factor()
        soh = max(self.state.ageing.soh, 0.0)
        max_discharge_a = min(self.pack.max_discharge_current_a, self.config.max_pack_current_a or float("inf"))
        max_charge_a = min(self.pack.max_charge_current_a, self.config.max_pack_current_a or float("inf"))
        return max_discharge_a * tf * soh, max_charge_a * tf * soh

    def _cell_voltages(self) -> list[float]:
        n = self.config.series_cells
        if not self.state.cell_soc_offsets:
            self.state.cell_soc_offsets = [((i % 7) - 3) * 0.00015 for i in range(n)]
        soc = self.state.soc.estimate
        temp = self.state.thermal.temperature_c
        cell = self.pack.profile
        r = resistance_at_temperature(cell, temp) * (1 + self.state.ageing.resistance_growth)
        current_cell = self._last_current_a / self.config.parallel_cells if hasattr(self, "_last_current_a") else 0.0
        return [cell_voltage_v(cell, min(max(soc + offset, 0.0), 1.0)) - current_cell * r for offset in self.state.cell_soc_offsets]

    def available_power_kw(
        self,
        *,
        discharge_limit_factor: float = 1.0,
        charge_limit_factor: float = 1.0,
        resistance_factor: float = 1.0,
        disconnected: bool = False,
        thermal_shutdown: bool = False,
    ) -> tuple[float, float]:
        discharge_a, charge_a = self._limits()
        discharge_a *= max(0.0, discharge_limit_factor)
        charge_a *= max(0.0, charge_limit_factor)
        if disconnected or thermal_shutdown:
            return 0.0, 0.0
        cell = self.pack.profile
        voc = self.config.series_cells * cell_voltage_v(cell, self.state.soc.estimate)
        r_pack = (
            resistance_at_temperature(cell, self.state.thermal.temperature_c)
            * (1 + self.state.ageing.resistance_growth)
            * max(1.0, resistance_factor)
            * self.config.series_cells
            / self.config.parallel_cells
        )
        max_voltage = self.pack.max_voltage_v
        if self.config.charging_mode.upper().replace("-", "") in {"CV", "CCCV"}:
            charge_a = charging_current_a(self.config.charging_mode, charge_a, voc, max_voltage, charge_a)
        discharge_w = discharge_a * max(voc - discharge_a * r_pack, 0.0)
        charge_w = charge_a * (voc + charge_a * r_pack)
        return discharge_w / 1000.0, charge_w / 1000.0

    def step(
        self,
        requested_battery_power_kw: float,
        dt_s: float,
        *,
        soc_floor: float = 0.20,
        capacity_factor: float = 1.0,
        resistance_factor: float = 1.0,
        discharge_limit_factor: float = 1.0,
        charge_limit_factor: float = 1.0,
        disconnected: bool = False,
        thermal_shutdown: bool = False,
    ) -> tuple[float, BMSReading, list[str]]:
        """Apply requested terminal power; return delivered power, telemetry and trips.

        Positive power discharges the pack. Negative power charges it.
        """
        if dt_s <= 0:
            raise ValueError("dt_s must be positive")
        cell = self.pack.profile
        p_req_w = float(requested_battery_power_kw) * 1000.0
        soc = self.state.soc.estimate
        temp = self.state.thermal.temperature_c
        voc = self.config.series_cells * cell_voltage_v(cell, soc)
        r_pack = (
            resistance_at_temperature(cell, temp)
            * (1 + self.state.ageing.resistance_growth)
            * max(1.0, resistance_factor)
            * self.config.series_cells
            / self.config.parallel_cells
        )
        dis_limit_a, chg_limit_a = self._limits()
        dis_limit_a *= max(0.0, discharge_limit_factor)
        chg_limit_a *= max(0.0, charge_limit_factor)
        limits: list[str] = []
        if disconnected:
            limits.append("battery disconnection")
            current_a = 0.0
        elif thermal_shutdown:
            limits.append("battery thermal shutdown")
            current_a = 0.0
        elif capacity_factor <= 0.05:
            limits.append("battery capacity unavailable")
            current_a = 0.0
        elif self.config.short_circuit_fault:
            limits.append("short-circuit fault")
            current_a = 0.0
        else:
            # Solve P = I(Voc - I*R), then enforce current and voltage safety.
            disc = max(voc * voc - 4 * r_pack * p_req_w, 0.0)
            current_a = (voc - disc**0.5) / max(2 * r_pack, 1e-12)
            requested_current_a = current_a
            current_a = min(max(current_a, -chg_limit_a), dis_limit_a)
            if p_req_w < 0:
                charge_limit_a = charging_current_a(self.config.charging_mode, chg_limit_a, voc, self.pack.max_voltage_v, chg_limit_a)
                current_a = max(current_a, -charge_limit_a)
            if p_req_w > 0 and soc <= soc_floor:
                current_a = 0.0
                limits.append("undervoltage/SoC reserve protection")
            if p_req_w < 0 and soc >= 0.999:
                current_a = 0.0
                limits.append("overvoltage/SoC protection")
            current_limit = dis_limit_a if p_req_w >= 0 else chg_limit_a
            if abs(requested_current_a) > current_limit + max(0.05, current_limit * 1e-3) and abs(p_req_w) > 0:
                limits.append("overcurrent/current derating")
        v_pack = voc - current_a * r_pack
        v_cell_mean = v_pack / self.config.series_cells
        if v_cell_mean < cell.min_discharge_voltage_v or v_cell_mean > cell.max_charge_voltage_v:
            current_a = 0.0
            limits.append("cell undervoltage/overvoltage protection")
            v_pack = voc
        delivered_w = current_a * v_pack
        if self.config.short_circuit_fault:
            delivered_w = 0.0
        self._last_current_a = current_a
        temp_capacity_factor = min(max(1.0 + cell.capacity_temp_coefficient_per_c * (temp - 25.0), 0.4), 1.0)
        effective_capacity = (
            self.pack.capacity_ah
            * max(self.state.ageing.soh, 0.05)
            * temp_capacity_factor
            * max(0.05, capacity_factor)
        )
        ocv_estimate_v = v_cell_mean + (current_a / self.config.parallel_cells) * resistance_at_temperature(cell, temp)
        self.state.soc.update(
            current_a, dt_s, effective_capacity, cell, measured_voltage_v=ocv_estimate_v,
            charge_efficiency=cell.charge_efficiency, discharge_efficiency=cell.discharge_efficiency,
        )
        temperature = thermal_step(self.state.thermal, current_a, cell, self.config.parallel_cells, self.config, dt_s)
        dod = max(0.0, 1.0 - self.state.soc.estimate)
        update_ageing(self.state.ageing, current_a, dt_s, self.pack.capacity_ah, dod, temperature, cell)
        before_balance = [min(max(self.state.soc.estimate + offset, 0.0), 1.0) for offset in self.state.cell_soc_offsets]
        curve_voltages = [v for _, v in cell.voltage_soc_curve]
        balanced_socs, _, loss_j = passive_balance(
            before_balance, dt_s, cell.capacity_ah,
            self.config.balancing_threshold_v, self.config.balancing_current_a,
            max(curve_voltages) - min(curve_voltages),
        )
        if before_balance:
            mean_bleed = sum(a - b for a, b in zip(before_balance, balanced_socs)) / len(before_balance)
            self.state.soc.estimate = max(0.0, self.state.soc.estimate - mean_bleed)
            self.state.cell_soc_offsets = [value - self.state.soc.estimate for value in balanced_socs]
        self.state.balancing_energy_j += loss_j
        voltages = self._cell_voltages()
        imbalance = max(voltages) - min(voltages) if voltages else 0.0
        if voltages and min(voltages) < cell.min_discharge_voltage_v:
            limits.append("cell undervoltage protection")
        if voltages and max(voltages) > cell.max_charge_voltage_v:
            limits.append("cell overvoltage protection")
        if temperature >= cell.max_temperature_c:
            limits.append("overtemperature protection")
        if temperature <= cell.min_temperature_c:
            limits.append("undertemperature protection")
        if imbalance > max(0.05, 3 * self.config.balancing_threshold_v):
            limits.append("cell imbalance protection")
        if limits:
            self.state.protection_events += 1
        max_discharge_kw, max_charge_kw = self.available_power_kw(
            discharge_limit_factor=discharge_limit_factor,
            charge_limit_factor=charge_limit_factor,
            resistance_factor=resistance_factor,
            disconnected=disconnected,
            thermal_shutdown=thermal_shutdown,
        )
        status = "; ".join(dict.fromkeys(limits)) if limits else "OK"
        reading = BMSReading(
            soc=self.state.soc.estimate, soh=self.state.ageing.soh,
            current_a=current_a, pack_voltage_v=v_pack,
            cell_voltage_min_v=min(voltages), cell_voltage_max_v=max(voltages),
            cell_voltages_v=tuple(voltages),
            cell_voltage_imbalance_v=imbalance, temperature_c=temperature,
            available_discharge_power_kw=max_discharge_kw, available_charge_power_kw=max_charge_kw,
            protection_status=status, protection_events=self.state.protection_events,
            balancing_loss_w=loss_j / dt_s,
        )
        if abs(delivered_w - p_req_w) > max(50.0, abs(p_req_w) * 0.02):
            limits.append("requested battery power unavailable")
            self.state.protection_events += 1
            reading = BMSReading(**{**reading.__dict__, "protection_status": "; ".join(dict.fromkeys(limits)), "protection_events": self.state.protection_events})
        return delivered_w / 1000.0, reading, list(dict.fromkeys(limits))
