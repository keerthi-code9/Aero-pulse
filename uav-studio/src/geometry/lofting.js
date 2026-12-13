import * as THREE from 'three';
const DEG = Math.PI / 180;
// Lofted lifting surface: NACA-00xx sections along the span with taper, LE sweep, dihedral, washout.
// Built directly in aircraft coordinates (x forward, y up, z span). side=+1 right, -1 left.
export function planformGeometry({ half, rootChord, taper, sweep, dihedral = 0, thick = 0.12, xLE, y0, side = 1, twist = -2, N = 10, n = 20 }) {
  const xs = []; for (let i = 0; i <= n; i++) xs.push((1 - Math.cos((Math.PI * i) / n)) / 2);
  const yt = (x, t) => 5 * t * (0.2969 * Math.sqrt(x) - 0.126 * x - 0.3516 * x * x + 0.2843 * x ** 3 - 0.1036 * x ** 4);
  const ring = [];
  for (let i = 0; i <= n; i++) ring.push([xs[i], 1]);
  for (let i = n - 1; i >= 1; i--) ring.push([xs[i], -1]);
  const w = ring.length, pos = [], idx = [];
  for (let s = 0; s <= N; s++) {
    const f = s / N, az = f * half, c = rootChord * (1 - (1 - taper) * f), t = thick * (1 - 0.25 * f), a = twist * f * DEG;
    const ca = Math.cos(a), sa = Math.sin(a);
    const lx = xLE - az * Math.tan(sweep * DEG), ly = y0 + az * Math.tan(dihedral * DEG);
    for (const [x, sg] of ring) { const px = -x * c, py = sg * yt(x, t) * c; pos.push(lx + px * ca - py * sa, ly + px * sa + py * ca, side * az); }
  }
  for (let s = 0; s < N; s++) for (let j = 0; j < w; j++) {
    const a = s * w + j, b = s * w + ((j + 1) % w), c = a + w, d = b + w; idx.push(a, c, b, b, c, d);
  }
  // tip cap (separate vertices so the rounded surface keeps smooth normals)
  const base = pos.length / 3, last = N * w; let cx = 0, cy = 0, cz = 0;
  for (let j = 0; j < w; j++) { const k = 3 * (last + j); pos.push(pos[k], pos[k + 1], pos[k + 2]); cx += pos[k]; cy += pos[k + 1]; cz += pos[k + 2]; }
  pos.push(cx / w, cy / w, cz / w);
  for (let j = 0; j < w; j++) idx.push(base + j, base + ((j + 1) % w), base + w);
  const g = new THREE.BufferGeometry();
  g.setAttribute('position', new THREE.Float32BufferAttribute(pos, 3)); g.setIndex(idx); g.computeVertexNormals();
  return g;
}
