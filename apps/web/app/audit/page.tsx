'use client'

import { Suspense, useState } from 'react'
import { useSearchParams } from 'next/navigation'
import Link from 'next/link'
import AppShell from '@/components/ui/AppShell'
import OrderList from '@/components/orders/OrderList'
import PillTabs from '@/components/motion/PillTabs'
import TransactionTimeline from '@/components/audit/TransactionTimeline'
import { LoadingState } from '@/components/ui/StateViews'
import { useAuth } from '@/lib/auth'

function AuditContent() {
  const { user } = useAuth()
  const txnId = useSearchParams().get('txn')
  const isMerchant = !!user?.role.startsWith('MERCHANT')
  const [scope, setScope] = useState<'sales' | 'purchases'>('sales')

  if (!user) return <LoadingState />
  if (txnId) {
    return (
      <div className="neo-card p-6">
        <div className="flex justify-between gap-4 mb-5 text-sm">
          <span className="font-mono text-[var(--text-muted)] break-all">{txnId}</span>
          <Link href="/audit" className="text-[var(--accent)] whitespace-nowrap">Show all</Link>
        </div>
        <TransactionTimeline transactionId={txnId} />
      </div>
    )
  }
  return (
    <>
      {isMerchant && (
        <PillTabs label="Which transactions" options={[['sales', 'Store sales'], ['purchases', 'My purchases']]} value={scope} onChange={setScope} />
      )}
      <OrderList
        scope={isMerchant ? scope : undefined}
        emptyMessage="No transactions yet. Every step of an order will be recorded here."
        emptyAction={{ label: 'Start shopping', href: '/buyer' }}
      />
    </>
  )
}

export default function AuditPage() {
  return (
    <AppShell active="audit" title="Audit center" subtitle="Who did what, when and why. Open a transaction to see each step.">
      <Suspense fallback={<LoadingState />}><AuditContent /></Suspense>
    </AppShell>
  )
}
