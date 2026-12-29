'use client'

import type { PointerEvent, ReactNode } from 'react'
import { motion, useReducedMotion, useSpring } from 'framer-motion'

const PULL = { stiffness: 220, damping: 16, mass: 0.6 }

/** Pulls its button towards the mouse, from a little outside its edge. */
export default function Magnetic({ children, className = '' }: { children: ReactNode; className?: string }) {
  const still = useReducedMotion()
  const x = useSpring(0, PULL), y = useSpring(0, PULL)
  const pull = (event: PointerEvent<HTMLElement>) => {
    if (still || event.pointerType !== 'mouse') return
    const box = event.currentTarget.getBoundingClientRect() // does not move, only the inner part does
    x.set((event.clientX - box.left - box.width / 2) * 0.3)
    y.set((event.clientY - box.top - box.height / 2) * 0.4)
  }
  return (
    <span onPointerMove={pull} onPointerLeave={() => { x.set(0); y.set(0) }} className={`inline-block p-4 -m-4 ${className}`}>
      <motion.span style={{ x, y }} className="inline-block">{children}</motion.span>
    </span>
  )
}
