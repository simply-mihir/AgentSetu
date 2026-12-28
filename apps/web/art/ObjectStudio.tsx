'use client'

import { useLayoutEffect, useRef, type ReactNode } from 'react'
import { Canvas, useThree } from '@react-three/fiber'
import * as THREE from 'three'
import { Agent, C, Cup, Jar, Parcel, Store, reflect } from '@/components/three/models'

/**
 * Makes the pictures in public/objects. It is not part of the site: to change a picture, render
 * <ObjectStudio name="gate" /> on a temporary page, save the canvas with toDataURL() and crop it.
 */
const glass = (color: string, opacity = 1) => <meshPhysicalMaterial color={color} roughness={0.12} clearcoat={1} transparent={opacity < 1} opacity={opacity} />
const outline = (draw: (shape: THREE.Shape) => void) => { const shape = new THREE.Shape(); draw(shape); return shape }
const solid = { depth: 0.22, bevelEnabled: true, bevelSize: 0.08, bevelThickness: 0.1, bevelSegments: 10, curveSegments: 32 }
const heart = outline(s => { s.moveTo(0, -0.5); s.bezierCurveTo(-0.75, 0, -0.65, 0.55, -0.3, 0.55); s.bezierCurveTo(-0.1, 0.55, 0, 0.4, 0, 0.3); s.bezierCurveTo(0, 0.4, 0.1, 0.55, 0.3, 0.55); s.bezierCurveTo(0.65, 0.55, 0.75, 0, 0, -0.5) })
const star = outline(s => { for (let i = 0; i <= 10; i++) { const a = Math.PI / 2 + i * Math.PI / 5, r = i % 2 ? 0.3 : 0.62; s[i ? 'lineTo' : 'moveTo'](Math.cos(a) * r, Math.sin(a) * r) } })

const OBJECTS: Record<string, ReactNode> = {
  agent: <group rotation={[0.1, 0.5, 0]}><Agent /></group>,
  parcel: <Parcel />,
  store: <Store />,
  gate: (
    <group>
      {[-0.7, 0.7].map(x => <mesh key={x} position={[x, 0, 0]} castShadow><cylinderGeometry args={[0.11, 0.11, 1.1, 32]} />{glass(C.deep)}</mesh>)}
      <mesh position={[0, 0.55, 0]} castShadow><torusGeometry args={[0.7, 0.11, 24, 64, Math.PI]} />{glass(C.deep)}</mesh>
      {[-0.42, -0.14, 0.14, 0.42].map(x => <mesh key={x} position={[x, 0.32, 0]} castShadow><cylinderGeometry args={[0.045, 0.045, 0.85, 20]} />{glass(C.soft)}</mesh>)}
      <mesh position={[0, 0.3, 0]} rotation={[0, 0, Math.PI / 2]}><cylinderGeometry args={[0.045, 0.045, 1.25, 20]} />{glass(C.soft)}</mesh>
      <mesh position={[0, 1.4, 0]}><sphereGeometry args={[0.14, 32, 24]} />{glass(C.mint)}</mesh>
      <mesh position={[0, -0.6, 0]} receiveShadow><cylinderGeometry args={[1.05, 1.05, 0.14, 64]} />{glass(C.aqua, 0.85)}</mesh>
    </group>
  ),
  chain: (
    <group rotation={[0, 0, 0.5]}>
      {[-1, 0, 1].map(i => (
        <mesh key={i} position={[i * 0.62, 0, 0]} rotation={[i ? 0.35 : Math.PI / 2 + 0.35, 0, 0]} scale={[1.35, 1, 1]} castShadow>
          <torusGeometry args={[0.34, 0.1, 24, 64]} />{glass(i ? C.green : C.soft)}
        </mesh>
      ))}
    </group>
  ),
  coins: (
    <group>
      {[[0, 0, 0], [0.04, 0.15, 0.02], [-0.03, 0.3, 0], [0.02, 0.45, -0.02]].map((p, i) => (
        <mesh key={i} position={p as [number, number, number]} castShadow receiveShadow><cylinderGeometry args={[0.46, 0.46, 0.12, 64]} />{glass(i % 2 ? C.aqua : C.green)}</mesh>
      ))}
      <group position={[0.62, 0.34, 0.42]} rotation={[Math.PI / 2 - 0.12, 0, -0.25]}>
        <mesh castShadow><cylinderGeometry args={[0.44, 0.44, 0.12, 64]} />{glass('#E9A93A')}</mesh>
        <mesh position={[0, 0.06, 0]} rotation={[Math.PI / 2, 0, 0]}><torusGeometry args={[0.33, 0.025, 12, 64]} />{glass('#F6CE7E')}</mesh>
      </group>
    </group>
  ),
  shelf: (
    <group>
      <mesh position={[0, -0.3, 0]} receiveShadow><cylinderGeometry args={[0.95, 0.95, 0.12, 64]} />{glass(C.aqua, 0.85)}</mesh>
      <group position={[-0.42, 0, 0.1]} scale={1.15}><Jar /></group>
      <group position={[0.35, -0.05, 0.4]} rotation={[0, 0.5, 0]}><Cup /></group>
      <group position={[0.22, 0, -0.35]} rotation={[0, 0.4, 0]} scale={1.1}><Parcel /></group>
    </group>
  ),
  jar: <Jar />,
  bowl: (
    <group>
      <mesh rotation={[Math.PI, 0, 0]} castShadow><sphereGeometry args={[0.5, 48, 24, 0, Math.PI * 2, 0, Math.PI / 2]} /><meshPhysicalMaterial color={C.green} roughness={0.12} clearcoat={1} side={THREE.DoubleSide} /></mesh>
      <mesh position={[0, -0.03, 0]} castShadow><coneGeometry args={[0.45, 0.36, 48]} /><meshStandardMaterial color="#E9A93A" roughness={0.85} /></mesh>
      <mesh position={[0, -0.5, 0]}><cylinderGeometry args={[0.2, 0.24, 0.1, 48]} />{glass(C.deep)}</mesh>
    </group>
  ),
  cable: (
    <group rotation={[0, 0, 0.6]}>
      <mesh position={[0, 0.42, 0]} scale={[1, 1, 0.4]} castShadow><capsuleGeometry args={[0.13, 0.12, 12, 32]} /><meshStandardMaterial color="#C9D6D1" metalness={0.7} roughness={0.25} /></mesh>
      <mesh position={[0, 0.1, 0]} scale={[1, 1, 0.55]} castShadow><capsuleGeometry args={[0.21, 0.26, 12, 32]} />{glass(C.green)}</mesh>
      <mesh castShadow><tubeGeometry args={[new THREE.CatmullRomCurve3([[0, -0.2, 0], [0, -0.45, 0], [0.3, -0.62, 0], [0.62, -0.35, 0], [0.5, 0.05, 0]].map(p => new THREE.Vector3(...p as [number, number, number]))), 64, 0.06, 16]} />{glass(C.soft)}</mesh>
    </group>
  ),
  basket: (
    <group>
      <mesh castShadow><cylinderGeometry args={[0.62, 0.48, 0.55, 48, 1, true]} /><meshPhysicalMaterial color={C.aqua} roughness={0.1} clearcoat={1} transparent opacity={0.8} side={THREE.DoubleSide} /></mesh>
      <mesh position={[0, -0.27, 0]}><cylinderGeometry args={[0.48, 0.48, 0.05, 48]} />{glass(C.green)}</mesh>
      <mesh position={[0, 0.28, 0]} rotation={[Math.PI / 2, 0, 0]}><torusGeometry args={[0.62, 0.05, 16, 64]} />{glass(C.green)}</mesh>
      <mesh position={[0, 0.28, 0]}><torusGeometry args={[0.6, 0.045, 16, 64, Math.PI]} />{glass(C.deep)}</mesh>
      <group position={[-0.2, 0.16, 0.12]}><Jar /></group>
      <group position={[0.22, 0.14, -0.05]} rotation={[0, 0.5, 0.15]} scale={0.8}><Parcel /></group>
    </group>
  ),
  heart: <mesh castShadow><extrudeGeometry args={[heart, solid]} />{glass(C.mint)}</mesh>,
  star: <mesh castShadow><extrudeGeometry args={[star, solid]} />{glass('#E9A93A')}</mesh>,
}

function Fit({ children }: { children: ReactNode }) {
  const group = useRef<THREE.Group>(null)
  const camera = useThree(state => state.camera)
  useLayoutEffect(() => {
    const { center, radius } = new THREE.Box3().setFromObject(group.current!).getBoundingSphere(new THREE.Sphere())
    camera.position.copy(center).add(new THREE.Vector3(0.62, 0.5, 1).normalize().multiplyScalar(radius * 4.6))
    camera.lookAt(center)
  }, [camera])
  return <group ref={group}>{children}</group>
}

export default function ObjectStudio({ name }: { name: string }) {
  return (
    <Canvas flat shadows="percentage" dpr={1} gl={{ alpha: true, preserveDrawingBuffer: true }} camera={{ fov: 28 }} style={{ width: 900, height: 900 }} onCreated={reflect}>
      <hemisphereLight args={['#FFFFFF', '#CDEEE3', 1.25]} />
      <directionalLight position={[-3, 6, 5]} intensity={1.75} castShadow shadow-mapSize={[2048, 2048]} shadow-camera-left={-2} shadow-camera-right={2} shadow-camera-top={2} shadow-camera-bottom={-2} shadow-normalBias={0.02} />
      <directionalLight position={[6, 3, -5]} intensity={0.7} color={C.aqua} />
      <Fit>{OBJECTS[name]}</Fit>
    </Canvas>
  )
}
