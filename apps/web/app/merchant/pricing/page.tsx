'use client'

import { useCallback, useEffect, useState } from 'react'
import toast from 'react-hot-toast'
import { Plus, Trash2 } from 'lucide-react'
import StorePage from '@/components/merchant/StorePage'
import Dialog from '@/components/ui/Dialog'
import { ErrorState, LoadingState } from '@/components/ui/StateViews'
import { extractErrorMessage, pricingApi, type Discount, type Merchant, type Pricing } from '@/lib/api'
import { inr } from '@/lib/orders'

export default function PricingPage() {
  return (
    <StorePage title="Delivery and discounts" subtitle="What buyers pay on top of your prices, or less" back="/merchant" place="pricing">
      {store => <PricingContent store={store} />}
    </StorePage>
  )
}

function PricingContent({ store }: { store: Merchant }) {
  const [pricing, setPricing] = useState<Pricing | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [adding, setAdding] = useState(false)
  const canManage = store.role !== 'OPERATOR'

  const load = useCallback(() => {
    pricingApi.get(store.merchant_id).then(next => { setError(null); setPricing(next) })
      .catch(err => setError(extractErrorMessage(err, 'Could not load your prices.')))
  }, [store.merchant_id])
  useEffect(load, [load])

  if (error) return <ErrorState message={error} onRetry={() => { setError(null); load() }} />
  if (!pricing) return <LoadingState message="" rows={2} />

  const remove = async (code: string) => {
    try {
      setPricing(await pricingApi.deleteDiscount(store.merchant_id, code))
    } catch (err) {
      toast.error(extractErrorMessage(err, 'Could not remove the code.'))
    }
  }

  return (
    <>
      {!canManage && <p className="text-sm text-[var(--text-muted)]">Only the store&apos;s owner or an admin can change this.</p>}
      <DeliveryForm store={store} pricing={pricing} canManage={canManage} onSaved={setPricing} />
      <section className="neo-card p-6">
        <div className="flex items-center justify-between gap-3 flex-wrap mb-2">
          <h2 className="font-semibold text-[var(--text-primary)]">Discount codes</h2>
          {canManage && <button onClick={() => setAdding(true)} className="btn-ghost text-sm py-2 px-4"><Plus size={14} /> Add a code</button>}
        </div>
        {!pricing.discounts.length && <p className="text-sm text-[var(--text-muted)]">No codes yet.</p>}
        <ul>
          {pricing.discounts.map(discount => (
            <li key={discount.code} className="flex items-center gap-3 py-3 border-b border-[var(--border)] last:border-0">
              <div className="flex-1 min-w-0">
                <p className="text-sm font-medium text-[var(--text-primary)]">
                  {discount.code} {discount.problem && <span className="chip chip-warning ml-1">Expired</span>}
                </p>
                <p className="text-xs text-[var(--text-muted)]">{describe(discount)}</p>
              </div>
              {canManage && (
                <button onClick={() => remove(discount.code)} aria-label={`Remove ${discount.code}`} className="p-1 text-[var(--text-muted)] hover:text-[var(--danger)]">
                  <Trash2 size={15} />
                </button>
              )}
            </li>
          ))}
        </ul>
      </section>
      {adding && (
        <DiscountDialog
          store={store} taken={pricing.discounts.map(d => d.code)} onClose={() => setAdding(false)}
          onSaved={next => { setAdding(false); setPricing(next) }}
        />
      )}
    </>
  )
}

const describe = (d: Discount) => [
  d.percent ? `${d.percent}% off${d.max_discount_inr ? `, at most ${inr(d.max_discount_inr)}` : ''}` : `${inr(d.amount_inr)} off`,
  d.min_order_inr > 0 && `orders from ${inr(d.min_order_inr)}`,
  d.once_per_buyer && 'once per buyer',
  d.last_day && `until ${new Date(d.last_day).toLocaleDateString('en-IN', { dateStyle: 'medium', timeZone: 'UTC' })}`,
  `used ${d.uses}${d.max_uses ? ` of ${d.max_uses}` : ''} time${(d.max_uses ?? d.uses) === 1 ? '' : 's'}`,
].filter(Boolean).join(' · ')

/** An amount that can be left empty. Empty is null. */
function Amount({ label, value, onChange, prefix = '₹', min = 1, max = 10_000_000, required = false }: {
  label: string; value: number | null; onChange: (value: number | null) => void
  prefix?: string; min?: number; max?: number; required?: boolean
}) {
  return (
    <label className="block text-sm text-[var(--text-secondary)]">
      {label}
      <span className="relative block mt-1.5">
        <span className="absolute left-4 top-1/2 -translate-y-1/2 text-[var(--text-muted)]">{prefix}</span>
        <input
          type="number" min={min} max={max} step={1} required={required} value={value ?? ''}
          onChange={event => onChange(event.target.value === '' ? null : event.target.valueAsNumber)} className="neo-input pl-9 text-sm"
        />
      </span>
    </label>
  )
}

function DeliveryForm({ store, pricing, canManage, onSaved }: {
  store: Merchant; pricing: Pricing; canManage: boolean; onSaved: (pricing: Pricing) => void
}) {
  const [fee, setFee] = useState<number | null>(pricing.delivery_fee_inr)
  const [freeFrom, setFreeFrom] = useState(pricing.free_delivery_from_inr)
  const [saving, setSaving] = useState(false)

  const save = async (event: React.FormEvent) => {
    event.preventDefault()
    setSaving(true)
    try {
      onSaved(await pricingApi.setDelivery(store.merchant_id, { delivery_fee_inr: fee ?? 0, free_delivery_from_inr: freeFrom }))
      toast.success('Delivery fee saved.')
    } catch (err) {
      toast.error(extractErrorMessage(err, 'Could not save the delivery fee.'))
    } finally {
      setSaving(false)
    }
  }

  return (
    <form onSubmit={save} className="neo-card p-6">
      <fieldset disabled={!canManage || saving} className="space-y-4">
        <h2 className="font-semibold text-[var(--text-primary)]">Delivery fee</h2>
        <div className="grid sm:grid-cols-2 gap-4">
          <Amount label="Fee per order (0 for free)" value={fee} onChange={setFee} min={0} required />
          <Amount label="Free from an order of (optional)" value={freeFrom} onChange={setFreeFrom} />
        </div>
        <p className="text-xs text-[var(--text-muted)]">The fee counts towards buyers&apos; and agents&apos; spending limits.</p>
        {canManage && <button type="submit" className="btn-primary text-sm">{saving ? 'Saving…' : 'Save delivery fee'}</button>}
      </fieldset>
    </form>
  )
}

function DiscountDialog({ store, taken, onClose, onSaved }: {
  store: Merchant; taken: string[]; onClose: () => void; onSaved: (pricing: Pricing) => void
}) {
  const [code, setCode] = useState('')
  const [kind, setKind] = useState<'percent' | 'amount'>('percent')
  const [value, setValue] = useState<number | null>(10)
  const [most, setMost] = useState<number | null>(null)
  const [minimum, setMinimum] = useState<number | null>(null)
  const [uses, setUses] = useState<number | null>(null)
  const [once, setOnce] = useState(false)
  const [lastDay, setLastDay] = useState('')
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)

  const submit = async (event: React.FormEvent) => {
    event.preventDefault()
    const name = code.trim().toUpperCase()
    if (taken.includes(name)) return setError('You already have this code. Remove it first to change it.')
    setBusy(true)
    try {
      onSaved(await pricingApi.saveDiscount(store.merchant_id, name, {
        percent: kind === 'percent' ? value : null, amount_inr: kind === 'amount' ? value : null,
        max_discount_inr: kind === 'percent' ? most : null, min_order_inr: minimum ?? 0,
        max_uses: uses, once_per_buyer: once, last_day: lastDay || null,
      }))
    } catch (err) {
      setError(extractErrorMessage(err, 'Could not save the code.'))
      setBusy(false)
    }
  }

  return (
    <Dialog title="Add a discount code" onClose={onClose}>
      <form onSubmit={submit} className="space-y-4">
        <label className="block text-sm text-[var(--text-secondary)]">
          Code
          <input
            value={code} onChange={event => setCode(event.target.value)} required minLength={3} maxLength={20} autoComplete="off"
            pattern="\s*[A-Za-z0-9][A-Za-z0-9_\-]*\s*" title="Letters, digits, - and _" className="neo-input text-sm mt-1.5 uppercase"
          />
        </label>
        <div className="grid sm:grid-cols-2 gap-4">
          <label className="block text-sm text-[var(--text-secondary)]">
            Kind
            <select value={kind} onChange={event => setKind(event.target.value as typeof kind)} className="neo-input text-sm mt-1.5">
              <option value="percent">Percentage</option>
              <option value="amount">Fixed amount</option>
            </select>
          </label>
          <Amount
            label={kind === 'percent' ? 'Percent off' : 'Amount off'} prefix={kind === 'percent' ? '%' : '₹'}
            max={kind === 'percent' ? 100 : undefined} value={value} onChange={setValue} required
          />
          {kind === 'percent' && <Amount label="At most (optional)" value={most} onChange={setMost} />}
          <Amount label="Smallest order (optional)" value={minimum} onChange={setMinimum} />
          <Amount label="How many orders (optional)" prefix="×" value={uses} onChange={setUses} />
          <label className="block text-sm text-[var(--text-secondary)]">
            Last day (optional)
            <input type="date" value={lastDay} onChange={event => setLastDay(event.target.value)} className="neo-input text-sm mt-1.5" />
          </label>
        </div>
        <label className="flex items-center gap-2 text-sm text-[var(--text-secondary)]">
          <input type="checkbox" checked={once} onChange={event => setOnce(event.target.checked)} className="accent-[var(--accent)]" />
          Each buyer can use it once
        </label>
        {error && <p role="alert" className="text-sm text-[var(--danger)]">{error}</p>}
        <button type="submit" disabled={busy} className="btn-primary w-full">{busy ? 'Saving…' : 'Save code'}</button>
      </form>
    </Dialog>
  )
}
