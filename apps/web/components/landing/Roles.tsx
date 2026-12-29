'use client'

import { useEffect, useRef, useState, type ReactNode } from 'react'
import { motion, useInView, useScroll, useTransform, type MotionValue } from 'framer-motion'
import { Pause, Play } from 'lucide-react'
import type { StaticImageData } from 'next/image'
import Words from './Words'
import { useStill } from '@/lib/still'

export interface Role { title: string; text: string; film: string; poster: StaticImageData; alt: string; look: string; action: ReactNode }

/** A recording of the real app. It plays while it is on the screen. */
function Film({ src, poster, alt }: { src: string; poster: StaticImageData; alt: string }) {
  const video = useRef<HTMLVideoElement>(null)
  const seen = useInView(video, { amount: 0.35 })
  const still = useStill()
  const [chosen, setChosen] = useState<boolean | null>(null)
  const playing = seen && (chosen ?? !still)
  useEffect(() => {
    if (playing) video.current?.play().catch(() => {}) // the browser may refuse, then the picture stays
    else video.current?.pause()
  }, [playing])
  return (
    <div className="relative">
      <video ref={video} src={src} poster={poster.src} aria-label={alt} width={1280} height={772} muted loop playsInline preload="none" className="role-film" />
      <button
        type="button" onClick={() => setChosen(!playing)} aria-label={playing ? 'Pause the recording' : 'Play the recording'}
        className="absolute right-3 bottom-3 w-11 h-11 rounded-full bg-[#06281F]/80 text-white flex items-center justify-center hover:bg-[#06281F] transition-colors"
      >
        {playing ? <Pause size={16} /> : <Play size={16} />}
      </button>
    </div>
  )
}

function RolePanel({ role, index, count, progress }: { role: Role; index: number; count: number; progress: MotionValue<number> }) {
  const own = useRef<HTMLDivElement>(null)
  const still = useStill()
  const { scrollYProgress } = useScroll({ target: own, offset: ['start end', 'start start'] })
  // The film stands up as its panel arrives. A covered panel moves back.
  const lean = useTransform(scrollYProgress, [0, 1], [38, 0])
  const lift = useTransform(scrollYProgress, [0, 1], [140, 0])
  const back = useTransform(progress, [index / count, 1], [1, 1 - (count - 1 - index) * 0.05])
  return (
    <div ref={own} className="lg:h-dvh lg:sticky lg:top-0 lg:flex lg:items-center lg:pt-[60px]" style={{ zIndex: index }}>
      <motion.article style={{ scale: still ? 1 : back }} className={`role-panel ${role.look}`}>
        <div className="relative">
          <h3 className="font-display text-5xl lg:text-7xl font-bold tracking-[-0.03em] leading-[0.95]"><Words text={role.title} /></h3>
          <p className="mt-4 text-base lg:text-lg leading-relaxed max-w-[38ch] opacity-90">{role.text}</p>
          {role.action}
        </div>
        <div style={{ perspective: 1300 }}>
          <motion.div style={{ rotateX: still ? 0 : lean, y: still ? 0 : lift }} className="origin-bottom">
            <Film src={role.film} poster={role.poster} alt={role.alt} />
          </motion.div>
        </div>
      </motion.article>
    </div>
  )
}

/** One panel per role. Each slides over the one before it. */
export default function Roles({ roles }: { roles: Role[] }) {
  const box = useRef<HTMLDivElement>(null)
  const { scrollYProgress } = useScroll({ target: box, offset: ['start start', 'end end'] })
  return (
    <div ref={box} className="relative space-y-6 lg:space-y-0 px-3 sm:px-6">
      {roles.map((role, i) => <RolePanel key={role.title} role={role} index={i} count={roles.length} progress={scrollYProgress} />)}
    </div>
  )
}
