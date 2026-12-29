'use client'

import { useEffect, useRef, useState, type ReactNode } from 'react'

const HOLD_MS = 900

interface Props { onConfirm: () => void; disabled?: boolean; children: ReactNode; className?: string }

/** For actions that cannot be undone: it acts after being held down, with the pointer, Enter or Space. */
export default function HoldButton({ onConfirm, disabled, children, className = '' }: Props) {
  const [holding, setHolding] = useState(false)
  const button = useRef<HTMLButtonElement>(null)
  const timer = useRef<ReturnType<typeof setTimeout>>(undefined)
  const since = useRef<number | null>(null) // when the press began
  useEffect(() => () => clearTimeout(timer.current), [])

  const confirm = () => {
    const form = button.current?.form
    if (!form || form.reportValidity()) onConfirm()
  }
  const stop = () => {
    clearTimeout(timer.current)
    since.current = null
    setHolding(false)
  }
  const finish = () => { stop(); confirm() }
  const start = (event: { timeStamp: number }) => {
    stop()
    since.current = event.timeStamp
    setHolding(true)
    timer.current = setTimeout(finish, HOLD_MS)
  }
  // A busy page can handle the release before the timer that is already due, so the times of the events decide.
  const release = (event: { timeStamp: number }) => {
    if (since.current !== null && event.timeStamp - since.current >= HOLD_MS) finish()
    else stop()
  }
  const isPress = (key: string) => key === 'Enter' || key === ' '

  return (
    <button
      ref={button} type="button" disabled={disabled} data-holding={holding || undefined} style={{ '--hold': `${HOLD_MS}ms` } as React.CSSProperties}
      className={`btn-ghost hold-button justify-center text-[var(--danger)]! ${className}`}
      onPointerDown={event => { if (event.button === 0) start(event) }} onPointerUp={release} onPointerLeave={stop} onPointerCancel={stop} onBlur={stop}
      onContextMenu={event => event.preventDefault()}
      onKeyDown={event => { if (isPress(event.key)) { event.preventDefault(); if (!event.repeat) start(event) } }}
      onKeyUp={event => { if (isPress(event.key)) { event.preventDefault(); release(event) } }}
      // Screen readers and voice control can only click, without a press. The dialog around it already asked.
      onClick={event => { if (event.detail === 0) confirm() }}
    >
      <span className="hold-fill" aria-hidden />
      <span className="relative">{children}</span>
    </button>
  )
}
