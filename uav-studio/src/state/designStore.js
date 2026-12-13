import { useState, useMemo, useCallback } from 'react';
import { DEFAULTS } from '../engineering/aircraftParameters.js';
import { buildAircraft } from '../geometry/buildAircraft.js';
// Design state hook: parameters -> derived 3D model (rebuilt only when parameters change).
export function useDesign() {
  const [params, setParams] = useState(DEFAULTS);
  const model = useMemo(() => buildAircraft(params), [params]);
  const setParam = useCallback((k, v) => setParams((p) => ({ ...p, [k]: v })), []);
  const reset = useCallback(() => setParams(DEFAULTS), []);
  return { params, model, setParam, reset };
}
