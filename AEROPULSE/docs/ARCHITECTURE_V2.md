# AEROPULSE V2 architecture and model notes

## Component flow

```mermaid
flowchart LR
  Fuel[Fuel tank] --> Turbine[Gas turbine]
  Turbine --> Generator[Generator]
  Generator --> Bus[DC bus]
  Pack[Cell pack] <--> Bus
  Bus --> Inverter[Inverter and motor]
  Inverter --> Prop[Propeller load]
  EMS[Rule based / ECMS / heuristic offline EMS] --> Generator
  BMS[Deterministic BMS] --> Pack
  BMS --> EMS
  Chemistry[Cell profile library] --> Pack
  Thermal[Lumped thermal model] --> BMS
  Ageing[Capacity fade and resistance growth] --> BMS
  Sim[One second mission simulator] --> Telemetry[Mission telemetry]
  Bus --> Sim
  BMS --> Sim
  Optimizer[NSGA-II design search] --> Sim
  Telemetry --> UI[Seven page Streamlit dashboard]
  Telemetry --> Export[CSV / charts / report]
```

`battery/chemistry.py` stores editable representative profiles. `battery/pack.py` sizes Ns/Np packs and calculates their nominal and limit voltages, Ah capacity, energy, current and mass. `battery/bms.py` applies deterministic protection and records cell voltage spread, current, pack voltage, SOC/SOH, temperature and derating. Thermal, ageing, charging and balancing helpers are separate modules. The simulator accepts an optional pack so legacy callers remain valid; the dashboard always supplies its configured pack.

`ai/` contains baseline estimators, leakage-aware chronological splits, threshold anomaly flags (including an advisory thermal runaway risk warning) and evaluation metrics. These are software interfaces and research baselines, not trained ML models. AI diagnostic outputs are not connected to or allowed to override BMS protection. No external datasets are bundled because a vetted source dataset and licensing/label review are still required.

## Representative cell assumptions

Profiles are broad conceptual placeholders and must be replaced with selected supplier datasheets. NMC is represented by 18650 3 Ah and 21700 5 Ah cells, LFP by a 20 Ah prismatic cell, and LiPo by a 10 Ah pouch cell. Each has editable voltage, capacity, mass, power/current, resistance, efficiency, temperature and cycle-life assumptions. The SOC-voltage curve is a small piecewise-linear approximation, not an electrochemical model. Specific energy/power fields are provided for comparison; actual pack sizing uses cell mass and the explicit enclosure/busbar/BMS allowances.

Pack nominal energy follows `Ns × Vcell,nom × Np × Ahcell`; maximum and minimum voltage follow `Ns × Vcell,max/min`. Current limits combine cell limits and configured C-rate. Pack mass is cell mass multiplied by separate configurable enclosure, busbar, wiring, insulation and BMS allowances. The default lumped thermal model uses I²R heat plus ambient conductance and optional fixed cooling power. Aging is a transparent throughput, DoD and temperature surrogate; its coefficients are placeholders, not validated life predictions.

The default matched chemistry comparison targets approximately 100 V and 24 kWh and writes `outputs/battery_chemistry_comparison.csv`. It uses the same mission, baseline EMS and propulsion settings for each profile. It is a model-to-model comparison, not a flight test or qualification report.

## Protection and limits

Hard deterministic limits include cell voltage, cell temperature, pack current, configured C-rate, SoC reserve, and short-circuit fault input. When requested power cannot be delivered, the simulator records a BMS violation and declares the candidate infeasible. This first-order model represents pack cells with a common thermal state and small deterministic cell SOC offsets; it does not model individual cell electrochemistry, contactor dynamics, fusing selectivity, propagation of thermal runaway, CFD, or hardware communication.

The SOC estimate is coulomb counting with a low-gain OCV correction. SOH is capacity fade; resistance growth feeds the voltage-drop calculation. Users can supply an initial SOH for an aged-pack mission study. Estimated RUL is a linearized equivalent-cycle helper and is not surfaced as a validated forecast. CC/CV charging is represented as a configurable current envelope.

## Optimizer and embedded pathway

NSGA-II retains its five objectives and adds discrete chemistry selection plus Ns/Np variables. Mass, mission constraints and BMS events are feasibility constraints. Chemistry selection is encoded as a bounded integer-like continuous variable then decoded into a profile. Runtime and search quality should be reviewed for program scale.

Future deployment path: collect labeled battery data → train/evaluate on cell/run-separated chronological splits → quantize a selected model to INT8 → integrate only advisory model outputs with TensorFlow Lite Micro on STM32G4. A future BQ76952 monitor/protection IC, STM32G4 MCU, and voltage/current/temperature sensors form a plausible hardware path; this repository has no physical device interface.

## Regression baseline

The preserved legacy generic-battery baseline currently reports a takeoff violation at `t=0s`: turbine shaft demand 69.1 kW exceeds its 60 kW rating, and battery demand 67.4 kW exceeds the 65 kW limit. It therefore returns zero endurance and zero fuel burned, with estimated aircraft mass 919.6 kg. `tests/test_baseline_regression.py` guards this existing behavior. The dashboard's battery-aware model changes the battery representation explicitly and records its effects rather than silently rewriting the legacy result.
