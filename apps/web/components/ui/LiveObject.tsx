'use client'

import { useEffect, useRef, ViewTransition } from 'react'
import { motion, useMotionValue, useSpring, useTransform } from 'framer-motion'
import Object3D, { type ObjectName } from './Object3D'
import { useStill } from '@/lib/still'

/** The object of a page. It turns towards the pointer, and changes into the object of the next page. */
export default function LiveObject({ name, size, className }: { name: ObjectName; size: number; className?: string }) {
  const box = useRef<HTMLDivElement>(null)
  const still = useStill()
  const [x, y] = [useMotionValue(0), useMotionValue(0)]
  const spring = { stiffness: 90, damping: 14 }
  const rotateY = useSpring(useTransform(x, [-1, 1], [-26, 26]), spring)
  const rotateX = useSpring(useTransform(y, [-1, 1], [20, -20]), spring)
  const shift = useSpring(useTransform(x, [-1, 1], [-10, 10]), spring)

  useEffect(() => {
    if (still || !window.matchMedia('(pointer: fine)').matches) return
    const follow = (event: PointerEvent) => {
      const area = box.current?.getBoundingClientRect()
      if (!area) return
      const side = (value: number) => Math.max(-1, Math.min(1, value))
      x.set(side((event.clientX - area.left - area.width / 2) / 500))
      y.set(side((event.clientY - area.top - area.height / 2) / 400))
    }
    window.addEventListener('pointermove', follow, { passive: true })
    return () => window.removeEventListener('pointermove', follow)
  }, [still, x, y])

  return (
    <ViewTransition name="page-object" share="page-object">
      <div ref={box} className="shrink-0 print:hidden" style={{ perspective: 600 }}>
        <motion.div style={{ rotateX, rotateY, x: shift }}><Object3D name={name} size={size} float className={className} /></motion.div>
      </div>
    </ViewTransition>
  )
}
