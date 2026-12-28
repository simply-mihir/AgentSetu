'use client'

import { useCallback, useEffect, useState } from 'react'
import Link from 'next/link'
import toast from 'react-hot-toast'
import { Code, CreditCard, Pause, Pencil, Play, RotateCcw } from 'lucide-react'
import CloseStore from '@/components/merchant/CloseStore'
import StorePage from '@/components/merchant/StorePage'
import SalesChart from '@/components/merchant/SalesChart'
import StoreForm from '@/components/merchant/StoreForm'
import Dialog from '@/components/ui/Dialog'
import RemoteImage from '@/components/ui/RemoteImage'
import { ErrorState } from '@/components/ui/StateViews'
import { analyticsApi, extractErrorMessage, healthApi, merchantsApi, type Health, type Merchant, type Overview } from '@/lib/api'
import CountUp from '@/components/ui/CountUp'
import Object3D, { type ObjectName } from '@/components/ui/Object3D'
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

  const stats = overview && [
    ['Net revenue, 30 days', inr(overview.revenue.net_30d_inr),
      overview.revenue.refunded_30d_inr ? `after ${inr(overview.revenue.refunded_30d_inr)} refunded` : `${overview.transactions.successful_30d} paid orders`],
    ['Orders, 30 days', overview.transactions.total_30d, `${overview.transactions.success_rate_pct}% were paid`],
    ['Products', store.product_count ?? 0, store.category],
    ['Visibility score', `${overview.visibility_score.total}/100`, 'how well agents can use your store'],
  ]

  const sections: { art: ObjectName; label: string; desc: string; href: string; owner?: boolean }[] = [
    { art: 'shelf', label: 'Products', desc: 'Prices, stock and details', href: `/merchant/products${query}` },
    { art: 'parcel', label: 'Orders and refunds', desc: 'What agents bought', href: `/merchant/orders${query}` },
    { art: 'gate', label: 'Agent policy', desc: 'Limits and refunds', href: `/merchant/policy${query}` },
    { art: 'coins', label: 'Delivery and discounts', desc: 'Delivery fee and codes', href: `/merchant/pricing${query}` },
    { art: 'chain', label: 'GST and invoices', desc: 'GSTIN, rates and exports', href: `/merchant/tax${query}`, owner: true },
    { art: 'coins', label: 'Payouts', desc: 'Your balance and bank account', href: `/merchant/payouts${query}`, owner: true },
    { art: 'star', label: 'Reviews', desc: 'What buyers say', href: `/merchant/reviews${query}` },
    { art: 'store', label: 'Team', desc: 'Who works for your store', href: `/merchant/team${query}` },
    { art: 'shelf', label: 'Import catalog', desc: 'Add many products at once', href: '/merchant/import', owner: true },
  ]

  return (
    <>
      <div className="neo-card p-5 flex items-center gap-4 flex-wrap">
        <RemoteImage src={store.logo_url} className="w-12 h-12" />
        <div className="flex-1 min-w-[220px]">
          <div className="flex items-center gap-2 mb-1">
            <h2 className="font-semibold text-[var(--text-primary)]">{store.name}</h2>
            <span className={store.is_active ? 'chip chip-success' : 'chip chip-warning'}>{store.is_active ? 'Open' : 'Paused'}</span>
          </div>
          <p className="text-sm text-[var(--text-muted)]">{store.description || 'No description yet.'}</p>
        </div>
        <button onClick={() => run(async () => setArm(await merchantsApi.getArm(store.merchant_id)), 'Could not load the manifest.')} disabled={busy} className="btn-ghost text-sm py-2 px-4">
          <Code size={14} /> View manifest
        </button>
        {canManage && (
          <>
            <button onClick={() => setEditing(true)} disabled={busy} className="btn-ghost text-sm py-2 px-4">
              <Pencil size={14} /> Edit details
            </button>
            <button onClick={toggleActive} disabled={busy} className="btn-ghost text-sm py-2 px-4">
              {store.is_active ? <><Pause size={14} /> Pause store</> : <><Play size={14} /> Reopen store</>}
            </button>
          </>
        )}
      </div>
      {editing && <StoreForm store={store} onClose={() => setEditing(false)} onSaved={() => { setEditing(false); reload(); load() }} />}

      {overview && overview.refunds_waiting > 0 && (
        <Link href={`/merchant/orders${query}`} className="neo-card p-4 flex items-center gap-3 text-sm text-[var(--text-primary)]">
          <RotateCcw size={16} className="text-[var(--warning)]" />
          {overview.refunds_waiting} refund request{overview.refunds_waiting === 1 ? '' : 's'} waiting for your decision
          <span className="ml-auto text-[var(--accent)]">Review</span>
        </Link>
      )}

      {error ? <ErrorState message={error} onRetry={() => { setError(null); load() }} /> : (
        <div className="grid grid-cols-2 lg:grid-cols-4 gap-3">
          {(stats || Array.from({ length: 4 }, () => null)).map((stat, i) => stat ? (
            <div key={stat[0]} className="neo-card p-4">
              <div className="text-xs text-[var(--text-muted)]">{stat[0]}</div>
              <div className="font-display text-4xl font-bold tracking-tight text-[var(--text-primary)] my-1"><CountUp value={stat[1]} /></div>
              <div className="text-xs text-[var(--text-secondary)]">{stat[2]}</div>
            </div>
          ) : <div key={i} className="neo-card h-24 shimmer" />)}
        </div>
      )}

      <div className="grid grid-cols-2 lg:grid-cols-3 gap-3 arrive">
        {sections.filter(item => !item.owner || canManage).map(item => (
          <Link key={item.label} href={item.href} className="neo-card neo-card-interactive p-5 block">
            <Object3D name={item.art} size={76} className="lively mb-2 -ml-1" />
            <h3 className="font-semibold text-[var(--text-primary)] text-sm">{item.label}</h3>
            <p className="text-[var(--text-muted)] text-xs mt-0.5">{item.desc}</p>
          </Link>
        ))}
      </div>

      <SalesChart merchantId={store.merchant_id} />

      {overview && (
        <section className="neo-card p-6">
          <h2 className="font-semibold text-[var(--text-primary)] mb-4">Visibility score: {overview.visibility_score.total}/100</h2>
          <div className="space-y-2.5">
            {SCORE_PARTS.map(([key, label, max]) => {
              const value = overview.visibility_score.breakdown[key] ?? 0
              return (
                <div key={key} className="flex items-center gap-3 text-xs">
                  <span className="w-32 text-[var(--text-secondary)]">{label}</span>
                  <div className="score-bar flex-1"><div className="score-bar-fill" style={{ width: `${Math.min(100, value / max * 100)}%`, background: 'var(--accent)' }} /></div>
                  <span className="w-10 text-right text-[var(--text-muted)]">{value}/{max}</span>
                </div>
              )
            })}
          </div>
          {overview.visibility_score.tips.length > 0 && (
            <ul className="mt-5 space-y-1.5 text-sm text-[var(--text-secondary)] list-disc pl-5">
              {overview.visibility_score.tips.map(tip => <li key={tip}>{tip}</li>)}
            </ul>
          )}
        </section>
      )}

      {health && (
        <div className="neo-card p-4 flex items-center gap-3 text-sm">
          <CreditCard size={16} className="text-[var(--accent)]" />
          <span className="text-[var(--text-secondary)] flex-1">
            {health.payments === 'razorpay'
              ? 'Payments go through Razorpay.'
              : 'Payments are simulated because the API has no Razorpay keys. No real money moves.'}
          </span>
          <span className={`chip leading-5 ${health.payments === 'razorpay' ? 'chip-success' : 'chip-warning'}`}>
            {health.payments === 'razorpay' ? 'Razorpay' : 'Simulated'}
          </span>
        </div>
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
