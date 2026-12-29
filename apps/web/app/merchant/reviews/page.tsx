'use client'

import { useCallback, useEffect, useState } from 'react'
import toast from 'react-hot-toast'
import StorePage from '@/components/merchant/StorePage'
import ReviewText from '@/components/reviews/ReviewText'
import Dialog from '@/components/ui/Dialog'
import { EmptyState, ErrorState, LoadingState } from '@/components/ui/StateViews'
import { extractErrorMessage, reviewsApi, type Merchant, type Review } from '@/lib/api'

type StoreReview = Review & { product_name: string }

export default function StoreReviewsPage() {
  return (
    <StorePage title="Reviews" subtitle="From buyers whose order arrived" back="/merchant" place="reviews">
      {store => <Reviews store={store} />}
    </StorePage>
  )
}

function Reviews({ store }: { store: Merchant }) {
  const [reviews, setReviews] = useState<StoreReview[]>([])
  const [total, setTotal] = useState<number | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [answering, setAnswering] = useState<StoreReview | null>(null)

  const load = useCallback((offset: number) => {
    reviewsApi.ofStore(store.merchant_id, offset).then(page => {
      setError(null)
      setTotal(page.review_count)
      setReviews(shown => [...shown.slice(0, offset), ...page.reviews])
    }).catch(err => setError(extractErrorMessage(err, 'Could not load the reviews.')))
  }, [store.merchant_id])
  useEffect(() => load(0), [load])

  if (error) return <ErrorState message={error} onRetry={() => { setError(null); load(0) }} />
  if (total === null) return <LoadingState message="" rows={3} />
  if (!total) return <EmptyState message="No reviews yet. Buyers can write one when their order has arrived." />
  return (
    <>
      <div className="neo-card sheet handoff">
      {reviews.map(review => (
        <div key={review.review_id} className="p-5 flex items-start justify-between gap-4 flex-wrap">
          <ReviewText review={review} product={review.product_name} />
          <button onClick={() => setAnswering(review)} className="btn-ghost text-xs py-1.5 px-3">{review.reply ? 'Edit answer' : 'Answer'}</button>
        </div>
      ))}
      </div>
      {reviews.length < total && <button onClick={() => load(reviews.length)} className="btn-ghost text-sm">Show more</button>}
      {answering && (
        <AnswerDialog
          review={answering} onClose={() => setAnswering(null)}
          onSaved={reply => {
            setReviews(reviews.map(r => r.review_id === answering.review_id ? { ...r, reply } : r))
            setAnswering(null)
          }}
        />
      )}
    </>
  )
}

function AnswerDialog({ review, onClose, onSaved }: { review: StoreReview; onClose: () => void; onSaved: (reply: string) => void }) {
  const [reply, setReply] = useState(review.reply)
  const [busy, setBusy] = useState(false)

  const save = async (event: React.FormEvent) => {
    event.preventDefault()
    setBusy(true)
    try {
      onSaved((await reviewsApi.reply(review.review_id, reply)).reply)
      toast.success('Answer saved.')
    } catch (err) {
      toast.error(extractErrorMessage(err, 'Could not save your answer.'))
      setBusy(false)
    }
  }

  return (
    <Dialog title="Answer this review" onClose={onClose}>
      <form onSubmit={save} className="space-y-4">
        <label className="block text-sm text-[var(--text-secondary)]">
          Everyone can read your answer
          <textarea value={reply} onChange={event => setReply(event.target.value)} maxLength={1000} rows={4} className="neo-input text-sm mt-1.5" />
        </label>
        <button type="submit" disabled={busy} className="btn-primary w-full">{busy ? 'Saving…' : 'Save answer'}</button>
      </form>
    </Dialog>
  )
}
