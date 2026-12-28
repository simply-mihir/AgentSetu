'use client'

import { useCallback, useEffect, useState } from 'react'
import toast from 'react-hot-toast'
import { format } from 'date-fns'
import StorePage from '@/components/merchant/StorePage'
import ShipDialog from '@/components/merchant/ShipDialog'
import OrderList from '@/components/orders/OrderList'
import Dialog from '@/components/ui/Dialog'
import { ErrorState } from '@/components/ui/StateViews'
import { deliveryApi, extractErrorMessage, refundsApi, type Merchant, type Refund, type Transaction } from '@/lib/api'
import { inr } from '@/lib/orders'

export default function MerchantOrdersPage() {
  return (
    <StorePage title="Orders and refunds" subtitle="What agents bought from your store" back="/merchant">
      {store => <Orders store={store} />}
    </StorePage>
  )
}

function Orders({ store }: { store: Merchant }) {
  const [refunds, setRefunds] = useState<Refund[]>([])
  const [error, setError] = useState<string | null>(null)
  const [deciding, setDeciding] = useState<{ refund: Refund; accept: boolean } | null>(null)
  const [version, setVersion] = useState(0)
  const [shipping, setShipping] = useState<Transaction | null>(null)
  const canManage = store.role !== 'OPERATOR'

  const load = useCallback(() => {
    // Failed refunds are listed too, because they can be tried again.
    refundsApi.list({ merchant_id: store.merchant_id })
      .then(all => { setError(null); setRefunds(all.filter(r => r.status === 'REQUESTED' || r.status === 'FAILED')) })
      .catch(err => setError(extractErrorMessage(err, 'Could not load refund requests.')))
  }, [store.merchant_id])
  useEffect(load, [load])

  const markDelivered = async (txn: Transaction, reload: () => void) => {
    try {
      await deliveryApi.confirmDelivered(txn.transaction_id)
      reload()
    } catch (err) {
      toast.error(extractErrorMessage(err, 'Could not save that.'))
    }
  }

  return (
    <>
      {error && <ErrorState message={error} onRetry={() => { setError(null); load() }} inline />}
      {refunds.length > 0 && (
        <section className="space-y-2">
          <h2 className="text-sm font-semibold text-[var(--text-primary)]">Refunds to decide ({refunds.length})</h2>
          {refunds.map(refund => (
            <div key={refund.refund_id} className="neo-card p-4 flex items-center gap-4 flex-wrap">
              <div className="flex-1 min-w-[220px]">
                <p className="text-sm font-medium text-[var(--text-primary)]">
                  {inr(refund.amount_inr)} · {refund.product_name}
                  {refund.status === 'FAILED' && <span className="chip chip-danger ml-2">Failed, try again</span>}
                </p>
                <p className="text-xs text-[var(--text-secondary)] mt-1">{refund.reason || 'No reason given'}</p>
                <p className="text-xs text-[var(--text-muted)] mt-1">{format(new Date(refund.created_at), 'd MMM yyyy, HH:mm')}</p>
              </div>
              {canManage && (
                <div className="flex gap-2">
                  <button onClick={() => setDeciding({ refund, accept: false })} className="btn-ghost text-sm py-2 px-4">Decline</button>
                  <button onClick={() => setDeciding({ refund, accept: true })} className="btn-trust text-sm py-2 px-4">Refund</button>
                </div>
              )}
            </div>
          ))}
        </section>
      )}

      <OrderList
        key={version} scope="sales" merchantId={store.merchant_id}
        emptyMessage="No orders yet. They will appear here when an agent chooses your products."
        actions={(txn, reload) => txn.state === 'RECEIPT_ISSUED' && (
          <>
            {!txn.delivery_status && <span className="text-xs text-[var(--text-muted)]">No address yet</span>}
            {txn.delivery_status === 'PENDING' && txn.refund_status !== 'PROCESSED' && (
              <button onClick={() => setShipping(txn)} className="btn-trust text-xs py-1.5 px-3">Send</button>
            )}
            {txn.delivery_status === 'SHIPPED' && (
              <>
                <button onClick={() => setShipping(txn)} className="btn-ghost text-xs py-1.5 px-3">Tracking</button>
                <button onClick={() => markDelivered(txn, reload)} className="btn-ghost text-xs py-1.5 px-3">Mark delivered</button>
              </>
            )}
          </>
        )}
      />

      {shipping && (
        <ShipDialog
          order={shipping} onClose={() => setShipping(null)}
          onDone={() => { setShipping(null); setVersion(v => v + 1) }}
        />
      )}

      {deciding && (
        <DecisionDialog
          {...deciding}
          onClose={() => { setDeciding(null); load() }}
          onDone={() => { setDeciding(null); load(); setVersion(v => v + 1) }}
        />
      )}
    </>
  )
}

function DecisionDialog({ refund, accept, onClose, onDone }: { refund: Refund; accept: boolean; onClose: () => void; onDone: () => void }) {
  const [note, setNote] = useState('')
  const [busy, setBusy] = useState(false)

  const submit = async (event: React.FormEvent) => {
    event.preventDefault()
    setBusy(true)
    try {
      await refundsApi.decide(refund.refund_id, accept, note)
      toast.success(accept ? `${inr(refund.amount_inr)} refunded.` : 'Refund declined.')
      onDone()
    } catch (err) {
      toast.error(extractErrorMessage(err, 'Could not save your decision.'))
      setBusy(false)
    }
  }

  return (
    <Dialog title={accept ? `Refund ${inr(refund.amount_inr)}?` : 'Decline this refund?'} onClose={onClose}>
      <form onSubmit={submit} className="space-y-4">
        <p className="text-sm text-[var(--text-secondary)]">
          {accept ? 'The full amount goes back to the buyer. This cannot be undone.' : 'The buyer will see your note. This cannot be undone.'}
        </p>
        <label className="block text-sm text-[var(--text-secondary)]">
          Note to the buyer{accept && ' (optional)'}
          <textarea value={note} onChange={e => setNote(e.target.value)} required={!accept} maxLength={500} rows={3} className="neo-input text-sm mt-1.5" />
        </label>
        <button type="submit" disabled={busy} className="btn-primary w-full">
          {busy ? 'Saving…' : accept ? `Refund ${inr(refund.amount_inr)}` : 'Decline refund'}
        </button>
      </form>
    </Dialog>
  )
}
