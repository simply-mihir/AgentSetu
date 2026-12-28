'use client'

import { motion } from 'framer-motion'

const word = {
  hidden: { y: '110%', rotate: 5 },
  shown: (i: number) => ({ y: '0%', rotate: 0, transition: { duration: 0.7, delay: i * 0.045, ease: [0.16, 1, 0.3, 1] } }),
}

/** Text whose words rise from behind an edge when `shown`, or when it comes into view. */
export default function Words({ text, shown }: { text: string; shown?: boolean }) {
  const when = shown === undefined
    ? { whileInView: 'shown', viewport: { once: true, amount: 0.6 } }
    : { animate: shown ? 'shown' : 'hidden' }
  return (
    <motion.span initial="hidden" {...when}>
      {text.split(' ').map((part, i) => (
        <span key={i}>
          <span className="inline-block overflow-hidden align-top pb-[0.12em] -mb-[0.12em]">
            <motion.span className="inline-block origin-bottom-left" variants={word} custom={i}>{part}</motion.span>
          </span>{' '}
        </span>
      ))}
    </motion.span>
  )
}
