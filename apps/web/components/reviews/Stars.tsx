import { Star } from 'lucide-react'

export default function Stars({ rating, size = 14 }: { rating: number; size?: number }) {
  return (
    <span role="img" aria-label={`${rating} of 5 stars`} className="inline-flex gap-0.5">
      {[1, 2, 3, 4, 5].map(n => (
        <Star key={n} size={size} className={n <= Math.round(rating) ? 'text-[var(--warning)] fill-[var(--warning)]' : 'text-[var(--border)]'} />
      ))}
    </span>
  )
}

/** Choosing 1 to 5 stars. Works with the arrow keys, because it is a group of radio buttons. */
export function StarInput({ value, onChange }: { value: number; onChange: (stars: number) => void }) {
  return (
    <fieldset className="flex gap-1">
      <legend className="text-sm text-[var(--text-secondary)] mb-1.5">Your rating</legend>
      {[1, 2, 3, 4, 5].map(n => (
        <label key={n} className="cursor-pointer rounded-lg has-focus-visible:outline-2 has-focus-visible:outline-[var(--accent)]">
          <input type="radio" name="stars" value={n} checked={value === n} onChange={() => onChange(n)} required className="sr-only" />
          <span className="sr-only">{n} star{n === 1 ? '' : 's'}</span>
          <Star size={26} className={n <= value ? 'text-[var(--warning)] fill-[var(--warning)]' : 'text-[var(--text-muted)]'} />
        </label>
      ))}
    </fieldset>
  )
}
