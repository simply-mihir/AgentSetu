'use client'

import { motion } from 'framer-motion'
import Object3D from '@/components/ui/Object3D'

const PLACES = { gate: '50%', store: '88%' }

/** The order on its way: it waits at the gate for the payment, then goes to the store. */
export default function Journey({ paid }: { paid: boolean }) {
  const place = paid ? 'store' : 'gate'
  return (
    <div className="journey" aria-hidden="true">
      <motion.span className="journey-road" initial={{ scaleX: 0 }} animate={{ scaleX: 1 }} transition={{ duration: 0.8, ease: [0.16, 1, 0.3, 1] }} />
      <span className="journey-stop" style={{ left: '12%' }}><Object3D name="agent" size={60} /></span>
      <span className="journey-stop" style={{ left: '50%' }}><Object3D name="gate" size={72} /></span>
      <motion.span
        className="journey-stop" style={{ left: '88%' }}
        animate={paid ? { scaleY: [1, 1, 0.82, 1.12, 1], scaleX: [1, 1, 1.12, 0.94, 1] } : {}} transition={{ duration: 1.7, times: [0, 0.6, 0.7, 0.85, 1] }}
      >
        <Object3D name="store" size={72} />
      </motion.span>
      <motion.span className="absolute bottom-3 inset-x-0 flex" initial={{ x: '12%' }} animate={{ x: PLACES[place] }} transition={{ duration: 1.1, ease: [0.65, 0, 0.35, 1] }}>
        <motion.span className="-ml-5" animate={{ y: [0, -14, 0, -10, 0], opacity: paid ? [1, 1, 1, 0] : 1 }} transition={{ duration: 1.1 }}><Object3D name="parcel" size={40} /></motion.span>
      </motion.span>
      {paid && [0, 1, 2].map(i => (
        <motion.span key={i} className="journey-stop" style={{ left: `${84 + i * 4}%` }} initial={{ y: 0, opacity: 0 }}
          animate={{ y: [-10, -74 - (i % 2) * 14], opacity: [0, 1, 1, 0], rotate: (i - 1) * 40 }} transition={{ delay: 1 + i * 0.12, duration: 1.1, ease: 'easeOut' }}>
          <Object3D name="coins" size={30} />
        </motion.span>
      ))}
    </div>
  )
}
