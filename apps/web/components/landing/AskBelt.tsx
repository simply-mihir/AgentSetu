'use client'

import { useRef } from 'react'
import { useInView } from 'framer-motion'
import Object3D, { type ObjectName } from '@/components/ui/Object3D'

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
            <button key={text} type="button" tabIndex={copy ? -1 : undefined} disabled={disabled} onClick={() => onAsk(text)} className="ask-parcel group">
              <Object3D name={object} size={92} className="transition-transform duration-500 group-hover:-translate-y-3 group-hover:rotate-6 group-hover:scale-110" />
              {text}
            </button>
          ))}
        </div>
      ))}
    </div>
  )
}
