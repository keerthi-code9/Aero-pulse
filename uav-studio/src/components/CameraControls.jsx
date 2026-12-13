import React from 'react';
const VIEWS = [['front', 'Front'], ['side', 'Side'], ['top', 'Top'], ['iso', 'Isometric'], ['fit', 'Fit'], ['iso', 'Reset camera']];
export default function CameraControls({ onView, spin, onSpin }) {
  return (
    <div className="camera">
      {VIEWS.map(([n, l]) => <button key={l} onClick={() => onView({ name: n, n: Math.random() })}>{l}</button>)}
      <label className="chk"><input type="checkbox" checked={spin} onChange={(e) => onSpin(e.target.checked)} /> Spin props</label>
    </div>
  );
}
