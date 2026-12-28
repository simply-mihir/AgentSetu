'use client'

import { motion } from 'framer-motion'
import { ShieldAlert, CheckCircle, ArrowLeft } from 'lucide-react'
import type { Charges, OrderLine } from '@/lib/api'
import { chargeRows, inr } from '@/lib/orders'

export interface PendingOrder {
  product_name: string
  merchant_name: string
  amount_inr: number
  quantity: number
  /** Every product, if the order has several. */
  items?: OrderLine[]
  charges?: Charges
  delivery?: string
  returns?: string
  /** Why approval is needed. Missing when the buyer resumes an order. */
  message?: string
}

interface Props {
  order: PendingOrder
  busy: boolean
  onApprove: () => void
  onBack?: () => void
  onCancel: () => void
}

export default function ApprovalSheet({ order, busy, onApprove, onBack, onCancel }: Props) {
  const rows = [
    ...(order.items && order.items.length > 1
      ? order.items.map(item => [`${item.quantity} × ${item.name}`, inr(item.unit_price_inr * item.quantity)])
      : [['Product', order.quantity > 1 ? `${order.quantity} × ${order.product_name}` : order.product_name]]),
    ...chargeRows(order.charges),
    ['Merchant', order.merchant_name],
    ['Delivery', order.delivery],
    ['Returns', order.returns],
  ].filter(([, value]) => value)

  return (
    <motion.div
      initial={{ opacity: 0, scale: 0.97 }}
      animate={{ opacity: 1, scale: 1 }}
      className="neo-card p-6"
    >
      <div className="flex items-center gap-2 mb-5">
        <div className="w-9 h-9 rounded-xl bg-[var(--warning-bg)] border border-[var(--warning-border)] flex items-center justify-center">
          <ShieldAlert className="text-[var(--warning)]" size={18} />
        </div>
        <span className="font-semibold text-[var(--text-primary)] text-sm">Your approval is needed</span>
      </div>

      <div className="text-center py-5 mb-5 rounded-2xl bg-[var(--surface-soft)] border border-[var(--border)]">
        <p className="text-[var(--text-muted)] text-sm mb-1">Total</p>
        <div className="text-4xl font-extrabold text-[var(--text-primary)] tracking-tight">{inr(order.amount_inr)}</div>
        {order.message && <p className="text-[var(--text-muted)] text-xs mt-2 px-4">{order.message}</p>}
      </div>

      <dl className="space-y-2.5 mb-5">
        {rows.map(([label, value]) => (
          <div key={label} className="flex justify-between text-sm gap-4">
            <dt className="text-[var(--text-muted)]">{label}</dt>
            <dd className="text-[var(--text-primary)] font-medium text-right">{value}</dd>
          </div>
        ))}
      </dl>

      <p className="text-[var(--text-muted)] text-xs text-center mb-5 leading-relaxed">
        This approval covers this exact amount, merchant and contents. You still pay yourself in the next step.
      </p>

      <div className="flex gap-3">
        {onBack && (
          <button onClick={onBack} disabled={busy} className="btn-ghost flex-1 justify-center py-3">
            <ArrowLeft size={16} /> Choose another
          </button>
        )}
        <button onClick={onApprove} disabled={busy} className="btn-trust flex-1 justify-center py-3 disabled:opacity-50">
          <CheckCircle size={16} /> Approve {inr(order.amount_inr)}
        </button>
      </div>
      <button
        onClick={onCancel} disabled={busy}
        className="block mx-auto mt-4 text-xs text-[var(--text-muted)] hover:text-[var(--danger)] transition-colors"
      >
        Cancel this order
      </button>
    </motion.div>
  )
}
