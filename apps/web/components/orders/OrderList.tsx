'use client'

import { useCallback, useEffect, useState, type ReactNode } from 'react'
import { format } from 'date-fns'
import toast from 'react-hot-toast'
import { ChevronLeft, ChevronRight, Download, RefreshCw } from 'lucide-react'
import { extractErrorMessage, transactionsApi, type Transaction, type TransactionQuery } from '@/lib/api'
import { DELIVERY_STATES, FILTER_STATES, fullyRefunded, inr, orderState, refundState, itemsText } from '@/lib/orders'
import ProgressButton, { useProgress } from '@/components/motion/ProgressButton'
import SearchField from '@/components/motion/SearchField'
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
  const csv = useProgress()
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
    await csv.run(() => transactionsApi.exportCsv(query), () => toast.error('Could not export these orders.'))
  }

  const filtered = !!(q || state)
  const pages = Math.ceil((data?.total ?? 0) / PAGE_SIZE)

  return (
    <div className="space-y-4">
      <div className="flex gap-2 flex-wrap">
        <SearchField value={search} onChange={setSearch} label="Search orders" placeholder="Product, store, request or ID" />
        <select
          value={state} onChange={e => { setState(e.target.value); setPage(0) }}
          aria-label="Filter by status" className="neo-input text-sm w-auto!"
        >
          <option value="">All statuses</option>
          {FILTER_STATES.map(s => <option key={s} value={s}>{orderState(s).label}</option>)}
        </select>
        <ProgressButton state={csv.state} busyLabel="Preparing the CSV file" onClick={exportCsv} disabled={!data?.total} className="btn-ghost text-sm py-2 px-3 sm:ml-auto disabled:opacity-40">
          <Download size={14} /> CSV
        </ProgressButton>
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
        <div className={`handoff neo-card sheet overflow-hidden transition-opacity ${loading ? 'opacity-60' : ''}`}>
          {data.items.map(txn => {
            const noDelivery = fullyRefunded(txn.refund_status, txn.refund_amount_inr, txn.amount_inr)
            // "Paid" is not worth saying once the parcel is on its way, or when all of it was paid back.
            const statuses = [
              !noDelivery && ((txn.state === 'RECEIPT_ISSUED' && txn.delivery_status && DELIVERY_STATES[txn.delivery_status]) || orderState(txn.state)),
              txn.refund_status && refundState(txn.refund_status, txn.refund_amount_inr, txn.amount_inr),
            ].filter(status => !!status)
            const isOpen = open === txn.transaction_id
            return (
              <div key={txn.transaction_id} className={isOpen ? 'bg-[var(--surface-soft)]' : undefined}>
                <div className="flex items-center gap-x-5 gap-y-3 flex-wrap sm:flex-nowrap px-5 py-4">
                  <button
                    onClick={() => setOpen(isOpen ? null : txn.transaction_id)} aria-expanded={isOpen}
                    className="group w-full sm:w-auto sm:flex-1 grid grid-cols-[minmax(0,1fr)_auto] gap-x-4 text-left"
                  >
                    <span className="min-w-0">
                      <span className="text-[15px] font-medium text-[var(--text-primary)] group-hover:text-[var(--accent)] block truncate">
                        {itemsText(txn) || txn.buyer_intent}
                      </span>
                      <span className="block text-[13px] text-[var(--text-muted)] mt-0.5">
                        {[scope !== 'sales' && txn.merchant_name, format(new Date(txn.created_at), 'd MMM yyyy, HH:mm'), txn.agent_name && `started by ${txn.agent_name}`].filter(Boolean).join(', ')}
                      </span>
                    </span>
                    <span className="text-right">
                      <span className="block text-[15px] font-semibold tabular-nums text-[var(--text-primary)]">{txn.amount_inr != null && inr(txn.amount_inr)}</span>
                      {statuses.map(status => <span key={status.label} className={`block ${status.chip}`}>{status.label}</span>)}
                    </span>
                  </button>
                  {actions && <div className="flex gap-2 flex-wrap shrink-0 sm:w-52 empty:hidden sm:empty:block">{actions(txn, reload)}</div>}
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
