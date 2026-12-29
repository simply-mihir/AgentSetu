'use client'

import { useEffect, useRef } from 'react'
import { useStill } from '@/lib/still'

/** A heading whose letters rise one after another. They grow wider and heavier near the pointer. */
export default function KineticTitle({ lines, className = '' }: { lines: { text: string; className?: string }[]; className?: string }) {
  const title = useRef<HTMLHeadingElement>(null)
  const still = useStill()

  useEffect(() => {
    if (still || !window.matchMedia('(pointer: fine)').matches) return
    const letters = [...title.current!.querySelectorAll<HTMLElement>('.kinetic-letter')]
    const near = letters.map(() => 0)
    let [x, y, frame] = [-9999, -9999, 0]
    const draw = () => {
      let moving = false
      // Read every place first, then write, so that the browser lays the text out once.
      const goals = letters.map(letter => {
        const box = letter.getBoundingClientRect()
        const distance = Math.hypot(box.left + box.width / 2 - x, (box.top + box.height / 2 - y) * 0.8)
        return Math.max(0, 1 - distance / 230)
      })
      goals.forEach((goal, i) => {
        const step = (goal - near[i]) * 0.16
        if (Math.abs(step) < 0.002) return
        moving = true
        near[i] += step
        letters[i].style.fontVariationSettings = `"wdth" ${86 + near[i] * 39}, "wght" ${640 + near[i] * 160}`
      })
      frame = moving ? requestAnimationFrame(draw) : 0
    }
    const follow = (event: PointerEvent) => {
      [x, y] = [event.clientX, event.clientY]
      const box = title.current!.getBoundingClientRect()
      const close = y < box.bottom + 260 && y > box.top - 260
      if (!frame && (close || near.some(value => value > 0.01))) frame = requestAnimationFrame(draw)
    }
    window.addEventListener('pointermove', follow, { passive: true })
    return () => { window.removeEventListener('pointermove', follow); cancelAnimationFrame(frame) }
  }, [still])

  return (
    <h1 ref={title} aria-label={lines.map(line => line.text).join(' ')} className={`kinetic-title ${className}`}>
      {lines.map((line, l) => (
        <span key={line.text} aria-hidden="true" className={`block whitespace-nowrap ${line.className ?? ''}`}>
          {line.text.split(' ').map((word, w) => (
            <span key={w}>
              <span className="kinetic-word">
                {[...word].map((letter, i) => <span key={i} className="kinetic-letter" style={{ animationDelay: `${(l * 3 + w) * 90 + i * 22}ms` }}>{letter}</span>)}
              </span>{' '}
            </span>
          ))}
        </span>
      ))}
    </h1>
  )
}
