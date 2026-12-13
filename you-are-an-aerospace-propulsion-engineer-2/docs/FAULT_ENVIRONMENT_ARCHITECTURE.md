# Fault Injection and Environmental Analysis

## Scope

This enhancement adds a configurable fault-injection framework and a
separate environmental-effects framework to the existing Aeropulse mission
simulation. It does not replace the existing propulsion, battery, EMS,
optimization or Streamlit behavior.

The normal mission path remains the default. When no fault is supplied and
the standard environment is selected, the existing mission result and
baseline regression are preserved.

## Architecture

```text
EnvironmentConditions
        |
        v
evaluate_environment()
        |
        v
FaultSpec[] -> FaultManager -> propagate_faults()
        |
        v
mission_sim.simulate_mission()
        |
        +-> motor power redistribution
        +-> sensor observations -> existing EMS policy
        +-> generator/turbine limits
        +-> battery/BMS limits
        +-> DC bus conditions
        +-> feasibility and telemetry
```

The modules are:

- `failure/fault_models.py`: `FaultSpec`, `FaultState`, `FaultEvent`
- `failure/fault_library.py`: supported fault taxonomy and descriptions
- `failure/fault_manager.py`: activation time, phase, duration and recovery
- `failure/fault_propagation.py`: component limit propagation
- `failure/fault_response.py`: sensor observations and fault-aware EMS wrapping
- `failure/fault_telemetry.py`: serializable mission telemetry
- `environment/environment_models.py`: conditions and scenario presets
- `environment/temperature_model.py`: generic-battery temperature factors
- `environment/altitude_model.py`: simplified standard atmosphere
- `environment/icing_model.py`: conceptual icing penalties
- `environment/environmental_effects.py`: combined normalized factors
- `pages/reliability_environment.py`: Streamlit reliability page

## Units

The internal units are consistent with the existing project:

- Power: kW
- Energy: kWh
- Time: seconds
- Mass: kg
- Temperature: degrees Celsius
- Altitude: metres
- Pressure: pascals
- Severity: dimensionless fraction in `[0, 1]`

## Fault taxonomy

### Turbine

- `turbine_shutdown`: zero turbine shaft power
- `turbine_derating`: turbine rating multiplied by `1 - severity`
- `turbine_start_delay`: unavailable until `parameters["delay_s"]` expires

### Generator

- `generator_loss`: zero generator output
- `generator_derating`: generator rating multiplied by `1 - severity`
- `generator_efficiency_degradation`: efficiency factor multiplied by
  `1 - 0.5 * severity`
- `generator_output_instability`: deterministic sinusoidal output factor

### Battery

- `battery_power_derating`: discharge and charge power limits
- `battery_capacity_degradation`: usable capacity factor
- `battery_resistance_increase`: equivalent pack resistance factor
- `battery_disconnection`: no battery power
- `battery_thermal_shutdown`: no battery power
- `battery_charge_restriction`: zero charge acceptance

### DC bus

- `bus_undervoltage`: bus voltage multiplied by `1 - 0.5 * severity`
- `bus_overvoltage`: bus voltage multiplied by `1 + 0.5 * severity`
- `bus_increased_loss`: bus loss increased by `0.10 * severity`
- `bus_disconnection`: no electrical power crosses the bus

### Inverter

- `inverter_shutdown`: associated motor output becomes zero
- `inverter_output_limit`: associated motor available power is reduced
- `inverter_efficiency_degradation`: associated motor efficiency is reduced

### Motors

- `motor_shutdown`: individual motor output becomes zero
- `motor_derating`: individual available peak power is reduced
- `motor_efficiency_degradation`: individual motor efficiency is reduced

### Sensors

- `sensor_bias`: controller observes a biased measurement
- `sensor_frozen`: controller observes the first value
- `sensor_noise`: deterministic measurement noise
- `sensor_disconnection`: controller receives no measurement and uses a
  conservative fallback

Sensor faults affect only the observed controller state. The physical
mission state remains unchanged.

## Fault activation and recovery

`FaultSpec` supports:

- `activation_time_s`
- `mission_phase`
- `duration_s`
- `severity`
- `transient`
- `parameters`

A phase activation occurs when the named mission phase begins. An activation
time is an additional lower bound. A transient fault becomes inactive after
its duration and is not reactivated.

Multiple faults are evaluated simultaneously. Fault events are stored in
mission telemetry and `SimulationResult.fault_events`.

## Effect application order

At each one-second mission step:

1. Evaluate the selected environment.
2. Activate/recover configured faults.
3. Propagate component faults into effective ratings and limits.
4. Apply environmental propeller and drag factors.
5. Redistribute propulsion demand among healthy motors.
6. Apply sensor faults to the controller's observed state.
7. Call the existing EMS policy.
8. Clamp generator command to effective generator/turbine limits.
9. Apply battery/BMS fault factors.
10. Evaluate mission feasibility and record telemetry.

This ordering separates normal behavior, environmental derating, injected
hardware faults, EMS control and feasibility assessment.

## Multi-motor redistribution

`models.distribute_propulsion_power()` now accepts:

- `available_peak_power_kw`: per-motor available power
- `efficiency_overrides`: per-motor efficiency

The existing equal-share allocation is retained. Demand is distributed among
healthy motors only. Individual motor peak limits are enforced. If remaining
motors cannot satisfy demand, `demand_satisfied` becomes false and
`propulsion_shortfall_kw` is recorded.

The model does not claim that electrical power availability guarantees
adequate thrust or safe flight.

## Environmental models

### Temperature

The battery-aware path passes ambient temperature into the existing BMS
configuration. The existing chemistry-specific reduced-order BMS uses:

- Temperature-dependent resistance
- Temperature-dependent capacity
- Current and charge limits
- Thermal state evolution
- Protection limits

The generic battery path uses a transparent conceptual temperature factor:

```text
Cold:
  power_factor = 1 - 0.55 * min(1, -T / 30)
  capacity_factor = 1 - 0.35 * min(1, -T / 30)
  charge_factor = 1 - 0.80 * min(1, -T / 30)

Hot:
  power_factor = 1 - 0.35 * min(1, (T - 45) / 25)
  capacity_factor = 1 - 0.15 * min(1, (T - 45) / 25)
  charge_factor = 1 - 0.25 * min(1, (T - 45) / 25)
```

This generic path is illustrative, not supplier data.

### Altitude

The altitude module uses a troposphere-only standard-atmosphere estimate:

```text
T = 288.15 - 0.0065 h
P = 101325 * (T / 288.15)^5.2561
rho = P / (287.05 * T)
density_ratio = rho / rho_sea_level
```

The density ratio scales conceptual propeller effectiveness. No turbine
altitude performance map is available; turbine altitude behavior is not
claimed.

### Icing

The simplified icing model uses:

```text
propeller_effectiveness = 1 - 0.35 * severity
aerodynamic_drag_factor = 1 + 0.25 * severity
```

This is a transparent conceptual penalty only. It does not model accretion,
stall or flight-control response.

## EMS fault response

The existing Rule-Based, ECMS and Offline-Optimal EMS implementations are
not replaced. `fault_aware_generator_command()`:

- Applies sensor observations
- Calls the existing EMS policy
- Clamps command to effective generator rating
- Suppresses output when the bus is disconnected
- Applies turbine/generator fault limits
- Records response and sensor status

The response layer distinguishes:

- Detection: active fault lookup
- Isolation: component ID and fault type
- Response: effective limit or control command
- Recovery: transient fault recovery event

The model does not claim sophisticated diagnosis because it knows which
fault was injected.

## Dashboard

The "Reliability & Environmental Analysis" page provides:

- Environmental scenario selection
- Ambient temperature, altitude and icing controls
- Component, component ID, fault type, activation time, phase, duration and
  severity controls
- Multiple fault events
- Baseline versus degraded mission execution
- Optional comparison of all existing EMS tiers
- Environmental scenario comparison
- Propulsion shortfall, battery SOC, temperature, power, generator output,
  DC bus voltage and fault event telemetry

The page calls the real `simulate_mission()` backend.

## Tests

The test suite covers:

- Normal mission baseline
- Single and multiple motor failures
- Generator and turbine failures
- Battery derating/disconnection
- Inverter failure
- Cold/hot battery operation
- High-altitude and icing factors
- Combined cold-weather/generator failure
- Activation timing
- Transient recovery
- Healthy motor power limits
- Battery charge restrictions
- Sensor bias
- Bus undervoltage
- Turbine startup delay
- EMS comparison
- Mission infeasibility

Run:

```powershell
cd D:\aeropuse_keer\you-are-an-aerospace-propulsion-engineer-2
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
```

## Known limitations

- Battery profiles are representative placeholders, not supplier data.
- The BMS is reduced-order and does not model cell-level electrochemistry,
  contactors or propagation of thermal runaway.
- The generic temperature model is conceptual.
- The altitude model is a standard-atmosphere density estimate only.
- Turbine altitude performance maps are not available.
- Icing is a conceptual propeller/drag penalty only.
- DC bus voltage is a simplified telemetry value, not a validated electrical
  network model.
- Generator output instability is deterministic and conceptual.
- Sensor disconnection uses conservative fallback values for the controller.
- No flight-dynamics or thrust-available model is introduced.

## Run the dashboard

```powershell
cd D:\aeropuse_keer\you-are-an-aerospace-propulsion-engineer-2
.\.venv\Scripts\streamlit.exe run app.py
```

Open the "Reliability & Environmental Analysis" page.

## Demonstration scenarios

1. Standard baseline: no faults, standard environment.
2. Cruise motor shutdown: one motor fails during Cruise.
3. Generator loss in cold weather: verify battery compensation limits.
4. Battery disconnection: verify mission infeasibility.
5. Multiple motor failures: verify shortfall and healthy motor limits.
6. Icing plus motor failure: verify combined propulsion penalties.
7. Transient turbine outage: verify activation and recovery.
8. EMS comparison: run the same generator fault through tiers 1–3.
