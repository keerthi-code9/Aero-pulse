// Single source of truth for design parameters, limits and defaults (metres, degrees).
export const DEFAULTS = {
  span: 4, rootChord: 0.5, taper: 0.6, sweep: 8, dihedral: 3,
  fusLength: 2.4, fusDiameter: 0.32,
  hSpan: 1.2, hRootChord: 0.3, vHeight: 0.42, vRootChord: 0.34,
  motors: 2, propDiameter: 0.5, blades: 2,
};
// [key, label, min, max, step, unit]
export const SPECS = [
  { group: 'Airframe', items: [
    ['span', 'Wingspan', 1.5, 8, 0.05, 'm'], ['rootChord', 'Wing root chord', 0.15, 1.2, 0.01, 'm'],
    ['taper', 'Taper ratio', 0.3, 1, 0.01, ''], ['sweep', 'Wing sweep (LE)', 0, 35, 0.5, '°'],
    ['dihedral', 'Wing dihedral', -3, 12, 0.5, '°'], ['fusLength', 'Fuselage length', 1, 5, 0.05, 'm'],
    ['fusDiameter', 'Fuselage diameter', 0.1, 0.8, 0.01, 'm'], ['hSpan', 'H-tail span', 0.4, 2.5, 0.05, 'm'],
    ['hRootChord', 'H-tail root chord', 0.1, 0.6, 0.01, 'm'], ['vHeight', 'V-tail height', 0.15, 0.9, 0.01, 'm'],
    ['vRootChord', 'V-tail root chord', 0.1, 0.6, 0.01, 'm'] ] },
  { group: 'Propulsion', items: [
    ['motors', 'Motor count', 1, 4, 1, ''], ['propDiameter', 'Propeller diameter', 0.2, 1.1, 0.01, 'm'],
    ['blades', 'Propeller blades', 2, 5, 1, ''] ] },
];
