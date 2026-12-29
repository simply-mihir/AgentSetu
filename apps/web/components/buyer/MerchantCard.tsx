'use client'

import { useState } from 'react'
import LiquidHeart from '@/components/motion/LiquidHeart'
import { motion } from 'framer-motion'
import { Minus, Plus, Star } from 'lucide-react'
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
    <motion.article
      initial={{ opacity: 0, y: 8 }}
      animate={{ opacity: 1, y: 0 }}
      transition={{ delay: rank * 0.06 }}
      className={`p-5 ${disabled ? 'opacity-60' : ''}`}
    >
      <div className="flex flex-col sm:flex-row sm:items-start justify-between gap-4">
        <RemoteImage src={product.image_url} className="w-16 h-16 sm:w-20 sm:h-20" />
        <div className="flex-1 min-w-0 w-full">
          {/* Header */}
          <div className="flex items-center gap-2 flex-wrap mb-1.5">
            <span className="text-[13px] text-[var(--text-muted)]">
              {isBest && <strong className="font-semibold text-[var(--accent)]">{product._loose ? 'Closest I found' : 'My pick'}, </strong>}
              {product.merchant_name}
            </span>
            <button
              type="button" onClick={() => onSave(product)} aria-pressed={isSaved(product)} aria-label={`Save ${product.name}`}
              title={isSaved(product) ? 'Saved' : 'Save for later'} className="ml-auto btn-quiet -my-2"
            >
              <LiquidHeart full={isSaved(product)} />
            </button>
          </div>

          <h3 className="font-semibold text-[var(--text-primary)] text-base mb-1">{product.name}</h3>
          <p className="text-[var(--text-muted)] text-[13px] mb-3 line-clamp-2">{product.description}</p>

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

          <p className="flex flex-wrap gap-x-4 gap-y-1 text-[13px] text-[var(--text-secondary)]">
            <span>{product.delivery_sla_days_max === 0 ? 'Arrives the same day' : `Arrives in ${deliveryText(product.delivery_sla_days_min, product.delivery_sla_days_max)}`}</span>
            <span>{returnText(product.return_policy)}</span>
            {product.review_count > 0 ? (
              <button type="button" onClick={() => setReading(true)} className="flex items-center gap-1 underline underline-offset-2 hover:text-[var(--accent)]">
                <Star size={12} className="text-[var(--warning)] fill-[var(--warning)]" />
                {product.review_average} ({product.review_count} review{product.review_count === 1 ? '' : 's'})
              </button>
            ) : <span>No reviews yet</span>}
          </p>
        </div>

        {/* Price + CTA */}
        <div className="flex flex-wrap items-center justify-between sm:flex-col sm:items-end gap-3 shrink-0">
          <div className="sm:text-right">
            <div className="text-2xl font-bold text-[var(--text-primary)]">{inr(total)}</div>
            {quantity > 1 && <div className="text-xs text-[var(--text-muted)]">{inr(product.price_inr)} each</div>}
            {product.delivery_fee_inr > 0 && (
              <div className="text-xs text-[var(--text-muted)]">{delivery ? `with ${inr(delivery)} delivery` : 'with free delivery'}</div>
            )}
            {total > approvalLimit ? (
              <div className="text-[var(--danger)] text-xs mt-0.5">Over limit</div>
            ) : overDaily ? (
              <div className="text-[var(--danger)] text-xs mt-0.5">Over daily limit</div>
            ) : total > autoLimit ? (
              <div className="text-[var(--warning)] text-xs mt-0.5">Needs approval</div>
            ) : (
              <div className="text-[var(--text-muted)] text-xs mt-0.5">Within your limit</div>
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
                className={`${isBest ? 'btn-trust' : 'btn-ghost'} text-sm py-2 px-5`}
                onClick={() => onSelect(product, quantity, code ?? '')}
              >
                Select
              </button>
              <button
                onClick={() => onAdd(product, quantity)} aria-label={`Add ${product.name} to basket`}
                className="flex items-center gap-1 text-xs text-[var(--text-muted)] hover:text-[var(--accent)]"
              >
                Add to basket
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
    </motion.article>
  )
}

