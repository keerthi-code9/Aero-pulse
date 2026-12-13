// Shared layout rules + conceptual planform calculations. Geometry builders use these so that
// the numbers shown in the UI and the generated meshes come from the same formulas.
const DEG = Math.PI / 180;
export const wingArea = (p) => (p.span * p.rootChord * (1 + p.taper)) / 2;
export const aspectRatio = (p) => (p.span * p.span) / wingArea(p);
export const meanChord = (p) => wingArea(p) / p.span;
export const wingXLE = (p) => 0.58 * p.fusLength;   // root leading edge station (x forward, tail at x=0)
export const wingY0 = (p) => 0.15 * p.fusDiameter;  // root height above fuselage axis
export const tailXTE = (p) => 0.04 * p.fusLength;   // stabilizer root trailing edge
export const wingPoint = (p, z) => ({ x: wingXLE(p) - Math.abs(z) * Math.tan(p.sweep * DEG), y: wingY0(p) + Math.abs(z) * Math.tan(p.dihedral * DEG) });

// Candidate motor mounting locations, spaced so propellers clear the fuselage and each other.
export function mountPoints(p) {
  const half = p.span / 2, R = p.fusDiameter / 2, D = p.propDiameter;
  const z1 = Math.min(Math.max(0.3 * half, R + D / 2 + 0.05), 0.92 * half);
  const z2 = Math.min(Math.max(0.62 * half, z1 + D + 0.05), 0.95 * half);
  return [
    { id: 'N', label: 'nose', kind: 'nose', z: 0 },
    { id: 'R1', label: 'right wing inboard', kind: 'wing', z: z1 }, { id: 'L1', label: 'left wing inboard', kind: 'wing', z: -z1 },
    { id: 'R2', label: 'right wing outboard', kind: 'wing', z: z2 }, { id: 'L2', label: 'left wing outboard', kind: 'wing', z: -z2 },
  ];
}
export const ACTIVE = { 1: ['N'], 2: ['R1', 'L1'], 3: ['N', 'R1', 'L1'], 4: ['R1', 'L1', 'R2', 'L2'] };

export function summarize(p, model) {
  return [
    ['Wingspan', `${p.span.toFixed(2)} m`], ['Wing area', `${wingArea(p).toFixed(2)} m²`],
    ['Aspect ratio', aspectRatio(p).toFixed(1)], ['Mean chord', `${meanChord(p).toFixed(2)} m`],
    ['Fuselage length', `${p.fusLength.toFixed(2)} m`], ['Overall length', `${model.size.x.toFixed(2)} m`],
    ['Motors', `${p.motors}`], ['Propeller Ø', `${p.propDiameter.toFixed(2)} m`],
  ];
}
