'use client'

import { useCallback, useEffect, useRef, useState, type FocusEvent, type ReactNode } from 'react'
import { AnimatePresence, motion, useInView, useMotionValueEvent, useScroll } from 'framer-motion'
import { Check } from 'lucide-react'
import SceneStage from './SceneStage'
import Words from './Words'
import { CEILING, EXAMPLE_LIMIT, Traffic, WORDS, decide } from './traffic'
import { useStill } from '@/lib/still'

const EXAMPLES = [120, 349, 898, 1240, 2199]
const TONES = { pay: 'verdict-pay', wait: 'verdict-wait', refuse: 'verdict-refuse' }
const rupees = (value: number) => `₹${value.toLocaleString('en-IN')}`

/** The limit that decides which orders on the bridge pass by themselves. */
function LimitControl({ onChange }: { onChange: (limit: number) => void }) {
  const [limit, setLimit] = useState(EXAMPLE_LIMIT)
  return (
    <div className="mt-7 max-w-md">
      <div className="flex items-baseline justify-between gap-4">
        <label htmlFor="example-limit" className="font-semibold text-[var(--text-primary)]">Buy without asking, up to</label>
        <output htmlFor="example-limit" className="font-display text-4xl font-bold tabular-nums text-[var(--accent)]">{rupees(limit)}</output>
      </div>
      <input
        id="example-limit" type="range" min={0} max={CEILING} step={50} value={limit}
        onChange={event => { const next = Number(event.target.value); setLimit(next); onChange(next) }}
        className="rule-slider w-full mt-3"
        style={{ background: `linear-gradient(90deg, var(--mint) calc(16px + (100% - 32px) * ${limit / CEILING}), #F6C667 0)` }}
      />
      <ul role="status" aria-label="Example orders" className="mt-5 flex flex-wrap gap-2">
        {EXAMPLES.map(price => {
          const verdict = decide(price, limit)
          return (
            <li key={price} className={`verdict ${TONES[verdict]}`}>
              <b className="font-bold">{rupees(price)}</b>{' '}
              <AnimatePresence mode="popLayout" initial={false}>
                <motion.span key={verdict} initial={{ y: 14, opacity: 0 }} animate={{ y: 0, opacity: 1 }} exit={{ y: -14, opacity: 0 }} transition={{ duration: 0.22 }} className="inline-block">
                  {WORDS[verdict]}
                </motion.span>
              </AnimatePresence>
            </li>
          )
        })}
      </ul>
    </div>
  )
}

/** The hero and four steps. They change in place while the camera moves through one 3D scene. */
export default function Story({ children }: { children: ReactNode }) {
  const box = useRef<HTMLDivElement>(null)
  const { scrollYProgress } = useScroll({ target: box, offset: ['start start', 'end end'] })
  const visible = useInView(box)
  const still = useStill()
  const [traffic] = useState(() => new Traffic())
  const [step, setStep] = useState(0)
  const [waiting, setWaiting] = useState<number | null>(null)
  const [approved, setApproved] = useState(0)

  useMotionValueEvent(scrollYProgress, 'change', value => setStep(Math.round(value * 4)))
  useEffect(() => { traffic.set({ manual: step === 3 }) }, [traffic, step])
  useEffect(() => traffic.listen({ onWaiting: setWaiting }), [traffic])
  const setLimit = useCallback((limit: number) => { traffic.set({ limit }) }, [traffic])

  const steps: { title: string; text: string; extra?: ReactNode }[] = [
    {
      title: 'The agent finds. It does not pay.',
      text: 'Ask in your own words. The agent ranks what stores really have in stock. It never holds your card.',
    },
    {
      title: 'Rules decide, not the model.',
      text: `Plain code checks every order. No prompt can change the answer. Move the limit and watch the gate. Above ${rupees(CEILING)}, orders are always refused.`,
      extra: <LimitControl onChange={setLimit} />,
    },
    {
      title: 'Permission for one purchase.',
      text: 'It covers one product, price and quantity, works once, and expires. Approve the order that hovers at the gate.',
      extra: (
        <div className="mt-7 flex items-center gap-4 min-h-14">
          <button type="button" disabled={waiting === null} onClick={() => { traffic.approve(); setApproved(count => count + 1) }} className="btn-primary text-base py-3.5 px-6">
            <Check size={18} /> {waiting === null ? 'No order is waiting' : `Approve ${rupees(waiting)}`}
          </button>
          <span role="status" className="text-sm font-medium text-[var(--text-secondary)]">{approved > 0 && `You approved ${approved}.`}</span>
        </div>
      ),
    },
    {
      title: 'Every step leaves a seal.',
      text: 'Each event is sealed together with the one before it. If someone edits the history, the receipt says so.',
    },
  ]

  /** Every step is in the page, so the keyboard can reach a hidden one. Then the page goes there. */
  const reveal = (index: number) => (event: FocusEvent) => {
    if (step === index || !event.target.matches(':focus-visible')) return
    const area = box.current!
    const top = area.getBoundingClientRect().top + window.scrollY
    window.scrollTo({ top: top + (area.offsetHeight - window.innerHeight) * index / 4, behavior: 'instant' })
  }
  const panel = (index: number) => ({
    className: `story-panel ${step === index ? '' : 'story-panel-off'}`,
    onFocus: reveal(index),
    animate: { opacity: step === index ? 1 : 0, y: still || step === index ? 0 : index < step ? -46 : 46 },
    transition: { duration: still ? 0 : 0.45, ease: [0.16, 1, 0.3, 1] as const },
  })

  return (
    <div ref={box} className="relative h-[520svh]">
      <div id="how-it-works" className="absolute top-[20%]" />
      <div id="features" className="absolute top-[40.4%]" />
      <div className="story-stage sticky top-0 h-svh overflow-hidden">
        <SceneStage progress={scrollYProgress} active={visible} traffic={traffic} />
        <div className="story-veil" aria-hidden="true" />
        <div className="relative max-w-[1400px] h-full mx-auto pointer-events-none">
          <motion.section initial={false} {...panel(0)}>{children}</motion.section>
          <h2 className="sr-only">How it works</h2>
          {steps.map((item, i) => (
            <motion.section key={item.title} initial={false} {...panel(i + 1)}>
              <h3 className="font-display text-[2.6rem] sm:text-6xl lg:text-[4.6rem] font-bold leading-[0.94] tracking-[-0.03em] text-[var(--text-primary)] max-w-[11ch]">
                <Words text={item.title} shown={step === i + 1} />
              </h3>
              <p className="mt-4 text-base lg:text-lg leading-relaxed text-[#2F3F39] max-w-[42ch]">{item.text}</p>
              {item.extra}
            </motion.section>
          ))}
        </div>
      </div>
    </div>
  )
}
