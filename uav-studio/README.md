# UAV Design Studio (standalone, Stage 1.5)
Parametric fixed-wing UAV configurator: React + Vite + Three.js / React Three Fiber.

## Setup
    npm install
    npm run dev      # http://localhost:5173
    npm test         # geometry + framing tests (Node, no browser)
    npm run build    # production build in dist/
Requires Node 18+.

## Structure
    src/
      App.jsx                      layout and wiring
      state/designStore.js         parameters -> derived model hook
      engineering/
        aircraftParameters.js      defaults, limits, slider specs
        geometryCalculator.js      layout rules, wing area/AR, motor mount stations
      geometry/                    pure Three.js builders (no React)
        buildAircraft.js  Fuselage.js  Wing.js  Tail.js  Motor.js  Propeller.js  LandingGear.js
        lofting.js (airfoil lofting)  utils.js
      viewport/framing.js          camera framing maths
      components/
        AircraftViewer.jsx  CameraControls.jsx  ParameterPanel.jsx  ComponentInspector.jsx
    tests/geometry.test.mjs

Not implemented yet: energy components, mass/CG, export (GLB/glTF/JSON/screenshot), custom motor positions.
