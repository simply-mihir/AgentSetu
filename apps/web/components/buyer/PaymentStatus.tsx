'use client'

import { useCallback, useEffect, useRef, useState } from 'react'
import Link from 'next/link'
import { motion } from 'framer-motion'
import toast from 'react-hot-toast'
import { ArrowRight, CheckCircle2, ExternalLink, Lock, RefreshCw } from 'lucide-react'
import AddressDialog from '@/components/orders/AddressDialog'
import { celebrate } from '@/components/world/place'
import Journey from './Journey'
import { extractErrorMessage, paymentsApi, transactionsApi, type TransactionDetail } from '@/lib/api'
import { UNPAID_STATES, chargeRows, inr, itemsText, orderState } from '@/lib/orders'

interface Props {
  transactionId: string
  /** Called once, when the payment is settled or the order is closed. */
  onSettled?: (state: string) => void
}

const POLL_MS = 4000

/** Follows one order from its payment link to a final state. */
export default function PaymentStatus({ transactionId, onSettled }: Props) {
  const [order, setOrder] = useState<TransactionDetail | null>(null)
  const [busy, setBusy] = useState(false)
  const [editing, setEditing] = useState(false)
  const settled = useRef(false)
  const notify = useRef(onSettled)
  useEffect(() => { notify.current = onSettled }, [onSettled])

  const load = useCallback(() => transactionsApi.get(transactionId).then(next => {
    setOrder(next)
    if (!UNPAID_STATES.includes(next.state) && next.state !== 'PAYMENT_UNKNOWN' && !settled.current) {
      settled.current = true
      if (next.state === 'RECEIPT_ISSUED') celebrate()
      notify.current?.(next.state)
    }
  }), [transactionId])

  // Reads our own database, which the payment webhook updates.
  useEffect(() => {
    load().catch(() => {})
    const refresh = () => { if (!settled.current && !document.hidden) load().catch(() => {}) }
    const timer = setInterval(refresh, POLL_MS)
    document.addEventListener('visibilitychange', refresh) // coming back from the payment tab
    return () => {
      clearInterval(timer)
      document.removeEventListener('visibilitychange', refresh)
    }
  }, [load])

  const run = async (action: () => Promise<unknown>, failure: string) => {
    setBusy(true)
    try {
      await action()
    } catch (err) {
      toast.error(extractErrorMessage(err, failure))
    } finally {
      await load().catch(() => {})
      setBusy(false)
    }
  }

  const check = () => run(async () => {
    const result = await paymentsApi.verify(transactionId)
    if (result.state === 'PAYMENT_LINK_CREATED') toast('Not paid yet.')
  }, 'Could not check the payment.')

  if (!order) return <div className="neo-card shimmer h-[360px]" />

  const paid = order.state === 'RECEIPT_ISSUED' || order.state === 'PAYMENT_SUCCESS'
  const open = order.state === 'PAYMENT_LINK_CREATED'
  const unclear = order.state === 'PAYMENT_UNKNOWN'
  const status = orderState(order.state)

  return (
    <motion.div initial={{ opacity: 0, y: 6 }} animate={{ opacity: 1, y: 0 }} className="neo-card p-6">
      <div className="flex items-center gap-2 mb-5">
        <div className="w-9 h-9 rounded-xl bg-[var(--success-bg)] border border-[var(--success-border)] flex items-center justify-center">
          {paid ? <CheckCircle2 className="text-[var(--success)]" size={18} /> : <Lock className="text-[var(--success)]" size={16} />}
        </div>
        <span className="font-semibold text-[var(--text-primary)] text-sm">
          {paid ? 'Payment confirmed' : open ? 'Ready to pay' : 'Payment'}
        </span>
        <span className={`${status.chip} ml-auto`} aria-live="polite">{status.label}</span>
      </div>

      {(open || paid) && <Journey paid={paid} />}

      <div className="text-center py-5 mb-5 rounded-2xl bg-[var(--surface-soft)] border border-[var(--border)]">
        <div className="text-4xl font-extrabold text-[var(--text-primary)] tracking-tight">{inr(order.amount_inr)}</div>
        <p className="text-[var(--text-muted)] text-xs mt-2">
          {itemsText(order)} · {order.merchant_name}
        </p>
        <p className="text-[var(--text-muted)] text-xs mt-1">
          {chargeRows(order.charges).map(([label, value]) => `${label} ${value}`).join(' · ')}
        </p>
      </div>

      {(open || paid) && order.delivery?.address && (
        <p className="text-sm text-[var(--text-secondary)] mb-4">
          Deliver to {order.delivery.address.recipient_name}, {order.delivery.address.line1}, {order.delivery.address.city}{' '}
          {order.delivery.address.postal_code}.{' '}
          {order.delivery.status === 'PENDING' && (
            <button onClick={() => setEditing(true)} className="text-[var(--accent)] font-medium">Change</button>
          )}
        </p>
      )}
      {editing && (
        <AddressDialog
          transactionId={transactionId} initial={order.delivery?.address}
          onClose={() => setEditing(false)}
          onSaved={() => { setEditing(false); load().catch(() => {}) }}
        />
      )}
      {paid && (
        <Link href={`/buyer/receipt?txn=${transactionId}`} className="btn-primary w-full mb-3">
          View receipt <ArrowRight size={14} />
        </Link>
      )}
      {open && order.razorpay_payment_link_url && (
        <a href={order.razorpay_payment_link_url} target="_blank" rel="noopener noreferrer" className="btn-primary w-full mb-3">
          Pay {inr(order.amount_inr)} <ExternalLink size={14} />
        </a>
      )}
      {!paid && order.recovery_action && (
        <p className="text-sm text-[var(--text-secondary)] mb-4">{order.recovery_action}</p>
      )}

      <div className="flex gap-2 flex-wrap">
        {(open || unclear) && (
          <button onClick={check} disabled={busy} className="btn-ghost flex-1 justify-center text-sm py-2.5">
            <RefreshCw size={14} className={busy ? 'animate-spin' : ''} /> Check status
          </button>
        )}
        {open && (
          <button
            onClick={() => run(() => paymentsApi.cancel(transactionId), 'Could not cancel the order.')}
            disabled={busy} className="btn-ghost text-sm py-2.5 px-4"
          >
            Cancel order
          </button>
        )}
        <Link href={`/audit?txn=${transactionId}`} className="btn-ghost text-sm py-2.5 px-4">Audit trail</Link>
      </div>

      {open && (
        <p className="mt-4 text-center text-[var(--text-muted)] text-xs">
          This page updates by itself after you pay.
        </p>
      )}
    </motion.div>
  )
}
