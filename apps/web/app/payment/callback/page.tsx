'use client'

import { Suspense, useEffect, useRef, useState } from 'react'
import { useSearchParams } from 'next/navigation'
import AppShell from '@/components/ui/AppShell'
import PaymentStatus from '@/components/buyer/PaymentStatus'
import { EmptyState, LoadingState } from '@/components/ui/StateViews'
import { paymentsApi } from '@/lib/api'
import { useAuth } from '@/lib/auth'

/** Where Razorpay sends the buyer after paying. The address is never trusted: the API asks Razorpay. */
function Result() {
  const { user } = useAuth()
  const txnId = useSearchParams().get('txn')
  const started = useRef(false)
  const [checked, setChecked] = useState(false)

  useEffect(() => {
    if (!txnId || !user || started.current) return
    started.current = true
    // If this fails, the card below keeps polling and can retry.
    paymentsApi.verify(txnId).catch(() => {}).finally(() => setChecked(true))
  }, [txnId, user])

  if (!txnId) return <EmptyState message="This link has no order." action={{ label: 'Your orders', href: '/buyer/orders' }} />
  // Until Razorpay answers, a buyer who has just paid must not see a Pay button.
  if (!user || !checked) return <LoadingState message="Confirming your payment…" rows={1} />
  return <PaymentStatus transactionId={txnId} />
}

export default function CallbackPage() {
  return (
    <AppShell active="orders" title="Payment result" place="payment" back="/buyer/orders" width="narrow">
      <Suspense fallback={<LoadingState rows={1} />}><Result /></Suspense>
    </AppShell>
  )
}
