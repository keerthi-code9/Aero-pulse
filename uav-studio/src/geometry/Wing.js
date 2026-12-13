import * as THREE from 'three';
import { mk, part } from './utils.js';
import { planformGeometry } from './lofting.js';
import { wingXLE, wingY0 } from '../engineering/geometryCalculator.js';
export function buildWing(p, side) {
  const geo = planformGeometry({ half: p.span / 2, rootChord: p.rootChord, taper: p.taper, sweep: p.sweep, dihedral: p.dihedral, thick: 0.13, xLE: wingXLE(p), y0: wingY0(p), side, twist: -2 });
  const name = side > 0 ? 'Right' : 'Left';
  return part(mk(geo, 'wing'), { id: side > 0 ? 'wing-right' : 'wing-left', type: 'wing', label: `${name} wing`,
    info: { 'Semi-span': `${(p.span / 2).toFixed(2)} m`, 'Root chord': `${p.rootChord.toFixed(2)} m`, 'Tip chord': `${(p.rootChord * p.taper).toFixed(2)} m`, Sweep: `${p.sweep}°`, Dihedral: `${p.dihedral}°` } });
}
