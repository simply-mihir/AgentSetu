'use client'

/**
 * Reusable loading, empty, and error state components.
 */

import { Loader2, AlertTriangle, RefreshCw } from 'lucide-react'
import { motion } from 'framer-motion'

// ── Loading ────────────────────────────────────────────────────────────────

interface LoadingProps {
  message?: string
  rows?: number
}

/** Rows in the shape of the list that replaces them (see .handoff). A message is shown if there is only one. */
export function LoadingState({ message = 'Loading…', rows = 3 }: LoadingProps) {
  return (
    <div role="status">
      <p className={rows === 1 && message ? 'text-sm text-[var(--text-secondary)] mb-3' : 'sr-only'}>{message || 'Loading…'}</p>
      <div className="neo-card sheet overflow-hidden" aria-hidden>{Array.from({ length: rows }, (_, i) => <div key={i}><div className="bones" /></div>)}</div>
    </div>
  )
}

export function Spinner({ size = 16, className = '' }: { size?: number; className?: string }) {
  return <Loader2 size={size} className={`animate-spin ${className}`} />
}

// ── Empty ──────────────────────────────────────────────────────────────────

interface EmptyProps {
  message: string
  action?: {
    label: string
    href?: string
    onClick?: () => void
  }
}

export function EmptyState({ message, action }: EmptyProps) {
  return (
    <motion.div
      initial={{ opacity: 0, y: 8 }}
      animate={{ opacity: 1, y: 0 }}
      className="neo-card px-6 py-12 sm:px-10"
    >
      <h2 className="text-lg font-medium leading-snug text-[var(--text-primary)] max-w-[40ch] text-balance">{message}</h2>
      {action && (
        <div className="mt-5">
          {action.href ? (
            <a href={action.href} className="btn-primary text-sm py-2.5 px-5 inline-flex">
              {action.label}
            </a>
          ) : (
            <button onClick={action.onClick} className="btn-primary text-sm py-2.5 px-5">
              {action.label}
            </button>
          )}
        </div>
      )}
    </motion.div>
  )
}

// ── Error ──────────────────────────────────────────────────────────────────

interface ErrorProps {
  message: string
  onRetry?: () => void
  inline?: boolean
}

export function ErrorState({ message, onRetry, inline }: ErrorProps) {
  if (inline) {
    return (
      <div className="flex items-center gap-2 bg-[var(--danger-bg)] border border-[var(--danger-border)] rounded-xl p-3">
        <AlertTriangle size={14} className="text-[var(--danger)] shrink-0" />
        <span className="text-xs text-[var(--danger)] flex-1">{message}</span>
        {onRetry && (
          <button
            onClick={onRetry}
            className="text-[var(--danger)] hover:text-[var(--text-primary)] text-xs flex items-center gap-1 transition-colors"
          >
            <RefreshCw size={12} /> Retry
          </button>
        )}
      </div>
    )
  }

  return (
    <motion.div
      initial={{ opacity: 0, y: 8 }}
      animate={{ opacity: 1, y: 0 }}
      className="neo-card px-6 py-10 sm:px-10"
    >
      <p className="text-[var(--danger)] text-base mb-4">{message}</p>
      {onRetry && (
        <button onClick={onRetry} className="btn-ghost text-sm py-2 px-4">
          <RefreshCw size={14} /> Try again
        </button>
      )}
    </motion.div>
  )
}
