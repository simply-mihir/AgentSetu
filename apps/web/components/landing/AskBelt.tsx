'use client'

import { useRef } from 'react'
import { useInView } from 'framer-motion'
import LiftButton from '@/components/motion/LiftButton'
import type { ObjectName } from '@/components/ui/Object3D'

const ASKS: [object: ObjectName, text: string][] = [
  ['jar', 'organic honey under ₹500'], ['cable', 'fast charging cable'], ['bowl', 'garam masala under ₹200'],
  ['parcel', 'wireless earbuds under ₹1,000'], ['shelf', 'spice combo box'], ['basket', 'almonds, best price'],
]

/** Requests that move past like parcels on a belt. Each one starts the demo with its text. */
export default function AskBelt({ onAsk, disabled }: { onAsk: (text: string) => void; disabled: boolean }) {
  const belt = useRef<HTMLDivElement>(null)
  const seen = useInView(belt, { margin: '200px' }) // out of sight it would only cost power
  return (
    <div ref={belt} className={`ask-belt ${seen ? 'ask-belt-on' : ''}`} role="group" aria-label="Example requests">
      {[0, 1].map(copy => (
        <div key={copy} className="ask-belt-half" aria-hidden={copy === 1}>
          {ASKS.map(([object, text]) => (
            <LiftButton key={text} art={object} size={92} tabIndex={copy ? -1 : undefined} disabled={disabled} onClick={() => onAsk(text)} className="ask-parcel">
              {text}
            </LiftButton>
          ))}
        </div>
      ))}
    </div>
  )
}
