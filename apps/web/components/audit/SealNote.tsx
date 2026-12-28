import { ShieldAlert, ShieldCheck, ShieldQuestion } from 'lucide-react'
import type { AuditIntegrity } from '@/lib/api'

/** Says whether anyone changed the audit trail after it was recorded. */
export default function SealNote({ integrity }: { integrity: AuditIntegrity }) {
  const { status, sealed, unsealed, redacted, seal, changed_event_id } = integrity
  const events = (n: number) => `${n} event${n === 1 ? '' : 's'}`
  const [Icon, color, text] = {
    intact: [ShieldCheck, 'text-[var(--success)]', `${events(sealed)} checked against their seals. Nothing was changed.`] as const,
    changed: [ShieldAlert, 'text-[var(--danger)]', `This trail was changed after it was recorded, at ${changed_event_id}.`] as const,
    unsealed: [ShieldQuestion, 'text-[var(--text-muted)]', 'Recorded before events were sealed, so changes cannot be ruled out.'] as const,
    unknown_key: [ShieldQuestion, 'text-[var(--text-muted)]', 'Sealed with an earlier key, so it cannot be checked now.'] as const,
  }[status]
  return (
    <div className="flex gap-2.5 mb-5 p-3 rounded-xl bg-[var(--surface-inset)] text-sm" role={status === 'changed' ? 'alert' : undefined}>
      <Icon size={16} className={`${color} shrink-0 mt-0.5`} aria-hidden />
      <div className="min-w-0">
        <p className="text-[var(--text-primary)]">{text}</p>
        {status === 'intact' && unsealed > 0 && <p className="text-xs text-[var(--text-muted)]">{events(unsealed)} from before that cannot be checked.</p>}
        {redacted > 0 && <p className="text-xs text-[var(--text-muted)]">Personal data was removed from {events(redacted)}, because the buyer deleted their account.</p>}
        {seal && <p className="text-xs text-[var(--text-muted)] font-mono break-all">Latest seal {seal}</p>}
      </div>
    </div>
  )
}
