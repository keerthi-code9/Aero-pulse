# Aero-pulse

This repository contains the complete Aeropulse workspace:

- [`aeropulse-python`](./you-are-an-aerospace-propulsion-engineer-2/)
  - Streamlit dashboard
  - Series-hybrid propulsion mission simulation
  - Battery/BMS models
  - NSGA-II optimization
  - Sensitivity analysis
  - Fault-injection and environmental-effects framework
- [`uav-studio`](./uav-studio/)
  - React + Vite + Three.js parametric aircraft visualizer

## Repository layout

```text
aeropuse_keer/
├── you-are-an-aerospace-propulsion-engineer-2/
│   ├── app.py
│   ├── models.py
│   ├── mission_sim.py
│   ├── optimize.py
│   ├── battery/
│   ├── failure/
│   ├── environment/
│   ├── pages/
│   ├── tests/
│   └── requirements.txt
└── uav-studio/
    ├── src/
    ├── tests/
    ├── package.json
    └── vite.config.js
```

## Aeropulse Python dashboard

```powershell
cd .\you-are-an-aerospace-propulsion-engineer-2
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
python -m streamlit run app.py
```

Run the Python tests:

```powershell
python -m unittest discover -s tests -v
```

## UAV Design Studio

```powershell
cd .\uav-studio
npm install
npm run dev
```

Run the geometry tests:

```powershell
npm test
```

## Engineering scope

The Python project is the engineering source of truth for propulsion,
mission simulation, battery behavior, fault injection and optimization.
The standalone UAV Design Studio is a parametric visualization prototype.

Representative battery, environmental and fault models are conceptual
engineering approximations. Replace them with validated supplier or
test-derived data before design release.
