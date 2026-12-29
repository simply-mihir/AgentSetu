'use client'

import { useEffect, useState } from 'react'
import toast from 'react-hot-toast'
import { Save } from 'lucide-react'
import StorePage from '@/components/merchant/StorePage'
import TagInput from '@/components/ui/TagInput'
import { discoveryApi, extractErrorMessage, merchantsApi, type Merchant } from '@/lib/api'
import { inr } from '@/lib/orders'

export default function PolicyPage() {
  return (
    <StorePage title="Agent policy" subtitle="What AI agents may buy from you, and when a person must approve" back="/merchant" place="policy">
      {(store, reload) => <PolicyForm store={store} reload={reload} />}
    </StorePage>
  )
}

const REFUND_OPTIONS = [
  { value: 'human_only', label: 'I decide', desc: 'Every refund waits for your approval.' },
  { value: 'agent_allowed', label: 'Automatic', desc: 'Refunds inside the return period are paid at once. Later ones wait for you.' },
]

function PolicyForm({ store, reload }: { store: Merchant; reload: () => void }) {
  const [form, setForm] = useState({
    max_autonomous_spend_inr: store.max_autonomous_spend_inr,
    approval_threshold_inr: store.approval_threshold_inr,
    restricted_categories: store.restricted_categories,
    refund_authority: store.refund_authority,
  })
  const [categories, setCategories] = useState<string[]>([])
  const [saving, setSaving] = useState(false)
  const canManage = store.role !== 'OPERATOR'

  useEffect(() => { discoveryApi.categories().then(setCategories).catch(() => {}) }, [])

  const save = async (event: React.FormEvent) => {
    event.preventDefault()
    setSaving(true)
    try {
      await merchantsApi.updatePolicy(store.merchant_id, form)
      toast.success('Policy saved and manifest updated.')
      reload()
    } catch (err) {
      toast.error(extractErrorMessage(err, 'Could not save the policy.'))
    } finally {
      setSaving(false)
    }
  }

  const amount = (key: 'max_autonomous_spend_inr' | 'approval_threshold_inr', label: string, min: number) => (
    <label className="block text-sm text-[var(--text-secondary)]">
      {label}
      <span className="relative block mt-1.5">
        <span className="absolute left-4 top-1/2 -translate-y-1/2 text-[var(--text-muted)]">₹</span>
        <input
          type="number" min={min} max={10_000_000} step={1} required
          value={Number.isNaN(form[key]) ? '' : form[key]}
          onChange={e => setForm(f => ({ ...f, [key]: e.target.valueAsNumber }))}
          className="neo-input pl-9 text-sm"
        />
      </span>
    </label>
  )

  return (
    <form onSubmit={save}>
      <fieldset disabled={!canManage || saving} className="space-y-5">
        {!canManage && <p className="text-sm text-[var(--text-muted)]">Only the store&apos;s owner or an admin can change this.</p>}
        <div className="neo-card p-6 space-y-5">
          <h2 className="font-semibold text-[var(--text-primary)]">Order limits</h2>
          {amount('max_autonomous_spend_inr', 'Agents can buy on their own, up to', 0)}
          {amount('approval_threshold_inr', 'With the buyer’s approval, up to', form.max_autonomous_spend_inr || 0)}
          <div className="flex gap-2 flex-wrap">
            <span className="chip chip-success">Automatic: up to {inr(form.max_autonomous_spend_inr)}</span>
            <span className="chip chip-warning">Approval: up to {inr(form.approval_threshold_inr)}</span>
            <span className="chip chip-danger">Blocked: above {inr(form.approval_threshold_inr)}</span>
          </div>
        </div>

        <div className="neo-card p-6">
          <h2 className="font-semibold text-[var(--text-primary)] mb-3">Restricted categories</h2>
          <TagInput
            label="Agents can never buy these, even with approval" value={form.restricted_categories} options={categories}
            placeholder="e.g. alcohol" onChange={restricted_categories => setForm(f => ({ ...f, restricted_categories }))}
          />
        </div>

        <div className="neo-card p-6">
          <h2 className="font-semibold text-[var(--text-primary)] mb-3">Refunds</h2>
          <div className="grid sm:grid-cols-2 gap-3">
            {REFUND_OPTIONS.map(opt => (
              <label
                key={opt.value}
                className={`flex items-start gap-3 cursor-pointer p-4 rounded-xl border ${form.refund_authority === opt.value
                  ? 'border-[var(--accent)] bg-[var(--accent-soft)]' : 'border-[var(--border)]'}`}
              >
                <input
                  type="radio" name="refund" value={opt.value} checked={form.refund_authority === opt.value}
                  onChange={() => setForm(f => ({ ...f, refund_authority: opt.value }))} className="accent-[var(--accent)] mt-1"
                />
                <span>
                  <span className="block text-sm text-[var(--text-primary)] font-medium">{opt.label}</span>
                  <span className="block text-xs text-[var(--text-muted)]">{opt.desc}</span>
                </span>
              </label>
            ))}
          </div>
        </div>

        {canManage && (
          <button type="submit" className="btn-primary w-full"><Save size={16} /> {saving ? 'Saving…' : 'Save policy'}</button>
        )}
      </fieldset>
    </form>
  )
}
