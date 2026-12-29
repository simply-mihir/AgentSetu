'use client'

import { useCallback, useEffect, useState } from 'react'
import toast from 'react-hot-toast'
import { format } from 'date-fns'
import StorePage from '@/components/merchant/StorePage'
import Dialog from '@/components/ui/Dialog'
import { EmptyState, ErrorState, LoadingState } from '@/components/ui/StateViews'
import { extractErrorMessage, payoutsApi, type Merchant, type Payout, type StorePayouts } from '@/lib/api'
import { inr } from '@/lib/orders'

export default function PayoutsPage() {
  return (
    <StorePage title="Payouts" subtitle="Buyers pay AgentSetu, and we transfer your share to your bank" back="/merchant" place="payouts">
      {store => store.role === 'OPERATOR'
        ? <EmptyState message="Only the store's owner or an admin can see this." /> : <Payouts store={store} />}
    </StorePage>
  )
}

const STATUS: Record<Payout['status'], [label: string, chip: string]> = {
  PENDING: ['On its way', 'chip-warning'], PAID: ['Paid', 'chip-success'], CANCELLED: ['Cancelled', 'chip-danger'],
}

function Payouts({ store }: { store: Merchant }) {
  const [data, setData] = useState<StorePayouts | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [editing, setEditing] = useState(false)

  const load = useCallback(() => {
    payoutsApi.forStore(store.merchant_id).then(next => { setError(null); setData(next) })
      .catch(err => setError(extractErrorMessage(err, 'Could not load your payouts.')))
  }, [store.merchant_id])
  useEffect(load, [load])

  if (error) return <ErrorState message={error} onRetry={() => { setError(null); load() }} />
  if (!data) return <LoadingState message="" rows={2} />

  return (
    <>
      <div className="neo-card grid sm:grid-cols-[3fr_2fr]">
        <div className="p-6">
          <p className="text-sm text-[var(--text-secondary)]">Ready to be paid out</p>
          <p className="font-display text-5xl font-bold tracking-tight text-[var(--text-primary)] mt-1 mb-2">{data.available_inr < 0 ? `−${inr(-data.available_inr)}` : inr(data.available_inr)}</p>
          <p className="text-sm text-[var(--text-secondary)]">
            {data.available_inr < 0 ? 'An order was refunded after its payout. Your next sales make up for it.'
              : !data.account ? 'Add a bank account to receive it.'
                : data.automatic ? 'We transfer this within minutes.' : 'We transfer this to your bank account.'}
          </p>
        </div>
        <div className="p-6 border-t sm:border-t-0 sm:border-l border-[var(--border)]">
          <p className="text-sm text-[var(--text-secondary)]">Not ready yet</p>
          <p className="font-display text-3xl font-bold tracking-tight text-[var(--text-primary)] mt-1 mb-2">{inr(data.waiting_inr)}</p>
          <p className="text-sm text-[var(--text-secondary)]">
            Ready {data.hold_days > 0 ? `${data.hold_days} day${data.hold_days === 1 ? '' : 's'} after` : 'as soon as'} you send the order, unless a refund is open.
          </p>
        </div>
      </div>

      <p className="text-sm text-[var(--text-secondary)]">
        {data.fee_percent > 0 && <>AgentSetu keeps {data.fee_percent}% of each order after refunds, {inr(data.fees_inr)} so far. The amounts above are what is left for you. </>}
        {data.automatic && 'Transfers are simulated, and no real money moves.'}
      </p>

      <section className="neo-card p-6 flex items-center gap-4 flex-wrap">
        <div className="flex-1 min-w-[200px]">
          <h2 className="font-semibold text-[var(--text-primary)]">Bank account</h2>
          <p className="text-sm text-[var(--text-secondary)]">
            {data.account ? `${data.account.holder_name}, ${data.account.ifsc}, account ending ${data.account.last4}` : 'None yet.'}
          </p>
        </div>
        {store.role === 'OWNER'
          ? <button onClick={() => setEditing(true)} className="btn-ghost text-sm">{data.account ? 'Change' : 'Add bank account'}</button>
          : <p className="text-xs text-[var(--text-muted)]">Only the owner can change it.</p>}
      </section>

      <section className="neo-card p-6">
        <h2 className="font-semibold text-[var(--text-primary)] mb-2">Your payouts</h2>
        {!data.payouts.length && <p className="text-sm text-[var(--text-muted)]">None yet.</p>}
        <ul>
          {data.payouts.map(payout => (
            <li key={payout.payout_id} className="flex items-center gap-3 py-3 border-b border-[var(--border)] last:border-0">
              <div className="flex-1 min-w-0">
                <p className="text-sm font-medium text-[var(--text-primary)]">{inr(payout.amount_inr)}</p>
                <p className="text-xs text-[var(--text-muted)] break-words">
                  {format(new Date(payout.settled_at || payout.created_at), 'd MMM yyyy')}, {payout.destination}
                  {payout.reference && `, ${payout.reference}`}
                </p>
              </div>
              <span className={`chip ${STATUS[payout.status][1]}`}>{STATUS[payout.status][0]}</span>
            </li>
          ))}
        </ul>
      </section>
      {editing && <AccountDialog store={store} onClose={() => setEditing(false)} onSaved={next => { setEditing(false); setData(next) }} />}
    </>
  )
}

function AccountDialog({ store, onClose, onSaved }: { store: Merchant; onClose: () => void; onSaved: (next: StorePayouts) => void }) {
  const [error, setError] = useState('')
  const [saving, setSaving] = useState(false)

  const save = async (event: React.FormEvent<HTMLFormElement>) => {
    event.preventDefault()
    const form = new FormData(event.currentTarget)
    const text = (name: string) => String(form.get(name))
    if (text('number').replace(/\s/g, '') !== text('again').replace(/\s/g, '')) return setError('The two account numbers are different.')
    setSaving(true)
    setError('')
    try {
      onSaved(await payoutsApi.saveAccount(store.merchant_id, {
        holder_name: text('holder'), ifsc: text('ifsc'), account_number: text('number'),
      }))
      toast.success('Bank account saved.')
    } catch (err) {
      setError(extractErrorMessage(err, 'Could not save the account.'))
      setSaving(false)
    }
  }

  const number = { required: true, inputMode: 'numeric', autoComplete: 'off', maxLength: 30, pattern: '\\s*\\d(\\s*\\d){8,17}\\s*', title: '9 to 18 digits' } as const
  return (
    <Dialog title="Bank account for payouts" onClose={onClose}>
      <form onSubmit={save} className="space-y-4 text-sm text-[var(--text-secondary)]">
        <label className="block">Account holder<input name="holder" required minLength={2} maxLength={120} autoComplete="off" className="neo-input text-sm mt-1.5" /></label>
        <label className="block">Account number<input name="number" {...number} className="neo-input text-sm mt-1.5" /></label>
        <label className="block">Account number again<input name="again" {...number} className="neo-input text-sm mt-1.5" /></label>
        <label className="block">IFSC<input name="ifsc" required maxLength={11} pattern="[A-Za-z]{4}0[A-Za-z0-9]{6}" title="11 characters, such as ABCD0123456" autoComplete="off" className="neo-input text-sm mt-1.5 uppercase" /></label>
        {error && <p role="alert" className="text-[var(--danger)]">{error}</p>}
        <button type="submit" disabled={saving} className="btn-primary w-full">{saving ? 'Saving…' : 'Save account'}</button>
      </form>
    </Dialog>
  )
}
