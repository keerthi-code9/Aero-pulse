// Pure camera-framing maths (unit-tested). Axes: +x = nose, +y = up, +z = right wing.
export const VIEW_DIRS = { front: [1, 0, 0], side: [0, 0, 1], top: [-0.001, 1, 0], iso: [0.9, 0.55, 1.0] };
export function framingDistance(radius, fovDeg, aspect, margin = 1.06) {
  const v = (fovDeg * Math.PI) / 360, h = Math.atan(Math.tan(v) * aspect);
  return (margin * radius) / Math.sin(Math.min(v, h));
}
export function cameraPose(center, radius, fovDeg, aspect, dir) {
  const len = Math.hypot(...dir), d = framingDistance(radius, fovDeg, aspect);
  return { distance: d, target: [...center], position: center.map((c, k) => c + (dir[k] / len) * d) };
}
