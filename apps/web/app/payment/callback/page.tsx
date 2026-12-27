'use client'

import { Suspense, useEffect, useRef } from 'react'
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
  const checked = useRef(false)

  useEffect(() => {
    if (!txnId || !user || checked.current) return
    checked.current = true
    paymentsApi.verify(txnId).catch(() => {}) // the card below keeps polling and can retry
  }, [txnId, user])

  if (!txnId) return <EmptyState message="This link has no order." action={{ label: 'Your orders', href: '/buyer/orders' }} />
  if (!user) return <LoadingState rows={1} />
  return <PaymentStatus transactionId={txnId} />
}

export default function CallbackPage() {
  return (
    <AppShell active="orders" title="Payment result" back="/buyer/orders" width="narrow">
      <Suspense fallback={<LoadingState rows={1} />}><Result /></Suspense>
    </AppShell>
  )
}
