'use client'

import { useEffect, useRef } from 'react'
import { animate } from 'framer-motion'
import { useStill } from '@/lib/still'

/** Counts up to the first number of a text such as "₹9,951" or "82/100". */
export default function CountUp({ value }: { value: string | number }) {
  const text = String(value)
  const node = useRef<HTMLSpanElement>(null)
  const still = useStill()
  useEffect(() => {
    const [, before, digits, after] = text.match(/^(\D*)([\d,]+)(.*)$/) ?? []
    const goal = Number(digits?.replaceAll(',', ''))
    if (still || !goal) return
    const run = animate(0, goal, {
      duration: 1.1, ease: [0.16, 1, 0.3, 1],
      onUpdate: now => { if (node.current) node.current.textContent = `${before}${Math.round(now).toLocaleString('en-IN')}${after}` },
      onComplete: () => { if (node.current) node.current.textContent = text },
    })
    return () => run.stop()
  }, [text, still])
  return <span ref={node} className="tabular-nums">{text}</span>
}
