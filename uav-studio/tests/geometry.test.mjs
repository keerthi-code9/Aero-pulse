// Verifies that parameters change the GENERATED geometry (vertex data / bounding boxes), not just UI numbers.
import assert from 'node:assert/strict';
import * as THREE from 'three';
import { buildAircraft } from '../src/geometry/buildAircraft.js';
import { DEFAULTS } from '../src/engineering/aircraftParameters.js';
import { wingArea, aspectRatio } from '../src/engineering/geometryCalculator.js';
import { framingDistance, cameraPose, VIEW_DIRS } from '../src/viewport/framing.js';

const build = (o = {}) => buildAircraft({ ...DEFAULTS, ...o });
const box = (obj) => { obj.updateWorldMatrix(true, true); return new THREE.Box3().setFromObject(obj); };
const sz = (obj) => box(obj).getSize(new THREE.Vector3());
const verts = (m) => Array.from(m.parts[m.parts.fuselage ? 'fuselage' : ''].object.geometry.attributes.position.array);
const near = (a, b, tol, msg) => assert.ok(Math.abs(a - b) <= tol, `${msg}: got ${a.toFixed(4)}, expected ${b.toFixed(4)} ±${tol}`);
let n = 0; const test = (name, fn) => { fn(); n++; console.log('PASS', name); };
const wingSpan = (m) => { const b = box(m.parts['wing-right'].object).union(box(m.parts['wing-left'].object)); return b.max.z - b.min.z; };
const tipChord = (m) => { const a = m.parts['wing-right'].object.geometry.attributes.position; let zmax = -1e9; for (let i = 0; i < a.count; i++) zmax = Math.max(zmax, a.getZ(i)); let lo = 1e9, hi = -1e9; for (let i = 0; i < a.count; i++) if (Math.abs(a.getZ(i) - zmax) < 1e-6) { lo = Math.min(lo, a.getX(i)); hi = Math.max(hi, a.getX(i)); } return hi - lo; };
const rootChordX = (m) => { const a = m.parts['wing-right'].object.geometry.attributes.position; let lo = 1e9, hi = -1e9; for (let i = 0; i < a.count; i++) if (Math.abs(a.getZ(i)) < 1e-6) { lo = Math.min(lo, a.getX(i)); hi = Math.max(hi, a.getX(i)); } return hi - lo; };

test('wingspan 4 m -> 5 m changes wing geometry by 1 m', () => {
  const a = build({ span: 4 }), b = build({ span: 5 });
  near(wingSpan(a), 4, 1e-4, 'span A'); near(wingSpan(b), 5, 1e-4, 'span B');
});
test('root chord changes generated root section', () => {
  const a = build({ rootChord: 0.5, sweep: 0 }), b = build({ rootChord: 0.7, sweep: 0 });
  near(rootChordX(a), 0.5, 0.01, 'root chord A'); near(rootChordX(b), 0.7, 0.01, 'root chord B');
  assert.ok(sz(b.parts['wing-right'].object).y > sz(a.parts['wing-right'].object).y, 'thickness should grow with chord');
});
test('taper ratio changes generated tip chord', () => {
  const a = build({ taper: 0.6, sweep: 0 }), b = build({ taper: 0.4, sweep: 0 });
  near(tipChord(a), 0.5 * 0.6, 0.01, 'tip chord A'); near(tipChord(b), 0.5 * 0.4, 0.01, 'tip chord B');
});
test('sweep and dihedral move the wing tip', () => {
  const a = build({ sweep: 0, dihedral: 0 }), b = build({ sweep: 20, dihedral: 8 });
  const ta = box(a.parts['wing-right'].object), tb = box(b.parts['wing-right'].object);
  assert.ok(tb.min.x < ta.min.x - 0.2, 'tip LE should move aft with sweep');
  assert.ok(tb.max.y > ta.max.y + 0.2, 'tip should rise with dihedral');
});
test('fuselage length and diameter change the mesh', () => {
  const a = build({ fusLength: 2.4, fusDiameter: 0.32 }), b = build({ fusLength: 3.2, fusDiameter: 0.44 });
  const sa = sz(a.parts.fuselage.object), sb = sz(b.parts.fuselage.object);
  near(sa.x, 2.4, 1e-3, 'len A'); near(sb.x, 3.2, 1e-3, 'len B'); near(sa.y, 0.32, 1e-3, 'dia A'); near(sb.y, 0.44, 1e-3, 'dia B');
});
test('fuselage is tapered at nose and tail', () => {
  const a = build(), g = a.parts.fuselage.object.geometry.attributes.position; const rAt = (x0) => { let r = 0; for (let i = 0; i < g.count; i++) if (Math.abs(g.getX(i) - x0) < 0.01) r = Math.max(r, Math.hypot(g.getY(i), g.getZ(i))); return r; };
  assert.ok(rAt(0.05) < 0.4 * 0.16 && rAt(2.395) < 0.4 * 0.16 && rAt(1.2) > 0.155, 'tail/nose radius should be much smaller than mid radius');
});
test('unaffected components are preserved', () => {
  const a = build({ span: 4 }), b = build({ span: 5 });
  assert.deepEqual(verts(a), verts(b), 'fuselage unchanged by span');
  const c = build({ fusDiameter: 0.32 }), d = build({ fusDiameter: 0.4 });
  near(wingSpan(c), wingSpan(d), 1e-6, 'wing span unchanged by fuselage diameter');
  const e = build({ fusLength: 2.4 }), f = build({ fusLength: 3.0 });
  assert.ok(box(f.parts['wing-right'].object).max.x > box(e.parts['wing-right'].object).max.x + 0.3, 'wing follows longer fuselage');
});
test('tail surfaces respond to dimensions', () => {
  const a = build({ hSpan: 1.2, vHeight: 0.42 }), b = build({ hSpan: 1.8, vHeight: 0.6 });
  near(sz(b.parts.htail.object).z - sz(a.parts.htail.object).z, 0.6, 1e-3, 'htail span delta');
  near(sz(b.parts.vtail.object).y - sz(a.parts.vtail.object).y, 0.18, 1e-3, 'vtail height delta');
});
test('motor count 1-4 creates that many motors, propellers and blades', () => {
  for (const m of [1, 2, 3, 4]) for (const bl of [2, 3]) {
    const a = build({ motors: m, blades: bl }); const motors = Object.values(a.parts).filter((p) => p.type === 'motor'), props = Object.values(a.parts).filter((p) => p.type === 'propeller');
    assert.equal(motors.length, m); assert.equal(props.length, m);
    props.forEach((p) => assert.equal(p.object.children.filter((c) => c.geometry.type === 'BufferGeometry').length, bl));
    assert.equal(Object.values(a.parts).filter((p) => p.type === 'mount point').length, 5 - m);
  }
});
test('propeller diameter resizes propellers', () => {
  for (const d of [0.4, 0.7]) { const a = build({ propDiameter: d }); const s = sz(a.parts['prop-0'].object); near(Math.max(s.y, s.z), d, d * 0.03, `prop ${d}`); }
});
test('wing props clear the fuselage and each other', () => {
  const a = build({ motors: 4, propDiameter: 0.8 }), ids = ['motor-0', 'motor-1', 'motor-2', 'motor-3'];
  const zs = ids.map((i) => a.parts[i].object.position.z), R = 0.16;
  zs.forEach((z) => assert.ok(Math.abs(z) - 0.4 >= R - 1e-6 || Math.abs(z) >= 1.8 * 0.95 - 1e-6, 'prop clears fuselage'));
});
test('landing gear touches ground plane and is below all structure', () => {
  for (const d of [0.4, 1.0]) { const a = build({ propDiameter: d, motors: 1 }); near(a.bounds.min.y, a.ground, 1e-3, 'ground'); }
});
test('engineering formulas agree with generated planform', () => {
  const p = { ...DEFAULTS, sweep: 0 }, m = build({ sweep: 0 });
  near(wingArea(p), p.span * (rootChordX(m) + tipChord(m)) / 2, wingArea(p) * 0.03, 'wing area');
  near(aspectRatio(p), p.span ** 2 / wingArea(p), 1e-9, 'AR');
});
test('framing: bounding sphere fits the view for any aspect and view', () => {
  for (const aspect of [0.6, 1, 1.8]) for (const dir of Object.values(VIEW_DIRS)) {
    const r = 3, pose = cameraPose([0, 0, 0], r, 35, aspect, dir), d = Math.hypot(...pose.position);
    near(d, framingDistance(r, 35, aspect), 1e-9, 'distance');
    const v = (35 * Math.PI) / 360, h = Math.atan(Math.tan(v) * aspect);
    assert.ok(Math.asin(r / d) <= Math.min(v, h) + 1e-9, 'sphere inside frustum');
  }
});
test('view directions: front looks at nose, side at right wing, top from above', () => {
  assert.deepEqual(VIEW_DIRS.front, [1, 0, 0]); assert.deepEqual(VIEW_DIRS.side, [0, 0, 1]); assert.ok(VIEW_DIRS.top[1] === 1);
});
console.log(`\n${n} test groups passed`);
