'use client'

import { useEffect, useMemo, useRef, useState } from 'react'
import { Canvas, useFrame } from '@react-three/fiber'
import * as THREE from 'three'
import { RoundedBoxGeometry } from 'three/examples/jsm/geometries/RoundedBoxGeometry.js'
import Sea, { Ripples } from '@/components/landing/Sea'
import { Agent, C, Parcel, Pier, reflect, Store } from '@/components/three/models'
import type { Wake } from '@/lib/wake'

/**
 * A bridge that grows while the server starts, plank by plank. The seconds move it forward and it slows down,
 * because nobody knows the end. It is finished only when the server answers. Then the agent brings its parcel across.
 */
const HALF = 4.4 // the same bridge as on the home page, so the water has its shadow in the right place
const PLANKS = 30
const FALL = 0.55
const FOV = 26
const { damp, clamp } = THREE.MathUtils

const deckY = (x: number) => 1.15 * (1 - (x / HALF) ** 2)
const angle = (x: number) => Math.atan2(-2.3 * x / HALF ** 2, 1)
const plankX = (i: number) => ((i + 0.5) / PLANKS * 2 - 1) * HALF
const part = (seconds: number) => 0.94 * (1 - Math.exp(-seconds / 32))
/** Falls, and springs back a little. */
const height = (t: number) => t < 0.6 ? 1 - (t / 0.6) ** 2 : Math.sin((t - 0.6) / 0.4 * Math.PI) * 0.08

interface Props { since: number; phase: Wake['phase']; still: boolean; onReady: () => void }
type Walk = React.RefObject<{ laid: number; x: number }>

function Planks({ since, phase, still, walkRef, ripples }: Omit<Props, 'onReady'> & { walkRef: Walk; ripples: Ripples }) {
  const planks = useRef<THREE.InstancedMesh>(null)
  const start = useRef<number[]>([])
  const shape = useMemo(() => new RoundedBoxGeometry(2 * HALF / PLANKS - 0.05, 0.1, 1.05, 2, 0.035), [])
  const o = useMemo(() => new THREE.Object3D(), [])
  useEffect(() => () => shape.dispose(), [shape])
  useFrame(({ clock }) => {
    const now = clock.elapsedTime
    const goal = still ? 18 : phase === 'waking' ? Math.floor(part((Date.now() - since) / 1000) * PLANKS) : phase === 'failed' ? 0 : PLANKS
    const starts = start.current
    // One after another, also when many are due at once.
    while (starts.length < goal && now - (starts.at(-1) ?? -9) > 0.045) starts.push(now)
    let laid = 0
    for (let i = 0; i < PLANKS; i++) {
      const x = plankX(i)
      const t = still ? (i < goal ? 1 : 0) : i < starts.length ? Math.min(1, (now - starts[i]) / FALL) : 0
      if (t >= 0.6) laid = i + 1
      // The next plank already waits above its place.
      const waits = !still && i === starts.length && phase === 'waking'
      const up = i < starts.length || still ? height(t) : 1
      o.position.set(x, deckY(x) + up * 1.25 + (waits ? Math.sin(now * 2.2) * 0.07 : 0), 0)
      o.rotation.set(0, 0, angle(x) + up * 0.3)
      o.scale.setScalar(t > 0 || waits ? 1 : 0.0001)
      o.updateMatrix()
      planks.current!.setMatrixAt(i, o.matrix)
    }
    if (laid > walkRef.current.laid && !still) ripples.add(plankX(laid - 1), 0, 0.5)
    walkRef.current.laid = laid
    planks.current!.instanceMatrix.needsUpdate = true
  }, -3)
  return <instancedMesh ref={planks} args={[shape, undefined, PLANKS]} castShadow receiveShadow frustumCulled={false}><meshStandardMaterial color="#E2F1EA" roughness={0.35} /></instancedMesh>
}

/** The ropes hang from the start. The planks come to lie on them. */
function Ropes() {
  const shapes = useMemo(() => [[-0.02, -0.4], [-0.02, 0.4]].map(([y, z]) => new THREE.TubeGeometry(
    new THREE.CatmullRomCurve3(Array.from({ length: 25 }, (_, i) => { const x = (i / 12 - 1) * HALF; return new THREE.Vector3(x, deckY(x) + y - 0.06, z) })), 60, 0.035, 8)), [])
  useEffect(() => () => shapes.forEach(shape => shape.dispose()), [shapes])
  return shapes.map(shape => <mesh key={shape.uuid} geometry={shape} castShadow><meshStandardMaterial color={C.soft} roughness={0.35} /></mesh>)
}

function Traveller({ walkRef, phase, still }: { walkRef: Walk; phase: Wake['phase']; still: boolean }) {
  const group = useRef<THREE.Group>(null)
  const HOME = -HALF - 0.95
  useFrame(({ clock }, delta) => {
    const time = still ? 0 : clock.elapsedTime
    const { laid } = walkRef.current
    const across = laid === PLANKS
    const goal = laid < 3 ? HOME : across ? HALF + 0.2 : plankX(laid - 1) - 0.55
    const before = walkRef.current.x
    const x = walkRef.current.x = still ? goal : damp(before, goal, across ? 4.2 : 2.4, Math.min(delta, 0.05))
    const pace = still ? 0 : clamp((x - before) / Math.max(delta, 0.001), 0, 4)
    group.current!.position.set(x, Math.max(0.07, Math.abs(x) < HALF ? deckY(x) : 0) + 0.62 + Math.sin(time * 1.6) * 0.05, 0)
    group.current!.rotation.z = -pace * 0.07
  }, -2)
  return (
    <group ref={group}>
      <group scale={0.62}><Agent /></group>
      <group position={[0, 0.6, 0]} scale={0.62} rotation={[0, 0.5, 0]}><Parcel /></group>
    </group>
  )
}

/** Shows the whole bridge in a wide window. In a narrow one it follows the agent. */
function Camera({ walkRef, still }: { walkRef: Walk; still: boolean }) {
  const at = useRef<number | null>(null)
  useFrame(({ camera, size, pointer, clock }, delta) => {
    const aspect = size.width / size.height
    const wide = aspect > 1.1
    const goal = wide ? 0 : clamp(walkRef.current.x + 0.7, -4.2, 4.2)
    const x = at.current = still || at.current === null ? goal : damp(at.current, goal, 3, Math.min(delta, 0.05))
    const distance = (wide ? 7.4 : 2.9) / (Math.tan(THREE.MathUtils.degToRad(FOV / 2)) * aspect)
    const turn = still ? 0 : pointer.x * 0.08 + Math.sin(clock.elapsedTime * 0.25) * 0.04
    const pitch = 0.16 + (still ? 0 : pointer.y * -0.02)
    camera.position.set(x + Math.sin(turn) * distance, 0.6 + Math.sin(pitch) * distance, Math.cos(turn) * distance)
    camera.lookAt(x, 0.6, 0)
    ;(camera as THREE.PerspectiveCamera).setViewOffset(size.width, size.height, 0, -size.height * 0.2, size.width, size.height)
  }, -1) // before the water, which fades by its distance from the camera
  return null
}

export default function WakeScene({ since, phase, still, onReady }: Props) {
  const [prepared, setPrepared] = useState(false)
  const ripples = useMemo(() => new Ripples(), [])
  const walkRef = useRef({ laid: 0, x: -HALF - 0.95 })
  return (
    <Canvas
      flat shadows="percentage" dpr={[1, 1.5]} gl={{ alpha: true, antialias: true }}
      frameloop={!prepared ? 'never' : still ? 'demand' : 'always'} camera={{ fov: FOV, near: 0.5, far: 120 }}
      onCreated={state => {
        reflect(state)
        // The materials are prepared in the background, so the page does not freeze.
        state.gl.compileAsync(state.scene, state.camera).finally(() => { state.clock.start(); setPrepared(true); onReady() })
      }}
    >
      <hemisphereLight args={['#FFFFFF', '#5FC4A6', 1.0]} />
      <directionalLight
        position={[-4, 9, 6]} intensity={1.65} castShadow shadow-mapSize={[1024, 1024]}
        shadow-camera-left={-8} shadow-camera-right={8} shadow-camera-top={6} shadow-camera-bottom={-4} shadow-bias={-0.0006} shadow-normalBias={0.03}
      />
      <directionalLight position={[6, 3, -5]} intensity={0.7} color={C.aqua} />
      <Sea ripples={ripples} still={still} deck={0} follow />
      <Ropes />
      <Planks since={since} phase={phase} still={still} walkRef={walkRef} ripples={ripples} />
      <group position={[-HALF - 0.95, 0, 0]}><Pier /></group>
      <group position={[HALF + 0.98, 0, 0]}>
        <Pier />
        <group position={[0.08, 0.07, -0.1]} rotation={[0, -0.32, 0]}><Store /></group>
      </group>
      <Traveller walkRef={walkRef} phase={phase} still={still} />
      <Camera walkRef={walkRef} still={still} />
    </Canvas>
  )
}
