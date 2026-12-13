import * as THREE from 'three';
import { mk, part } from './utils.js';
const smooth = (s) => s * s * (3 - 2 * s);
// Revolved body: elliptical nose, constant mid-section, smoothly tapered tail cone. Tail at x=0, nose tip at x=L.
export function fuselageRadius(t, R) {
  if (t < 0.38) return R * (0.06 + 0.94 * smooth(t / 0.38));
  if (t > 0.82) { const s = (t - 0.82) / 0.18; return R * Math.sqrt(Math.max(0, 1 - s * s)); }
  return R;
}
export function buildFuselage(p) {
  const L = p.fusLength, R = p.fusDiameter / 2, pts = [];
  for (let i = 0; i <= 64; i++) { const t = i / 64; pts.push(new THREE.Vector2(Math.max(fuselageRadius(t, R), 1e-4), t * L)); }
  const geo = new THREE.LatheGeometry(pts, 48); geo.rotateZ(-Math.PI / 2);
  return part(mk(geo, 'fuselage'), { id: 'fuselage', type: 'fuselage', label: 'Fuselage',
    info: { Length: `${L.toFixed(2)} m`, Diameter: `${p.fusDiameter.toFixed(2)} m`, Fineness: (L / p.fusDiameter).toFixed(1) } });
}
