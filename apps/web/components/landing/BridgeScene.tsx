'use client'

import { Component, useEffect, useMemo, useRef, useState, type ReactNode } from 'react'
import { Canvas, useFrame, useThree } from '@react-three/fiber'
import { useReducedMotion, type MotionValue } from 'framer-motion'
import * as THREE from 'three'
import { RoundedBoxGeometry } from 'three/examples/jsm/geometries/RoundedBoxGeometry.js'
import { Agent, C, Cup, Jar, Parcel, Pier, Store, reflect } from '@/components/three/models'

/**
 * "Setu" means bridge. An order leaves the agent, waits at the gate where the rules
 * check it, crosses to the store, and leaves a sealed trail. The page's scroll moves it.
 *
 * Time in this scene is `s`, the step of the story: 0 is the top of the page, 4 the last step.
 */
const HALF = 4.4
const PLANKS = 31
const LINKS = 25
const { clamp, lerp, smoothstep, damp } = THREE.MathUtils

/** A point on the deck, from 0 (agent) to 1 (store), and its slope. */
const deckX = (t: number) => lerp(-HALF, HALF, t)
const deckY = (t: number) => 1.15 * (1 - (2 * t - 1) ** 2)
const deckAngle = (t: number) => Math.atan2(-4.6 * (2 * t - 1), 2 * HALF)

/** Value at `s` between [step, value] pairs. */
function at(s: number, keys: [number, number][]) {
  for (let i = 1; i < keys.length; i++) {
    if (s <= keys[i][0]) return lerp(keys[i - 1][1], keys[i][1], smoothstep(s, keys[i - 1][0], keys[i][0]))
  }
  return keys[keys.length - 1][1]
}
const orderAt = (s: number) => at(s, [[0, 0.04], [0.35, 0.04], [1, 0.26], [1.7, 0.41], [2.3, 0.41], [3, 0.8], [3.4, 0.93]])
const gateAt = (s: number) => at(s, [[2, 0], [2.4, 1]])
const permitAt = (s: number) => at(s, [[2.15, 0], [2.5, 1]])
const sealsAt = (s: number) => at(s, [[3.15, 0], [3.9, 1]])

type View = [camera: [number, number, number], target: [number, number, number]]
const VIEWS: View[] = [
  [[-9.4, 5.2, 10.4], [-1.0, 0.35, 0]],
  [[-7.6, 3.1, 7.4], [-4.2, 1.35, 0]],
  [[-4.6, 3.0, 5.6], [-0.3, 1.5, 0]],
  [[7.2, 3.2, 7.4], [3.0, 0.8, 0]],
  [[5.2, 7.4, 11.4], [0.1, 0.2, 0]],
]

const curve = (y: number, z: number) => new THREE.CatmullRomCurve3(
  Array.from({ length: 25 }, (_, i) => new THREE.Vector3(deckX(i / 24), deckY(i / 24) + y, z)))

function Bridge({ stepRef }: { stepRef: React.RefObject<number> }) {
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

  const tools = useMemo(() => ({ o: new THREE.Object3D(), a: new THREE.Color(C.aqua), b: new THREE.Color(C.green), c: new THREE.Color() }), [])
  useEffect(() => {
    const { o } = tools
    o.scale.setScalar(1)
    for (let i = 0; i < PLANKS; i++) {
      const t = i / (PLANKS - 1)
      o.position.set(deckX(t), deckY(t), 0)
      o.rotation.set(0, 0, deckAngle(t))
      o.updateMatrix()
      planks.current!.setMatrixAt(i, o.matrix)
      planks.current!.setColorAt(i, tools.a)
    }
    for (let i = 0; i < 22; i++) {
      const t = 0.03 + (Math.floor(i / 2) / 10) * 0.94
      o.position.set(deckX(t), deckY(t) + 0.21, i % 2 ? 0.8 : -0.8)
      o.rotation.set(0, 0, 0)
      o.updateMatrix()
      posts.current!.setMatrixAt(i, o.matrix)
    }
    planks.current!.instanceMatrix.needsUpdate = posts.current!.instanceMatrix.needsUpdate = true
  }, [tools])

  useFrame(() => {
    const { o, a, b, c } = tools
    const order = orderAt(stepRef.current)
    const done = sealsAt(stepRef.current)
    for (let i = 0; i < PLANKS; i++) {
      const t = i / (PLANKS - 1)
      const passed = stepRef.current < 0.35 ? 0 : clamp((order - t) * 14 + 0.5, 0, 1)
      planks.current!.setColorAt(i, c.copy(a).lerp(b, Math.max(passed, clamp((done * 1.3 - t) * 6, 0, 1))))
    }
    planks.current!.instanceColor!.needsUpdate = true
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
        <meshPhysicalMaterial roughness={0.12} clearcoat={1} clearcoatRoughness={0.08} transparent opacity={0.86} />
      </instancedMesh>
      <instancedMesh ref={posts} args={[undefined, undefined, 22]} castShadow frustumCulled={false}>
        <cylinderGeometry args={[0.028, 0.028, 0.42, 8]} />
        <meshStandardMaterial color={C.white} roughness={0.4} />
      </instancedMesh>
      <instancedMesh ref={links} args={[undefined, undefined, LINKS]} castShadow frustumCulled={false}>
        <torusGeometry args={[0.17, 0.045, 10, 24]} />
        <meshStandardMaterial color={C.deep} roughness={0.25} metalness={0.35} />
      </instancedMesh>
      {shapes.rails.map(shape => (
        <mesh key={shape.uuid} geometry={shape} castShadow><meshStandardMaterial color={C.white} roughness={0.4} /></mesh>
      ))}
      {shapes.arches.map(shape => (
        <mesh key={shape.uuid} geometry={shape} castShadow><meshPhysicalMaterial color={C.mint} roughness={0.15} clearcoat={1} /></mesh>
      ))}
    </group>
  )
}

/** What the agent found: it compares three products and one of them becomes the order. */
function Offers({ stepRef, still }: { stepRef: React.RefObject<number>; still: boolean }) {
  const group = useRef<THREE.Group>(null)
  useFrame(({ clock }) => {
    const shown = at(stepRef.current, [[0.3, 0], [0.8, 1], [1.35, 1], [1.75, 0]])
    group.current!.visible = shown > 0.01
    group.current!.children.forEach((offer, i) => {
      const angle = i * 0.95 + 0.62
      const time = still ? 0 : clock.elapsedTime
      offer.position.set(-HALF - 0.95 + Math.cos(angle) * 2.0 * shown, 1.0 + Math.sin(angle) * 1.55 * shown + Math.sin(time * 1.4 + i * 2) * 0.05, 0.5)
      offer.rotation.y = time * 0.5 + i
      offer.scale.setScalar(Math.max(shown, 0.001) * (i === 0 ? 1.15 : 0.9))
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

/** Still water with rings spreading from the piers. */
function Water({ still }: { still: boolean }) {
  const rings = useRef<THREE.Group>(null)
  useFrame(({ clock }) => {
    rings.current!.children.forEach((ring, i) => {
      const age = ((still ? 2.5 : clock.elapsedTime * 0.12) + (i % 3) / 3) % 1
      ring.scale.setScalar(0.9 + age * 2.1)
      ;((ring as THREE.Mesh).material as THREE.MeshBasicMaterial).opacity = Math.sin(age * Math.PI) * 0.4
    })
  })
  return (
    <group position={[0, -1.44, 0]} rotation={[-Math.PI / 2, 0, 0]}>
      <mesh receiveShadow><planeGeometry args={[40, 40]} /><shadowMaterial color={C.deep} transparent opacity={0.16} /></mesh>
      <group ref={rings}>
        {[-1, -1, -1, 1, 1, 1].map((side, i) => (
          <mesh key={i} position={[side * (HALF + 0.95), 0, 0.01]}>
            <ringGeometry args={[0.985, 1, 96]} /><meshBasicMaterial color={C.mint} transparent opacity={0} depthWrite={false} />
          </mesh>
        ))}
      </group>
    </group>
  )
}

/** Where the rules decide: bars that rise for an allowed order, and a lamp. */
function Gate({ stepRef }: { stepRef: React.RefObject<number> }) {
  const bars = useRef<THREE.Group>(null)
  const lamp = useRef<THREE.MeshStandardMaterial>(null)
  const colors = useMemo(() => ({ wait: new THREE.Color(C.wait), go: new THREE.Color(C.mint) }), [])
  useFrame(() => {
    const open = gateAt(stepRef.current)
    bars.current!.position.y = open * 1.02
    bars.current!.scale.y = 1 - open * 0.55
    lamp.current!.color.copy(colors.wait).lerp(colors.go, open)
    lamp.current!.emissive.copy(lamp.current!.color)
  })
  return (
    <group position={[0, deckY(0.5) + 0.05, 0]} rotation={[0, Math.PI / 2, 0]}>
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
        <sphereGeometry args={[0.13, 24, 16]} />
        <meshStandardMaterial ref={lamp} emissiveIntensity={0.55} roughness={0.3} />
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

/** The parcel. After the check it carries a ring: permission for this one purchase. */
function Order({ stepRef, still }: { stepRef: React.RefObject<number>; still: boolean }) {
  const group = useRef<THREE.Group>(null)
  const ring = useRef<THREE.Mesh>(null)
  useFrame(({ clock }) => {
    const t = orderAt(stepRef.current)
    const time = still ? 0 : clock.elapsedTime
    group.current!.position.set(deckX(t), deckY(t) + 0.42 + Math.sin(time * 1.8) * 0.035, 0)
    group.current!.rotation.z = deckAngle(t)
    const permit = permitAt(stepRef.current)
    ring.current!.scale.setScalar(Math.max(permit, 0.001) * (1 + (1 - permit) * 0.8))
    ring.current!.rotation.z = time * 0.8
  })
  return (
    <group ref={group}>
      <Parcel />
      <mesh ref={ring} rotation={[Math.PI / 2, 0, 0]}>
        <torusGeometry args={[0.5, 0.035, 12, 48]} />
        <meshStandardMaterial color={C.mint} emissive={C.mint} emissiveIntensity={0.35} roughness={0.25} />
      </mesh>
    </group>
  )
}

/** Turns the scroll position into `s` and moves the camera between the five views. */
function Director({ stepRef, progress, still }: { stepRef: React.RefObject<number>; progress: MotionValue<number>; still: boolean }) {
  const look = useRef(new THREE.Vector3(...VIEWS[0][1]))
  const started = useRef(false)
  const offset = useRef<object>(null)
  const invalidate = useThree(state => state.invalidate)
  useEffect(() => progress.on('change', () => invalidate()), [progress, invalidate])

  useFrame(({ camera, size, pointer }, delta) => {
    const goal = clamp(progress.get() * 4, 0, 4)
    const jump = still || !started.current
    const dt = Math.min(delta, 0.1)
    // Without motion, the picture changes from step to step.
    stepRef.current = still ? Math.round(goal) : jump ? goal : damp(stepRef.current, goal, 5, dt)
    started.current = true

    const from = Math.min(Math.floor(stepRef.current), 3)
    const mix = smoothstep(stepRef.current - from, 0, 1)
    const [[cx, cy, cz], [tx, ty, tz]] = VIEWS[from].map((point, i) => point.map((value, j) => lerp(value, VIEWS[from + 1][i][j], mix)))
    // On a wide window the text is on the left, so the scene's centre is right of the middle.
    const side = size.width >= 1024 ? 0.25 : 0
    if (offset.current !== size) {
      offset.current = size
      ;(camera as THREE.PerspectiveCamera).setViewOffset(size.width, size.height, -side * size.width, 0, size.width, size.height)
    }
    // A narrow space needs more distance to show the same width.
    const far = clamp(1.02 / (size.width * (1 - side * 1.7) / size.height), 0.86, 1.7)
    const sway = still ? 0 : 0.35
    const place = (axis: 'x' | 'y' | 'z', value: number) => { camera.position[axis] = jump ? value : damp(camera.position[axis], value, 6, dt) }
    place('x', tx + (cx - tx) * far + pointer.x * sway)
    place('y', ty + (cy - ty) * far + pointer.y * sway * 0.5)
    place('z', tz + (cz - tz) * far)
    if (jump) look.current.set(tx, ty, tz)
    else look.current.set(damp(look.current.x, tx, 6, dt), damp(look.current.y, ty, 6, dt), damp(look.current.z, tz, 6, dt))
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
  onReady: () => void
}

export default function BridgeScene({ progress, active, onReady }: Props) {
  const still = !!useReducedMotion()
  const stepRef = useRef(0)
  const [prepared, setPrepared] = useState(false)
  return (
    <Quiet>
      <Canvas
        flat shadows="percentage" dpr={[1, 1.5]} gl={{ alpha: true, antialias: true }}
        frameloop={!prepared ? 'never' : active && !still ? 'always' : 'demand'}
        camera={{ fov: 32, near: 0.5, far: 60, position: VIEWS[0][0] }}
        onCreated={state => {
          reflect(state)
          // The materials are prepared in the background, so the page does not freeze.
          state.gl.compileAsync(state.scene, state.camera).finally(() => { setPrepared(true); onReady() })
        }}
      >
        <Director stepRef={stepRef} progress={progress} still={still} />
        <hemisphereLight args={['#FFFFFF', '#CDEEE3', 1.25]} />
        <directionalLight
          position={[-4, 9, 6]} intensity={1.75} castShadow
          shadow-mapSize={[1024, 1024]} shadow-camera-left={-8} shadow-camera-right={8} shadow-camera-top={6} shadow-camera-bottom={-4} shadow-bias={-0.0006} shadow-normalBias={0.03}
        />
        <directionalLight position={[6, 3, -5]} intensity={0.7} color={C.aqua} />
        <Water still={still} />
        <group position={[-HALF - 0.95, 0, 0]}><Pier /><group position={[0, 1.02, 0]}><Agent /></group></group>
        <Offers stepRef={stepRef} still={still} />
        <Bridge stepRef={stepRef} />
        <Gate stepRef={stepRef} />
        <group position={[HALF + 0.98, 0, 0]}><Pier /><group position={[0.08, 0.07, -0.1]} rotation={[0, -0.32, 0]}><Store /></group></group>
        <Order stepRef={stepRef} still={still} />
      </Canvas>
    </Quiet>
  )
}
