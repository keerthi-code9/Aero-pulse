import * as THREE from 'three';
import { mk, part } from './utils.js';
import { planformGeometry } from './lofting.js';
import { tailXTE } from '../engineering/geometryCalculator.js';
export function buildHTail(p) {
  const R = p.fusDiameter / 2, g = new THREE.Group();
  for (const side of [1, -1]) g.add(mk(planformGeometry({ half: p.hSpan / 2, rootChord: p.hRootChord, taper: 0.65, sweep: 12, dihedral: 2, thick: 0.1, xLE: tailXTE(p) + p.hRootChord, y0: R * 0.06, side, twist: 0, N: 6 }), 'wing'));
  return part(g, { id: 'htail', type: 'stabilizer', label: 'Horizontal stabilizer', info: { Span: `${p.hSpan.toFixed(2)} m`, 'Root chord': `${p.hRootChord.toFixed(2)} m`, Area: `${(p.hSpan * p.hRootChord * 0.825).toFixed(3)} m²` } });
}
export function buildVTail(p) {
  const geo = planformGeometry({ half: p.vHeight, rootChord: p.vRootChord, taper: 0.55, sweep: 28, thick: 0.09, xLE: tailXTE(p) + p.vRootChord, y0: 0, side: 1, twist: 0, N: 6 });
  geo.rotateX(-Math.PI / 2); // span (z) -> up (y)
  return part(mk(geo, 'fin'), { id: 'vtail', type: 'stabilizer', label: 'Vertical stabilizer', info: { Height: `${p.vHeight.toFixed(2)} m`, 'Root chord': `${p.vRootChord.toFixed(2)} m`, 'LE sweep': '28°' } });
}
