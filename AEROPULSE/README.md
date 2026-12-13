# Series Hybrid-Electric UAV Propulsion Optimization

> The dashboard now includes an optional battery-aware V2 simulation path with representative NMC, LFP and LiPo cell packs, pack sizing, reduced-order BMS/thermal/ageing models, telemetry, and chemistry comparison. See [docs/ARCHITECTURE_V2.md](docs/ARCHITECTURE_V2.md) for assumptions and limits.

This project is a complete simulation and multi-objective optimization framework for a 1000 kg-class fixed-wing UAV with a series hybrid-electric propulsion chain:

`Fuel tank -> gas turbine -> generator -> DC bus <-> battery -> inverter/motor -> propeller`

The code is intentionally modular: `models.py` contains replaceable subsystem curves, `ems.py` contains pluggable energy-management strategies, `mission_sim.py` performs the one-Hz mission integration, and `optimize.py` runs NSGA-II to produce a Pareto set rather than a single hardcoded design.

It also includes a professional Streamlit dashboard for interactive mission simulation, timeline visualization, Pareto exploration, sensitivity review, and design-summary export.

## Install

```bash
python -m venv .venv
.venv\Scripts\activate
python -m pip install -r requirements.txt
```

The required libraries are `numpy`, `scipy`, `pymoo`, `matplotlib`, and `pandas`.

## Run Dashboard

```bash
streamlit run app.py
```

The dashboard is structured as:

- `app.py`: Streamlit entry point, page router, theme toggle, and shared sidebar configuration
- `pages/mission_overview.py`: hardware/EMS configuration and simulation KPIs
- `pages/mission_timeline.py`: synchronized Plotly mission charts
- `pages/optimization_pareto.py`: Pareto CSV loader, NSGA-II trigger, parallel coordinates, scatter matrix, and selectable table
- `pages/sensitivity_analysis.py`: tornado-style sensitivity plots
- `pages/design_summary_export.py`: current design summary, PDF export, and CSV downloads
- `components/`: reusable Plotly chart, theme, and export helpers
- `utils/data_loader.py`: cached wrappers around the backend simulation and optimizer

If `outputs/pareto_front.csv` does not exist yet, the Pareto Explorer shows an empty state instead of crashing. You can create it from the dashboard with **Re-optimize** or from the CLI with `python main.py --pop 48 --gens 40`.

## Run Baseline Validation

```bash
python main.py --skip-optimization
```

This preserves the original generic-battery baseline. To run the cell-pack/BMS model from the CLI:

```bash
python main.py --skip-optimization --battery-aware --battery-profile NMC_21700 --battery-series 28 --battery-parallel 48
```

This runs the baseline hardware and Tier 1 rule-based EMS:

- 60 kW turbine
- 65 kW generator
- one 120 kW motor (the compatible single-motor default)
- 65 kW battery peak power
- battery capacity and fuel mass from `HardwareConfig`

The CLI prints mission success, first violated constraint if any, endurance, fuel burned, final SoC, average efficiency, degradation proxy, and a climb-segment energy balance.

The Streamlit dashboard also supports 1, 2, 3, 4, or a custom motor count.
Each motor can have its own ID, rated and peak power, efficiency, maximum RPM,
mass, and optional propeller diameter, pitch, and blade count. Mission
telemetry uses the selected motor configuration for power distribution,
electrical demand, propulsion mass, and battery/DC bus calculations.

## Run Full Optimization

```bash
python main.py --pop 48 --gens 40
```

For a quick smoke run:

```bash
python main.py --pop 12 --gens 4
```

Outputs are written to `outputs/`:

- `pareto_front.csv`: objective values and design variables for non-dominated candidates
- `hypervolume_log.csv`: hypervolume convergence by generation
- `mission_timeline.png`
- `soc_profile.png`
- `fuel_remaining.png`
- `power_split.png`
- `pareto_parallel_coordinates.png`

## Pareto Front Interpretation

The optimizer minimizes five objectives:

- `neg_endurance_h`, which is `-endurance` so that longer endurance is better
- `fuel_burned_kg`
- `degradation_proxy`
- `neg_efficiency`, which is `-mission_avg_efficiency` so that higher efficiency is better
- `total_mass_kg`

The CSV also includes readable columns such as `endurance_h`, `efficiency`, `ems_tier`, hardware ratings, EMS setpoints, SoC bands, and first-violation diagnostics.

There is no single final answer configuration baked into the code. `select_knee_point()` in `optimize.py` provides one documented compromise method: normalize all objectives and choose the design closest to the utopia point. HAL engineers can replace this with mission-weighted scoring, minimum-endurance filters, or program-specific constraints.

## Sensitivity

Run fixed-baseline one-parameter-at-a-time sweeps from Python:

```python
from sensitivity import run_fixed_baseline_sensitivity
run_fixed_baseline_sensitivity("outputs")
```

To re-run the optimizer for each perturbation:

```python
from sensitivity import run_optimizer_sensitivity
run_optimizer_sensitivity("outputs")
```

The sensitivity module varies turbine SFC, battery specific energy, and motor/inverter efficiency, then reports percent shifts in each objective.

## Battery-aware V2

- Set the representative cell profile and Ns/Np in the dashboard sidebar. The pack voltage, energy, cell-limited power and estimated mass are calculated from that configuration.
- Run a mission to populate BMS current, pack/cell voltage, SOC, SOH, temperature, protection and balancing telemetry.
- The Analytics Dashboard can run a same-mission, approximately 100 V / 24 kWh comparison across all included profiles and exports `outputs/battery_chemistry_comparison.csv`.
- NSGA-II includes chemistry, series count and parallel count while retaining the original five objectives.
- Run tests with `python -m unittest discover -s tests`.

These profiles and reduced-order models are configurable conceptual assumptions, not supplier guarantees or validated aircraft performance. AI modules are baseline helpers only; no training dataset or trained model is bundled, and deterministic BMS limits remain independent.

## Assumptions to Review

The mission powers and baseline component ratings are treated as given Section 5.1 data. Efficiency, SFC, battery specific energy, round-trip efficiency, DC bus loss, and degradation coefficients are adjustable Section 5.2 assumptions in `ModelAssumptions`.

Mission segment durations were not specified in the prompt, so `MissionProfile` makes them explicit adjustable defaults:

- takeoff: 120 s
- climb: 900 s
- cruise: 7200 s
- loiter: extended until a constraint binds
- descent: 600 s
- landing: 180 s
