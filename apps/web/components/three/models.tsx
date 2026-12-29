'use client'

import { useEffect, useMemo, useRef } from 'react'
import { useFrame, type RootState } from '@react-three/fiber'
import * as THREE from 'three'
import { RoomEnvironment } from 'three/examples/jsm/environments/RoomEnvironment.js'
import { RoundedBoxGeometry } from 'three/examples/jsm/geometries/RoundedBoxGeometry.js'

/** The objects of the bridge scene. art/ObjectStudio.tsx also makes the pictures in public/objects from them. */
export const C = {
  deep: '#0F7263', green: '#168F79', mint: '#2EAF91', soft: '#67D8B5', aqua: '#A5EBD3', pale: '#E3F5EE', white: '#FCFEFD', wait: '#D4940A',
}

/** Soft studio reflections for the glass, made here so that nothing is downloaded. */
export function reflect({ gl, scene }: RootState) {
  const maker = new THREE.PMREMGenerator(gl)
  const room = new RoomEnvironment()
  scene.environment = maker.fromScene(room, 0.04).texture
  scene.environmentIntensity = 0.5
  room.dispose()
  maker.dispose()
}

export function Pier() {
  return (
    <group>
      <mesh position={[0, -0.03, 0]} receiveShadow castShadow>
        <cylinderGeometry args={[1.22, 1.22, 0.2, 64]} />
        <meshStandardMaterial color={C.white} roughness={0.5} />
      </mesh>
      <mesh position={[0, -0.78, 0]} castShadow>
        <cylinderGeometry args={[0.92, 0.74, 1.3, 48]} />
        <meshPhysicalMaterial color={C.aqua} roughness={0.1} clearcoat={1} transparent opacity={0.72} />
      </mesh>
    </group>
  )
}

/** The agent: the rings of the logo around a sphere. */
export function Agent() {
  const rings = useRef<THREE.Group>(null)
  useFrame((_, delta) => { rings.current!.rotation.y += Math.min(delta, 0.1) * 0.35 })
  return (
    <group>
      <mesh castShadow>
        <sphereGeometry args={[0.4, 48, 32]} />
        <meshPhysicalMaterial color={C.green} emissive={C.mint} emissiveIntensity={0.25} roughness={0.15} clearcoat={1} />
      </mesh>
      <mesh>
        <sphereGeometry args={[0.64, 48, 32]} />
        <meshPhysicalMaterial color={C.soft} roughness={0.03} clearcoat={1} transparent opacity={0.3} depthWrite={false} />
      </mesh>
      <group ref={rings}>
        <mesh rotation={[1.25, 0, 0]}><torusGeometry args={[0.82, 0.03, 10, 64]} /><meshStandardMaterial color={C.soft} roughness={0.3} /></mesh>
        <mesh rotation={[1.75, 0.5, 0]}><torusGeometry args={[1.0, 0.018, 8, 64]} /><meshStandardMaterial color={C.aqua} roughness={0.3} /></mesh>
      </group>
    </group>
  )
}

export function Store() {
  const shapes = useMemo(() => ({ body: new RoundedBoxGeometry(1.35, 1, 1.1, 3, 0.06), flap: new RoundedBoxGeometry(0.262, 0.09, 0.62, 2, 0.04) }), [])
  useEffect(() => () => { shapes.body.dispose(); shapes.flap.dispose() }, [shapes])
  return (
    <group>
        <mesh geometry={shapes.body} position={[0, 0.5, 0]} castShadow receiveShadow><meshStandardMaterial color={C.white} roughness={0.5} /></mesh>
        <mesh position={[0.3, 0.36, 0.56]}><boxGeometry args={[0.36, 0.66, 0.03]} /><meshStandardMaterial color={C.deep} roughness={0.35} /></mesh>
        <mesh position={[-0.27, 0.45, 0.56]}><boxGeometry args={[0.56, 0.4, 0.03]} /><meshStandardMaterial color={C.aqua} roughness={0.15} /></mesh>
        {[0, 1, 2, 3, 4].map(i => (
          <mesh key={i} geometry={shapes.flap} position={[-0.56 + i * 0.28, 0.98, 0.72]} rotation={[0.45, 0, 0]} castShadow>
            <meshStandardMaterial color={i % 2 ? C.white : C.green} roughness={0.45} />
          </mesh>
        ))}
    </group>
  )
}

export function Parcel({ ribbon }: { ribbon?: THREE.Material }) {
  const shape = useMemo(() => new RoundedBoxGeometry(0.5, 0.42, 0.5, 3, 0.05), [])
  useEffect(() => () => shape.dispose(), [shape])
  return (
    <group>
      <mesh geometry={shape} castShadow><meshStandardMaterial color={C.white} roughness={0.5} /></mesh>
      <mesh material={ribbon}><boxGeometry args={[0.13, 0.43, 0.51]} />{!ribbon && <meshStandardMaterial color={C.green} roughness={0.4} />}</mesh>
      <mesh material={ribbon}><boxGeometry args={[0.51, 0.43, 0.13]} />{!ribbon && <meshStandardMaterial color={C.green} roughness={0.4} />}</mesh>
    </group>
  )
}

/** Outline of the jar: rounded at the bottom and at the shoulder. */
const JAR = [[0, -0.21], [0.19, -0.21], [0.225, -0.2], [0.24, -0.165], [0.24, 0.1], [0.225, 0.16], [0.19, 0.2], [0, 0.205]].map(([x, y]) => new THREE.Vector2(x, y))

export function Jar({ color = '#E9A93A' }: { color?: string }) {
  return (
    <group>
      <mesh castShadow><latheGeometry args={[JAR, 48]} /><meshPhysicalMaterial color={color} roughness={0.08} clearcoat={1} /></mesh>
      <mesh position={[0, 0.26, 0]}><cylinderGeometry args={[0.2, 0.2, 0.1, 48]} /><meshStandardMaterial color={C.deep} roughness={0.35} /></mesh>
    </group>
  )
}

export function Cup() {
  return (
    <group>
      <mesh castShadow><cylinderGeometry args={[0.25, 0.17, 0.38, 48]} /><meshPhysicalMaterial color={C.white} roughness={0.2} clearcoat={1} /></mesh>
      <mesh position={[0.25, 0, 0]}><torusGeometry args={[0.11, 0.03, 10, 24]} /><meshStandardMaterial color={C.white} roughness={0.3} /></mesh>
    </group>
  )
}

const outline = (draw: (shape: THREE.Shape) => void) => { const shape = new THREE.Shape(); draw(shape); return shape }
const SOLID = { depth: 0.22, bevelEnabled: true, bevelSize: 0.08, bevelThickness: 0.1, bevelSegments: 6, curveSegments: 20 }
const HEART = outline(s => { s.moveTo(0, -0.5); s.bezierCurveTo(-0.75, 0, -0.65, 0.55, -0.3, 0.55); s.bezierCurveTo(-0.1, 0.55, 0, 0.4, 0, 0.3); s.bezierCurveTo(0, 0.4, 0.1, 0.55, 0.3, 0.55); s.bezierCurveTo(0.65, 0.55, 0.75, 0, 0, -0.5) })
const STAR = outline(s => { for (let i = 0; i <= 10; i++) { const a = Math.PI / 2 + i * Math.PI / 5, r = i % 2 ? 0.3 : 0.62; s[i ? 'lineTo' : 'moveTo'](Math.cos(a) * r, Math.sin(a) * r) } })

export const Glass = ({ color }: { color: string }) => <meshPhysicalMaterial color={color} roughness={0.12} clearcoat={1} />
export const Heart = () => <mesh castShadow><extrudeGeometry args={[HEART, SOLID]} /><Glass color={C.mint} /></mesh>
export const Star = () => <mesh castShadow><extrudeGeometry args={[STAR, SOLID]} /><Glass color="#E9A93A" /></mesh>

/** A flat coin. */
export function Coin({ color = '#E9A93A' }: { color?: string }) {
  return (
    <group>
      <mesh castShadow receiveShadow><cylinderGeometry args={[0.32, 0.32, 0.09, 40]} /><Glass color={color} /></mesh>
      <mesh position={[0, 0.045, 0]} rotation={[Math.PI / 2, 0, 0]}><torusGeometry args={[0.23, 0.02, 8, 40]} /><meshStandardMaterial color={C.white} roughness={0.4} /></mesh>
    </group>
  )
}

export function Basket() {
  return (
    <group>
      <mesh castShadow><cylinderGeometry args={[0.62, 0.48, 0.55, 40, 1, true]} /><meshPhysicalMaterial color={C.aqua} roughness={0.1} clearcoat={1} transparent opacity={0.8} side={THREE.DoubleSide} /></mesh>
      <mesh position={[0, -0.27, 0]}><cylinderGeometry args={[0.48, 0.48, 0.05, 40]} /><Glass color={C.green} /></mesh>
      <mesh position={[0, 0.28, 0]} rotation={[Math.PI / 2, 0, 0]}><torusGeometry args={[0.62, 0.05, 12, 48]} /><Glass color={C.green} /></mesh>
      <mesh position={[0, 0.28, 0]}><torusGeometry args={[0.6, 0.045, 12, 48, Math.PI]} /><Glass color={C.deep} /></mesh>
    </group>
  )
}
