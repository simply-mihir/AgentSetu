'use client'

import { motion } from 'framer-motion'
import { format } from 'date-fns'
import {
  Activity, Ban, Banknote, Calculator, CircleCheck, CircleX, CreditCard, House, MessageSquare, PackageCheck, ReceiptText, RefreshCw, Repeat, Search, Shield, ShoppingBasket, ShoppingCart, Siren, Tag, Target, TriangleAlert, Truck, Undo2, Zap, type LucideIcon,
} from 'lucide-react'
import type { AuditEvent } from '@/lib/api'

interface Props {
  events: AuditEvent[]
  compact?: boolean
}

const EVENT_ICONS: Record<string, LucideIcon> = {
  'intent.received': MessageSquare,
  'catalog.discovered': Search,
  'recommendation.made': Target,
  'policy.decision': Shield,
  'product.selected': ShoppingCart,
  'price.changed': Tag,
  'approval.granted': CircleCheck,
  'payment.created': CreditCard,
  'payment.status': Activity,
  'receipt.issued': ReceiptText,
  'tax.invoice_issued': Calculator,
  'tax.credit_note_issued': Calculator,
  'recovery.proposed': RefreshCw,
  'payment.cancelled': Ban,
  'payment.attempt_failed': TriangleAlert,
  'payment.unexpected': Siren,
  'payment.amount_mismatch': Siren,
  'order.repeated': Repeat,
  'order.started': ShoppingBasket,
  'delivery.address_saved': House,
  'delivery.shipped': Truck,
  'delivery.delivered': PackageCheck,
  'refund.requested': Undo2,
  'refund.processed': Banknote,
  'refund.rejected': CircleX,
  'refund.failed': TriangleAlert,
}

const ACTOR_COLORS: Record<string, string> = {
  agentsetu: 'var(--teal-500)',
  razorpay: 'var(--success)',
  simulator: 'var(--warning)',
  policy: 'var(--teal-500)',
}

const DECISION_COLORS: Record<string, string> = {
  ALLOW: 'var(--success)',
  APPROVED: 'var(--success)',
  SUCCESS: 'var(--success)',
  DENY: 'var(--danger)',
  FAILED: 'var(--danger)',
  REJECTED: 'var(--danger)',
  PROCESSED: 'var(--success)',
  REQUESTED: 'var(--warning)',
  NEEDS_APPROVAL: 'var(--warning)',
}

export default function EventTimeline({ events, compact = false }: Props) {
  return (
    <div className="space-y-0">
      {events.map((event, i) => {
        const Icon = EVENT_ICONS[event.event_type] || Zap
        const actorColor = ACTOR_COLORS[event.actor] || 'var(--accent)'
        const decisionColor = event.decision ? DECISION_COLORS[event.decision] || 'var(--text-muted)' : undefined

        return (
          <motion.div
            key={event.event_id}
            initial={{ opacity: 0, x: -18 }}
            animate={{ opacity: 1, x: 0 }}
            transition={{ delay: Math.min(i, 12) * 0.09, type: 'spring', stiffness: 200, damping: 22 }}
            className="flex gap-3"
          >
            {/* Timeline line */}
            <div className="flex flex-col items-center">
              <div className="event-icon" style={{ color: actorColor }}><Icon size={14} /></div>
              {i < events.length - 1 && (
                <motion.div initial={{ scaleY: 0 }} animate={{ scaleY: 1 }} transition={{ delay: Math.min(i, 12) * 0.09 + 0.15, duration: 0.25 }} className="w-0.5 flex-1 my-1 origin-top bg-[var(--green-200)]" />
              )}
            </div>

            {/* Content */}
            <div className={`pb-4 flex-1 ${compact ? 'pb-2' : ''}`}>
              <div className="flex items-baseline gap-x-3 flex-wrap text-[13px]">
                <span className="text-[15px] text-[var(--text-primary)] font-medium first-letter:uppercase inline-block">
                  {event.event_type.replace(/[._]/g, ' ')}
                </span>
                <span className="text-[var(--text-muted)]">by {event.actor}</span>
                {event.decision && (
                  <span className="font-semibold first-letter:uppercase inline-block" style={{ color: decisionColor }}>{event.decision.replace(/_/g, ' ').toLowerCase()}</span>
                )}
                <span className="text-[var(--text-muted)] tabular-nums ml-auto">
                  {format(new Date(event.timestamp), 'd MMM, HH:mm:ss')}
                </span>
              </div>

              {!compact && (
                <div className="mt-0.5 text-[13px] text-[var(--text-secondary)] space-y-0.5">
                  {event.result && <p>{event.result.replace(/_/g, ' ')}</p>}
                  {event.next_state && <p>Order state: {event.next_state.replace(/_/g, ' ').toLowerCase()}</p>}
                  {event.payment_reference && <p className="font-mono text-xs break-all">{event.payment_reference}</p>}
                  {event.reason_codes && event.reason_codes.length > 0 && (
                    <p className="font-mono text-xs text-[var(--text-muted)] break-words">{event.reason_codes.join(', ')}</p>
                  )}
                </div>
              )}
            </div>
          </motion.div>
        )
      })}
    </div>
  )
}
