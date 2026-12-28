import { format } from 'date-fns'
import Stars from './Stars'
import type { Review } from '@/lib/api'

export default function ReviewText({ review, product }: { review: Review; product?: string }) {
  return (
    <div className="text-sm min-w-0">
      <p className="flex items-center gap-2 flex-wrap">
        <Stars rating={review.rating} />
        {product && <span className="font-medium text-[var(--text-primary)]">{product}</span>}
      </p>
      {review.comment && <p className="text-[var(--text-primary)] whitespace-pre-line break-words mt-1.5">{review.comment}</p>}
      <p className="text-xs text-[var(--text-muted)] mt-1">
        {review.author}, {format(new Date(review.created_at), 'd MMM yyyy')}{review.edited && ', edited'}
      </p>
      {review.reply && (
        <p className="mt-2 pl-3 border-l-2 border-[var(--border)] text-[var(--text-secondary)] whitespace-pre-line break-words">
          <span className="text-xs text-[var(--text-muted)] block">The store answered</span>{review.reply}
        </p>
      )}
    </div>
  )
}
