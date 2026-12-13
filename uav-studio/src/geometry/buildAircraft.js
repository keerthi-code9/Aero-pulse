import * as THREE from 'three';
import { buildFuselage } from './Fuselage.js';
import { buildWing } from './Wing.js';
import { buildHTail, buildVTail } from './Tail.js';
import { buildGear } from './LandingGear.js';
import { buildMotor, buildMountMarker } from './Motor.js';
import { mountPoints, ACTIVE } from '../engineering/geometryCalculator.js';
// Pure function: parameters -> { group, parts, bounds, size, center, radius, ground }.
export function buildAircraft(p) {
  const group = new THREE.Group(), gear = buildGear(p), active = ACTIVE[Math.round(p.motors)] || ACTIVE[2];
  group.add(buildFuselage(p), buildWing(p, 1), buildWing(p, -1), buildHTail(p), buildVTail(p), gear.group);
  let i = 0;
  for (const pt of mountPoints(p)) group.add(active.includes(pt.id) ? buildMotor(p, pt, i++) : buildMountMarker(p, pt));
  group.updateMatrixWorld(true);
  const bounds = new THREE.Box3().setFromObject(group), size = bounds.getSize(new THREE.Vector3()), center = bounds.getCenter(new THREE.Vector3());
  const parts = {}; group.traverse((o) => { if (o.userData.part) parts[o.userData.part.id] = { ...o.userData.part, object: o }; });
  return { group, parts, bounds, size, center, radius: size.length() / 2, ground: gear.ground };
}
