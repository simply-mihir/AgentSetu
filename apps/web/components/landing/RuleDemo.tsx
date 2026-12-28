'use client'

import { useState } from 'react'
import { Ban, CheckCircle2, UserCheck } from 'lucide-react'

const AUTOMATIC = 500
const CEILING = 1500
const LEAST = 49
const MOST = 2499

/** Where an amount is on the slider. The middle of its 32 pixel handle stops 16 pixels before each end. */
const place = (value: number) => `calc(16px + (100% - 32px) * ${(value - LEAST) / (MOST - LEAST)})`
const TRACK = `linear-gradient(90deg, var(--soft-mint) ${place(AUTOMATIC)}, #F1CE84 ${place(AUTOMATIC)} ${place(CEILING)}, #EFA9B0 ${place(CEILING)})`

/** Rules 8 and 9 of services/api/policy/engine.py, with example limits. */
function decide(amount: number) {
  if (amount > CEILING) return { icon: Ban, tone: 'danger', title: 'Refused', text: `Above the ceiling of ₹${CEILING.toLocaleString('en-IN')}. Approval cannot override it.` }
  if (amount > AUTOMATIC) return { icon: UserCheck, tone: 'warning', title: 'Waits for you', text: `Above the automatic limit of ₹${AUTOMATIC}. A person has to approve it.` }
  return { icon: CheckCircle2, tone: 'success', title: 'May be paid', text: `Within the automatic limit of ₹${AUTOMATIC}. The payment link is created.` }
}

export default function RuleDemo() {
  const [amount, setAmount] = useState(449)
  const { icon: Icon, tone, title, text } = decide(amount)
  return (
    <div className="neo-card p-6 sm:p-10">
      <label htmlFor="order-amount" className="text-sm font-medium text-[var(--text-secondary)]">Order total</label>
      <p className="text-5xl sm:text-7xl font-bold tracking-tight tabular-nums text-[var(--text-primary)] mt-1">₹{amount.toLocaleString('en-IN')}</p>

      <input
        id="order-amount" type="range" min={LEAST} max={MOST} step={50} value={amount} onChange={event => setAmount(Number(event.target.value))}
        aria-valuetext={`₹${amount}: ${title}`} className="rule-slider w-full mt-8" style={{ background: TRACK }}
      />
      <div className="relative h-10 mt-2 text-xs text-[var(--text-secondary)]">
        <span className="absolute -translate-x-1/2 text-center" style={{ left: place(AUTOMATIC) }}>₹{AUTOMATIC}<br />automatic</span>
        <span className="absolute -translate-x-1/2 text-center" style={{ left: place(CEILING) }}>₹{CEILING.toLocaleString('en-IN')}<br />ceiling</span>
      </div>

      <div role="status" className="mt-6 flex items-start gap-4 rounded-2xl p-5 transition-colors duration-300" style={{ background: `var(--${tone}-bg)` }}>
        <Icon size={26} className="shrink-0 mt-0.5" style={{ color: `var(--${tone})` }} />
        <div>
          <p className="text-lg font-semibold text-[var(--text-primary)]">{title}</p>
          <p className="text-sm text-[var(--text-secondary)] mt-0.5">{text}</p>
        </div>
      </div>
    </div>
  )
}
