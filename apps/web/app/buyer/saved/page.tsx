'use client'

import { useCallback, useEffect, useState } from 'react'
import Link from 'next/link'
import toast from 'react-hot-toast'
import { ShoppingCart, Star, Trash2 } from 'lucide-react'
import AppShell from '@/components/ui/AppShell'
import RemoteImage from '@/components/ui/RemoteImage'
import { EmptyState, ErrorState, LoadingState } from '@/components/ui/StateViews'
import { basketApi, extractErrorMessage, wishlistApi, type SavedProduct } from '@/lib/api'
import { inr } from '@/lib/orders'
import { useAuth } from '@/lib/auth'

export default function SavedPage() {
  const { isAuthenticated } = useAuth()
  const [items, setItems] = useState<SavedProduct[] | null>(null)
  const [error, setError] = useState<string | null>(null)

  const load = useCallback(() => {
    wishlistApi.get().then(next => { setError(null); setItems(next) })
      .catch(err => setError(extractErrorMessage(err, 'Could not load your saved products.')))
  }, [])
  useEffect(() => { if (isAuthenticated) load() }, [isAuthenticated, load])

  const run = async (action: () => Promise<unknown>, done: string) => {
    try {
      await action()
      toast.success(done)
    } catch (err) {
      toast.error(extractErrorMessage(err, 'Could not save that.'))
    }
  }

  return (
    <AppShell
      place="saved" active="buyer" title="Saved products" back="/buyer" width="narrow"
      actions={<Link href="/buyer/basket" className="btn-ghost text-sm py-1.5 px-3"><ShoppingCart size={14} /> Basket</Link>}
    >
      {error ? <ErrorState message={error} onRetry={() => { setError(null); load() }} />
        : !items ? <LoadingState message="Loading…" />
        : !items.length ? <EmptyState message="Nothing saved yet. Press the heart on a product to keep it here." action={{ label: 'Start shopping', href: '/buyer' }} />
        : (
          <ul className="neo-card px-5">
            {items.map(item => {
              const change = item.price_inr - item.saved_price_inr
              return (
                <li key={`${item.merchant_id}/${item.product_id}`} className="flex items-center gap-3 flex-wrap py-4 border-b border-[var(--border)] last:border-0">
                  <RemoteImage src={item.image_url} className="w-12 h-12" />
                  <div className="flex-1 min-w-[160px]">
                    <p className="text-sm font-medium text-[var(--text-primary)] break-words">{item.name}</p>
                    <p className="text-xs text-[var(--text-muted)] flex items-center gap-1 flex-wrap">
                      {item.merchant_name}
                      {item.review_count > 0 && <><Star size={11} className="text-[var(--warning)] fill-[var(--warning)] ml-1" /> {item.review_average} ({item.review_count})</>}
                    </p>
                    <p className="text-sm text-[var(--text-primary)] mt-1">
                      {inr(item.price_inr)}
                      {change < 0 && <span className="text-xs text-[var(--success)] ml-2">{inr(-change)} less than when you saved it</span>}
                      {change > 0 && <span className="text-xs text-[var(--text-muted)] ml-2">was {inr(item.saved_price_inr)}</span>}
                    </p>
                    {item.problem && <p className="text-xs text-[var(--danger)]">{item.problem}</p>}
                  </div>
                  {!item.problem && (
                    <button onClick={() => run(() => basketApi.add(item.merchant_id, item.product_id, 1), 'Added to your basket.')} className="btn-ghost text-xs py-1.5 px-3">
                      <ShoppingCart size={12} /> Add to basket
                    </button>
                  )}
                  <button
                    onClick={() => run(async () => setItems(await wishlistApi.remove(item.merchant_id, item.product_id)), 'No longer saved.')}
                    aria-label={`Remove ${item.name}`} className="p-1 text-[var(--text-muted)] hover:text-[var(--danger)]"
                  >
                    <Trash2 size={15} />
                  </button>
                </li>
              )
            })}
          </ul>
        )}
    </AppShell>
  )
}
