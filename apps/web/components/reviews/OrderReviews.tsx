'use client'

import { useCallback, useEffect, useState } from 'react'
import toast from 'react-hot-toast'
import { Star } from 'lucide-react'
import ReviewText from './ReviewText'
import { StarInput } from './Stars'
import Dialog from '@/components/ui/Dialog'
import { extractErrorMessage, reviewsApi, type OrderReview } from '@/lib/api'

/** On the receipt of an order that arrived: the buyer's reviews of its products. */
export default function OrderReviews({ transactionId }: { transactionId: string }) {
  const [items, setItems] = useState<OrderReview[]>([])
  const [writing, setWriting] = useState<OrderReview | null>(null)

  const load = useCallback(() => {
    reviewsApi.ofOrder(transactionId).then(setItems).catch(() => {}) // the receipt is useful without it
  }, [transactionId])
  useEffect(load, [load])

  if (!items.length) return null
  return (
    <section className="neo-card p-6 print:hidden">
      <h2 className="flex items-center gap-2 font-semibold text-[var(--text-primary)] mb-2">
        <Star size={16} className="text-[var(--accent)]" /> Your review
      </h2>
      <ul className="divide-y divide-[var(--border)]">
        {items.map(item => (
          <li key={item.product_id} className="py-3 flex items-start justify-between gap-3 flex-wrap">
            {item.review ? <ReviewText review={item.review} product={item.name} />
              : <span className="text-sm text-[var(--text-secondary)] self-center">{item.name}</span>}
            <button onClick={() => setWriting(item)} aria-label={`${item.review ? 'Edit your review of' : 'Review'} ${item.name}`} className="btn-ghost text-xs py-1.5 px-3">
              {item.review ? 'Edit' : 'Write a review'}
            </button>
          </li>
        ))}
      </ul>
      {writing && <ReviewForm item={writing} onClose={() => setWriting(null)} onDone={() => { setWriting(null); load() }} />}
    </section>
  )
}

function ReviewForm({ item, onClose, onDone }: { item: OrderReview; onClose: () => void; onDone: () => void }) {
  const { review } = item
  const [stars, setStars] = useState(review?.rating ?? 0)
  const [comment, setComment] = useState(review?.comment ?? '')
  const [busy, setBusy] = useState(false)

  const run = async (action: () => Promise<unknown>, done: string) => {
    setBusy(true)
    try {
      await action()
      toast.success(done)
      onDone()
    } catch (err) {
      toast.error(extractErrorMessage(err, 'Could not save your review.'))
      setBusy(false)
    }
  }

  return (
    <Dialog title={item.name} onClose={onClose}>
      <form
        onSubmit={event => { event.preventDefault(); run(() => reviewsApi.write(item.merchant_id, item.product_id, stars, comment), 'Thank you for your review.') }}
        className="space-y-4"
      >
        <StarInput value={stars} onChange={setStars} />
        <label className="block text-sm text-[var(--text-secondary)]">
          What should others know? (optional)
          <textarea value={comment} onChange={event => setComment(event.target.value)} maxLength={1000} rows={4} className="neo-input text-sm mt-1.5" />
        </label>
        <p className="text-xs text-[var(--text-muted)]">Everyone can read this, with your first name.</p>
        <div className="flex gap-3">
          <button type="submit" disabled={busy || !stars} className="btn-primary flex-1">{busy ? 'Saving…' : 'Publish review'}</button>
          {review && <button type="button" disabled={busy} onClick={() => run(() => reviewsApi.remove(review.review_id), 'Review deleted.')} className="btn-ghost">Delete</button>}
        </div>
      </form>
    </Dialog>
  )
}
