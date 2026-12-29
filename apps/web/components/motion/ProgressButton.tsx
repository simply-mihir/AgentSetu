'use client'

import { useState, type ButtonHTMLAttributes, type ReactNode } from 'react'
import { Check } from 'lucide-react'

type State = 'idle' | 'busy' | 'done'

/** `run` resolves to true after the action worked and the button had time to show it. */
export function useProgress() {
  const [state, setState] = useState<State>('idle')
  const run = async (action: () => Promise<unknown>, onError: (error: unknown) => void) => {
    setState('busy')
    try {
      await action()
    } catch (error) {
      setState('idle')
      onError(error)
      return false
    }
    setState('done')
    await new Promise(resolve => setTimeout(resolve, 650))
    setState('idle')
    return true
  }
  return { state, run }
}

type Props = ButtonHTMLAttributes<HTMLButtonElement> & { state: State; busyLabel: string; children: ReactNode }

/**
 * A button that becomes a bar while its action runs, and a check mark when it worked.
 * The server sends no percentage, so the bar slows down and only fills up with the real answer.
 */
export default function ProgressButton({ state, busyLabel, children, disabled, className = 'btn-primary', ...button }: Props) {
  return (
    <button {...button} disabled={disabled || state !== 'idle'} aria-busy={state === 'busy'} data-state={state} className={`${className} progress-button`}>
      <span className="progress-fill" aria-hidden />
      <span className="progress-label" aria-hidden={state !== 'idle'}>{children}</span>
      <Check size={18} aria-hidden className="progress-check" />
      <span className="sr-only" role="status">{state === 'busy' ? busyLabel : state === 'done' ? 'Done' : ''}</span>
    </button>
  )
}
