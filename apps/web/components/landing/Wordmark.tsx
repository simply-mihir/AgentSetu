'use client'

import { useRef } from 'react'
import { motion, useScroll, useTransform } from 'framer-motion'
import { useStill } from '@/lib/still'

/** The name, as wide as the page. It rises out of the water, and all of it shows at the end of the page. */
export default function Wordmark() {
  const box = useRef<HTMLDivElement>(null)
  const still = useStill()
  const { scrollYProgress } = useScroll({ target: box, offset: ['start end', 'end end'] })
  const y = useTransform(scrollYProgress, [0, 1], ['70%', '0%'])
  return (
    <div ref={box} aria-hidden="true" className="overflow-hidden select-none">
      <motion.p style={{ y: still ? 0 : y }} className="font-display font-bold text-center leading-none pt-[0.06em] pb-[0.1em] tracking-[-0.045em] text-[21.6vw] text-[#A5EBD3]">AgentSetu</motion.p>
    </div>
  )
}
