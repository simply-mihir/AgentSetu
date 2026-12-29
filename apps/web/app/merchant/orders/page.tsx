'use client'

import { useCallback, useEffect, useState } from 'react'
import Link from 'next/link'
import toast from 'react-hot-toast'
import { format } from 'date-fns'
import StorePage from '@/components/merchant/StorePage'
import ShipDialog from '@/components/merchant/ShipDialog'
import OrderList from '@/components/orders/OrderList'
import AmountField from '@/components/ui/AmountField'
import Dialog from '@/components/ui/Dialog'
import { ErrorState } from '@/components/ui/StateViews'
import { deliveryApi, extractErrorMessage, refundsApi, type Merchant, type Refund, type Transaction } from '@/lib/api'
import { fullyRefunded, inr } from '@/lib/orders'

export default function MerchantOrdersPage() {
  return (
    <StorePage title="Orders and refunds" subtitle="What agents bought from your store" back="/merchant" place="sales">
      {store => <Orders store={store} />}
    </StorePage>
  )
}

function Orders({ store }: { store: Merchant }) {
  const [{ items: refunds, total }, setRefunds] = useState<{ items: Refund[]; total: number }>({ items: [], total: 0 })
  const [error, setError] = useState<string | null>(null)
  const [deciding, setDeciding] = useState<{ refund: Refund; accept: boolean } | null>(null)
  const [version, setVersion] = useState(0)
  const [shipping, setShipping] = useState<Transaction | null>(null)
  const canManage = store.role !== 'OPERATOR'

  const load = useCallback(() => {
    refundsApi.waiting(store.merchant_id).then(waiting => { setError(null); setRefunds(waiting) })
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
        <section className="neo-card sheet">
          <h2 className="px-5 py-4 font-semibold text-[var(--text-primary)]">Refunds to decide ({total})</h2>
          {refunds.map(refund => (
            <div key={refund.refund_id} className="px-5 py-4 flex items-center gap-4 flex-wrap">
              <div className="flex-1 min-w-[220px]">
                <p className="text-sm font-medium text-[var(--text-primary)]">
                  {inr(refund.amount_inr)}{refund.amount_inr < (refund.order_amount_inr || 0) && ` of ${inr(refund.order_amount_inr)}`} for {refund.product_name}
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
            {txn.invoice_number && (
              <Link href={`/buyer/invoice?txn=${txn.transaction_id}`} className="btn-ghost text-xs py-1.5 px-3">Invoice</Link>
            )}
            {!txn.delivery_status && <span className="text-xs text-[var(--text-muted)]">No address yet</span>}
            {txn.delivery_status === 'PENDING' && !fullyRefunded(txn.refund_status, txn.refund_amount_inr, txn.amount_inr) && (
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
  const [amount, setAmount] = useState(refund.amount_inr)
  const [note, setNote] = useState('')
  const [busy, setBusy] = useState(false)

  const submit = async (event: React.FormEvent) => {
    event.preventDefault()
    setBusy(true)
    try {
      if (accept) {
        const paid = await refundsApi.approve(refund.refund_id, amount, note)
        toast.success(`${inr(paid.amount_inr)} refunded.`)
      } else {
        await refundsApi.reject(refund.refund_id, note)
        toast.success('Refund declined.')
      }
      onDone()
    } catch (err) {
      toast.error(extractErrorMessage(err, 'Could not save your decision.'))
      setBusy(false)
    }
  }

  const less = accept && amount < refund.amount_inr

  return (
    <Dialog title={accept ? 'Refund this order?' : 'Decline this refund?'} onClose={onClose}>
      <form onSubmit={submit} className="space-y-4">
        {accept ? (
          <AmountField
            label="Amount to refund" value={amount} max={refund.amount_inr} onChange={setAmount}
            hint={`The buyer asked for ${inr(refund.amount_inr)}. A refund cannot be undone or added to later.`}
          />
        ) : <p className="text-sm text-[var(--text-secondary)]">The buyer will see your note. This cannot be undone.</p>}
        <label className="block text-sm text-[var(--text-secondary)]">
          {less ? 'Tell the buyer why it is less' : accept ? 'Note to the buyer (optional)' : 'Note to the buyer'}
          <textarea value={note} onChange={e => setNote(e.target.value)} required={!accept || less} maxLength={500} rows={3} className="neo-input text-sm mt-1.5" />
        </label>
        <button type="submit" disabled={busy} className="btn-primary w-full">
          {busy ? 'Saving…' : accept ? `Refund ${Number.isNaN(amount) ? '' : inr(amount)}` : 'Decline refund'}
        </button>
      </form>
    </Dialog>
  )
}
