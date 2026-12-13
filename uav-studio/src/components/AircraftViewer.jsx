import React, { useEffect, useRef } from 'react';
import { Canvas, useFrame, useThree } from '@react-three/fiber';
import { OrbitControls } from '@react-three/drei';
import { VIEW_DIRS, cameraPose } from '../viewport/framing.js';
import { partOf } from '../geometry/utils.js';

// Auto-frames when overall dimensions change (keeping the user's viewing direction) and on view commands.
function Rig({ model, viewCmd }) {
  const { camera, size } = useThree(); const controls = useThree((s) => s.controls); const first = useRef(true);
  const aspect = useRef(1); aspect.current = size.width / size.height;
  const go = (dir) => {
    const pose = cameraPose(model.center.toArray(), model.radius, camera.fov, aspect.current, dir);
    camera.position.set(...pose.position); camera.near = Math.max(0.01, pose.distance / 100); camera.far = pose.distance * 100; camera.updateProjectionMatrix();
    controls.target.set(...pose.target); controls.update();
  };
  const cur = () => camera.position.clone().sub(controls.target).normalize().toArray();
  const key = ['x', 'y', 'z'].map((a) => model.size[a].toFixed(2)).join('|');
  useEffect(() => { if (!controls) return; go(first.current ? VIEW_DIRS.iso : cur()); first.current = false; }, [key, controls]);
  useEffect(() => { if (!controls || !viewCmd) return; go(viewCmd.name === 'fit' ? cur() : VIEW_DIRS[viewCmd.name] || VIEW_DIRS.iso); }, [viewCmd]);
  return null;
}
function Highlight({ model, selectedId }) {
  useEffect(() => { model.group.traverse((o) => { if (o.isMesh) o.material.emissive?.setHex(partOf(o)?.id === selectedId ? 0x2455b8 : 0x000000); }); }, [model, selectedId]);
  return null;
}
function Spin({ model, enabled }) {
  const props = useRef([]); useEffect(() => { props.current = []; model.group.traverse((o) => { if (o.userData.spin) props.current.push(o); }); }, [model]);
  useFrame((_, dt) => { if (enabled) props.current.forEach((o) => { o.rotation.x += o.userData.spin * dt * 14; }); });
  return null;
}
export default function AircraftViewer({ model, selectedId, onSelect, viewCmd, spin }) {
  return (
    <Canvas camera={{ fov: 35, position: [4, 3, 4] }} dpr={[1, 2]} gl={{ preserveDrawingBuffer: true, antialias: true }} onPointerMissed={() => onSelect(null)}>
      <hemisphereLight args={['#ffffff', '#8c9bb5', 0.9]} />
      <directionalLight position={[4, 6, 3]} intensity={1.3} />
      <directionalLight position={[-4, 2, -3]} intensity={0.45} />
      <gridHelper args={[24, 48, '#8fa0bb', '#cdd6e4']} position={[0, model.ground - 0.002, 0]} />
      <primitive object={model.group} onClick={(e) => { e.stopPropagation(); onSelect(partOf(e.object)?.id ?? null); }} />
      <OrbitControls makeDefault enableDamping dampingFactor={0.08} rotateSpeed={0.8} zoomSpeed={0.9} panSpeed={0.9} screenSpacePanning minDistance={0.3} maxDistance={80} />
      <Rig model={model} viewCmd={viewCmd} /><Highlight model={model} selectedId={selectedId} /><Spin model={model} enabled={spin} />
    </Canvas>
  );
}
