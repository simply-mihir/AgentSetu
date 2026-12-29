'use client'

import { Component, useEffect, useMemo, useRef, useState, type ReactNode } from 'react'
import { Canvas, useFrame, useThree } from '@react-three/fiber'
import { type MotionValue } from 'framer-motion'
import * as THREE from 'three'
import { RoundedBoxGeometry } from 'three/examples/jsm/geometries/RoundedBoxGeometry.js'
import { Agent, C, Cup, Jar, Pier, Store, reflect } from '@/components/three/models'
import { HALF, deckAngle, deckX, deckY } from './deck'
import { Orders, Sales, Splash } from './Orders'
import Sea, { Ripples } from './Sea'
import { CHECK, type Traffic } from './traffic'
import { useStill } from '@/lib/still'

/**
 * "Setu" means bridge. Orders leave the agent all the time. At the gate the rules let them pass,
 * keep them for a person, or drop them into the sea. The page's scroll moves the camera.
 *
 * `s` is the step of the page: 0 is the top, 4 the last step.
 */
const PLANKS = 31
const LINKS = 25
const { clamp, lerp, smoothstep, damp } = THREE.MathUtils

/** The chain of seals grows along the rail in the last step. */
const sealsAt = (s: number) => smoothstep(s, 3.2, 3.9)

/** How much of the bridge is built, `age` seconds after the start. */
const built = (age: number, t: number) => smoothstep(age * 1.1 - t * 1.1, 0, 0.75)
export const BUILD_TIME = 1.7

/** Camera, target, and how far right of the middle the target is on a wide window. */
type View = [camera: [number, number, number], target: [number, number, number], side: number]
const VIEWS: View[] = [
  [[-2.4, 3.8, 15.6], [0, 3.0, 0], 0.03],
  [[-8.4, 2.5, 8.6], [-4.9, 1.75, 0], 0.2],
  [[-2.6, 2.7, 8.4], [0.5, 1.75, 0], 0.22],
  [[1.6, 2.6, 8.2], [0.5, 1.9, 0.6], 0.25],
  [[5.6, 6.2, 13.6], [1.0, 1.5, 0], 0.12],
]

const curve = (y: number, z: number) => new THREE.CatmullRomCurve3(
  Array.from({ length: 25 }, (_, i) => new THREE.Vector3(deckX(i / 24), deckY(i / 24) + y, z)))

function Bridge({ stepRef, traffic, still }: { stepRef: React.RefObject<number>; traffic: Traffic; still: boolean }) {
  const rails = useRef<THREE.Group>(null)
  const trap = useRef(0)
  const planks = useRef<THREE.InstancedMesh>(null)
  const posts = useRef<THREE.InstancedMesh>(null)
  const links = useRef<THREE.InstancedMesh>(null)
  const shapes = useMemo(() => ({
    plank: new RoundedBoxGeometry(0.235, 0.12, 1.7, 2, 0.045),
    rails: [-0.8, 0.8].map(z => new THREE.TubeGeometry(curve(0.42, z), 48, 0.035, 8)),
    // The arch under the deck starts lower and meets it in the middle.
    arches: [-0.55, 0.55].map(z => new THREE.TubeGeometry(new THREE.CatmullRomCurve3(
      Array.from({ length: 25 }, (_, i) => new THREE.Vector3(deckX(i / 24) * 1.09, deckY(i / 24) - 0.16 - 1.15 * (i / 12 - 1) ** 2, z))), 48, 0.075, 10)),
  }), [])
  useEffect(() => () => [shapes.plank, ...shapes.rails, ...shapes.arches].forEach(shape => shape.dispose()), [shapes])

  const tools = useMemo(() => ({ o: new THREE.Object3D(), a: new THREE.Color('#E2F1EA'), b: new THREE.Color(C.mint), c: new THREE.Color() }), [])

  useFrame(({ clock }, delta) => {
    const { o, a, b, c } = tools
    const age = still ? 9 : clock.elapsedTime
    const active = traffic.orders.filter(order => order.phase === 'come' || order.phase === 'check' || order.phase === 'go')
    const falling = traffic.orders.some(order => order.phase === 'fall' && order.age < 0.9)
    trap.current = damp(trap.current, falling ? 1 : 0, falling ? 22 : 7, Math.min(delta, 0.1))
    for (let i = 0; i < PLANKS; i++) {
      const t = i / (PLANKS - 1)
      const ready = built(age, t)
      // A plank sinks and lights up under an order.
      const load = active.reduce((most, order) => Math.max(most, Math.exp(-(((t - order.t) / 0.032) ** 2))), 0)
      const open = Math.abs(t - CHECK) < 0.055 ? trap.current : 0
      o.position.set(deckX(t) + open * Math.sign(t - CHECK) * 0.16, deckY(t) - load * 0.07 - (1 - ready) * 3.4 - open * 0.34, 0)
      o.rotation.set((1 - ready) * 1.6, 0, deckAngle(t) - open * Math.sign(t - CHECK || 1) * 1.35)
      o.scale.setScalar(Math.max(ready, 0.001))
      o.updateMatrix()
      planks.current!.setMatrixAt(i, o.matrix)
      planks.current!.setColorAt(i, c.copy(a).lerp(b, load))
    }
    planks.current!.instanceMatrix.needsUpdate = planks.current!.instanceColor!.needsUpdate = true
    for (let i = 0; i < 22; i++) {
      const t = 0.03 + (Math.floor(i / 2) / 10) * 0.94
      const ready = built(age - 0.25, t)
      o.position.set(deckX(t), deckY(t) + 0.21 * ready, i % 2 ? 0.8 : -0.8)
      o.rotation.set(0, 0, 0)
      o.scale.set(1, Math.max(ready, 0.001), 1)
      o.updateMatrix()
      posts.current!.setMatrixAt(i, o.matrix)
    }
    posts.current!.instanceMatrix.needsUpdate = true
    // Tubes are drawn from the agent to the store.
    rails.current!.children.forEach((rail, i) => {
      const geometry = (rail as THREE.Mesh).geometry
      geometry.setDrawRange(0, Math.floor(geometry.index!.count / 6 * clamp(age * 0.75 - (i < 2 ? 0.3 : 0), 0, 1)) * 6)
    })

    const done = sealsAt(stepRef.current)
    for (let i = 0; i < LINKS; i++) {
      const t = 0.03 + (i / (LINKS - 1)) * 0.94
      const shown = clamp((done * 1.25 - t) * 5, 0, 1)
      o.position.set(deckX(t), deckY(t) + 0.42 + (1 - shown) * 0.7, 0.8)
      o.rotation.set(i % 2 ? Math.PI / 2 : 0, 0, deckAngle(t))
      o.scale.set(shown * 1.35, shown, shown)
      o.updateMatrix()
      links.current!.setMatrixAt(i, o.matrix)
    }
    links.current!.instanceMatrix.needsUpdate = true
    links.current!.visible = done > 0
  })

  return (
    <group>
      <instancedMesh ref={planks} args={[shapes.plank, undefined, PLANKS]} castShadow receiveShadow frustumCulled={false}>
        <meshStandardMaterial roughness={0.35} />
      </instancedMesh>
      <instancedMesh ref={posts} args={[undefined, undefined, 22]} castShadow frustumCulled={false}>
        <cylinderGeometry args={[0.028, 0.028, 0.42, 8]} />
        <meshStandardMaterial color={C.white} roughness={0.4} />
      </instancedMesh>
      <instancedMesh ref={links} args={[undefined, undefined, LINKS]} castShadow frustumCulled={false}>
        <torusGeometry args={[0.17, 0.045, 10, 24]} />
        <meshStandardMaterial color={C.deep} roughness={0.25} metalness={0.35} />
      </instancedMesh>
      <group ref={rails}>
        {shapes.rails.map(shape => (
          <mesh key={shape.uuid} geometry={shape} castShadow><meshStandardMaterial color={C.white} roughness={0.4} /></mesh>
        ))}
        {shapes.arches.map(shape => (
          <mesh key={shape.uuid} geometry={shape}><meshPhysicalMaterial color={C.soft} roughness={0.15} clearcoat={1} /></mesh>
        ))}
      </group>
    </group>
  )
}

/** Products that the agent compares. They circle it, closer in the step about searching. */
function Offers({ stepRef, still }: { stepRef: React.RefObject<number>; still: boolean }) {
  const group = useRef<THREE.Group>(null)
  useFrame(({ clock }) => {
    const time = still ? 0 : clock.elapsedTime
    const shown = still ? 1 : smoothstep(time, 1.2, 2.2)
    const focus = 1 - Math.min(1, Math.abs(stepRef.current - 1))
    group.current!.children.forEach((offer, i) => {
      const angle = time * 0.55 + i * (Math.PI * 2 / 3)
      const radius = (1.75 + focus * 0.15) * shown
      offer.position.set(-HALF - 0.95 + Math.cos(angle) * radius, 1.15 + focus * 0.35 + Math.sin(time * 1.3 + i * 2) * 0.22, Math.sin(angle) * radius)
      offer.rotation.y = time * 0.8 + i
      offer.scale.setScalar(Math.max(shown, 0.001) * (0.95 + focus * 0.35))
    })
  })
  return (
    <group ref={group}>
      <group><Jar /></group>
      <group><Cup /></group>
      <mesh castShadow><octahedronGeometry args={[0.3]} /><meshPhysicalMaterial color={C.soft} roughness={0.08} clearcoat={1} flatShading /></mesh>
    </group>
  )
}

/** The agent grows for a moment when it sends an order. */
function Sender({ sent }: { sent: React.RefObject<number> }) {
  const group = useRef<THREE.Group>(null)
  useFrame(({ clock }) => {
    const age = clock.elapsedTime - sent.current
    group.current!.scale.setScalar(1.15 + (age < 0.8 ? Math.sin(age * 12) * Math.exp(-age * 5) * 0.22 : 0))
    group.current!.position.y = 1.12 + Math.sin(clock.elapsedTime * 1.1) * 0.05
  })
  return <group ref={group} position={[0, 1.12, 0]} scale={1.15}><Agent /></group>
}

/** Where the rules decide: bars that rise for an allowed order, and a lamp with its verdict. */
function Gate({ traffic, still }: { traffic: Traffic; still: boolean }) {
  const gate = useRef<THREE.Group>(null)
  const bars = useRef<THREE.Group>(null)
  const lamp = useRef<THREE.MeshStandardMaterial>(null)
  const lift = useRef(0)
  const colors = useMemo(() => ({ pay: new THREE.Color('#3BE0B0'), wait: new THREE.Color('#F2A51E'), refuse: new THREE.Color('#E5505F'), none: new THREE.Color(C.aqua) }), [])
  useFrame(({ clock }, delta) => {
    const dt = Math.min(delta, 0.1)
    const passing = traffic.orders.find(o => (o.phase === 'go' && o.t < 0.6) || (o.phase === 'land' && o.age > 0.25))
    const judged = passing ?? traffic.orders.find(o => o.verdict && (o.phase === 'check' || o.phase === 'lift' || (o.phase === 'fall' && o.age < 1)))
    lift.current = damp(lift.current, passing ? 1 : 0, 11, dt)
    bars.current!.position.y = lift.current * 1.02
    bars.current!.scale.y = 1 - lift.current * 0.55
    lamp.current!.color.lerp(colors[judged ? passing ? 'pay' : judged.verdict! : 'none'], still ? 1 : Math.min(1, dt * 12))
    lamp.current!.emissive.copy(lamp.current!.color)
    const ready = still ? 1 : built(clock.elapsedTime - 0.5, 0.5)
    gate.current!.scale.setScalar(Math.max(0.001, ready * (1 + Math.sin(ready * Math.PI) * 0.12)))
  })
  return (
    <group ref={gate} position={[0, deckY(0.5) + 0.05, 0]} rotation={[0, Math.PI / 2, 0]}>
      {[-0.98, 0.98].map(x => (
        <mesh key={x} position={[x, 0.42, 0]} castShadow>
          <cylinderGeometry args={[0.12, 0.12, 1.24, 24]} />
          <meshPhysicalMaterial color={C.deep} roughness={0.15} clearcoat={1} />
        </mesh>
      ))}
      <mesh position={[0, 1.04, 0]} castShadow>
        <torusGeometry args={[0.98, 0.12, 16, 48, Math.PI]} />
        <meshPhysicalMaterial color={C.deep} roughness={0.15} clearcoat={1} />
      </mesh>
      <mesh position={[0, 2.2, 0]}>
        <sphereGeometry args={[0.19, 24, 16]} />
        <meshStandardMaterial ref={lamp} emissiveIntensity={0.6} roughness={0.3} />
      </mesh>
      <group ref={bars}>
        {[-0.6, -0.3, 0, 0.3, 0.6].map(x => (
          <mesh key={x} position={[x, 0.62, 0]} castShadow>
            <cylinderGeometry args={[0.045, 0.045, 1.2, 12]} />
            <meshStandardMaterial color={C.soft} roughness={0.35} />
          </mesh>
        ))}
        <mesh position={[0, 0.62, 0]} rotation={[0, 0, Math.PI / 2]} castShadow>
          <cylinderGeometry args={[0.045, 0.045, 1.5, 12]} />
          <meshStandardMaterial color={C.soft} roughness={0.35} />
        </mesh>
      </group>
    </group>
  )
}

/** Lets the traffic run, and turns its events into rings, drops and coins. */
function Clockwork({ traffic, ripples, hit, sold, sent, still }: {
  traffic: Traffic; ripples: Ripples; still: boolean
  hit: React.RefObject<number>; sold: React.RefObject<number>; sent: React.RefObject<number>
}) {
  const { clock } = useThree()
  useEffect(() => {
    if (still) { traffic.pose(); return }
    return traffic.listen({ onEvent: kind => {
      if (kind === 'splash') { hit.current = clock.elapsedTime; ripples.add(deckX(CHECK), 0, 2.2) }
      if (kind === 'sold') sold.current = clock.elapsedTime
      if (kind === 'sent') sent.current = clock.elapsedTime
    } })
  }, [traffic, ripples, hit, sold, sent, still, clock])
  useFrame((_, delta) => {
    if (still || clock.elapsedTime <= BUILD_TIME) return
    // Slow graphics draw few frames. Small steps keep the orders at their normal speed all the same.
    for (let left = Math.min(delta, 1); left > 0; left -= 0.1) traffic.step(Math.min(left, 0.1))
  }, -2)
  return null
}

/** Turns the scroll position into `s` and moves the camera between the five views. */
function Director({ stepRef, progress, still }: { stepRef: React.RefObject<number>; progress: MotionValue<number>; still: boolean }) {
  const look = useRef(new THREE.Vector3())
  const started = useRef(false)
  const shift = useRef(-1)
  const invalidate = useThree(state => state.invalidate)
  useEffect(() => progress.on('change', () => invalidate()), [progress, invalidate])

  useFrame(({ camera, size, pointer, clock }, delta) => {
    const goal = clamp(progress.get() * 4, 0, 4)
    const jump = still || !started.current
    const dt = Math.min(delta, 0.1)
    // Without motion, the picture changes from step to step.
    stepRef.current = still ? Math.round(goal) : jump ? goal : damp(stepRef.current, goal, 5, dt)
    started.current = true

    const from = Math.min(Math.floor(stepRef.current), 3)
    const mix = smoothstep(stepRef.current - from, 0, 1)
    const [[cx, cy, cz], [tx, ty, tz]] = [0, 1].map(i => (VIEWS[from][i] as number[]).map((value, j) => lerp(value, (VIEWS[from + 1][i] as number[])[j], mix)))
    const wide = size.width >= 1024
    const side = wide ? lerp(VIEWS[from][2], VIEWS[from + 1][2], mix) : 0
    const down = wide ? 0 : 0.16 // On a phone the text is above the scene.
    const key = side + size.width * 10 + size.height * 0.001
    if (Math.abs(shift.current - key) > 0.0005) {
      shift.current = key
      ;(camera as THREE.PerspectiveCamera).setViewOffset(size.width, size.height, -side * size.width, -down * size.height, size.width, size.height)
    }

    const time = still ? 0 : clock.elapsedTime
    const top = 1 - Math.min(1, stepRef.current)
    // A narrow window shows a part of the bridge, so at the top the camera walks along it.
    // At the gate it looks a little to the left, where orders wait.
    const walk = wide ? 0 : -Math.cos(time * 0.16) * 3.2 * top - 1.15 * smoothstep(stepRef.current, 1, 2)
    const aspect = size.width / size.height
    const far = wide ? clamp(1.62 / aspect, 0.92, 1.5) : lerp(1.15, 0.92, top)
    // The camera arrives from the side while the bridge is built.
    const arrive = still ? 0 : (1 - smoothstep(time, 0, 2.6)) * top
    const sway = still ? 0 : 0.55
    const place = (axis: 'x' | 'y' | 'z', value: number) => { camera.position[axis] = jump ? value : damp(camera.position[axis], value, 5, dt) }
    place('x', tx + walk + (cx - tx) * far + pointer.x * sway - arrive * 7 + Math.sin(time * 0.23) * 0.35 * (still ? 0 : 1))
    place('y', ty + (cy - ty) * far + pointer.y * sway * 0.35 + arrive * 2.5)
    place('z', tz + (cz - tz) * far - arrive * 4)
    if (jump) look.current.set(tx + walk, ty, tz)
    else look.current.set(damp(look.current.x, tx + walk, 5, dt), damp(look.current.y, ty, 5, dt), damp(look.current.z, tz, 5, dt))
    camera.lookAt(look.current)
  }, -1)
  return null
}

/** Without 3D graphics the picture behind the scene stays, and the page works as before. */
class Quiet extends Component<{ children: ReactNode }, { failed: boolean }> {
  state = { failed: false }
  static getDerivedStateFromError() { return { failed: true } }
  render() { return this.state.failed ? null : this.props.children }
}

interface Props {
  progress: MotionValue<number>
  active: boolean
  traffic: Traffic
  onReady: () => void
}

export default function BridgeScene({ progress, active, traffic, onReady }: Props) {
  const still = useStill()
  const stepRef = useRef(0)
  const [prepared, setPrepared] = useState(false)
  const ripples = useMemo(() => new Ripples(), [])
  const hit = useRef(-9)
  const sold = useRef(-9)
  const sent = useRef(-9)
  return (
    <Quiet>
      <Canvas
        flat shadows="percentage" dpr={[1, 1.5]} gl={{ alpha: true, antialias: true }}
        frameloop={!prepared ? 'never' : active && !still ? 'always' : 'demand'}
        camera={{ fov: 32, near: 0.5, far: 90, position: VIEWS[0][0] }}
        onCreated={state => {
          reflect(state)
          // The materials are prepared in the background, so the page does not freeze.
          state.gl.compileAsync(state.scene, state.camera).finally(() => { state.clock.start(); setPrepared(true); onReady() })
        }}
      >
        <Clockwork traffic={traffic} ripples={ripples} hit={hit} sold={sold} sent={sent} still={still} />
        <Director stepRef={stepRef} progress={progress} still={still} />
        <hemisphereLight args={['#FFFFFF', '#5FC4A6', 1.0]} />
        <directionalLight
          position={[-4, 9, 6]} intensity={1.65} castShadow
          shadow-mapSize={[1024, 1024]} shadow-camera-left={-8} shadow-camera-right={8} shadow-camera-top={6} shadow-camera-bottom={-4} shadow-bias={-0.0006} shadow-normalBias={0.03}
        />
        <directionalLight position={[6, 3, -5]} intensity={0.7} color={C.aqua} />
        <Sea ripples={ripples} still={still} />
        <group position={[-HALF - 0.95, 0, 0]}><Pier /><Sender sent={sent} /></group>
        <Offers stepRef={stepRef} still={still} />
        <Bridge stepRef={stepRef} traffic={traffic} still={still} />
        <Gate traffic={traffic} still={still} />
        <group position={[HALF + 0.98, 0, 0]}>
          <Pier />
          <group position={[0.08, 0.07, -0.1]} rotation={[0, -0.32, 0]}><Sales sold={sold}><Store /></Sales></group>
        </group>
        <Orders traffic={traffic} stepRef={stepRef} still={still} />
        <Splash hit={hit} />
      </Canvas>
    </Quiet>
  )
}
