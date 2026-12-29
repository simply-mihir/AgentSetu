'use client'

import { useEffect, useRef, useState, type ReactNode } from 'react'

const HOLD_MS = 900

interface Props { onConfirm: () => void; disabled?: boolean; children: ReactNode; className?: string }

/** For actions that cannot be undone: it acts after being held down, with the pointer, Enter or Space. */
export default function HoldButton({ onConfirm, disabled, children, className = '' }: Props) {
  const [holding, setHolding] = useState(false)
  const button = useRef<HTMLButtonElement>(null)
  const timer = useRef<ReturnType<typeof setTimeout>>(undefined)
  useEffect(() => () => clearTimeout(timer.current), [])

  const confirm = () => {
    const form = button.current?.form
    if (!form || form.reportValidity()) onConfirm()
  }
  const stop = () => { clearTimeout(timer.current); setHolding(false) }
  const start = () => {
    clearTimeout(timer.current)
    setHolding(true)
    timer.current = setTimeout(() => { setHolding(false); confirm() }, HOLD_MS)
  }
  const isPress = (key: string) => key === 'Enter' || key === ' '

  return (
    <button
      ref={button} type="button" disabled={disabled} data-holding={holding || undefined} style={{ '--hold': `${HOLD_MS}ms` } as React.CSSProperties}
      className={`btn-ghost hold-button justify-center text-[var(--danger)]! ${className}`}
      onPointerDown={event => { if (event.button === 0) start() }} onPointerUp={stop} onPointerLeave={stop} onPointerCancel={stop} onBlur={stop}
      onContextMenu={event => event.preventDefault()}
      onKeyDown={event => { if (isPress(event.key)) { event.preventDefault(); if (!event.repeat) start() } }}
      onKeyUp={event => { if (isPress(event.key)) { event.preventDefault(); stop() } }}
      // Screen readers and voice control can only click, without a press. The dialog around it already asked.
      onClick={event => { if (event.detail === 0) confirm() }}
    >
      <span className="hold-fill" aria-hidden />
      <span className="relative">{children}</span>
    </button>
  )
}
