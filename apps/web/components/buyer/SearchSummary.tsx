import type { Constraints } from '@/lib/api'
import { inr } from '@/lib/orders'

/** One line that says what the agent searched for, so a wrong guess is easy to see. */
export default function SearchSummary({ constraints }: { constraints: Constraints }) {
  const what = [...(constraints.quality_preferences ?? []).slice(0, 2), constraints.category].filter(Boolean).join(' ')
  const limits = [
    constraints.max_budget_inr ? `under ${inr(constraints.max_budget_inr)}` : null,
    constraints.delivery_sla_days ? `delivered in ${constraints.delivery_sla_days} day${constraints.delivery_sla_days === 1 ? '' : 's'}` : null,
    constraints.quantity && constraints.quantity > 1 ? `${constraints.quantity} pieces` : null,
  ].filter(Boolean).join(', ')
  if (!what && !limits) return null
  return (
    <p className="text-sm text-[var(--text-secondary)]">
      I searched for {[what, 'products'].filter(Boolean).join(' ')}{limits && ` ${limits}`}.{constraints.confidence != null && constraints.confidence < 0.5 && ' If that is not what you meant, tell me more.'}
    </p>
  )
}
