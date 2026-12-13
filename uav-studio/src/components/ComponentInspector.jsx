import React from 'react';
import { summarize } from '../engineering/geometryCalculator.js';
export default function ComponentInspector({ part, params, model }) {
  const c = part && part.object ? new (model.center.constructor)() : null;
  if (c) { part.object.updateWorldMatrix(true, true); const b = model.bounds.clone().makeEmpty().setFromObject(part.object); b.getCenter(c); }
  return (
    <aside className="panel right">
      <h3>Selected component</h3>
      {part ? <table><tbody>
        <tr><td>Name</td><td>{part.label}</td></tr><tr><td>Type</td><td>{part.type}</td></tr>
        {Object.entries(part.info || {}).map(([k, v]) => <tr key={k}><td>{k}</td><td>{v}</td></tr>)}
        {c && ['x', 'y', 'z'].map((a) => <tr key={a}><td>Centre {a}</td><td>{c[a].toFixed(2)} m</td></tr>)}
      </tbody></table> : <p className="note">Click a component in the viewport.</p>}
      <h3>Engineering summary</h3>
      <table><tbody>{summarize(params, model).map(([k, v]) => <tr key={k}><td>{k}</td><td>{v}</td></tr>)}</tbody></table>
      <p className="note">Conceptual estimates from geometry only. Mass, power and centre of gravity are not modelled yet (Stage 4).</p>
    </aside>
  );
}
