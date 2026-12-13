import * as THREE from 'three';
import { mk, part, strut } from './utils.js';
// Tricycle gear. Leg length is chosen so the lowest propeller tip keeps ~6 cm ground clearance.
export function buildGear(p) {
  const R = p.fusDiameter / 2, yAtt = -R * 0.85, wr = 0.05;
  const h = Math.max(0.14, p.propDiameter / 2 + 0.06 - R * 0.85 - wr);
  const yW = yAtt - h, ground = yW - wr, g = new THREE.Group();
  const wheel = (x, z, r = wr) => { const geo = new THREE.CylinderGeometry(r, r, 0.035, 24); geo.rotateX(Math.PI / 2); const m = mk(geo, 'tire'); m.position.set(x, yW, z); g.add(m); };
  const xN = 0.78 * p.fusLength, xM = 0.44 * p.fusLength, gap = Math.max(0.2, R * 1.2);
  g.add(strut([xN, yAtt, 0], [xN + 0.03, yW, 0], 0.008, 'gear')); wheel(xN + 0.03, 0, 0.04);
  for (const s of [1, -1]) { g.add(strut([xM, yAtt, s * R * 0.3], [xM, yW, s * gap], 0.011, 'gear')); wheel(xM, s * gap); }
  return { group: part(g, { id: 'gear', type: 'landing gear', label: 'Landing gear', info: { Type: 'Tricycle', 'Leg length': `${h.toFixed(2)} m` } }), ground };
}
