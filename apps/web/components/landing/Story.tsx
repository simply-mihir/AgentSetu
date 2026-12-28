'use client'

import { useRef, type ReactNode } from 'react'
import { useInView, useScroll } from 'framer-motion'
import SceneStage from './SceneStage'

const STEPS = [
  {
    title: 'The agent finds. It does not pay.',
    text: 'Ask in your own words. The agent turns that into a search and ranks what stores really have in stock. It never holds your card.',
  },
  {
    title: 'Rules decide, not the model.',
    text: 'Stock, stores, categories and spending limits are checked by plain code in a fixed order. No prompt can change the answer.',
  },
  {
    title: 'Permission for one purchase.',
    text: 'An approval fits one product, price and quantity. It works once, then expires. Razorpay takes the payment, simulated in this demo.',
  },
  {
    title: 'Every step leaves a seal.',
    text: 'Each event is sealed together with the one before it. If someone edits the history, the receipt says so.',
  },
]

/** The hero and the four steps, next to one 3D scene that follows the scroll. */
export default function Story({ children }: { children: ReactNode }) {
  const box = useRef<HTMLDivElement>(null)
  const { scrollYProgress } = useScroll({ target: box, offset: ['start start', 'end end'] })
  const visible = useInView(box)

  return (
    <div ref={box} className="relative">
      {/* Fills the window behind the text. On a phone it stays at the top and the text moves under it. */}
      <div className="story-stage sticky top-[61px] z-10 lg:z-0 h-[36svh] lg:h-[calc(100dvh-61px)]">
        <SceneStage progress={scrollYProgress} active={visible} />
      </div>

      <div className="max-w-7xl mx-auto px-6 lg:-mt-[calc(100dvh-61px)] relative pointer-events-none">
        <div className="lg:w-[43%] pointer-events-auto">
          <section className="lg:min-h-[calc(100dvh-61px)] pt-6 pb-20 lg:py-10 flex flex-col justify-center">{children}</section>
          <div id="how-it-works" className="scroll-mt-16">
            <h2 className="sr-only">How it works</h2>
            {STEPS.map(step => (
              <section key={step.title} className="min-h-[62svh] lg:min-h-[85dvh] flex flex-col justify-center">
                <h3 className="text-3xl lg:text-5xl font-bold tracking-tight leading-[1.08] text-[var(--text-primary)] text-balance">{step.title}</h3>
                <p className="mt-5 text-base lg:text-lg leading-relaxed text-[var(--text-secondary)] max-w-[46ch]">{step.text}</p>
              </section>
            ))}
          </div>
        </div>
      </div>
    </div>
  )
}
