'use client'

import { useCallback, useEffect, useState } from 'react'
import Toggle from '@/components/motion/Toggle'
import Link from 'next/link'
import toast from 'react-hot-toast'
import CloseStore from '@/components/merchant/CloseStore'
import StorePage from '@/components/merchant/StorePage'
import SalesChart from '@/components/merchant/SalesChart'
import StoreForm from '@/components/merchant/StoreForm'
import Dialog from '@/components/ui/Dialog'
import RemoteImage from '@/components/ui/RemoteImage'
import { ErrorState } from '@/components/ui/StateViews'
import { analyticsApi, extractErrorMessage, healthApi, merchantsApi, type Health, type Merchant, type Overview } from '@/lib/api'
import CountUp from '@/components/ui/CountUp'
import { inr } from '@/lib/orders'

export default function MerchantPage() {
  return (
    <StorePage title="Merchant console" subtitle="Your catalog, sales and rules for AI agents" width="wide">
      {(store, reload) => <Dashboard store={store} reload={reload} />}
    </StorePage>
  )
}

const SCORE_PARTS: [key: string, label: string, max: number][] = [
  ['catalog_completeness', 'Catalog', 25],
  ['policy_quality', 'Policy', 20],
  ['transaction_health', 'Orders', 25],
  ['arm_freshness', 'Manifest freshness', 15],
  ['account_standing', 'Account', 15],
]

function Dashboard({ store, reload }: { store: Merchant; reload: () => void }) {
  const [overview, setOverview] = useState<Overview | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [health, setHealth] = useState<Health | null>(null)
  const [arm, setArm] = useState<unknown>(null)
  const [busy, setBusy] = useState(false)
  const [editing, setEditing] = useState(false)
  const canManage = store.role !== 'OPERATOR'
  const query = `?id=${encodeURIComponent(store.merchant_id)}`

  const load = useCallback(() => {
    analyticsApi.overview(store.merchant_id).then(next => { setError(null); setOverview(next) })
      .catch(err => setError(extractErrorMessage(err, 'Could not load your numbers.')))
  }, [store.merchant_id])
  useEffect(load, [load, store.is_active])
  useEffect(() => { healthApi.get().then(setHealth).catch(() => {}) }, [])

  const run = async (action: () => Promise<unknown>, failure: string) => {
    setBusy(true)
    try { await action() } catch (err) { toast.error(extractErrorMessage(err, failure)) } finally { setBusy(false) }
  }

  const toggleActive = () => run(async () => {
    await merchantsApi.update(store.merchant_id, { is_active: !store.is_active })
    toast.success(store.is_active ? 'Store paused. Agents can no longer find it.' : 'Store is open again.')
    reload()
  }, 'Could not update the store.')

  // A number that asks for attention, or shows what is behind the link.
  const groups: { title: string; links: { label: string; href: string; note?: string | number; owner?: boolean }[] }[] = [
    { title: 'Catalog', links: [
      { label: 'Products', href: `/merchant/products${query}`, note: store.product_count },
      { label: 'Import catalog', href: '/merchant/import', owner: true },
      { label: 'Reviews', href: `/merchant/reviews${query}` },
    ] },
    { title: 'Money', links: [
      { label: 'Orders and refunds', href: `/merchant/orders${query}`, note: overview?.refunds_waiting ? `${overview.refunds_waiting} to decide` : undefined },
      { label: 'Payouts', href: `/merchant/payouts${query}`, owner: true },
      { label: 'Delivery and discounts', href: `/merchant/pricing${query}` },
      { label: 'GST and invoices', href: `/merchant/tax${query}`, owner: true },
    ] },
    { title: 'Control', links: [
      { label: 'Agent policy', href: `/merchant/policy${query}` },
      { label: 'Team', href: `/merchant/team${query}` },
    ] },
  ]

  return (
    <>
      <div className="neo-card p-5 sm:px-6 flex items-center gap-4 flex-wrap">
        <RemoteImage src={store.logo_url} className="w-12 h-12" />
        <div className="flex-1 min-w-[220px]">
          <div className="flex items-baseline gap-2.5">
            <h2 className="text-xl font-bold text-[var(--text-primary)]">{store.name}</h2>
            {(!canManage || !store.is_active) && <span className={store.is_active ? 'chip chip-success' : 'chip chip-warning'}>{store.is_active ? 'Open' : 'Paused'}</span>}
          </div>
          <p className="text-sm text-[var(--text-muted)]">{store.description || 'No description yet.'}</p>
        </div>
        <button onClick={() => run(async () => setArm(await merchantsApi.getArm(store.merchant_id)), 'Could not load the manifest.')} disabled={busy} className="btn-ghost text-sm py-2 px-4">
          View manifest
        </button>
        {canManage && (
          <>
            <button onClick={() => setEditing(true)} disabled={busy} className="btn-ghost text-sm py-2 px-4">
              Edit details
            </button>
            <Toggle checked={store.is_active} onChange={toggleActive} disabled={busy} className="items-center">Open to agents</Toggle>
          </>
        )}
      </div>
      {editing && <StoreForm store={store} onClose={() => setEditing(false)} onSaved={() => { setEditing(false); reload(); load() }} />}

      <div className="grid gap-6 lg:grid-cols-[minmax(0,1fr)_17rem] items-start">
        <div className="space-y-6 min-w-0">
          {error ? <ErrorState message={error} onRetry={() => { setError(null); load() }} /> : !overview ? <div className="neo-card h-36 shimmer" /> : (
            <section aria-label="The last 30 days" className="px-1 sm:px-2 flex flex-wrap items-end gap-x-12 gap-y-5">
              <div>
                <p className="text-sm text-[var(--text-secondary)]">Net revenue, last 30 days</p>
                <p className="font-display text-6xl sm:text-7xl font-bold tracking-tight leading-none text-[var(--text-primary)] mt-1"><CountUp value={inr(overview.revenue.net_30d_inr)} /></p>
              </div>
              <p className="text-sm leading-relaxed text-[var(--text-secondary)] max-w-[30ch] pb-1">
                {overview.transactions.total_30d} orders, {overview.transactions.successful_30d} of them paid.
                {overview.revenue.refunded_30d_inr > 0 && ` ${inr(overview.revenue.refunded_30d_inr)} refunded.`}
              </p>
            </section>
          )}
          <SalesChart merchantId={store.merchant_id} />
        </div>

        <nav aria-label="Store" className="neo-card sheet row-start-1 lg:row-start-auto lg:sticky lg:top-24">
          {groups.map(group => (
            <div key={group.title} className="py-3">
              <h2 className="px-5 pb-1 text-sm font-semibold text-[var(--text-muted)]">{group.title}</h2>
              <ul className="grid grid-cols-2 lg:grid-cols-1">
                {group.links.filter(link => !link.owner || canManage).map(link => (
                  <li key={link.label} className={typeof link.note === 'string' ? 'col-span-2 lg:col-span-1' : undefined}>
                    <Link href={link.href} className="group flex items-baseline justify-between gap-3 px-5 py-2 text-[15px] text-[var(--text-primary)] hover:bg-[var(--surface-soft)] hover:text-[var(--accent)]">
                      {link.label}
                      {link.note !== undefined && <span className={`text-sm whitespace-nowrap ${typeof link.note === 'string' ? 'text-[var(--warning)] font-medium' : 'text-[var(--text-muted)]'}`}>{link.note}</span>}
                    </Link>
                  </li>
                ))}
              </ul>
            </div>
          ))}
        </nav>
      </div>

      {overview && (
        <section className="neo-card p-6 grid gap-x-12 gap-y-6 md:grid-cols-2">
          <div>
            <h2 className="text-lg font-semibold text-[var(--text-primary)]">Agents rate your store {overview.visibility_score.total} of 100</h2>
            <p className="mt-1 text-sm text-[var(--text-secondary)]">The better they can read it, the more often they can offer your products.</p>
            {overview.visibility_score.tips.length > 0 && (
              <ul className="mt-4 space-y-2 text-sm text-[var(--text-primary)] list-disc pl-4 marker:text-[var(--accent)]">
                {overview.visibility_score.tips.map(tip => <li key={tip}>{tip}</li>)}
              </ul>
            )}
          </div>
          <dl className="text-sm self-start tabular-nums">
            {SCORE_PARTS.map(([key, label, max]) => {
              const value = overview.visibility_score.breakdown[key] ?? 0
              return (
                <div key={key} className="flex justify-between gap-4 py-1.5">
                  <dt className="text-[var(--text-secondary)]">{label}</dt>
                  <dd className={value < max ? 'text-[var(--text-primary)]' : 'text-[var(--text-muted)]'}>{value < max ? `${value} of ${max}` : 'Complete'}</dd>
                </div>
              )
            })}
          </dl>
        </section>
      )}

      {health && (
        <p className="px-1 text-sm text-[var(--text-secondary)]">
          {health.payments === 'razorpay'
            ? 'Payments go through Razorpay.'
            : 'Payments are simulated because the API has no Razorpay keys. No real money moves.'}
        </p>
      )}

      {store.role === 'OWNER' && <CloseStore store={store} onClosed={reload} />}

      {arm !== null && (
        <Dialog title="Agent-readable manifest" onClose={() => setArm(null)}>
          <pre className="text-xs text-[var(--text-secondary)] font-mono overflow-auto max-h-[60vh] p-3 rounded-xl bg-[var(--surface-inset)]">
            {JSON.stringify(arm, null, 2)}
          </pre>
        </Dialog>
      )}
    </>
  )
}
