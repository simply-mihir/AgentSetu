'use client'

import { useEffect, useMemo, useRef } from 'react'
import { useFrame } from '@react-three/fiber'
import * as THREE from 'three'
import { Parcel, C } from '@/components/three/models'
import { deckAngle, deckX, deckY } from './deck'
import { SEA } from './Sea'
import { CHECK, WORDS, outcome, type Order, type Traffic, type Verdict } from './traffic'

const COLORS: Record<Verdict | 'new', string> = { new: '#17231F', pay: '#0F7263', wait: '#8A5A00', refuse: '#B32C3E' }
const RIBBONS: Record<Verdict | 'new', THREE.Color> = {
  new: new THREE.Color(C.green), pay: new THREE.Color(C.mint), wait: new THREE.Color('#F2A51E'), refuse: new THREE.Color('#E5505F'),
}
const { clamp, smoothstep } = THREE.MathUtils
const screen = new THREE.Vector3()

/** The price above an order, drawn again when its verdict is known. */
class Tag {
  canvas = Object.assign(document.createElement('canvas'), { width: 384, height: 96 })
  texture = new THREE.CanvasTexture(this.canvas)
  private shown = ''
  constructor() { this.texture.colorSpace = THREE.SRGBColorSpace }
  draw(order: Order) {
    const { price } = order
    const verdict = outcome(order)
    const text = `₹${price.toLocaleString('en-IN')}${verdict ? ` ${WORDS[verdict]}` : ''}`
    if (text === this.shown) return
    this.shown = text
    const g = this.canvas.getContext('2d')
    if (!g) return
    g.clearRect(0, 0, 384, 96)
    g.font = `700 54px ${getComputedStyle(document.documentElement).getPropertyValue('--font-anek') || 'sans-serif'}, sans-serif`
    const width = g.measureText(text).width + 52
    g.fillStyle = verdict ? COLORS[verdict] : '#FCFEFD'
    g.beginPath()
    g.roundRect((384 - width) / 2, 8, width, 80, 24)
    g.fill()
    g.fillStyle = verdict ? '#FCFEFD' : COLORS.new
    g.textAlign = 'center'
    g.textBaseline = 'middle'
    g.fillText(text, 192, 52)
    this.texture.needsUpdate = true
  }
}

function OrderBox({ order, stepRef, still, onApprove }: { order: Order; stepRef: React.RefObject<number>; still: boolean; onApprove: () => void }) {
  const group = useRef<THREE.Group>(null)
  const ring = useRef<THREE.Mesh>(null)
  const label = useRef<THREE.SpriteMaterial>(null)
  const ribbon = useMemo(() => new THREE.MeshStandardMaterial({ color: C.green, roughness: 0.4 }), [])
  const tag = useMemo(() => new Tag(), [])
  useEffect(() => () => { tag.texture.dispose(); ribbon.dispose() }, [tag, ribbon])

  useFrame(({ clock, camera, size: view }, delta) => {
    const { phase, age, t } = order
    const box = group.current!
    box.visible = phase !== 'off'
    if (!box.visible) return
    tag.draw(order)
    ribbon.color.lerp(RIBBONS[outcome(order) ?? 'new'], still ? 1 : Math.min(1, delta * 8))

    const time = still ? 0 : clock.elapsedTime
    let [x, y, z, size, roll] = [deckX(t), deckY(t) + 0.3, 0, 1, deckAngle(t)]
    if (phase === 'come' || phase === 'go') y += Math.abs(Math.sin(t * 60)) * 0.07 // it hops from plank to plank
    if (phase === 'come' && t < 0.06) size = 0.2 + 0.8 * smoothstep(t, 0, 0.06)
    if (phase === 'go' && t > 0.93) size = 1 - smoothstep(t, 0.93, 1) * 0.85

    // Above the deck, in front of the gate.
    const [hx, hy, hz] = [-0.75 + order.place * 1.5, 2.15 + order.place * 0.5 + Math.sin(time * 1.7 + order.place * 2) * 0.08, 1.75]
    const up = phase === 'lift' ? smoothstep(age, 0, 0.7) : phase === 'hover' || phase === 'fade' ? 1 : phase === 'land' ? 1 - smoothstep(age, 0, 0.6) : 0
    if (up > 0) { x += (hx - x) * up; y += (hy - y) * up; z = hz * up; roll *= 1 - up }
    if (phase === 'fade') size = 1 - age / 0.5
    if (phase === 'fall') {
      const drop = Math.max(0, age - 0.18)
      y = Math.max(y - 4.6 * drop * drop, SEA + 0.05)
      if (y <= SEA + 0.06) { y += Math.sin(age * 5) * 0.06 - Math.max(0, age - 1.5) * 0.6; roll = Math.sin(age * 3) * 0.4 }
      else roll += drop * 2.2
    }
    box.position.set(x, y, z)
    box.rotation.set(phase === 'fall' ? Math.max(0, age - 0.18) * 1.1 : 0, up * time * 0.7, roll)
    box.scale.setScalar(Math.max(size, 0.001) * (1 + up * 0.12))

    // In the steps of a wide window, the text is on the left. Prices fade out before they reach it.
    screen.copy(box.position).project(camera)
    label.current!.opacity = view.width < 1024 || stepRef.current < 0.5 ? 1 : smoothstep(screen.x, -0.2, 0)

    const show = phase === 'lift' || phase === 'hover' ? up : order.approved && (phase === 'land' || phase === 'go') ? 1 : 0
    ring.current!.scale.setScalar(Math.max(0.001, show))
    ring.current!.rotation.set(Math.PI / 2 + Math.sin(time * 1.3) * 0.25, Math.cos(time * 1.1) * 0.25, 0)
    ;(ring.current!.material as THREE.MeshStandardMaterial).color.copy(RIBBONS[order.approved ? 'pay' : 'wait'])
  })

  return (
    <group ref={group} visible={false}>
      <group
        onClick={onApprove}
        onPointerOver={() => { if (order.phase === 'hover') document.body.style.cursor = 'pointer' }}
        onPointerOut={() => { document.body.style.cursor = '' }}
      >
        <Parcel ribbon={ribbon} />
      </group>
      <mesh ref={ring}><torusGeometry args={[0.52, 0.04, 12, 48]} /><meshStandardMaterial roughness={0.3} /></mesh>
      <sprite position={[0, 0.72, 0]} scale={[1.6, 0.4, 1]}><spriteMaterial ref={label} map={tag.texture} transparent depthTest={false} /></sprite>
    </group>
  )
}

export function Orders({ traffic, stepRef, still }: { traffic: Traffic; stepRef: React.RefObject<number>; still: boolean }) {
  return traffic.orders.map((order, i) => (
    <OrderBox key={i} order={order} stepRef={stepRef} still={still} onApprove={() => { if (order.phase === 'hover') { document.body.style.cursor = ''; traffic.approve(order) } }} />
  ))
}

const DROPS = 26

/** Drops that fly up where a refused order hits the water. */
export function Splash({ hit }: { hit: React.RefObject<number> }) {
  const drops = useRef<THREE.InstancedMesh>(null)
  const o = useMemo(() => new THREE.Object3D(), [])
  useFrame(({ clock }) => {
    const age = clock.elapsedTime - hit.current
    drops.current!.visible = age < 1.2
    if (age >= 1.2) return
    for (let i = 0; i < DROPS; i++) {
      const angle = i * 2.4
      const speed = 0.6 + (i * 0.37) % 1.1
      o.position.set(deckX(CHECK) + Math.cos(angle) * speed * age, SEA + (3.1 + (i * 0.53) % 1.8) * age - 4.6 * age * age, Math.sin(angle) * speed * age)
      o.scale.setScalar(o.position.y < SEA ? 0 : 0.045 + (i % 4) * 0.018)
      o.updateMatrix()
      drops.current!.setMatrixAt(i, o.matrix)
    }
    drops.current!.instanceMatrix.needsUpdate = true
  })
  return (
    <instancedMesh ref={drops} args={[undefined, undefined, DROPS]} frustumCulled={false} visible={false}>
      <sphereGeometry args={[1, 10, 8]} /><meshStandardMaterial color="#DDFBF1" roughness={0.1} />
    </instancedMesh>
  )
}

/** The store jumps, and a coin rises from it, when an order arrives. */
export function Sales({ sold, children }: { sold: React.RefObject<number>; children: React.ReactNode }) {
  const store = useRef<THREE.Group>(null)
  const coin = useRef<THREE.Mesh>(null)
  useFrame(({ clock }) => {
    const age = clock.elapsedTime - sold.current
    const jump = age < 0.7 ? Math.sin(age * 18) * Math.exp(-age * 5) * 0.16 : 0
    store.current!.scale.set(1 - jump, 1 + jump, 1 - jump)
    const live = clamp(age / 1.3, 0, 1)
    coin.current!.visible = live < 1
    coin.current!.position.y = 1.2 + 1.7 * (1 - (1 - live) ** 2)
    coin.current!.rotation.set(Math.PI / 2, 0, live * 9)
    coin.current!.scale.setScalar(Math.max(0.001, Math.sin(Math.min(1, live * 1.15) * Math.PI) ** 0.5 || 0.001))
  })
  return (
    <group>
      <group ref={store}>{children}</group>
      <mesh ref={coin} visible={false} castShadow>
        <cylinderGeometry args={[0.24, 0.24, 0.07, 40]} /><meshStandardMaterial color="#F2A51E" roughness={0.25} metalness={0.35} />
      </mesh>
    </group>
  )
}
