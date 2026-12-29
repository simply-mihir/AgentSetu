'use client'

import { useState, type InputHTMLAttributes, type ReactNode } from 'react'

type Props = Omit<InputHTMLAttributes<HTMLInputElement>, 'type' | 'role'> & { children: ReactNode }

/** An on/off switch. Its knob is squeezed while pressed, and stretches on the way over. */
export default function Toggle({ children, onChange, className = '', ...input }: Props) {
  const [moved, setMoved] = useState(false) // no movement when the page opens
  return (
    <label className={`flex items-start gap-3 text-sm text-[var(--text-primary)] cursor-pointer ${className}`}>
      <input
        {...input} type="checkbox" role="switch" className="toggle" data-moved={moved || undefined}
        onChange={event => { setMoved(true); onChange?.(event) }}
      />
      <span className="pt-0.5">{children}</span>
    </label>
  )
}
