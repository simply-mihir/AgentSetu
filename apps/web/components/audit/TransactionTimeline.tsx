'use client'

import { useCallback, useEffect, useState } from 'react'
import { auditApi, extractErrorMessage, type AuditEvent, type AuditIntegrity } from '@/lib/api'
import { ErrorState } from '@/components/ui/StateViews'
import EventTimeline from './EventTimeline'
import SealNote from './SealNote'

/** Loads and shows every audit event of one transaction. */
export default function TransactionTimeline({ transactionId }: { transactionId: string }) {
  const [trail, setTrail] = useState<{ events: AuditEvent[]; integrity: AuditIntegrity | null } | null>(null)
  const [error, setError] = useState<string | null>(null)

  const load = useCallback(() => {
    auditApi.getTimeline(transactionId)
      .then(next => { setError(null); setTrail(next) })
      .catch(err => setError(extractErrorMessage(err, 'Could not load the audit trail.')))
  }, [transactionId])

  useEffect(load, [load])

  if (error) return <ErrorState message={error} onRetry={() => { setError(null); load() }} inline />
  if (!trail) return <p className="text-[var(--text-muted)] text-sm animate-pulse">Loading events…</p>
  if (!trail.events.length) return <p className="text-[var(--text-muted)] text-sm">No events found for this transaction.</p>
  return <>{trail.integrity && <SealNote integrity={trail.integrity} />}<EventTimeline events={trail.events} /></>
}
