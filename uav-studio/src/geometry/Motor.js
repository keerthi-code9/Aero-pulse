import * as THREE from 'three';
import { mk, part } from './utils.js';
import { buildPropeller } from './Propeller.js';
import { wingPoint } from '../engineering/geometryCalculator.js';
const cylX = (rt, rb, len, cx, key) => { const geo = new THREE.CylinderGeometry(rt, rb, len, 24); geo.rotateZ(-Math.PI / 2); const m = mk(geo, key); m.position.x = cx; return m; };
export function mountLocation(p, pt) {
  if (pt.kind === 'nose') return new THREE.Vector3(p.fusLength, 0, 0);
  const w = wingPoint(p, pt.z); return new THREE.Vector3(w.x, w.y, pt.z);
}
// Local frame: origin at mount point, thrust axis +x. Wing motors sit on a nacelle ahead of the leading edge.
export function buildMotor(p, pt, i) {
  const g = new THREE.Group(), wing = pt.kind === 'wing';
  const plate = wing ? 0.22 : -0.005, canLen = 0.08;
  if (wing) g.add(cylX(0.04, 0.05, 0.26, 0.09, 'motor'));
  g.add(cylX(0.052, 0.052, 0.01, plate, 'blue'));                      // mounting plate
  g.add(cylX(0.036, 0.036, canLen, plate + canLen / 2, 'motor'));       // motor can
  const prop = buildPropeller(p.propDiameter, p.blades, i);
  prop.position.x = plate + canLen + 0.005; prop.userData.spin = pt.z >= 0 ? 1 : -1;
  g.add(prop);
  g.position.copy(mountLocation(p, pt));
  return part(g, { id: `motor-${i}`, type: 'motor', label: `Motor ${i + 1}`,
    info: { Mount: pt.label, Rotation: prop.userData.spin > 0 ? 'CW (from rear)' : 'CCW (from rear)', 'Prop Ø': `${p.propDiameter.toFixed(2)} m`, Blades: `${p.blades}` } });
}
export function buildMountMarker(p, pt) {
  const geo = new THREE.TorusGeometry(0.045, 0.004, 8, 28); geo.rotateY(Math.PI / 2);
  const m = mk(geo, 'blue', { transparent: true, opacity: 0.55 }); m.position.copy(mountLocation(p, pt));
  return part(m, { id: `mount-${pt.id}`, type: 'mount point', label: `Motor mount (${pt.label})`, info: { State: 'Unused at current motor count' } });
}
