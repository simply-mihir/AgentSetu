'use client'

import { useCallback, useEffect, useState } from 'react'
import toast from 'react-hot-toast'
import { Download, Save } from 'lucide-react'
import StorePage from '@/components/merchant/StorePage'
import { EmptyState, ErrorState, LoadingState } from '@/components/ui/StateViews'
import { extractErrorMessage, taxApi, type Merchant, type TaxRegistration } from '@/lib/api'
import { GST_PERCENTS } from '@/lib/orders'

export default function TaxPage() {
  return (
    <StorePage title="GST and invoices" subtitle="Paid orders get a GST invoice, and refunds a credit note" back="/merchant" art="coins">
      {store => store.role === 'OPERATOR'
        ? <EmptyState message="Only the store's owner or an admin can see this." /> : <TaxContent store={store} />}
    </StorePage>
  )
}

function TaxContent({ store }: { store: Merchant }) {
  const [registration, setRegistration] = useState<TaxRegistration | null>()
  const [error, setError] = useState<string | null>(null)

  const load = useCallback(() => {
    taxApi.get(store.merchant_id).then(next => { setError(null); setRegistration(next) })
      .catch(err => setError(extractErrorMessage(err, 'Could not load your GST details.')))
  }, [store.merchant_id])
  useEffect(load, [load])

  if (error) return <ErrorState message={error} onRetry={() => { setError(null); load() }} />
  if (registration === undefined) return <LoadingState message="" rows={2} />
  return (
    <>
      <Registration key={registration?.gstin} store={store} registration={registration} onChange={setRegistration} />
      <Export store={store} />
    </>
  )
}

function Registration({ store, registration, onChange }: {
  store: Merchant; registration: TaxRegistration | null; onChange: (next: TaxRegistration | null) => void
}) {
  const [form, setForm] = useState<TaxRegistration>(registration ?? {
    gstin: '', legal_name: store.name, address: '', invoice_prefix: 'INV', default_gst_percent: 18,
  })
  const [error, setError] = useState('')
  const [saving, setSaving] = useState(false)

  const run = async (action: () => Promise<void>) => {
    setSaving(true)
    setError('')
    try { await action() } catch (err) { setError(extractErrorMessage(err, 'Could not save your GST details.')) } finally { setSaving(false) }
  }
  const save = (event: React.FormEvent) => {
    event.preventDefault()
    run(async () => {
      onChange(await taxApi.save(store.merchant_id, form))
      toast.success('GST details saved.')
    })
  }

  return (
    <form onSubmit={save} className="neo-card p-6 space-y-4 text-sm text-[var(--text-secondary)]">
      <div>
        <h2 className="font-semibold text-[var(--text-primary)]">Your registration</h2>
        <p className="text-xs text-[var(--text-muted)] mt-1">
          {registration ? 'New orders get an invoice when they are paid. Changes here do not touch earlier invoices.'
            : 'Not registered for GST? Then leave this empty, and buyers get a receipt without tax.'}
        </p>
      </div>
      <label className="block">
        GSTIN
        <input value={form.gstin} onChange={e => setForm({ ...form, gstin: e.target.value })} required maxLength={30} autoComplete="off" className="neo-input text-sm mt-1.5 uppercase" />
      </label>
      <label className="block">
        Legal name
        <input value={form.legal_name} onChange={e => setForm({ ...form, legal_name: e.target.value })} required minLength={2} maxLength={200} className="neo-input text-sm mt-1.5" />
      </label>
      <label className="block">
        Registered address
        <textarea value={form.address} onChange={e => setForm({ ...form, address: e.target.value })} required minLength={5} maxLength={500} rows={3} className="neo-input text-sm mt-1.5" />
      </label>
      <div className="grid sm:grid-cols-2 gap-4">
        <label className="block">
          GST rate for products without their own
          <select value={form.default_gst_percent} onChange={e => setForm({ ...form, default_gst_percent: Number(e.target.value) })} className="neo-input text-sm mt-1.5">
            {GST_PERCENTS.map(percent => <option key={percent} value={percent}>{percent}%</option>)}
          </select>
        </label>
        <label className="block">
          Start of invoice numbers
          <input value={form.invoice_prefix} onChange={e => setForm({ ...form, invoice_prefix: e.target.value })} required maxLength={3} pattern="[A-Za-z0-9]{1,3}" title="1 to 3 letters or digits" className="neo-input text-sm mt-1.5 uppercase" />
        </label>
      </div>
      <p className="text-xs text-[var(--text-muted)]">Your prices include GST. Set the rate and HSN code of single products on the Products page.</p>
      {error && <p role="alert" className="text-[var(--danger)]">{error}</p>}
      <div className="flex gap-3 flex-wrap">
        <button type="submit" disabled={saving} className="btn-primary text-sm"><Save size={14} /> {saving ? 'Saving…' : 'Save'}</button>
        {registration && (
          <button
            type="button" disabled={saving} className="btn-ghost text-sm"
            onClick={() => run(async () => { await taxApi.remove(store.merchant_id); onChange(null) })}
          >
            Stop issuing invoices
          </button>
        )}
      </div>
    </form>
  )
}

function Export({ store }: { store: Merchant }) {
  const thisMonth = new Date().toLocaleDateString('en-CA', { timeZone: 'Asia/Kolkata' }).slice(0, 7)
  const [month, setMonth] = useState(thisMonth)
  const [busy, setBusy] = useState(false)

  const download = async () => {
    setBusy(true)
    try {
      await taxApi.exportCsv(store.merchant_id, month)
    } catch {
      toast.error('Could not download that month.')
    } finally {
      setBusy(false)
    }
  }

  return (
    <section className="neo-card p-6">
      <h2 className="font-semibold text-[var(--text-primary)] mb-1">For your tax return</h2>
      <p className="text-xs text-[var(--text-muted)] mb-4">Every invoice and credit note of a month, with its tax.</p>
      <div className="flex gap-3 flex-wrap items-center">
        <input type="month" aria-label="Month" value={month} max={thisMonth} onChange={e => setMonth(e.target.value)} className="neo-input text-sm w-auto!" />
        <button onClick={download} disabled={busy || !month} className="btn-ghost text-sm"><Download size={14} /> Download CSV</button>
      </div>
    </section>
  )
}
