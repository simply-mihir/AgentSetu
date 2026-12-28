'use client'

import { useCallback, useEffect, useState } from 'react'
import ReviewText from './ReviewText'
import Dialog from '@/components/ui/Dialog'
import { ErrorState, LoadingState } from '@/components/ui/StateViews'
import { extractErrorMessage, reviewsApi, type Product, type Review } from '@/lib/api'

export default function ReviewsDialog({ product, onClose }: { product: Product; onClose: () => void }) {
  const [reviews, setReviews] = useState<Review[]>([])
  const [total, setTotal] = useState<number | null>(null)
  const [error, setError] = useState<string | null>(null)

  const load = useCallback((offset: number) => {
    reviewsApi.ofProduct(product.merchant_id, product.product_id, offset).then(page => {
      setError(null)
      setTotal(page.review_count)
      setReviews(shown => [...shown.slice(0, offset), ...page.reviews])
    }).catch(err => setError(extractErrorMessage(err, 'Could not load the reviews.')))
  }, [product.merchant_id, product.product_id])
  useEffect(() => load(0), [load])

  return (
    <Dialog title={`Reviews of ${product.name}`} onClose={onClose}>
      {error ? <ErrorState message={error} onRetry={() => { setError(null); load(0) }} inline />
        : total === null ? <LoadingState message="" rows={2} /> : (
          <>
            <ul className="divide-y divide-[var(--border)]">
              {reviews.map(review => <li key={review.review_id} className="py-3"><ReviewText review={review} /></li>)}
            </ul>
            {reviews.length < total && <button onClick={() => load(reviews.length)} className="btn-ghost text-sm mt-3">Show more</button>}
          </>
        )}
    </Dialog>
  )
}
