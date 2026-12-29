'use client'

import { useCallback, useEffect, useState } from 'react'
import Link from 'next/link'
import { useRouter } from 'next/navigation'
import toast from 'react-hot-toast'
import { ArrowRight, Heart, Minus, Plus, Trash2 } from 'lucide-react'
import AppShell from '@/components/ui/AppShell'
import RemoteImage from '@/components/ui/RemoteImage'
import { EmptyState, ErrorState, LoadingState } from '@/components/ui/StateViews'
import { basketApi, extractErrorMessage, type Basket } from '@/lib/api'
import { inr } from '@/lib/orders'
import { useAuth } from '@/lib/auth'

export default function BasketPage() {
  const { isAuthenticated } = useAuth()
  const router = useRouter()
  const [basket, setBasket] = useState<Basket | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [codes, setCodes] = useState<Record<string, string>>({}) // by store
  const [busy, setBusy] = useState(false)

  const load = useCallback(() => {
    basketApi.get().then(next => { setError(null); setBasket(next) })
      .catch(err => setError(extractErrorMessage(err, 'Could not load your basket.')))
  }, [])
  useEffect(() => { if (isAuthenticated) load() }, [isAuthenticated, load])

  const change = async (action: () => Promise<Basket>) => {
    setBusy(true)
    try {
      setBasket(await action())
    } catch (err) {
      toast.error(extractErrorMessage(err, 'Could not change your basket.'))
      load()
    } finally {
      setBusy(false)
    }
  }

  const order = async (merchantId: string) => {
    setBusy(true)
    try {
      const { transaction_id } = await basketApi.checkOut(merchantId, codes[merchantId] ?? '')
      router.push(`/buyer?txn=${transaction_id}`)
    } catch (err) {
      toast.error(extractErrorMessage(err, 'Could not place this order.'))
      setBusy(false)
      load()
    }
  }

  return (
    <AppShell active="orders" title="Your basket" place="basket" subtitle="Each store is a separate order" back="/buyer" width="narrow"
      actions={<Link href="/buyer/saved" className="btn-ghost text-sm py-1.5 px-3"><Heart size={14} /> Saved products</Link>}
    >
      {error ? <ErrorState message={error} onRetry={() => { setError(null); load() }} />
        : !basket ? <LoadingState message="Loading your basket…" />
        : !basket.count ? <EmptyState message="Your basket is empty." action={{ label: 'Start shopping', href: '/buyer' }} />
        : basket.stores.map(store => (
          <section key={store.merchant_id} aria-label={store.merchant_name} className="neo-card p-5">
            <h2 className="font-semibold text-[var(--text-primary)] mb-2">{store.merchant_name}</h2>
            <ul>
              {store.items.map(item => {
                const most = Math.min(item.inventory_count, 100)
                const set = (quantity: number) => change(() => basketApi.setQuantity(store.merchant_id, item.product_id, quantity))
                return (
                  <li key={item.product_id} className="flex items-center gap-3 flex-wrap py-3 border-b border-[var(--border)]">
                    <RemoteImage src={item.image_url} className="w-12 h-12" />
                    <div className="flex-1 min-w-[140px]">
                      <p className="text-sm text-[var(--text-primary)] break-words">{item.name}</p>
                      <p className="text-xs text-[var(--text-muted)]">{inr(item.price_inr)} each</p>
                      {item.problem && <p className="text-xs text-[var(--danger)]">{item.problem}</p>}
                    </div>
                    <div className="flex items-center gap-1 text-sm" role="group" aria-label={`Quantity of ${item.name}`}>
                      <button
                        onClick={() => set(Math.min(item.quantity - 1, Math.max(most, 1)))} disabled={busy || item.quantity <= 1} aria-label="Fewer"
                        className="w-7 h-7 rounded-lg border border-[var(--border)] flex items-center justify-center disabled:opacity-30"
                      >
                        <Minus size={12} />
                      </button>
                      <span className="w-7 text-center font-medium text-[var(--text-primary)]" aria-live="polite">{item.quantity}</span>
                      <button
                        onClick={() => set(item.quantity + 1)} disabled={busy || item.quantity >= most} aria-label="More"
                        className="w-7 h-7 rounded-lg border border-[var(--border)] flex items-center justify-center disabled:opacity-30"
                      >
                        <Plus size={12} />
                      </button>
                    </div>
                    <span className="w-20 text-right text-sm font-medium text-[var(--text-primary)]">{inr(item.price_inr * item.quantity)}</span>
                    <button
                      onClick={() => change(() => basketApi.remove(store.merchant_id, item.product_id))} disabled={busy}
                      aria-label={`Remove ${item.name}`} className="p-1 text-[var(--text-muted)] hover:text-[var(--danger)]"
                    >
                      <Trash2 size={15} />
                    </button>
                  </li>
                )
              })}
            </ul>
            <label className="flex items-center gap-3 text-sm text-[var(--text-secondary)] mt-4">
              Discount code
              <input
                value={codes[store.merchant_id] ?? ''} onChange={event => setCodes({ ...codes, [store.merchant_id]: event.target.value })}
                maxLength={20} autoComplete="off" className="neo-input text-sm py-1.5! w-40! uppercase"
              />
            </label>
            <div className="flex items-center justify-between gap-3 flex-wrap mt-4">
              <span className="text-sm text-[var(--text-secondary)]">
                Total <strong className="text-lg text-[var(--text-primary)] ml-1">{inr(store.total_inr)}</strong>
                {store.delivery_inr > 0 && <span className="block text-xs text-[var(--text-muted)]">with {inr(store.delivery_inr)} delivery</span>}
              </span>
              <button
                onClick={() => order(store.merchant_id)} disabled={busy || store.items.some(item => item.problem)}
                className="btn-primary text-sm disabled:opacity-50"
              >
                Order from {store.merchant_name} <ArrowRight size={14} />
              </button>
            </div>
          </section>
        ))}
    </AppShell>
  )
}
