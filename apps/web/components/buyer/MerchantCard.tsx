'use client'

import { useState } from 'react'
import { motion } from 'framer-motion'
import { Heart, Star, Truck, Clock, ShieldCheck, ChevronRight, Minus, Plus, ShoppingCart } from 'lucide-react'
import type { BuyerPolicy, Product } from '@/lib/api'
import { deliveryCost, deliveryText, inr, optionText, returnText } from '@/lib/orders'
import ReviewsDialog from '@/components/reviews/ReviewsDialog'
import RemoteImage from '@/components/ui/RemoteImage'

interface Props {
  product: Product
  rank: number
  isBest: boolean
  disabled: boolean
  /** The buyer's own limits, if loaded. The stricter of the two sides applies. */
  policy: BuyerPolicy | null
  initialQuantity: number
  onSelect: (product: Product, quantity: number, discountCode: string) => void
  /** Into the basket. */
  onAdd: (product: Product, quantity: number) => void
  isSaved: (product: Product) => boolean
  /** Save for later, or no longer. */
  onSave: (product: Product) => void
}

export default function MerchantCard({ product: found, rank, isBest, disabled, policy, initialQuantity, onSelect, onAdd, isSaved, onSave }: Props) {
  const [chosenId, setChosenId] = useState(found.product_id)
  const [reading, setReading] = useState(false)
  const [code, setCode] = useState<string | null>(null)
  const [wanted, setQuantity] = useState(initialQuantity)
  const product: Product = { ...found, ...found.variants?.find(v => v.product_id === chosenId) }
  const maxQuantity = Math.min(product.inventory_count, 100)
  const quantity = Math.min(wanted, maxQuantity) // another size can have less in stock
  const items = product.price_inr * quantity
  const delivery = deliveryCost(product, items)
  const total = items + delivery
  const autoLimit = Math.min(product.max_autonomous_spend_inr, policy?.per_transaction_auto_limit_inr ?? Infinity)
  const approvalLimit = Math.min(product.approval_threshold_inr, policy?.approval_threshold_inr ?? Infinity)
  const overDaily = policy != null && total > policy.remaining_today_inr

  return (
    <motion.div
      initial={{ opacity: 0, y: 8 }}
      animate={{ opacity: 1, y: 0 }}
      transition={{ delay: rank * 0.06 }}
      className={`neo-card p-5 ${isBest && !product._loose ? 'border-[var(--success)]/25 bg-[var(--success-bg)]' : ''} ${disabled ? 'opacity-60' : ''} transition-all`}
    >
      <div className="flex flex-col sm:flex-row sm:items-start justify-between gap-4">
        <RemoteImage src={product.image_url} className="w-16 h-16 sm:w-20 sm:h-20" />
        <div className="flex-1 min-w-0 w-full">
          {/* Header */}
          <div className="flex items-center gap-2 flex-wrap mb-1.5">
            {isBest && (product._loose
              ? <span className="chip chip-warning text-[10px]">Closest option</span>
              : <span className="chip chip-success text-[10px]">Best Match</span>)}
            {rank === 1 && !isBest && <span className="chip chip-mint text-[10px]">Runner Up</span>}
            <span className="text-xs text-[var(--text-muted)]">{product.merchant_name}</span>
            <button
              type="button" onClick={() => onSave(product)} aria-pressed={isSaved(product)} aria-label={`Save ${product.name}`}
              title={isSaved(product) ? 'Saved' : 'Save for later'} className="ml-auto p-1 text-[var(--text-muted)] hover:text-[var(--danger)]"
            >
              <Heart size={15} className={isSaved(product) ? 'fill-[var(--danger)] text-[var(--danger)]' : ''} />
            </button>
          </div>

          <h3 className="font-semibold text-[var(--text-primary)] text-sm mb-1">{product.name}</h3>
          <p className="text-[var(--text-muted)] text-xs mb-3 line-clamp-2">{product.description}</p>

          {found.variants && found.variants.length > 1 ? (
            <select
              value={chosenId} onChange={event => setChosenId(event.target.value)} disabled={disabled}
              aria-label={`Options for ${found.name}`} className="neo-input text-xs py-1.5! mb-3 w-auto! max-w-full"
            >
              {found.variants.map(v => <option key={v.product_id} value={v.product_id}>{optionText(v.options)}, {inr(v.price_inr)}</option>)}
            </select>
          ) : optionText(product.options) && (
            <p className="text-xs text-[var(--text-secondary)] mb-3">{optionText(product.options)}</p>
          )}

          {/* Attributes */}
          <div className="flex flex-wrap gap-3 text-xs text-[var(--text-secondary)]">
            <div className="flex items-center gap-1">
              <Truck size={11} className="text-[var(--teal-500)]" />
              <span>{deliveryText(product.delivery_sla_days_min, product.delivery_sla_days_max)}</span>
            </div>
            {product.review_count > 0 ? (
              <button type="button" onClick={() => setReading(true)} className="flex items-center gap-1 underline underline-offset-2 hover:text-[var(--accent)]">
                <Star size={11} className="text-[var(--warning)] fill-[var(--warning)]" />
                {product.review_average} ({product.review_count} review{product.review_count === 1 ? '' : 's'})
              </button>
            ) : <span className="text-[var(--text-muted)]">No reviews yet</span>}
            <div className="flex items-center gap-1">
              <Clock size={11} className="text-[var(--text-muted)]" />
              <span>{returnText(product.return_policy)}</span>
            </div>
          </div>

          {/* Score breakdown */}
          {product._score !== undefined && (
            <div className="mt-3 space-y-1.5">
              <ScoreBar label="Price" value={product._price_score || 0} color="var(--success)" />
              <ScoreBar label="Delivery" value={product._delivery_score || 0} color="var(--teal-500)" />
              <ScoreBar label="Rating" value={product._rating_score || 0} color="var(--warning)" />
            </div>
          )}
        </div>

        {/* Price + CTA */}
        <div className="flex flex-wrap items-center justify-between sm:flex-col sm:items-end gap-3 shrink-0">
          <div className="sm:text-right">
            <div className="text-2xl font-bold text-[var(--text-primary)]">{inr(total)}</div>
            {quantity > 1 && <div className="text-[10px] text-[var(--text-muted)]">{inr(product.price_inr)} each</div>}
            {product.delivery_fee_inr > 0 && (
              <div className="text-[10px] text-[var(--text-muted)]">{delivery ? `with ${inr(delivery)} delivery` : 'with free delivery'}</div>
            )}
            {total > approvalLimit ? (
              <div className="text-[var(--danger)] text-xs mt-0.5">Over limit</div>
            ) : overDaily ? (
              <div className="text-[var(--danger)] text-xs mt-0.5">Over daily limit</div>
            ) : total > autoLimit ? (
              <div className="text-[var(--warning)] text-xs mt-0.5">Needs approval</div>
            ) : (
              <div className="flex items-center gap-1 text-[var(--success)] text-xs mt-0.5">
                <ShieldCheck size={10} />
                <span>Within auto limit</span>
              </div>
            )}
          </div>
          {!disabled && (
            <>
              <div className="flex items-center gap-1 text-sm" role="group" aria-label="Quantity">
                <button
                  type="button" aria-label="Fewer" disabled={quantity <= 1}
                  onClick={() => setQuantity(quantity - 1)}
                  className="w-7 h-7 rounded-lg border border-[var(--border)] flex items-center justify-center disabled:opacity-30"
                >
                  <Minus size={12} />
                </button>
                <span className="w-7 text-center font-medium text-[var(--text-primary)]" aria-live="polite">{quantity}</span>
                <button
                  type="button" aria-label="More" disabled={quantity >= maxQuantity}
                  onClick={() => setQuantity(quantity + 1)}
                  className="w-7 h-7 rounded-lg border border-[var(--border)] flex items-center justify-center disabled:opacity-30"
                >
                  <Plus size={12} />
                </button>
              </div>
              <button
                className={`${isBest ? 'btn-trust' : 'btn-ghost'} text-xs py-2 px-3`}
                style={{ borderRadius: 'var(--radius-md)' }}
                onClick={() => onSelect(product, quantity, code ?? '')}
              >
                Select <ChevronRight size={12} />
              </button>
              <button
                onClick={() => onAdd(product, quantity)} aria-label={`Add ${product.name} to basket`}
                className="flex items-center gap-1 text-xs text-[var(--text-muted)] hover:text-[var(--accent)]"
              >
                <ShoppingCart size={12} /> Add to basket
              </button>
              {code === null ? (
                <button onClick={() => setCode('')} className="text-xs text-[var(--text-muted)] hover:text-[var(--accent)]">Have a code?</button>
              ) : (
                <input
                  value={code} onChange={event => setCode(event.target.value)} maxLength={20} autoFocus autoComplete="off"
                  aria-label="Discount code" placeholder="Discount code" className="neo-input text-xs py-1.5! w-32! uppercase placeholder:normal-case"
                />
              )}
            </>
          )}
        </div>
      </div>
      {reading && <ReviewsDialog product={product} onClose={() => setReading(false)} />}
    </motion.div>
  )
}

function ScoreBar({ label, value, color }: { label: string; value: number; color: string }) {
  return (
    <div className="flex items-center gap-2">
      <span className="text-[10px] text-[var(--text-muted)] w-12 shrink-0">{label}</span>
      <div className="score-bar flex-1">
        <div
          className="score-bar-fill"
          style={{ width: `${Math.round(value * 100)}%`, background: color }}
        />
      </div>
      <span className="text-[10px] text-[var(--text-muted)] w-6 text-right">{Math.round(value * 100)}%</span>
    </div>
  )
}
