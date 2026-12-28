'use client'

import { useCallback, useEffect, useState } from 'react'
import toast from 'react-hot-toast'
import AppShell from '@/components/ui/AppShell'
import { EmptyState, ErrorState, LoadingState } from '@/components/ui/StateViews'
import { extractErrorMessage, payoutsApi, type OwedStore } from '@/lib/api'
import { useAuth } from '@/lib/auth'
import { inr } from '@/lib/orders'

export default function AdminPayoutsPage() {
  const { user } = useAuth()
  return (
    <AppShell active="payouts" title="Payouts to stores" subtitle="With test money, stores are paid automatically. With real money, make each transfer at your bank and enter its reference here.">
      {!user ? <LoadingState /> : user.role === 'PLATFORM_ADMIN' ? <Stores /> : <EmptyState message="Only platform admins can see this." />}
    </AppShell>
  )
}

function Stores() {
  const [stores, setStores] = useState<OwedStore[] | null>(null)
  const [error, setError] = useState<string | null>(null)

  const load = useCallback(() => payoutsApi.owed().then(next => { setError(null); setStores(next) })
    .catch(err => setError(extractErrorMessage(err, 'Could not load the payouts.'))), [])
  useEffect(() => { load() }, [load])

  if (error) return <ErrorState message={error} onRetry={() => { setError(null); load() }} />
  if (!stores) return <LoadingState message="Loading stores…" />
  if (!stores.length) return <EmptyState message="No store is owed anything." />
  return stores.map(store => <Store key={store.merchant_id} store={store} reload={load} />)
}

function Store({ store, reload }: { store: OwedStore; reload: () => Promise<void> }) {
  const [reference, setReference] = useState('')
  const [busy, setBusy] = useState(false)
  const { pending } = store

  const run = async (action: () => Promise<unknown>, done: string) => {
    setBusy(true)
    try {
      await action()
      if (done) toast.success(done)
    } catch (err) {
      toast.error(extractErrorMessage(err, 'Could not save that.'))
    }
    await reload()
    setBusy(false)
  }

  return (
    <section aria-label={store.name} className="neo-card p-5 text-sm text-[var(--text-secondary)]">
      <div className="flex items-center gap-4 flex-wrap">
        <div className="flex-1 min-w-[200px]">
          <h2 className="font-semibold text-[var(--text-primary)]">{store.name}</h2>
          <p className="text-xs text-[var(--text-muted)]">
            {store.available_inr < 0 ? `Owes ${inr(-store.available_inr)}` : `${inr(store.available_inr)} ready`} · {inr(store.waiting_inr)} not ready yet
          </p>
        </div>
        {!pending && !store.has_account && <span className="chip chip-warning">No bank account yet</span>}
        {!pending && store.has_account && store.available_inr > 0 && (
          <button onClick={() => run(() => payoutsApi.start(store.merchant_id), '')} disabled={busy} className="btn-primary text-sm">
            Pay out {inr(store.available_inr)}
          </button>
        )}
      </div>
      {pending && (
        <form
          onSubmit={event => { event.preventDefault(); run(() => payoutsApi.paid(pending.payout_id, reference), 'Payout recorded.') }}
          className="mt-4 pt-4 border-t border-[var(--border)] space-y-3"
        >
          <dl className="grid grid-cols-[auto_1fr] gap-x-4 gap-y-1">
            {[['Transfer', inr(pending.amount_inr)], ['To', pending.holder_name], ['Account', pending.account_number || 'Cannot be read: the encryption key changed'], ['IFSC', pending.ifsc]].map(([label, value]) => (
              <div key={label} className="contents"><dt className="text-[var(--text-muted)]">{label}</dt><dd className="text-[var(--text-primary)] font-medium break-all">{value}</dd></div>
            ))}
          </dl>
          <label className="block">
            Bank reference (UTR)
            <input value={reference} onChange={e => setReference(e.target.value)} required minLength={4} maxLength={60} autoComplete="off" className="neo-input text-sm mt-1.5" />
          </label>
          <div className="flex gap-3 flex-wrap">
            <button type="submit" disabled={busy} className="btn-primary text-sm">Transfer made</button>
            <button type="button" disabled={busy} onClick={() => run(() => payoutsApi.cancel(pending.payout_id), 'Payout cancelled.')} className="btn-ghost text-sm">Not transferred, cancel</button>
          </div>
        </form>
      )}
    </section>
  )
}
