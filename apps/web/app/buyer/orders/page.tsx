'use client'

import { useEffect, useState } from 'react'
import { useRouter } from 'next/navigation'
import Link from 'next/link'
import toast from 'react-hot-toast'
import { ArrowRight, Receipt, RotateCcw, ShoppingCart } from 'lucide-react'
import AppShell from '@/components/ui/AppShell'
import OrderList from '@/components/orders/OrderList'
import { buyerApi, extractErrorMessage, transactionsApi, type BuyerPolicy } from '@/lib/api'
import { REORDER_STATES, UNPAID_STATES, inr } from '@/lib/orders'
import { useAuth } from '@/lib/auth'

export default function OrdersPage() {
  const { isAuthenticated } = useAuth()
  const router = useRouter()
  const [policy, setPolicy] = useState<BuyerPolicy | null>(null)
  const [busy, setBusy] = useState<string | null>(null)

  useEffect(() => {
    if (isAuthenticated) buyerApi.getPolicy().then(setPolicy).catch(() => {})
  }, [isAuthenticated])

  const reorder = async (transactionId: string) => {
    setBusy(transactionId)
    try {
      const order = await transactionsApi.reorder(transactionId)
      router.push(`/buyer?txn=${order.transaction_id}`)
    } catch (err) {
      toast.error(extractErrorMessage(err, 'Could not order this again.'))
      setBusy(null)
    }
  }

  return (
    <AppShell active="orders" title="Your orders" subtitle="Everything you asked for, bought or cancelled" back="/buyer"
      actions={<Link href="/buyer/basket" className="btn-ghost text-sm py-2 px-4"><ShoppingCart size={14} /> Basket</Link>}
    >
      {policy && (
        <div className="neo-card p-4 flex items-center gap-4 flex-wrap text-sm">
          <span className="text-[var(--text-secondary)]">
            <strong className="text-[var(--text-primary)]">{inr(policy.spent_today_inr)}</strong> spent or reserved today,{' '}
            <strong className="text-[var(--text-primary)]">{inr(policy.remaining_today_inr)}</strong> left
          </span>
          <Link href="/settings" className="text-[var(--accent)] ml-auto">Change limits</Link>
        </div>
      )}
      {isAuthenticated && (
        <OrderList
          scope="purchases"
          emptyMessage="No orders yet. Tell the agent what you want to buy."
          emptyAction={{ label: 'Start shopping', href: '/buyer' }}
          actions={txn => (
            <>
              {(UNPAID_STATES.includes(txn.state) || txn.state === 'PAYMENT_UNKNOWN') && (
                <Link href={`/buyer?txn=${txn.transaction_id}`} className="btn-ghost text-xs py-1.5 px-3">
                  Continue <ArrowRight size={12} />
                </Link>
              )}
              {txn.state === 'RECEIPT_ISSUED' && (
                <Link href={`/buyer/receipt?txn=${txn.transaction_id}`} className="btn-ghost text-xs py-1.5 px-3">
                  <Receipt size={12} /> Receipt
                </Link>
              )}
              {REORDER_STATES.includes(txn.state) && txn.product_name && (
                <button
                  onClick={() => reorder(txn.transaction_id)} disabled={busy !== null}
                  className="btn-ghost text-xs py-1.5 px-3 disabled:opacity-50"
                >
                  <RotateCcw size={12} /> Order again
                </button>
              )}
            </>
          )}
        />
      )}
    </AppShell>
  )
}
