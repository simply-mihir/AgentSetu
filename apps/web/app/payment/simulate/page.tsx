'use client'

import { Suspense, useEffect, useState } from 'react'
import { useRouter, useSearchParams } from 'next/navigation'
import { FlaskConical } from 'lucide-react'
import AppShell from '@/components/ui/AppShell'
import { EmptyState, ErrorState, LoadingState } from '@/components/ui/StateViews'
import { extractErrorMessage, paymentsApi, transactionsApi, type TransactionDetail } from '@/lib/api'
import { inr } from '@/lib/orders'
import { useAuth } from '@/lib/auth'

/** Stands in for Razorpay's payment page when the API runs in demo mode without keys. */
function Checkout() {
  const { user } = useAuth()
  const router = useRouter()
  const txnId = useSearchParams().get('txn')
  const [order, setOrder] = useState<TransactionDetail | null>(null)
  const [message, setMessage] = useState('')
  const [error, setError] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)

  useEffect(() => {
    if (!txnId || !user) return
    transactionsApi.get(txnId).then(setOrder)
      .catch(err => setError(extractErrorMessage(err, 'Could not open this payment.')))
  }, [txnId, user])

  const finish = async (outcome: 'paid' | 'failed' | 'expired') => {
    if (!txnId) return
    setBusy(true)
    setMessage('')
    try {
      await paymentsApi.simulate(txnId, outcome)
      if (outcome === 'failed') {
        setMessage('The payment was declined. The link is still open, so you can try again.')
        setBusy(false)
      } else {
        router.replace(`/payment/callback?txn=${encodeURIComponent(txnId)}`)
      }
    } catch (err) {
      setError(extractErrorMessage(err, 'The simulator is not available.'))
      setBusy(false)
    }
  }

  if (!txnId) return <EmptyState message="This payment link is incomplete." action={{ label: 'Your orders', href: '/buyer/orders' }} />
  if (error) return <ErrorState message={error} />
  if (!order) return <LoadingState message="Opening payment…" rows={1} />

  return (
    <div className="neo-card p-8 text-center">
      <span className="chip chip-warning"><FlaskConical size={11} /> Simulated payment</span>
      <p className="text-sm text-[var(--text-secondary)] mt-3">No real money moves. Choose what should happen.</p>
      <div className="text-4xl font-extrabold text-[var(--text-primary)] mt-6">{inr(order.amount_inr)}</div>
      <p className="text-sm text-[var(--text-muted)] mt-1 mb-6">
        {order.quantity > 1 && `${order.quantity} × `}{order.product_name} · {order.merchant_name}
      </p>
      {message && <p role="alert" className="text-sm text-[var(--danger)] mb-4">{message}</p>}
      <button onClick={() => finish('paid')} disabled={busy} className="btn-primary w-full mb-3">Pay {inr(order.amount_inr)}</button>
      <div className="flex gap-3">
        <button onClick={() => finish('failed')} disabled={busy} className="btn-ghost flex-1 justify-center">Decline payment</button>
        <button onClick={() => finish('expired')} disabled={busy} className="btn-ghost flex-1 justify-center">Let link expire</button>
      </div>
    </div>
  )
}

export default function SimulatePage() {
  return (
    <AppShell active="orders" title="Payment" width="narrow">
      <Suspense fallback={<LoadingState rows={1} />}><Checkout /></Suspense>
    </AppShell>
  )
}
