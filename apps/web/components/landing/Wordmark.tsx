'use client'

import { useRef } from 'react'
import { motion, useScroll, useTransform } from 'framer-motion'
import { useStill } from '@/lib/still'

/** The name, as wide as the page. It rises out of the water at the end. */
export default function Wordmark() {
  const box = useRef<HTMLDivElement>(null)
  const still = useStill()
  const { scrollYProgress } = useScroll({ target: box, offset: ['start end', 'end end'] })
  const y = useTransform(scrollYProgress, [0, 1], ['70%', '12%'])
  return (
    <div ref={box} aria-hidden="true" className="overflow-hidden select-none">
      <motion.p style={{ y: still ? '12%' : y }} className="font-display font-bold text-center leading-[0.86] tracking-[-0.045em] text-[21.6vw] text-[#A5EBD3]">AgentSetu</motion.p>
    </div>
  )
}
