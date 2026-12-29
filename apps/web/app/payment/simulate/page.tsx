'use client'

import { Suspense, useEffect, useState } from 'react'
import ProgressButton, { useProgress } from '@/components/motion/ProgressButton'
import { useRouter, useSearchParams } from 'next/navigation'
import AppShell from '@/components/ui/AppShell'
import { EmptyState, ErrorState, LoadingState } from '@/components/ui/StateViews'
import { extractErrorMessage, paymentsApi, transactionsApi, type TransactionDetail } from '@/lib/api'
import { inr, itemsText } from '@/lib/orders'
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
  const payment = useProgress()
  const locked = busy || payment.state !== 'idle'

  useEffect(() => {
    if (!txnId || !user) return
    transactionsApi.get(txnId).then(setOrder)
      .catch(err => setError(extractErrorMessage(err, 'Could not open this payment.')))
  }, [txnId, user])

  const finish = async (outcome: 'paid' | 'failed' | 'expired') => {
    if (!txnId) return
    setMessage('')
    const failed = (err: unknown) => setError(extractErrorMessage(err, 'The simulator is not available.'))
    const leave = () => router.replace(`/payment/callback?txn=${encodeURIComponent(txnId)}`)
    if (outcome === 'paid') {
      if (await payment.run(() => paymentsApi.simulate(txnId, outcome), failed)) leave()
      return
    }
    setBusy(true)
    try {
      await paymentsApi.simulate(txnId, outcome)
      if (outcome === 'expired') return leave()
      setMessage('The payment was declined. The link is still open, so you can try again.')
    } catch (err) {
      failed(err)
    }
    setBusy(false)
  }

  if (!txnId) return <EmptyState message="This payment link is incomplete." action={{ label: 'Your orders', href: '/buyer/orders' }} />
  if (error) return <ErrorState message={error} />
  if (!order) return <LoadingState message="Opening payment…" rows={1} />

  return (
    <div className="neo-card p-8">
      <p className="text-sm text-[var(--text-secondary)]">This payment is simulated, and no real money moves. Choose what should happen.</p>
      <div className="font-display text-5xl font-bold text-[var(--text-primary)] mt-6">{inr(order.amount_inr)}</div>
      <p className="text-sm text-[var(--text-muted)] mt-1 mb-6">
        {itemsText(order)} from {order.merchant_name}
      </p>
      {message && <p role="alert" className="text-sm text-[var(--danger)] mb-4">{message}</p>}
      <ProgressButton state={payment.state} busyLabel="Paying" onClick={() => finish('paid')} disabled={busy} className="btn-primary w-full mb-3">Pay {inr(order.amount_inr)}</ProgressButton>
      <div className="flex gap-3">
        <button onClick={() => finish('failed')} disabled={locked} className="btn-ghost flex-1 justify-center">Decline payment</button>
        <button onClick={() => finish('expired')} disabled={locked} className="btn-ghost flex-1 justify-center">Let link expire</button>
      </div>
    </div>
  )
}

export default function SimulatePage() {
  return (
    <AppShell active="orders" title="Payment" place="payment" width="narrow">
      <Suspense fallback={<LoadingState rows={1} />}><Checkout /></Suspense>
    </AppShell>
  )
}
