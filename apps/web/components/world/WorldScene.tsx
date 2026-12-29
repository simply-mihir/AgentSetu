'use client'

import { useEffect, useLayoutEffect, useMemo, useRef, useState, type RefObject } from 'react'
import { Canvas, useFrame, useThree } from '@react-three/fiber'
import * as THREE from 'three'
import { RoundedBoxGeometry } from 'three/examples/jsm/geometries/RoundedBoxGeometry.js'
import Sea, { Ripples } from '@/components/landing/Sea'
import { C, Coin, Parcel, Pier, reflect } from '@/components/three/models'
import { useStill } from '@/lib/still'
import { DIORAMAS, Life, Tree } from './dioramas'
import { ORDER, type Layout, type Place, type Scene } from './place'

/**
 * One bridge, and a pier for every page. The bridge repeats, so it has no end. When the page changes,
 * the camera travels to the next pier in that direction, and the scene of the new page is built there.
 */
const SPAN = 13.5
const SPANS = 5
const PLANKS = 39
const ROAD = -1.75 // z of the bridge, behind the piers
const FOV = 26
const HALF_TAN = Math.tan(THREE.MathUtils.degToRad(FOV / 2))
const PITCH = 0.13
const { damp, smoothstep } = THREE.MathUtils

const roadY = (x: number) => { const u = (((x / SPAN) % 1) + 1) % 1; return 0.55 * (1 - (2 * u - 1) ** 2) }
const roadAngle = (x: number) => Math.atan2(roadY(x + 0.05) - roadY(x - 0.05), 0.1)

/** Where the top of the pier is in the canvas, and how many pixels one unit has. */
function layoutOf(layout: Layout, w: number, h: number): [x: number, y: number, unit: number] {
  if (layout === 'narrow' || layout === 'medium' || layout === 'wide') {
    if (w < 640) return [w - 92, h - 84, 52]
    const half = Math.min(w / 2 - 16, { narrow: 336, medium: 448, wide: 576 }[layout])
    return [w / 2 + half - 130, h - 118, 84]
  }
  if (layout === 'sign-in') return w < 1024 ? [w / 2, h - 60, 62] : [w * 0.25, h * 0.76, Math.min(w, h * 1.7) / 10.5]
  if (layout === 'card') return w < 1024 ? [w / 2, h * 0.21, 58] : [w * 0.79, h * 0.68, Math.min(w, h * 1.7) / 12]
  if (layout === 'shop') return w < 640 ? [w / 2, h * 0.53, 66] : [w < 1024 ? w / 2 : w / 2 + 32, h * 0.58, h / 8.6]
  return w < 1240 ? [w / 2, h * 0.9, 60] : [w - (w - 780) / 4, h * 0.8, 74]
}

interface Travel { slot: number; look: THREE.Vector2; cheer: number }

function Camera({ layout, travel, still }: { layout: Layout; travel: RefObject<Travel>; still: boolean }) {
  const now = useRef<{ x: number; at: [number, number, number]; h: number } | null>(null)
  useFrame(({ camera, size, clock }, delta) => {
    const goal = layoutOf(layout, size.width, size.height)
    const target = travel.current.slot * SPAN
    const dt = Math.min(delta, 0.05)
    const jump = still || !now.current
    // The canvas has another height on another kind of page. The pier stays where it is in the window.
    if (jump || now.current!.h !== size.height) now.current = { x: jump ? target : now.current!.x, at: jump ? goal : now.current!.at, h: size.height }
    const state = now.current!
    state.x = jump ? target : damp(state.x, target, 3.6, dt)
    state.at = jump ? goal : goal.map((value, i) => damp(state.at[i], value, 5, dt)) as typeof goal
    const [ax, ay, unit] = state.at
    const time = still ? 0 : clock.elapsedTime
    const rush = Math.min(1, Math.abs(target - state.x) / SPAN)
    const distance = size.height / (2 * HALF_TAN) / unit * (1 + Math.sin(rush * Math.PI) * 0.16)
    const { x: px, y: py } = travel.current.look
    const turn = still ? 0 : px * 0.09 + Math.sin(time * 0.3) * 0.025
    const pitch = PITCH + (still ? 0 : py * -0.03)
    camera.position.set(state.x + Math.sin(turn) * distance, 0.07 + Math.sin(pitch) * distance, Math.cos(turn) * distance)
    camera.lookAt(state.x, 0.07, 0)
    ;(camera as THREE.PerspectiveCamera).setViewOffset(size.width, size.height, size.width / 2 - ax, size.height / 2 - ay, size.width, size.height)
  }, -1)
  return null
}

/** The sun and everything that repeats stay near the camera. */
function useNear() {
  const group = useRef<THREE.Group>(null)
  useFrame(({ camera }) => { group.current!.position.x = Math.round(camera.position.x / SPAN) * SPAN })
  return group
}

function Road({ still }: { still: boolean }) {
  const near = useNear()
  const planks = useRef<THREE.InstancedMesh>(null)
  const posts = useRef<THREE.InstancedMesh>(null)
  const parcels = useRef<THREE.Group>(null)
  const shapes = useMemo(() => {
    const line = (y: number, z: number, radius: number) => new THREE.TubeGeometry(new THREE.CatmullRomCurve3(
      Array.from({ length: SPANS * 16 + 1 }, (_, i) => { const x = (i / 16 - SPANS / 2) * SPAN; return new THREE.Vector3(x, roadY(x) + y, z) })), SPANS * 40, radius, 6)
    return { plank: new RoundedBoxGeometry(SPAN / PLANKS - 0.05, 0.1, 1.05, 2, 0.035), rails: [line(0.36, -0.48, 0.03), line(0.36, 0.48, 0.03)], beams: [line(-0.12, -0.36, 0.06), line(-0.12, 0.36, 0.06)] }
  }, [])
  const o = useMemo(() => new THREE.Object3D(), [])
  useEffect(() => () => [shapes.plank, ...shapes.rails, ...shapes.beams].forEach(shape => shape.dispose()), [shapes])
  useEffect(() => {
    for (let i = 0; i < SPANS * 10; i++) {
      const x = (Math.floor(i / 2) / 5 - SPANS / 2 + 0.1) * SPAN
      o.position.set(x, roadY(x) + 0.17, i % 2 ? 0.48 : -0.48)
      o.rotation.set(0, 0, 0); o.scale.setScalar(1); o.updateMatrix()
      posts.current!.setMatrixAt(i, o.matrix)
    }
    posts.current!.instanceMatrix.needsUpdate = true
  }, [o])

  useFrame(({ clock }) => {
    const time = still ? 1 : clock.elapsedTime
    // Orders cross all the time, in both directions. The planks give way under them.
    const riders = parcels.current!.children.map((box, i) => {
      const back = i % 2 === 1
      const way = (((time * (0.95 + (i % 3) * 0.14) + i * 6.3) % (SPAN * SPANS)) + SPAN * SPANS) % (SPAN * SPANS) - SPAN * SPANS / 2
      // In the world, not in the group: the group jumps when the camera moves on.
      const total = SPAN * SPANS
      const x = ((((back ? -way : way) - near.current!.position.x + total / 2) % total) + total) % total - total / 2
      box.position.set(x, roadY(x) + 0.3 + Math.abs(Math.sin(x * 4.6)) * 0.08, back ? -0.2 : 0.18)
      box.rotation.z = roadAngle(x)
      return x
    })
    for (let i = 0; i < SPANS * PLANKS; i++) {
      const x = ((i + 0.5) / PLANKS - SPANS / 2) * SPAN
      const load = riders.reduce((most, rider) => Math.max(most, Math.exp(-(((x - rider) / 0.3) ** 2))), 0)
      o.position.set(x, roadY(x) - load * 0.06, 0)
      o.rotation.set(0, 0, roadAngle(x)); o.scale.setScalar(1); o.updateMatrix()
      planks.current!.setMatrixAt(i, o.matrix)
    }
    planks.current!.instanceMatrix.needsUpdate = true
  })

  return (
    <group ref={near}>
      <group position={[0, 0, ROAD]}>
        <instancedMesh ref={planks} args={[shapes.plank, undefined, SPANS * PLANKS]} castShadow receiveShadow frustumCulled={false}><meshStandardMaterial color="#E2F1EA" roughness={0.35} /></instancedMesh>
        <instancedMesh ref={posts} args={[undefined, undefined, SPANS * 10]} castShadow frustumCulled={false}><cylinderGeometry args={[0.024, 0.024, 0.36, 6]} /><meshStandardMaterial color={C.white} roughness={0.4} /></instancedMesh>
        {shapes.rails.map(shape => <mesh key={shape.uuid} geometry={shape} castShadow><meshStandardMaterial color={C.white} roughness={0.4} /></mesh>)}
        {shapes.beams.map(shape => <mesh key={shape.uuid} geometry={shape}><meshStandardMaterial color={C.soft} roughness={0.3} /></mesh>)}
        <group ref={parcels}>{Array.from({ length: 8 }, (_, i) => <group key={i} scale={0.74}><Parcel /></group>)}</group>
      </group>
    </group>
  )
}

/** Hills in the haze. They pass more slowly, which gives the journey its depth. */
function Hills() {
  const group = useRef<THREE.Group>(null)
  const hills = useMemo(() => Array.from({ length: 9 }, (_, i) => ({ x: i * 10.4, z: -22 - (i * 5) % 9, size: 3 + (i * 1.7) % 2.8 })), [])
  useFrame(({ camera }) => group.current!.children.forEach((hill, i) => {
    const width = 93.6
    hill.position.x = camera.position.x + ((((hills[i].x - camera.position.x) % width) + width) % width) - width / 2
  }))
  return (
    <group ref={group}>
      {hills.map(({ z, size }, i) => (
        <mesh key={i} position={[0, -2 - size * 0.45, z]} scale={[size * 2.6, size * 1.15, 1]}>
          <sphereGeometry args={[1, 32, 16, 0, Math.PI * 2, 0, Math.PI / 2]} /><meshBasicMaterial color={i % 2 ? '#A9E2CF' : '#B9E8D8'} />
        </mesh>
      ))}
    </group>
  )
}

/** The scene of a page: it is built when the camera comes, hops when it is touched, and celebrates what went well. */
function Island({ slot, place, leaving, ripples, travel, still }: { slot: number; place?: Place; leaving?: boolean; ripples: Ripples; travel: RefObject<Travel>; still: boolean }) {
  const group = useRef<THREE.Group>(null)
  const coins = useRef<THREE.Group>(null)
  const state = useRef({ size: 0, touched: -9, seen: -9 })
  const clock = useThree(three => three.clock)
  const Diorama = place && DIORAMAS[place]
  useFrame((_, delta) => {
    const s = state.current
    const now = clock.elapsedTime
    if (!leaving && place && travel.current.cheer > Math.max(s.seen, now - 0.5)) { s.seen = s.touched = travel.current.cheer; ripples.add(slot * SPAN, 0.3, 1.8) }
    s.size = still ? 1 : damp(s.size, leaving ? 0 : 1, leaving ? 9 : 5, Math.min(delta, 0.05))
    const age = now - s.touched
    const hop = age < 1.1 ? Math.abs(Math.sin(age * 5.7)) * Math.exp(-age * 2.6) : 0
    group.current!.position.y = hop * 0.55 - (1 - s.size) * 1.2
    group.current!.rotation.y = still ? 0 : (1 - s.size) * -2.4
    group.current!.scale.setScalar(Math.max(0.001, s.size))
    if (!coins.current) return
    const burst = now - s.seen
    coins.current.visible = burst < 1.5
    if (burst < 1.5) coins.current.children.forEach((coin, i) => {
      const angle = i * 2.4
      coin.position.set(Math.cos(angle) * burst * (0.7 + i % 3 * 0.35), 1.3 + burst * (3.1 + i % 4 * 0.5) - 3.6 * burst * burst, Math.sin(angle) * burst * 0.8 + 0.3)
      coin.rotation.set(burst * 9 + i, i, burst * 5)
      coin.scale.setScalar(Math.max(0.001, 0.5 * (1 - smoothstep(burst, 1, 1.5))))
    })
  })
  return (
    <group position={[slot * SPAN, 0, 0]}>
      <Pier />
      <group ref={group} scale={0.001}
        onClick={event => { event.stopPropagation(); if (!still && place) { state.current.touched = clock.elapsedTime; ripples.add(slot * SPAN, 0.4, 1.4) } }}
        onPointerOver={() => { if (place && !still) document.body.style.cursor = 'pointer' }}
        onPointerOut={() => { document.body.style.cursor = '' }}
      >
        {Diorama ? <Diorama /> : <Tree />}
      </group>
      {place && <group ref={coins} visible={false}>{Array.from({ length: 10 }, (_, i) => <group key={i}><Coin color={i % 3 ? undefined : C.mint} /></group>)}</group>}
    </group>
  )
}

function Sun() {
  const near = useNear()
  const sun = useRef<THREE.DirectionalLight>(null)
  useEffect(() => { near.current!.add(sun.current!.target) }, [near])
  return (
    <group ref={near}>
      <directionalLight
        ref={sun} position={[-4, 9, 6]} intensity={1.65} castShadow shadow-mapSize={[1024, 1024]}
        shadow-camera-left={-7} shadow-camera-right={7} shadow-camera-top={5} shadow-camera-bottom={-4} shadow-bias={-0.0006} shadow-normalBias={0.03}
      />
      <directionalLight position={[6, 3, -5]} intensity={0.7} color={C.aqua} />
    </group>
  )
}

/** Draws once when something changed and nothing moves by itself. */
function Redraw({ on }: { on: unknown }) {
  const invalidate = useThree(state => state.invalidate)
  useEffect(() => { invalidate() }, [on, invalidate])
  return null
}

interface Props { scene: Scene; active: boolean; cheer: number; onReady: () => void }

export default function WorldScene({ scene, active, cheer, onReady }: Props) {
  const still = useStill()
  const [prepared, setPrepared] = useState(false)
  const ripples = useMemo(() => new Ripples(), [])
  const travel = useRef<Travel>({ slot: 0, look: new THREE.Vector2(), cheer: -9 })
  const clock = useRef<THREE.Clock>(null)

  // The next pier is always the neighbour: to the right for a page further on, to the left for one before.
  const [stops, setStops] = useState<{ slot: number; place: Place; from?: { slot: number; place: Place } }>({ slot: 0, place: scene.place })
  if (stops.place !== scene.place) {
    const way = ORDER.indexOf(scene.place) > ORDER.indexOf(stops.place) ? 1 : -1
    setStops({ slot: stops.slot + way, place: scene.place, from: { slot: stops.slot, place: stops.place } })
  }
  const { slot, place, from } = stops
  useLayoutEffect(() => { travel.current.slot = slot }, [slot])
  useEffect(() => { if (cheer && clock.current) travel.current.cheer = clock.current.elapsedTime }, [cheer])
  const life = useMemo(() => ({ still, mood: scene.mood }), [still, scene.mood])

  return (
    <Canvas
      flat shadows="percentage" dpr={[1, 1.5]} gl={{ alpha: true, antialias: true }}
      frameloop={!prepared ? 'never' : active && !still ? 'always' : 'demand'}
      camera={{ fov: FOV, near: 0.5, far: 90 }}
      eventSource={document.body}
      onCreated={state => {
        reflect(state)
        clock.current = state.clock
        // The page is above the canvas, so the pointer comes from the page. What lies under a card or a button is not touched.
        state.setEvents({ compute: (event, three) => {
          const area = three.gl.domElement.getBoundingClientRect()
          const x = ((event.clientX - area.left) / area.width) * 2 - 1
          const y = 1 - ((event.clientY - area.top) / area.height) * 2
          travel.current.look.set(THREE.MathUtils.clamp(x, -1, 1), THREE.MathUtils.clamp(y, -1, 1))
          const covered = (event.target as Element).closest?.('a, button, input, textarea, select, label, nav, aside, dialog, [role=dialog], .neo-card, .glass-panel')
          three.pointer.set(x, covered ? 50 : y)
          three.raycaster.setFromCamera(three.pointer, three.camera)
        } })
        // The materials are prepared in the background, so the page does not freeze.
        state.gl.compileAsync(state.scene, state.camera).finally(() => { state.clock.start(); setPrepared(true); onReady() })
      }}
    >
      <Life.Provider value={life}>
        <Camera layout={scene.layout} travel={travel} still={still} />
        <hemisphereLight args={['#FFFFFF', '#5FC4A6', 1.0]} />
        <Sun />
        <Sea ripples={ripples} still={still} row={SPAN} />
        <Hills />
        <Road still={still} />
        {[-2, -1, 0, 1, 2].map(i => slot + i).map(n => {
          const here = n === slot ? place : n === from?.slot && !still ? from.place : undefined
          return <Island key={`${n}-${here ?? 'tree'}`} slot={n} place={here} leaving={!!here && n !== slot} ripples={ripples} travel={travel} still={still} />
        })}
        {still && <Redraw on={scene} />}
      </Life.Provider>
    </Canvas>
  )
}
