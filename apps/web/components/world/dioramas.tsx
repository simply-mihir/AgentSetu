'use client'

import { createContext, useContext, useMemo, useRef, type ReactNode } from 'react'
import { useFrame } from '@react-three/fiber'
import * as THREE from 'three'
import { RoundedBoxGeometry } from 'three/examples/jsm/geometries/RoundedBoxGeometry.js'
import { Agent, Basket, C, Coin, Cup, Glass, Heart, Jar, Parcel, Star, Store } from '@/components/three/models'
import type { Mood, Place } from './place'

/** What happens on the pier of each page. The top of the pier is at y = 0.07, and it is 1.2 wide on every side. */
export const Life = createContext<{ still: boolean; mood: Mood }>({ still: false, mood: 'calm' })

const { smoothstep, lerp, damp } = THREE.MathUtils
const TOP = 0.07
const part = (time: number, length: number, offset = 0) => (((time / length + offset) % 1) + 1) % 1
/** Grows at the start and shrinks at the end of a round, from 0 to 1. */
const inOut = (t: number, edge = 0.12) => Math.max(0.001, smoothstep(t, 0, edge) * (1 - smoothstep(t, 1 - edge, 1)))
/** Falls, and springs back a little. */
const land = (t: number) => { const a = Math.min(1, t); return a < 0.6 ? 1 - (a / 0.6) ** 2 : Math.sin((a - 0.6) / 0.4 * Math.PI) * 0.09 }

/** A part that `by` moves in every frame. Without motion, everybody sees the same good moment. */
function Move({ by, children }: { by: (part: THREE.Group, time: number, mood: Mood, delta: number) => void; children?: ReactNode }) {
  const group = useRef<THREE.Group>(null)
  const { still, mood } = useContext(Life)
  useFrame(({ clock }, delta) => by(group.current!, still ? 3.4 : clock.elapsedTime, mood, still ? 9 : Math.min(delta, 0.1)))
  return <group ref={group}>{children}</group>
}

function Box({ size, at, color, turn }: { size: [number, number, number]; at?: [number, number, number]; color: string; turn?: [number, number, number] }) {
  const [x, y, z] = size
  const shape = useMemo(() => new RoundedBoxGeometry(x, y, z, 2, Math.min(x, y, z) * 0.3), [x, y, z])
  return <mesh geometry={shape} position={at} rotation={turn} castShadow receiveShadow><meshStandardMaterial color={color} roughness={0.4} /></mesh>
}

const GOODS = [<Jar key="jar" />, <Cup key="cup" />, <Parcel key="parcel" />, <Jar key="jam" color="#C4503C" />]

/** Products circle the agent. They hurry while it searches, and come closer while an order waits for a person. */
function Shop() {
  const turn = useRef(0)
  return (
    <group position={[0, 1.2, 0]}>
      <Move by={(g, time, mood, dt) => {
        turn.current += Math.min(dt, 0.1) * (mood === 'busy' ? 3.4 : 0.5)
        g.position.y = Math.sin(time * 1.2) * 0.06
        g.scale.setScalar(damp(g.scale.x, mood === 'busy' ? 1.18 : 1, 6, dt))
      }}><Agent /></Move>
      {GOODS.map((product, i) => (
        <Move key={i} by={(g, time, mood, dt) => {
          const angle = turn.current + i * Math.PI / 2
          const radius = damp(g.userData.radius ?? 0.3, mood === 'waiting' ? 1.15 : 1.6, 4, dt)
          g.userData.radius = radius
          g.position.set(Math.cos(angle) * radius, Math.sin(time * 1.3 + i * 2) * 0.16 + Math.sin(angle) * 0.12, Math.sin(angle) * radius * 0.75)
          g.rotation.y = time * 0.7 + i
        }}><group scale={0.78}>{product}</group></Move>
      ))}
    </group>
  )
}

/** A heart that beats, with the products it keeps. */
function Saved() {
  return (
    <>
      <Move by={(g, time) => {
        const t = part(time, 1.7)
        g.position.y = 1.05 + Math.sin(time) * 0.04
        g.rotation.y = Math.sin(time * 0.6) * 0.45
        g.scale.setScalar(1.15 + Math.max(0, Math.sin(t * 22) * Math.exp(-t * 7)) * 0.22)
      }}><Heart /></Move>
      {GOODS.slice(0, 3).map((product, i) => (
        <Move key={i} by={(g, time) => {
          const angle = time * 0.45 + i * Math.PI * 2 / 3
          g.position.set(Math.cos(angle) * 0.95, TOP + 0.26, Math.sin(angle) * 0.85)
          g.rotation.y = -angle
        }}>{product}</Move>
      ))}
    </>
  )
}

/** Products jump into the basket, one after another. */
function InTheBasket() {
  return (
    <>
      <Move by={(g, time) => {
        const t = part(time, 1.2, 0.3)
        g.position.y = 0.4
        g.scale.set(1.25 + Math.sin(t * 16) * Math.exp(-t * 7) * 0.1, 1.25 - Math.sin(t * 16) * Math.exp(-t * 7) * 0.12, 1.25)
      }}><Basket /></Move>
      {GOODS.map((product, i) => (
        <Move key={i} by={(g, time) => {
          const t = part(time, 4.8, i / 4)
          const fly = Math.min(1, t / 0.2)
          g.position.set(lerp(1.7, (i % 2 - 0.5) * 0.45, fly), TOP + 0.45 + Math.sin(fly * Math.PI) * 1.75 + fly * 0.12, lerp(0.7, (i > 1 ? 0.18 : -0.18), fly))
          g.rotation.set(0, i, (1 - fly) * 5)
          g.scale.setScalar(Math.max(0.001, smoothstep(t, 0, 0.04) * (1 - smoothstep(t, 0.7, 0.8))) * 0.85)
        }}>{product}</Move>
      ))}
    </>
  )
}

/** The gate of the rules. `lift` says how far its bars are open, and `lamp` its colour. */
function Gate({ lift, lamp }: { lift: (time: number, mood: Mood) => number; lamp: (time: number, mood: Mood) => string }) {
  const light = useRef<THREE.MeshStandardMaterial>(null)
  const color = useMemo(() => new THREE.Color(), [])
  return (
    <group position={[0, TOP, 0]} scale={0.98}>
      {[-0.82, 0.82].map(x => <mesh key={x} position={[x, 0.55, 0]} castShadow><cylinderGeometry args={[0.12, 0.12, 1.1, 24]} /><Glass color={C.deep} /></mesh>)}
      <mesh position={[0, 1.08, 0]} castShadow><torusGeometry args={[0.82, 0.12, 16, 48, Math.PI]} /><Glass color={C.deep} /></mesh>
      <mesh position={[0, 2.08, 0]}><sphereGeometry args={[0.17, 24, 16]} /><meshStandardMaterial ref={light} emissiveIntensity={0.55} roughness={0.3} /></mesh>
      <Move by={(g, time, mood, dt) => {
        g.position.y = damp(g.position.y, lift(time, mood) * 0.95, 10, dt)
        g.scale.y = 1 - g.position.y * 0.5
        light.current!.color.lerp(color.set(lamp(time, mood)), Math.min(1, dt * 10))
        light.current!.emissive.copy(light.current!.color)
      }}>
        {[-0.5, -0.17, 0.17, 0.5].map(x => <mesh key={x} position={[x, 0.6, 0]} castShadow><cylinderGeometry args={[0.045, 0.045, 1.15, 12]} /><meshStandardMaterial color={C.soft} roughness={0.35} /></mesh>)}
        <mesh position={[0, 0.6, 0]} rotation={[0, 0, Math.PI / 2]}><cylinderGeometry args={[0.045, 0.045, 1.4, 12]} /><meshStandardMaterial color={C.soft} roughness={0.35} /></mesh>
      </Move>
    </group>
  )
}
const [PASS, WAIT, QUIET] = ['#3BE0B0', '#F2A51E', C.aqua]

/** One by one, orders come to the gate. Every third waits for a person before it may pass. */
function Policy() {
  const LENGTH = 3
  const waits = (time: number) => Math.floor(time / LENGTH) % 3 === 1
  const opens = (time: number) => waits(time) ? 0.66 : 0.3
  return (
    <group rotation={[0, 0.95, 0]}>
      <Gate
        lift={time => { const t = part(time, LENGTH); return t > opens(time) && t < opens(time) + 0.24 ? 1 : 0 }}
        lamp={time => { const t = part(time, LENGTH); return t < 0.2 ? QUIET : t > opens(time) ? PASS : waits(time) ? WAIT : QUIET }}
      />
      <Move by={(g, time) => {
        const t = part(time, LENGTH)
        const start = opens(time) + 0.04
        const z = t < start ? lerp(1.35, 0.42, smoothstep(t, 0, 0.24)) : lerp(0.42, -1.3, smoothstep(t, start, start + 0.3))
        g.position.set(0, TOP + 0.24 + Math.abs(Math.sin(z * 7)) * 0.09, z)
        g.scale.setScalar(inOut(t, 0.08))
      }}><Parcel /></Move>
    </group>
  )
}

/** A coin rolls to the gate, which opens for it. */
function Payment() {
  return (
    <>
      <Gate
        lift={time => { const t = part(time, 3.4); return t > 0.3 && t < 0.68 ? 1 : 0 }}
        lamp={time => { const t = part(time, 3.4); return t > 0.3 && t < 0.85 ? PASS : QUIET }}
      />
      <Move by={(g, time) => {
        const t = part(time, 3.4)
        const z = lerp(1.25, -1.05, smoothstep(t, 0.08, 0.85))
        g.position.set(0, TOP + 0.38, z)
        g.rotation.x = z / 0.33
        g.scale.setScalar(inOut(t, 0.1) * 1.15)
      }}><group rotation={[0, 0, Math.PI / 2]}><Coin /></group></Move>
    </>
  )
}

/** The gate opens for whoever may come in. The agent waits next to it. */
function SignIn() {
  return (
    <>
      <Gate lift={(_, mood) => mood === 'busy' ? 1 : 0} lamp={(_, mood) => mood === 'busy' ? PASS : QUIET} />
      <Move by={(g, time, mood, dt) => {
        g.position.z = damp(g.position.z, mood === 'busy' ? 0 : 0.75, 3, dt)
        g.position.x = damp(g.position.x, mood === 'busy' ? 0 : -1.15, 3, dt)
        g.position.y = 0.75 + Math.sin(time * 1.3) * 0.08
      }}><group scale={0.62}><Agent /></group></Move>
    </>
  )
}

/** Lines are written, then the seal comes down on them. */
function Paper({ children }: { children?: ReactNode }) {
  const LENGTH = 5
  return (
    <group position={[0, TOP, 0]} rotation={[-0.1, -0.35, 0]}>
      <Box size={[1.35, 1.75, 0.09]} at={[0, 0.92, 0]} color={C.white} />
      <Box size={[1.35, 0.28, 0.11]} at={[0, 1.67, 0]} color={C.green} />
      {[0.78, 0.95, 0.6, 0.85].map((width, i) => (
        <Move key={i} by={(g, time) => {
          const t = part(time, LENGTH)
          g.scale.x = Math.max(0.001, smoothstep(t, i * 0.07, i * 0.07 + 0.09) * (1 - smoothstep(t, 0.94, 1)))
          g.position.set(-0.5, 1.33 - i * 0.2, 0.05)
        }}><Box size={[width, 0.07, 0.03]} at={[width / 2, 0, 0]} color={i === 3 ? C.deep : C.aqua} /></Move>
      ))}
      <Move by={(g, time) => {
        const t = part(time, LENGTH)
        g.position.set(0.32, 0.38, 0.07 + (1 - smoothstep(t, 0.36, 0.46)) * 1.3)
        g.scale.setScalar(Math.max(0.001, smoothstep(t, 0.32, 0.38) * (1 - smoothstep(t, 0.94, 1)) * (1 + Math.sin(Math.max(0, t - 0.46) * 60) * Math.exp(-Math.max(0, t - 0.46) * 30) * 0.25)))
        g.rotation.z = (1 - smoothstep(t, 0.34, 0.46)) * 2
      }}>
        <mesh rotation={[Math.PI / 2, 0, 0]} castShadow><cylinderGeometry args={[0.25, 0.25, 0.08, 12]} /><Glass color="#E9A93A" /></mesh>
        <mesh position={[0, 0, 0.05]}><torusGeometry args={[0.15, 0.02, 8, 32]} /><meshStandardMaterial color={C.white} /></mesh>
      </Move>
      {children}
    </group>
  )
}

/** Parcels hop along the pier, from the hands of the store to the buyer. */
function Orders() {
  return [0, 1, 2, 3].map(i => (
    <Move key={i} by={(g, time) => {
      const t = part(time, 6, i / 4)
      const hop = part(t * 5, 1)
      const step = (Math.floor(t * 5) + smoothstep(hop, 0.25, 0.85)) / 5
      const air = Math.sin(smoothstep(hop, 0.25, 0.85) * Math.PI)
      const squash = Math.sin(Math.min(1, hop / 0.25) * Math.PI) * 0.16
      g.position.set(lerp(-1.25, 1.25, step), TOP + 0.3 + air * 0.62, Math.sin(step * Math.PI) * 0.45)
      g.rotation.set(0, step * Math.PI * 2.5, 0)
      const size = inOut(t, 0.1) * 1.25
      g.scale.set(size * (1 + squash * 0.6), size * (1 - squash), size * (1 + squash * 0.6))
    }}><Parcel /></Move>
  ))
}

/** The sliders of your rules. */
function Settings() {
  return (
    <group position={[0, TOP, 0]} rotation={[-0.12, -0.3, 0]}>
      <Box size={[2, 1.7, 0.16]} at={[0, 0.95, -0.12]} color={C.white} />
      {[0, 1, 2].map(i => (
        <group key={i} position={[0, 1.42 - i * 0.47, 0]}>
          <Box size={[1.6, 0.09, 0.08]} at={[0, 0, 0]} color={C.aqua} />
          <Move by={(g, time) => {
            // Rests on a value, then slides to the next.
            const steps = time / 2.6 + i * 0.37
            const value = (n: number) => (Math.sin(n * 12.9 + i * 4.1) * 0.5) * 1.25
            g.position.set(lerp(value(Math.floor(steps)), value(Math.floor(steps) + 1), smoothstep(steps % 1, 0.55, 0.9)), 0, 0.08)
            g.scale.setScalar(1 + Math.sin(smoothstep(steps % 1, 0.5, 1) * Math.PI) * 0.18)
          }}><mesh castShadow><sphereGeometry args={[0.18, 32, 20]} /><Glass color={i === 1 ? '#E9A93A' : C.green} /></mesh></Move>
        </group>
      ))}
    </group>
  )
}

/** A closed chain. A light runs along it and checks every link. */
function Audit() {
  const LINKS = 12
  const [plain, lit] = useMemo(() => [new THREE.Color(C.deep), new THREE.Color('#3BE0B0')], [])
  return (
    <group position={[0, 1.18, 0]} rotation={[0, -0.35, 0]}>
      <Move by={(g, time) => { g.rotation.z = time * 0.16 }}>
        {Array.from({ length: LINKS }, (_, i) => {
          const angle = i / LINKS * Math.PI * 2
          return (
            <group key={i} position={[Math.cos(angle) * 0.92, Math.sin(angle) * 0.92, 0]} rotation={[0, 0, angle + Math.PI / 2]}>
              <Move by={(g, time) => {
                const near = Math.max(0, 1 - Math.abs(part(time, 3.2, -i / LINKS) - 0.5) * 7)
                g.scale.setScalar(1 + near * 0.35)
                const material = ((g.children[0] as THREE.Mesh).material as THREE.MeshStandardMaterial)
                material.color.lerpColors(plain, lit, near)
              }}>
                <mesh rotation={[i % 2 ? Math.PI / 2 : 0.25, 0, 0]} scale={[1.45, 1, 1]} castShadow><torusGeometry args={[0.19, 0.055, 10, 28]} /><meshStandardMaterial roughness={0.25} metalness={0.3} /></mesh>
              </Move>
            </group>
          )
        })}
      </Move>
      <Move by={(g, time) => { g.rotation.y = Math.sin(time * 0.8) * 0.7; g.scale.setScalar(1.25) }}>
        <mesh rotation={[Math.PI / 2, 0, 0]} castShadow><cylinderGeometry args={[0.3, 0.3, 0.12, 12]} /><Glass color="#E9A93A" /></mesh>
        {[0.07, -0.07].map(z => <mesh key={z} position={[0, 0, z]}><torusGeometry args={[0.18, 0.024, 8, 32]} /><meshStandardMaterial color={C.white} /></mesh>)}
      </Move>
    </group>
  )
}

/** The store sells: a parcel leaves, a coin comes back. */
function Selling() {
  return (
    <>
      <Move by={(g, time) => {
        const t = part(time, 2.4, 0.1)
        const jump = Math.sin(t * 24) * Math.exp(-t * 8) * 0.1
        g.position.set(-0.12, TOP, -0.12)
        g.rotation.y = -0.3 + Math.sin(time * 0.5) * 0.12
        g.scale.set(1.18 - jump, 1.18 + jump, 1.18 - jump)
      }}><Store /></Move>
      <Move by={(g, time) => {
        const t = part(time, 2.4)
        g.position.set(lerp(0.2, 1.45, t), TOP + 0.24 + Math.abs(Math.sin(t * Math.PI * 3)) * 0.4 * (1 - t * 0.5), lerp(0.5, 0.95, t))
        g.rotation.y = t * 5
        g.scale.setScalar(inOut(t, 0.14) * 0.85)
      }}><Parcel /></Move>
      <Move by={(g, time) => {
        const t = part(time, 2.4, 0.1)
        g.position.set(-0.12, 1.3 + (1 - (1 - t) ** 2) * 1.05, 0.1)
        g.rotation.set(Math.PI / 2, 0, t * 9)
        g.scale.setScalar(inOut(t, 0.25) * 0.85)
      }}><Coin /></Move>
    </>
  )
}

const Rack = () => (
  <>
    {[0.08, 0.86].map(y => <Box key={y} size={[2, 0.1, 0.72]} at={[0, TOP + y, 0]} color={y > 0.5 ? C.white : C.aqua} />)}
    {[-0.95, 0.95].map(x => <Box key={x} size={[0.1, 1.75, 0.72]} at={[x, TOP + 0.9, 0]} color={C.green} />)}
  </>
)
const PLACED = [...GOODS, ...GOODS.slice(0, 2)].map((product, i) => ({ product, x: (i % 3 - 1) * 0.58, y: TOP + (i < 3 ? 0.4 : 1.18) }))

/** One product after another steps forward to be looked at. */
function Products() {
  return (
    <group rotation={[0, -0.25, 0]}>
      <Rack />
      {PLACED.map(({ product, x, y }, i) => (
        <Move key={i} by={(g, time) => {
          const t = part(time, 7.2, -i / 6)
          const out = smoothstep(t, 0, 0.05) * (1 - smoothstep(t, 0.13, 0.18))
          g.position.set(x, y + out * 0.16, out * 0.75)
          g.rotation.y = smoothstep(t, 0, 0.18) * Math.PI * 2
          g.scale.setScalar(1 + out * 0.28)
        }}>{product}</Move>
      ))}
    </group>
  )
}

/** A whole catalog falls into the shelf. */
function Import() {
  return (
    <group rotation={[0, -0.25, 0]}>
      <Rack />
      {PLACED.map(({ product, x, y }, i) => (
        <Move key={i} by={(g, time) => {
          const t = part(time, 5.5)
          const fall = Math.max(0, t - i * 0.07) / 0.12
          g.position.set(x, y + land(fall) * (fall < 0.6 ? 2.6 : 1), 0.02)
          g.rotation.z = fall < 0.6 ? (0.6 - fall) * 2.4 : 0
          g.scale.setScalar(Math.max(0.001, smoothstep(fall, 0, 0.1) * (1 - smoothstep(t, 0.93, 1))))
        }}>{product}</Move>
      ))}
    </group>
  )
}

/** A balance: what the buyer gets, and what it costs. */
function Pricing() {
  const swing = (time: number) => Math.sin(time * 1.1) * 0.17 + Math.sin(time * 2.7) * 0.04
  return (
    <group position={[0, TOP, 0]} rotation={[0, -0.25, 0]}>
      <mesh position={[0, 0.06, 0]} castShadow><cylinderGeometry args={[0.45, 0.55, 0.12, 40]} /><Glass color={C.deep} /></mesh>
      <mesh position={[0, 0.85, 0]} castShadow><cylinderGeometry args={[0.07, 0.1, 1.6, 20]} /><Glass color={C.deep} /></mesh>
      <mesh position={[0, 1.7, 0]}><sphereGeometry args={[0.13, 24, 16]} /><Glass color="#E9A93A" /></mesh>
      <Move by={(g, time) => { g.position.y = 1.62; g.rotation.z = swing(time) }}><Box size={[2.1, 0.1, 0.12]} color={C.green} /></Move>
      {[-1, 1].map(side => (
        <Move key={side} by={(g, time) => { g.position.set(side * 1.0 * Math.cos(swing(time)), 1.6 + side * Math.sin(swing(time)), 0); g.rotation.z = Math.sin(time * 1.1 + side) * 0.05 }}>
          {[-0.2, 0.2].map(x => <mesh key={x} position={[x, -0.4, 0]} rotation={[0, 0, x * 1.25]}><cylinderGeometry args={[0.014, 0.014, 0.82, 6]} /><meshStandardMaterial color={C.white} /></mesh>)}
          <mesh position={[0, -0.8, 0]} castShadow><cylinderGeometry args={[0.46, 0.34, 0.09, 40]} /><Glass color={C.aqua} /></mesh>
          {side < 0 ? <group position={[0, -0.52, 0]} scale={0.95}><Parcel /></group> : [0, 1, 2].map(i => <group key={i} position={[i % 2 * 0.04, -0.7 + i * 0.1, 0]}><Coin color={i % 2 ? C.soft : undefined} /></group>)}
        </Move>
      ))}
    </group>
  )
}

/** Coins fall onto three growing piles, and are paid out. */
function Payouts() {
  const HEIGHTS = [3, 6, 4]
  let before = 0
  return HEIGHTS.map((height, pile) => {
    const start = before
    before += height
    return Array.from({ length: height }, (_, i) => (
      <Move key={`${pile}-${i}`} by={(g, time) => {
        const t = part(time, 7)
        const fall = Math.max(0, t - (start + i) * 0.045) / 0.09
        const gone = smoothstep(t, 0.86 + pile * 0.02, 0.96 + pile * 0.02)
        g.position.set((pile - 1) * 0.76, TOP + 0.05 + i * 0.105 + (fall < 0.6 ? land(fall) * 2.4 : 0) + gone * 1.2, pile === 1 ? -0.2 : 0.2)
        g.rotation.set(fall < 0.6 ? (0.6 - fall) * 3 : 0, i, 0)
        g.scale.setScalar(Math.max(0.001, smoothstep(fall, 0, 0.1) * (1 - gone)) * 1.08)
      }}><Coin color={i % 2 ? C.mint : undefined} /></Move>
    ))
  })
}

/** Five stars, one after another. */
function Reviews() {
  return [0, 1, 2, 3, 4].map(i => (
    <Move key={i} by={(g, time) => {
      const t = part(time, 5)
      const age = Math.max(0, t - 0.04 - i * 0.07) / 0.1
      const shown = Math.min(1, age) * (1 + Math.sin(Math.min(1.6, age) * Math.PI) * 0.35) * (1 - smoothstep(t, 0.92, 1))
      const angle = (i - 2) * 0.52
      g.position.set(Math.sin(angle) * 1.35, 0.25 + Math.cos(angle) * 1.15 + Math.sin(time * 1.6 + i) * 0.05, 0)
      g.rotation.set(0, (1 - Math.min(1, age)) * -4 + Math.sin(time * 1.2 + i * 0.7) * 0.35, -angle * 0.6)
      g.scale.setScalar(Math.max(0.001, shown) * (i === 2 ? 0.92 : 0.68))
    }}><Star /></Move>
  ))
}

/** People of the store. They greet each other in turn. */
function Team() {
  const COLORS = [C.green, '#E9A93A', C.deep, C.soft]
  return COLORS.map((color, i) => (
    <Move key={color} by={(g, time) => {
      const t = part(time, 3.2, -i * 0.13)
      const jump = Math.max(0, Math.sin(t / 0.2 * Math.PI)) * (t < 0.2 ? 1 : 0)
      g.position.set((i - 1.5) * 0.58, TOP + jump * 0.5, i % 3 ? 0.35 : -0.15)
      g.rotation.set(0, Math.sin(time * 0.9 + i * 1.7) * 0.5, t < 0.2 ? Math.sin(t * 30) * 0.12 : 0)
      g.scale.set(1, 1 + (t > 0.2 ? Math.sin((t - 0.2) * 40) * Math.exp(-(t - 0.2) * 22) * -0.18 : 0), 1)
    }}>
      <mesh position={[0, 0.4, 0]} castShadow><capsuleGeometry args={[0.24, 0.34, 10, 28]} /><Glass color={color} /></mesh>
      <mesh position={[0, 1.03, 0]} castShadow><sphereGeometry args={[0.23, 32, 20]} /><meshStandardMaterial color={C.white} roughness={0.35} /></mesh>
      {[-0.08, 0.08].map(x => <mesh key={x} position={[x, 1.06, 0.215]}><sphereGeometry args={[0.028, 10, 8]} /><meshStandardMaterial color={C.deep} /></mesh>)}
    </Move>
  ))
}

/** Stands on the piers where nothing else is. */
export function Tree() {
  return (
    <group position={[0, TOP, 0]}>
      <mesh position={[0, 0.17, 0]} castShadow><cylinderGeometry args={[0.3, 0.23, 0.34, 32]} /><meshStandardMaterial color={C.white} roughness={0.4} /></mesh>
      <mesh position={[0, 0.5, 0]}><cylinderGeometry args={[0.04, 0.05, 0.5, 10]} /><meshStandardMaterial color="#8A5A2B" /></mesh>
      <mesh position={[0, 1.0, 0]} castShadow><sphereGeometry args={[0.42, 32, 20]} /><Glass color={C.mint} /></mesh>
      <mesh position={[0.24, 1.25, 0.12]} castShadow><sphereGeometry args={[0.24, 24, 16]} /><Glass color={C.soft} /></mesh>
    </group>
  )
}

export const DIORAMAS: Record<Place, () => ReactNode> = {
  'sign-in': SignIn, shop: Shop, saved: Saved, basket: InTheBasket, payment: Payment, receipt: () => <Paper />, orders: Orders, settings: Settings,
  audit: Audit, store: Selling, products: Products, import: Import, sales: Selling, policy: Policy, pricing: Pricing,
  tax: () => <Paper><group position={[-0.42, 0.34, 0.16]} rotation={[Math.PI / 2, 0, 0]}><Coin color={C.mint} /></group></Paper>,
  payouts: Payouts, reviews: Reviews, team: Team,
}
