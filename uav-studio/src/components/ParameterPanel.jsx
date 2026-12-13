import React from 'react';
import { SPECS } from '../engineering/aircraftParameters.js';
export default function ParameterPanel({ params, onChange, onReset }) {
  return (
    <aside className="panel left">
      {SPECS.map((g) => (
        <section key={g.group}><h3>{g.group}</h3>
          {g.items.map(([k, label, min, max, step, unit]) => {
            const set = (v) => { const n = parseFloat(v); if (Number.isFinite(n)) onChange(k, Math.min(max, Math.max(min, n))); };
            return (
              <div className="row" key={k}>
                <label htmlFor={k}>{label}{unit && <span className="u"> ({unit})</span>}</label>
                <input className="num" type="number" min={min} max={max} step={step} value={params[k]} onChange={(e) => set(e.target.value)} aria-label={`${label} value`} />
                <input id={k} type="range" min={min} max={max} step={step} value={params[k]} onChange={(e) => set(e.target.value)} />
              </div>);
          })}
        </section>))}
      <button onClick={onReset}>Reset parameters</button>
    </aside>
  );
}
