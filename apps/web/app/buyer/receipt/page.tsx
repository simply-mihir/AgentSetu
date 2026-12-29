'use client'

import { Suspense, useCallback, useEffect, useState } from 'react'
import { useSearchParams } from 'next/navigation'
import Link from 'next/link'
import { format } from 'date-fns'
import { CheckCircle2, FileText, Printer, RotateCcw, ShieldCheck } from 'lucide-react'
import AppShell from '@/components/ui/AppShell'
import EventTimeline from '@/components/audit/EventTimeline'
import SealNote from '@/components/audit/SealNote'
import DeliveryCard from '@/components/orders/DeliveryCard'
import OrderReviews from '@/components/reviews/OrderReviews'
import RefundDialog from '@/components/orders/RefundDialog'
import { EmptyState, ErrorState, LoadingState } from '@/components/ui/StateViews'
import { extractErrorMessage, paymentsApi, type AuditEvent, type AuditIntegrity, type Charges, type Delivery, type Refund, type TaxDocument } from '@/lib/api'
import { chargeRows, deliveryText, fullyRefunded, inr, orderState, refundState, returnText } from '@/lib/orders'
import { useAuth } from '@/lib/auth'

interface ReceiptData {
  receipt: {
    transaction_id: string
    state: string
    created_at: string
    total_amount_inr: number | null
    buyer: { buyer_id: string }
    merchant: { name: string | null }
    line_items: {
      name: string | null; quantity: number; unit_price_inr: number | null
      delivery_sla_days: [number, number] | null; return_policy: string | null
    }[]
    charges: Charges
    intent: { raw: string | null }
    policy: { decision: string | null }
    approval: { approval_id: string | null }
    payment: { payment_id: string | null; payment_link_id: string | null }
  }
  receipt_hash: string
  refund: Refund | null
  delivery: Delivery | null
  tax_documents: TaxDocument[]
  audit_trail: AuditEvent[]
  integrity: AuditIntegrity
}

function ReceiptContent() {
  const { user } = useAuth()
  const txnId = useSearchParams().get('txn')
  const [data, setData] = useState<ReceiptData | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [refunding, setRefunding] = useState(false)

  const load = useCallback(() => {
    if (!txnId || !user) return
    paymentsApi.getReceipt(txnId)
      .then(receipt => { setError(null); setData(receipt) })
      .catch(err => setError(extractErrorMessage(err, 'Could not load this receipt.')))
  }, [txnId, user])

  useEffect(load, [load])

  if (!txnId) return <EmptyState message="Choose an order to see its receipt." action={{ label: 'Your orders', href: '/buyer/orders' }} />
  if (error) return <ErrorState message={error} onRetry={() => { setError(null); load() }} />
  if (!data) return <LoadingState message="Loading receipt…" />

  const { receipt, receipt_hash, refund, delivery, tax_documents, audit_trail, integrity } = data
  const items = receipt.line_items
  const item = items.length === 1 ? items[0] : undefined
  const paid = receipt.state === 'RECEIPT_ISSUED'
  const status = orderState(receipt.state)
  const isBuyer = receipt.buyer.buyer_id === user?.user_id
  const refunded = refund && refundState(refund.status, refund.amount_inr, receipt.total_amount_inr)
  const canRefund = paid && isBuyer && (!refund || refund.status === 'FAILED')

  const rows = [
    ['You asked for', receipt.intent.raw],
    ['Merchant', receipt.merchant.name],
    ...(item ? [['Product', item.name], ['Quantity', `${item.quantity} × ${inr(item.unit_price_inr)}`]]
      : items.map(line => [`${line.quantity} × ${line.name}`, inr((line.unit_price_inr ?? 0) * line.quantity)])),
    ...chargeRows(receipt.charges),
    ['Expected delivery', item?.delivery_sla_days && deliveryText(...item.delivery_sla_days)],
    ['Returns', item?.return_policy && returnText(item.return_policy)],
    ['Authorized by', receipt.approval.approval_id ? `Your approval (${receipt.approval.approval_id})` : 'Automatic, within limits'],
    ['Payment ID', receipt.payment.payment_id || receipt.payment.payment_link_id],
    ['Order date', format(new Date(receipt.created_at), 'd MMM yyyy, HH:mm')],
  ].filter(([, value]) => value)

  return (
    <>
      <div className="neo-card p-8 text-center">
        {paid && <CheckCircle2 className="text-[var(--success)] mx-auto mb-3" size={36} />}
        <div className="text-3xl font-extrabold text-[var(--text-primary)]">{inr(receipt.total_amount_inr)}</div>
        <div className="flex justify-center gap-2 mt-3 flex-wrap">
          <span className={status.chip}>{status.label}</span>
          {refunded && <span className={refunded.chip}>{refunded.label}</span>}
        </div>
        <p className="text-[var(--text-muted)] text-xs font-mono mt-3 break-all">{receipt.transaction_id}</p>
      </div>

      <dl className="neo-card p-6">
        {rows.map(([label, value]) => (
          <div key={label} className="flex justify-between gap-4 py-2.5 border-b border-[var(--border)] last:border-0 text-sm">
            <dt className="text-[var(--text-muted)]">{label}</dt>
            <dd className="text-right text-[var(--text-primary)] break-words min-w-0">{value}</dd>
          </div>
        ))}
      </dl>

      {paid && (delivery || !fullyRefunded(refund?.status, refund?.amount_inr, receipt.total_amount_inr)) && (
        <DeliveryCard transactionId={receipt.transaction_id} delivery={delivery} isBuyer={isBuyer} onChange={load} />
      )}

      {isBuyer && delivery?.status === 'DELIVERED' && <OrderReviews transactionId={receipt.transaction_id} />}

      {refund && refunded && (
        <div className="neo-card p-6 text-sm space-y-1">
          <h2 className="font-semibold text-[var(--text-primary)]">{refunded.label}: {inr(refund.amount_inr)}</h2>
          {refund.reason && <p className="text-[var(--text-secondary)]">Reason: {refund.reason}</p>}
          {refund.decision_note && <p className="text-[var(--text-secondary)]">Note: {refund.decision_note}</p>}
        </div>
      )}

      <div className="flex gap-3 flex-wrap print:hidden">
        {canRefund && (
          <button onClick={() => setRefunding(true)} className="btn-ghost flex-1 justify-center">
            <RotateCcw size={15} /> Request a refund
          </button>
        )}
        {tax_documents.length > 0 && (
          <Link href={`/buyer/invoice?txn=${receipt.transaction_id}`} className="btn-ghost flex-1 justify-center">
            <FileText size={15} /> GST invoice
          </Link>
        )}
        <button onClick={() => window.print()} className="btn-ghost flex-1 justify-center">
          <Printer size={15} /> Print
        </button>
        <Link href="/buyer" className="btn-primary flex-1">New purchase</Link>
      </div>

      <div className="neo-card p-6">
        <h2 className="flex items-center gap-2 font-semibold text-[var(--text-primary)] mb-4">
          <ShieldCheck size={16} className="text-[var(--success)]" /> Audit trail
        </h2>
        <SealNote integrity={integrity} />
        <EventTimeline events={audit_trail} />
      </div>

      <details className="neo-card overflow-hidden print:hidden">
        <summary className="p-4 cursor-pointer text-[var(--text-secondary)] text-sm font-medium">Machine-readable receipt</summary>
        <p className="px-4 pb-3 text-xs text-[var(--text-muted)] font-mono break-all">SHA-256 {receipt_hash}</p>
        <pre className="p-4 text-xs text-[var(--text-muted)] overflow-x-auto font-mono border-t border-[var(--border)] bg-[var(--surface-inset)]">
          {JSON.stringify(receipt, null, 2)}
        </pre>
      </details>

      {refunding && (
        <RefundDialog
          transactionId={receipt.transaction_id} amount={receipt.total_amount_inr || 0}
          onClose={() => setRefunding(false)}
          onDone={() => { setRefunding(false); load() }}
        />
      )}
    </>
  )
}

export default function ReceiptPage() {
  return (
    <AppShell active="orders" title="Receipt" place="receipt" back="/buyer/orders" width="narrow">
      <Suspense fallback={<LoadingState message="Loading receipt…" />}><ReceiptContent /></Suspense>
    </AppShell>
  )
}
