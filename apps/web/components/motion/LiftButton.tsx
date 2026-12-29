'use client'

import { useEffect, useRef, type ButtonHTMLAttributes, type PointerEvent, type ReactNode } from 'react'
import { motion, useReducedMotion, useSpring } from 'framer-motion'
import Object3D, { type ObjectName } from '@/components/ui/Object3D'

const SPRING = { stiffness: 260, damping: 13, mass: 0.7 }
const REST = 5 // px above the button while the pointer stays on it
const clamp = (value: number, limit: number) => Math.max(-limit, Math.min(limit, value))

type Props = ButtonHTMLAttributes<HTMLButtonElement> & { art: ObjectName; size: number; children: ReactNode }

/** Its object is thrown up by a passing pointer. A faster one throws it higher, and tilts it the way it went. */
export default function LiftButton({ art, size, children, ...button }: Props) {
  const still = useReducedMotion()
  const y = useSpring(0, SPRING), rotate = useSpring(0, SPRING), scale = useSpring(1, SPRING)
  const last = useRef({ x: 0, y: 0, at: 0 })
  const settle = useRef<ReturnType<typeof setTimeout>>(undefined)
  useEffect(() => () => clearTimeout(settle.current), [])

  const rest = (height: number) => { y.set(-height); rotate.set(0); scale.set(1) }
  const move = (event: PointerEvent) => {
    if (still) return
    const { x: fromX, y: fromY, at } = last.current, ms = event.timeStamp - at
    if (ms < 8) return
    last.current = { x: event.clientX, y: event.clientY, at: event.timeStamp }
    if (ms > 120) return // it only just arrived, so there is no speed yet
    const vx = (event.clientX - fromX) / ms, speed = Math.min(1, Math.hypot(vx, (event.clientY - fromY) / ms) / 2) // 2 px per ms is a fast flick
    y.set(-(REST + speed * size * 0.45))
    rotate.set(clamp(vx * 12, 22))
    scale.set(1 + speed * 0.12)
    clearTimeout(settle.current)
    settle.current = setTimeout(() => rest(REST), 90)
  }
  return (
    <button type="button" {...button} onPointerMove={move} onPointerLeave={() => { clearTimeout(settle.current); rest(0) }}>
      <motion.span style={{ y, rotate, scale }} className="block shrink-0"><Object3D name={art} size={size} /></motion.span>
      {children}
    </button>
  )
}
