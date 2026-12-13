import React, { useEffect, useState } from 'react';
import { useDesign } from './state/designStore.js';
import AircraftViewer from './components/AircraftViewer.jsx';
import ParameterPanel from './components/ParameterPanel.jsx';
import ComponentInspector from './components/ComponentInspector.jsx';
import CameraControls from './components/CameraControls.jsx';
import { disposeModel } from './geometry/utils.js';
export default function App() {
  const { params, model, setParam, reset } = useDesign();
  const [selectedId, setSelected] = useState(null), [viewCmd, setView] = useState(null), [spin, setSpin] = useState(true);
  useEffect(() => () => disposeModel(model), [model]);
  return (
    <div className="app">
      <header><b>UAV Design Studio</b><span>Parametric fixed-wing configurator · standalone prototype</span></header>
      <ParameterPanel params={params} onChange={setParam} onReset={reset} />
      <main><CameraControls onView={setView} spin={spin} onSpin={setSpin} />
        <AircraftViewer model={model} selectedId={selectedId} onSelect={setSelected} viewCmd={viewCmd} spin={spin} />
        <div className="hint">Drag: orbit · right-drag: pan · wheel: zoom · click: inspect</div></main>
      <ComponentInspector part={model.parts[selectedId]} params={params} model={model} />
    </div>
  );
}
