import * as THREE from 'three';
const PAL = { fuselage: ['#f4f6fa', 0.38, 0.1], wing: ['#dfe7f3', 0.45, 0.05], fin: ['#1f3a6b', 0.45, 0.1],
  motor: ['#1b2438', 0.35, 0.7], blue: ['#2f6fd6', 0.4, 0.2], gear: ['#3b455a', 0.5, 0.5], tire: ['#14171f', 0.9, 0], blade: ['#10182a', 0.5, 0.1] };
export function mk(geo, key, extra = {}) {
  const [color, roughness, metalness] = PAL[key];
  return new THREE.Mesh(geo, new THREE.MeshStandardMaterial({ color, roughness, metalness, side: THREE.DoubleSide, ...extra }));
}
export const part = (obj, info) => { obj.userData.part = info; return obj; };
export function partOf(o) { while (o) { if (o.userData.part) return o.userData.part; o = o.parent; } return null; }
export function disposeModel(m) { m.group.traverse((o) => { o.geometry?.dispose(); o.material?.dispose(); }); }
export function strut(a, b, r, key) {
  const A = new THREE.Vector3(...a), B = new THREE.Vector3(...b), d = B.clone().sub(A), len = d.length();
  const m = mk(new THREE.CylinderGeometry(r, r, len, 10), key);
  m.position.copy(A).add(B).multiplyScalar(0.5);
  m.quaternion.setFromUnitVectors(new THREE.Vector3(0, 1, 0), d.normalize());
  return m;
}
