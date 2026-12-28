'use client'

import { useEffect, useSyncExternalStore } from 'react'
import { Loader2 } from 'lucide-react'
import { apiAwake, isWaking, onWaking } from '@/lib/wake'

/** Starts a sleeping server as soon as someone opens the app, and says why things take longer. */
export default function WakeNotice() {
  const waking = useSyncExternalStore(onWaking, isWaking, () => false)
  useEffect(() => { void apiAwake() }, [])
  return (
    <div role="status" className="print:hidden fixed inset-x-0 bottom-4 z-[70] flex justify-center px-4 pointer-events-none">
      {waking && (
        <p className="flex items-center gap-2 rounded-full border border-[var(--border)] bg-[var(--surface)] px-4 py-2 text-sm text-[var(--text-primary)] shadow-lg">
          <Loader2 size={16} className="animate-spin shrink-0" aria-hidden />
          The demo server was asleep and is starting. This takes about a minute.
        </p>
      )}
    </div>
  )
}
