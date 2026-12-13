import * as THREE from 'three';
import { mk, part } from './utils.js';
const DEG = Math.PI / 180;
// Twisted, tapered blades around the local +x axis; spinner cone. Tip radius = D/2 exactly.
export function buildPropeller(D, blades, i) {
  const R = D / 2, r0 = D * 0.045, g = new THREE.Group(), S = 9;
  const pos = [], idx = [];
  for (let s = 0; s <= S; s++) {
    const u = s / S, r = r0 + (R - r0) * u;
    const c = D * 0.1 * (0.55 + 0.45 * Math.sin(Math.PI * Math.min(1, u * 1.6)) ) * (1 - 0.45 * u);
    const phi = (42 - 28 * u) * DEG;
    const ax = Math.sin(phi) * c / 2, az = Math.cos(phi) * c / 2;
    pos.push(-ax, r, -az, ax, r, az);
  }
  for (let s = 0; s < S; s++) { const a = 2 * s; idx.push(a, a + 2, a + 1, a + 1, a + 2, a + 3); }
  const bg = new THREE.BufferGeometry(); bg.setAttribute('position', new THREE.Float32BufferAttribute(pos, 3)); bg.setIndex(idx); bg.computeVertexNormals();
  for (let b = 0; b < blades; b++) { const m = mk(bg.clone(), 'blade'); m.rotation.x = (b / blades) * Math.PI * 2; g.add(m); }
  const sp = mk(new THREE.ConeGeometry(D * 0.05, D * 0.14, 20), 'blue'); sp.geometry.rotateZ(-Math.PI / 2); sp.position.x = D * 0.07; g.add(sp);
  return part(g, { id: `prop-${i}`, type: 'propeller', label: `Propeller ${i + 1}`, info: { Diameter: `${D.toFixed(2)} m`, Blades: `${blades}` } });
}
