'use client'

import { useCallback, useEffect, useState, type ReactNode } from 'react'
import { format } from 'date-fns'
import toast from 'react-hot-toast'
import { ChevronDown, ChevronLeft, ChevronRight, Download, RefreshCw, Search } from 'lucide-react'
import { extractErrorMessage, transactionsApi, type Transaction, type TransactionQuery } from '@/lib/api'
import { DELIVERY_STATES, FILTER_STATES, fullyRefunded, inr, orderState, refundState } from '@/lib/orders'
import { EmptyState, ErrorState, LoadingState } from '@/components/ui/StateViews'
import TransactionTimeline from '@/components/audit/TransactionTimeline'

const PAGE_SIZE = 20

interface Props {
  scope?: 'purchases' | 'sales'
  merchantId?: string
  emptyMessage: string
  emptyAction?: { label: string; href: string }
  /** Buttons for one row. Call `reload` after changing the order. */
  actions?: (txn: Transaction, reload: () => void) => ReactNode
}

/** Searchable, filterable, paged list of transactions. Click a row to see its audit trail. */
export default function OrderList({ scope, merchantId, emptyMessage, emptyAction, actions }: Props) {
  const [search, setSearch] = useState('')
  const [q, setQ] = useState('')
  const [state, setState] = useState('')
  const [page, setPage] = useState(0)
  const [version, setVersion] = useState(0)
  const [data, setData] = useState<{ items: Transaction[]; total: number } | null>(null)
  const [answer, setAnswer] = useState<{ request: string; error?: string } | null>(null)
  const [exporting, setExporting] = useState(false)
  const [open, setOpen] = useState<string | null>(null)

  const reload = useCallback(() => setVersion(v => v + 1), [])

  useEffect(() => {
    const timer = setTimeout(() => { setQ(search.trim()); setPage(0) }, 300)
    return () => clearTimeout(timer)
  }, [search])

  // Start again at the first page when the list shows other orders.
  const source = JSON.stringify([scope, merchantId])
  const [shownSource, setShownSource] = useState(source)
  if (source !== shownSource) {
    setShownSource(source)
    setPage(0)
    setOpen(null)
  }

  // An answer counts only for the request it belongs to; until then the list is loading.
  const request = JSON.stringify([scope, merchantId, q, state, page, version])
  const loading = answer?.request !== request
  const error = loading ? undefined : answer.error

  useEffect(() => {
    let current = true // ignore answers to an older search
    transactionsApi.list({
      scope, merchant_id: merchantId, q: q || undefined, state: state || undefined,
      limit: PAGE_SIZE, offset: page * PAGE_SIZE,
    })
      .then(result => { if (current) { setData(result); setAnswer({ request }) } })
      .catch(err => { if (current) setAnswer({ request, error: extractErrorMessage(err, 'Could not load orders.') }) })
    return () => { current = false }
  }, [scope, merchantId, q, state, page, request])

  const exportCsv = async () => {
    const query: TransactionQuery = { scope, merchant_id: merchantId, q: q || undefined, state: state || undefined }
    setExporting(true)
    try {
      await transactionsApi.exportCsv(query)
    } catch {
      toast.error('Could not export these orders.')
    } finally {
      setExporting(false)
    }
  }

  const filtered = !!(q || state)
  const pages = Math.ceil((data?.total ?? 0) / PAGE_SIZE)

  return (
    <div className="space-y-4">
      <div className="flex gap-2 flex-wrap">
        <div className="relative flex-1 min-w-[200px]">
          <Search size={15} className="absolute left-4 top-1/2 -translate-y-1/2 text-[var(--text-muted)]" />
          <input
            value={search} onChange={e => setSearch(e.target.value)} maxLength={100} aria-label="Search orders"
            placeholder="Search product, merchant, request or ID" className="neo-input pl-11 text-sm"
          />
        </div>
        <select
          value={state} onChange={e => { setState(e.target.value); setPage(0) }}
          aria-label="Filter by status" className="neo-input text-sm w-auto!"
        >
          <option value="">All statuses</option>
          {FILTER_STATES.map(s => <option key={s} value={s}>{orderState(s).label}</option>)}
        </select>
        <button onClick={exportCsv} disabled={exporting || !data?.total} className="btn-ghost text-sm py-2 px-3 disabled:opacity-40">
          <Download size={14} /> CSV
        </button>
        <button onClick={reload} aria-label="Refresh" className="btn-ghost text-sm py-2 px-3">
          <RefreshCw size={14} className={loading ? 'animate-spin' : ''} />
        </button>
      </div>

      {error ? (
        <ErrorState message={error} onRetry={reload} />
      ) : !data ? (
        <LoadingState message="Loading orders…" />
      ) : !data.items.length ? (
        filtered ? (
          <EmptyState
            message="No orders match these filters."
            action={{ label: 'Clear filters', onClick: () => { setSearch(''); setQ(''); setState('') } }}
          />
        ) : <EmptyState message={emptyMessage} action={emptyAction} />
      ) : (
        <div className={`space-y-2 transition-opacity ${loading ? 'opacity-60' : ''}`}>
          {data.items.map(txn => {
            const status = orderState(txn.state)
            const refund = txn.refund_status && refundState(txn.refund_status, txn.refund_amount_inr, txn.amount_inr)
            const noDelivery = fullyRefunded(txn.refund_status, txn.refund_amount_inr, txn.amount_inr)
            const delivery = txn.state === 'RECEIPT_ISSUED' && !noDelivery && txn.delivery_status
              ? DELIVERY_STATES[txn.delivery_status] : undefined
            const isOpen = open === txn.transaction_id
            return (
              <div key={txn.transaction_id} className="neo-card overflow-hidden">
                <div className="flex items-center gap-3 flex-wrap p-4">
                  <button
                    onClick={() => setOpen(isOpen ? null : txn.transaction_id)} aria-expanded={isOpen}
                    className="flex-1 min-w-[220px] flex items-start gap-3 text-left"
                  >
                    {isOpen ? <ChevronDown size={16} className="mt-1 shrink-0 text-[var(--text-muted)]" />
                      : <ChevronRight size={16} className="mt-1 shrink-0 text-[var(--text-muted)]" />}
                    <span className="min-w-0 block">
                      <span className="flex items-center gap-2 flex-wrap mb-1">
                        <span className={status.chip} style={{ fontSize: 10 }}>{status.label}</span>
                        {refund && <span className={refund.chip} style={{ fontSize: 10 }}>{refund.label}</span>}
                        {delivery && <span className={delivery.chip} style={{ fontSize: 10 }}>{delivery.label}</span>}
                        {txn.amount_inr != null && (
                          <span className="text-[var(--text-primary)] font-semibold text-sm">{inr(txn.amount_inr)}</span>
                        )}
                      </span>
                      <span className="text-sm text-[var(--text-primary)] block truncate">
                        {txn.product_name ? `${txn.quantity > 1 ? `${txn.quantity} × ` : ''}${txn.product_name}` : txn.buyer_intent}
                      </span>
                      <span className="flex gap-3 text-xs text-[var(--text-muted)] mt-1 flex-wrap">
                        {txn.merchant_name && <span>{txn.merchant_name}</span>}
                        {txn.agent_name && <span>Started by {txn.agent_name}</span>}
                        <span>{format(new Date(txn.created_at), 'd MMM yyyy, HH:mm')}</span>
                      </span>
                    </span>
                  </button>
                  {actions && <div className="flex gap-2 flex-wrap">{actions(txn, reload)}</div>}
                </div>
                {isOpen && (
                  <div className="border-t border-[var(--border)] p-5">
                    <p className="text-xs font-mono text-[var(--text-muted)] mb-4 break-all">{txn.transaction_id}</p>
                    <TransactionTimeline transactionId={txn.transaction_id} />
                  </div>
                )}
              </div>
            )
          })}
        </div>
      )}

      {pages > 1 && !error && (
        <div className="flex items-center justify-center gap-3 text-sm text-[var(--text-muted)]">
          <button onClick={() => setPage(p => p - 1)} disabled={page === 0} aria-label="Previous page" className="btn-ghost py-1.5 px-3 disabled:opacity-40">
            <ChevronLeft size={14} />
          </button>
          Page {page + 1} of {pages}
          <button onClick={() => setPage(p => p + 1)} disabled={page + 1 >= pages} aria-label="Next page" className="btn-ghost py-1.5 px-3 disabled:opacity-40">
            <ChevronRight size={14} />
          </button>
        </div>
      )}
    </div>
  )
}
