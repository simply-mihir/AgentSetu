import { Heart } from 'lucide-react'

/** A heart that fills up like a glass when something is saved, and drains when it is not. */
export default function LiquidHeart({ full, size = 20 }: { full: boolean; size?: number }) {
  return (
    <span className="liquid-heart" data-full={full || undefined} style={{ width: size, height: size }} aria-hidden>
      <Heart size={size} />
      <Heart size={size} className="liquid" />
    </span>
  )
}
