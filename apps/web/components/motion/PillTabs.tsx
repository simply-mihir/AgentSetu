'use client'

import { useId } from 'react'
import { motion } from 'framer-motion'

interface Props<T extends string | number> { label: string; options: readonly (readonly [value: T, text: string])[]; value: T; onChange: (value: T) => void }

/** A few choices in a row. The pill behind the chosen one glides to the next. */
export default function PillTabs<T extends string | number>({ label, options, value, onChange }: Props<T>) {
  const id = useId()
  return (
    <div role="group" aria-label={label} className="inline-flex p-1 rounded-[var(--radius-md)] bg-[var(--surface-muted)]">
      {options.map(([option, text]) => (
        <button
          key={option} type="button" aria-pressed={value === option} onClick={() => onChange(option)}
          className={`relative px-3.5 py-1.5 text-[13px] font-medium rounded-[7px] transition-colors ${value === option ? 'text-[var(--text-primary)]' : 'text-[var(--text-secondary)] hover:text-[var(--text-primary)]'}`}
        >
          {value === option && (
            <motion.span layoutId={id} transition={{ type: 'spring', stiffness: 420, damping: 32 }} className="absolute inset-0 rounded-[7px] bg-[var(--surface)] shadow-sm" />
          )}
          <span className="relative z-10">{text}</span>
        </button>
      ))}
    </div>
  )
}
