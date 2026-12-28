'use client'

import { useState, useRef, useEffect, Suspense } from 'react'
import { useSearchParams } from 'next/navigation'
import { motion, AnimatePresence } from 'framer-motion'
import { Loader2, Heart, History, Sparkles, Package, Settings, FileText, ShoppingCart, Store, LogOut } from 'lucide-react'
import Link from 'next/link'
import dynamic from 'next/dynamic'
import toast from 'react-hot-toast'
import {
  basketApi, buyerApi, extractApiError, extractErrorMessage, paymentsApi, transactionsApi, wishlistApi,
  type BuyerPolicy, type Constraints, type Product,
} from '@/lib/api'
import { deliveryText, inr, returnText } from '@/lib/orders'
import { useAuth } from '@/lib/auth'
import MerchantCard from '@/components/buyer/MerchantCard'
import AddressDialog from '@/components/orders/AddressDialog'
import ApprovalSheet, { type PendingOrder } from '@/components/buyer/ApprovalSheet'
import PaymentStatus from '@/components/buyer/PaymentStatus'
import ConstraintChips from '@/components/buyer/ConstraintChips'
import AmbientBackground from '@/components/ui/AmbientBackground'
import AgentComposer from '@/components/ui/AgentComposer'

const AgentSetuOrb = dynamic(() => import('@/components/agent/AgentSetuOrb'), {
  ssr: false,
  loading: () => (
    <div className="w-[160px] h-[160px] flex items-center justify-center">
      <div className="w-24 h-24 rounded-full bg-linear-to-br from-[var(--green-200)] to-[var(--teal-200)] opacity-25 animate-pulse" />
    </div>
  ),
})

/** What the agent is doing. Finished orders stay in the chat, so a new request can start at any time. */
type Step = 'idle' | 'searching' | 'choosing' | 'checking' | 'approving' | 'confirming' | 'addressing' | 'paying' | 'done' | 'failed'

/** Cards belong to one transaction. Only the current one's can be used. */
type Card =
  | { type: 'candidates'; txn: string; candidates: Product[]; constraints: Constraints }
  | { type: 'approval'; txn: string; order: PendingOrder; canGoBack: boolean }
  | { type: 'address'; txn: string }
  | { type: 'payment'; txn: string }
  | { type: 'blocked'; reasons: string[] }

interface ChatMessage {
  id: number
  role: 'user' | 'agent'
  content: string
  card?: Card
}

const QUICK_INTENTS = [
  { emoji: '🍯', label: 'Best price', text: 'Buy organic honey under ₹500, deliver in 2 days' },
  { emoji: '🛒', label: 'Groceries', text: 'Find turmeric powder under ₹200' },
  { emoji: '📦', label: 'Under ₹500', text: 'USB-C cable under ₹400' },
  { emoji: '🚀', label: 'Fast delivery', text: 'Garam masala under ₹200, deliver in 3 days' },
]

const STEP_INFO: Record<Step, {
  orb: 'idle' | 'thinking' | 'processing' | 'success' | 'error' | 'payment' | 'approval'
  label: string
  loading?: string
}> = {
  idle: { orb: 'idle', label: 'Ready' },
  searching: { orb: 'thinking', label: 'Searching…', loading: 'Searching merchants…' },
  choosing: { orb: 'idle', label: 'Choose a product' },
  checking: { orb: 'processing', label: 'Checking…', loading: 'Checking your spending rules…' },
  approving: { orb: 'approval', label: 'Waiting for your approval' },
  confirming: { orb: 'processing', label: 'Working…', loading: 'One moment…' },
  addressing: { orb: 'approval', label: 'Waiting for your address' },
  paying: { orb: 'payment', label: 'Waiting for payment' },
  done: { orb: 'success', label: 'Paid' },
  failed: { orb: 'error', label: 'Not completed' },
}

/* ── Rail icons ─────────────────────────────────────────────── */
const railItems = [
  { icon: Sparkles, label: 'Shop', href: '/buyer' },
  { icon: ShoppingCart, label: 'Basket', href: '/buyer/basket' },
  { icon: Heart, label: 'Saved products', href: '/buyer/saved' },
  { icon: Package, label: 'Orders', href: '/buyer/orders' },
  { icon: FileText, label: 'Audit', href: '/audit' },
  { icon: Settings, label: 'Spending limits and account', href: '/settings' },
]

const savedKey = (product: { merchant_id: string; product_id: string }) => `${product.merchant_id}/${product.product_id}`

function BuyerContent() {
  const { user, isDemoMode, logout } = useAuth()
  const searchParams = useSearchParams()
  const initialIntent = searchParams.get('intent')
  const resumeTxn = searchParams.get('txn')

  const [step, setStep] = useState<Step>('idle')
  const [messages, setMessages] = useState<ChatMessage[]>([])
  const [currentTxn, setCurrentTxn] = useState<string | null>(null)
  const [basketCount, setBasketCount] = useState(0)
  const [saved, setSaved] = useState<string[]>([])
  const [policy, setPolicy] = useState<BuyerPolicy | null>(null)
  // The order that waits for an address before it can be paid.
  const [addressing, setAddressing] = useState<{ txn: string; order: PendingOrder; open: boolean } | null>(null)
  const messagesEndRef = useRef<HTMLDivElement>(null)
  const started = useRef(false)
  const nextId = useRef(0)

  useEffect(() => { messagesEndRef.current?.scrollIntoView({ behavior: 'smooth' }) }, [messages, step])

  const addToBasket = async (product: Product, quantity: number) => {
    try {
      const basket = await basketApi.add(product.merchant_id, product.product_id, quantity)
      setBasketCount(basket.count)
      toast.success('Added to your basket.')
    } catch (err) {
      toast.error(extractErrorMessage(err, 'Could not add that.'))
    }
  }

  const toggleSaved = async (product: Product) => {
    const wasSaved = saved.includes(savedKey(product))
    try {
      const items = await (wasSaved ? wishlistApi.remove : wishlistApi.save)(product.merchant_id, product.product_id)
      setSaved(items.map(savedKey))
      toast.success(wasSaved ? 'No longer saved.' : 'Saved for later.')
    } catch (err) {
      toast.error(extractErrorMessage(err, 'Could not save that.'))
    }
  }

  const refreshPolicy = () => { buyerApi.getPolicy().then(setPolicy).catch(() => {}) }

  const say = (role: 'user' | 'agent', content: string, card?: Card) =>
    setMessages(prev => [...prev, { id: nextId.current++, role, content, card }])

  const askApproval = (txn: string, order: PendingOrder, canGoBack = true) => {
    say('agent', `Please review this ${inr(order.amount_inr)} purchase.`, { type: 'approval', txn, order, canGoBack })
    setStep('approving')
  }

  const handleSubmit = async (query: string) => {
    say('user', query)
    setCurrentTxn(null)
    setStep('searching')
    try {
      const result = await transactionsApi.processIntent(query)
      if (result.no_results) {
        say('agent', result.relaxation_hint || 'Nothing matches. Try a higher budget or a longer delivery time.')
        setStep('idle')
        return
      }
      setCurrentTxn(result.transaction_id)
      say('agent', result.explanation || `I found ${result.total_found} matching products.`, {
        type: 'candidates', txn: result.transaction_id,
        candidates: result.candidates, constraints: result.constraints,
      })
      setStep('choosing')
    } catch (err) {
      say('agent', extractErrorMessage(err, 'Could not process your request.'))
      setStep('idle')
    }
  }

  const resume = async (txnId: string) => {
    setStep('checking')
    try {
      const order = await transactionsApi.get(txnId)
      say('user', order.buyer_intent)
      setCurrentTxn(txnId)
      if (order.razorpay_payment_link_id) {
        say('agent', 'Here is your order.', { type: 'payment', txn: txnId })
        setStep('paying')
      } else if (['CANCELLED', 'RECOVERY_PROPOSED'].includes(order.state)) {
        say('agent', order.failure_reason === 'cancelled_by_user'
          ? 'This order was cancelled. Tell me what you want to buy.'
          : order.failure_reason || 'This order is closed.')
        setStep('idle')
      } else {
        const candidates = order.candidates.slice(0, 3)
        if (candidates.length) {
          say('agent', 'These are the products I found.', {
            type: 'candidates', txn: txnId, candidates, constraints: order.parsed_constraints,
          })
        }
        if (order.product_id && order.amount_inr) {
          const product = order.candidates.find(c =>
            c.merchant_id === order.merchant_id
            && (c.product_id === order.product_id || c.variants?.some(v => v.product_id === order.product_id)))
          askApproval(txnId, {
            product_name: order.product_name || '', merchant_name: order.merchant_name || '',
            amount_inr: order.amount_inr, quantity: order.quantity, items: order.items, charges: order.charges,
            delivery: product && deliveryText(product.delivery_sla_days_min, product.delivery_sla_days_max),
            returns: product && returnText(product.return_policy),
          }, candidates.length > 0)
        } else {
          setStep('choosing')
        }
      }
    } catch (err) {
      say('agent', extractErrorMessage(err, 'Could not open that order.'))
      setStep('idle')
    }
  }

  // Start from a link: a request typed on the landing page, or an order to continue.
  useEffect(() => {
    if (!user || started.current) return
    started.current = true
    refreshPolicy()
    basketApi.get().then(basket => setBasketCount(basket.count)).catch(() => {})
    wishlistApi.get().then(items => setSaved(items.map(savedKey))).catch(() => {})
    if (initialIntent || resumeTxn) window.history.replaceState(null, '', '/buyer') // reloading must not repeat it
    // eslint-disable-next-line react-hooks/set-state-in-effect -- runs once, to start the chat the link asks for
    if (resumeTxn) resume(resumeTxn)
    else if (initialIntent) handleSubmit(initialIntent)
  // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [user])

  const handleSelect = async (txn: string, product: Product, quantity: number, code: string) => {
    setStep('checking')
    try {
      const selection = await transactionsApi.select(txn, product, quantity, code)
      if (selection.policy.is_denied) {
        say('agent', `${selection.policy.message} You can choose another product or a smaller quantity.`,
          { type: 'blocked', reasons: selection.policy.reason_codes })
        setStep('choosing')
        return
      }
      const order: PendingOrder = {
        product_name: selection.selected.name, merchant_name: product.merchant_name,
        amount_inr: selection.amount_inr, quantity, charges: selection.charges,
        delivery: deliveryText(product.delivery_sla_days_min, product.delivery_sla_days_max),
        returns: returnText(product.return_policy),
        message: selection.policy.message,
      }
      if (selection.policy.needs_approval) askApproval(txn, order)
      else await pay(txn, order)
    } catch (err) {
      say('agent', extractErrorMessage(err, 'Could not select that product.'))
      setStep('choosing')
    }
  }

  const handleApprove = async (txn: string, order: PendingOrder) => {
    setStep('confirming')
    try {
      const { state } = await transactionsApi.get(txn)
      if (state !== 'APPROVED') await transactionsApi.approve(txn)
      await pay(txn, order)
    } catch (err) {
      say('agent', extractErrorMessage(err, 'Could not record your approval.'))
      setStep('approving')
    }
  }

  const pay = async (txn: string, order: PendingOrder) => {
    try {
      const link = await paymentsApi.createPaymentLink(txn)
      if (link.needs_approval) {
        askApproval(txn, { ...order, amount_inr: link.amount_inr, message: link.message })
        return
      }
      say('agent', 'Your payment link is ready.', { type: 'payment', txn })
      setStep('paying')
    } catch (err) {
      const error = extractApiError(err)
      if (error?.code === 'ADDRESS_REQUIRED') {
        say('agent', error.message, { type: 'address', txn })
        setAddressing({ txn, order, open: true })
        setStep('addressing')
        return
      }
      say('agent', extractErrorMessage(err, 'Could not create the payment link.'),
        error?.code === 'POLICY_BLOCKED'
          ? { type: 'blocked', reasons: (error.details?.reason_codes as string[]) || [] } : undefined)
      if (error?.code === 'PRICE_CHANGED') {
        const now = await transactionsApi.get(txn).catch(() => null)
        askApproval(txn, { ...order, amount_inr: Number(error.details?.new_price_inr), items: now?.items, charges: now?.charges })
      }
      else if (error?.code === 'INVENTORY_CHANGED') setStep('choosing')
      else if (error?.code === 'PAYMENT_FAILED') setStep('approving')
      else setStep('failed')
    }
  }

  const handleCancel = async (txn: string) => {
    setStep('confirming')
    try {
      await paymentsApi.cancel(txn)
      say('agent', 'Order cancelled. Nothing was charged.')
      setCurrentTxn(null)
      setStep('idle')
    } catch (err) {
      say('agent', extractErrorMessage(err, 'Could not cancel the order.'))
      setStep('approving')
    }
  }

  const handleSettled = (txn: string, state: string) => {
    refreshPolicy()
    if (txn === currentTxn) setStep(state === 'RECEIPT_ISSUED' ? 'done' : 'failed')
  }

  const handleReset = () => {
    setStep('idle')
    setCurrentTxn(null)
    setMessages([])
  }

  const { orb: orbStatus, label: stepLabel, loading: loadingText } = STEP_INFO[step]
  const isLoading = !!loadingText
  const hasMessages = messages.length > 0
  const lastApproval = messages.filter(m => m.card?.type === 'approval').at(-1)?.id

  // Greeting
  const hour = new Date().getHours()
  const greeting = hour < 12 ? 'Good morning' : hour < 17 ? 'Good afternoon' : 'Good evening'
  const userName = user?.display_name?.split(' ')[0] || 'there'

  return (
    <div className="h-screen flex flex-col overflow-hidden relative">
      {/* Demo mode banner */}
      {isDemoMode && (
        <div className="shrink-0 bg-linear-to-r from-[var(--sea-green)] to-[var(--mint)] text-white text-center text-xs py-1.5 px-4 flex items-center justify-center gap-3 relative z-50">
          <span>🎮 Demo mode</span>
          <Link href="/auth?mode=signup" className="underline font-semibold">Create a free account →</Link>
        </div>
      )}
      <div className="flex-1 flex overflow-hidden relative">
      <AmbientBackground variant="subtle" />

      {/* ═══ LEFT RAIL ═══ */}
      <aside className="hidden lg:flex flex-col items-center py-6 px-3 gap-1 relative z-20 w-16">
        <Link href="/" className="mb-6">
          <div className="w-10 h-10 rounded-2xl bg-linear-to-br from-[var(--mint)] to-[var(--sea-green)] flex items-center justify-center shadow-sm">
            <svg width="18" height="18" viewBox="0 0 24 24" fill="none">
              <circle cx="12" cy="12" r="5" fill="white" opacity="0.9"/>
              <circle cx="12" cy="12" r="9" stroke="white" strokeWidth="1.5" opacity="0.5"/>
              <circle cx="12" cy="12" r="11.5" stroke="white" strokeWidth="1" opacity="0.25"/>
            </svg>
          </div>
        </Link>

        {[...railItems, ...(user && user.role !== 'BUYER' ? [{ icon: Store, label: 'Merchant console', href: '/merchant' }] : [])].map(item => {
          const Icon = item.icon
          return (
            <Link
              key={item.label}
              href={item.href}
              className={`
                group relative w-10 h-10 flex items-center justify-center
                rounded-xl transition-all duration-200
                ${item.href === '/buyer'
                  ? 'bg-[var(--accent-soft)] text-[var(--accent)]'
                  : 'text-[var(--text-muted)] hover:text-[var(--accent)] hover:bg-[var(--accent-soft)]'
                }
              `}
              aria-label={item.label}
            >
              <Icon size={18} />
              <span className="absolute left-14 px-2 py-1 rounded-lg bg-[var(--surface)] border border-[var(--border)] shadow-md text-[10px] font-medium text-[var(--text-primary)] opacity-0 group-hover:opacity-100 pointer-events-none transition-opacity whitespace-nowrap">
                {item.label}
              </span>
            </Link>
          )
        })}
      </aside>

      {/* ═══ MAIN ═══ */}
      <main className="flex-1 flex flex-col min-w-0 relative z-10">
        {/* ── Header ─────────────────────────────────────────── */}
        <header className="flex items-center justify-between px-4 sm:px-6 lg:px-8 py-4 relative z-20">
          {/* Mobile logo */}
          <div className="flex items-center gap-2 lg:hidden">
            <Link href="/" aria-label="AgentSetu home" className="w-8 h-8 rounded-xl bg-linear-to-br from-[var(--mint)] to-[var(--sea-green)] flex items-center justify-center shadow-sm">
              <svg width="14" height="14" viewBox="0 0 24 24" fill="none">
                <circle cx="12" cy="12" r="5" fill="white" opacity="0.9"/>
                <circle cx="12" cy="12" r="9" stroke="white" strokeWidth="1.5" opacity="0.5"/>
              </svg>
            </Link>
            <span className="hidden sm:inline font-bold text-sm text-[var(--text-primary)]">AgentSetu</span>
          </div>

          {/* Status */}
          <div className="hidden lg:flex items-center gap-2">
            {policy && (
              <Link href="/settings" className="text-xs text-[var(--text-muted)] font-medium hover:text-[var(--accent)]">
                {inr(policy.remaining_today_inr)} left of today&apos;s {inr(policy.daily_limit_inr)} limit
              </Link>
            )}
          </div>

          {/* Right */}
          <div className="flex items-center gap-2">
            <Link href="/buyer/basket" aria-label={`Basket, ${basketCount} products`} className="btn-ghost text-xs py-2 px-3 rounded-xl">
              <ShoppingCart size={13} /> {basketCount > 0 && basketCount}
            </Link>
            <Link href="/buyer/orders" className="btn-ghost text-xs py-2 px-3 rounded-xl">
              <History size={13} /> Orders
            </Link>
            {hasMessages && (
              <button onClick={handleReset} disabled={isLoading} className="btn-ghost text-xs py-2 px-3 rounded-xl disabled:opacity-40">
                New
              </button>
            )}
            <Link href="/settings" aria-label="Settings" className="btn-ghost text-xs py-2 px-3 rounded-xl lg:hidden">
              <Settings size={13} />
            </Link>
            <button onClick={logout} aria-label="Sign out" title="Sign out" className="btn-ghost text-xs py-2 px-3 rounded-xl">
              <LogOut size={13} />
            </button>
          </div>
        </header>

        {/* ── Content area ───────────────────────────────────── */}
        <div className="flex-1 flex flex-col overflow-hidden">
          <div className="flex-1 overflow-y-auto px-4 sm:px-6 lg:px-8">
            <div className="max-w-2xl mx-auto w-full">
              {/* ── Empty state: orb + greeting + quick actions ─── */}
              {!hasMessages && (
                <motion.div
                  initial={{ opacity: 0, y: 12 }}
                  animate={{ opacity: 1, y: 0 }}
                  className="flex flex-col items-center justify-center pt-8 lg:pt-16 pb-8"
                >
                  <AgentSetuOrb variant="compact" status={orbStatus} />

                  <div className="text-center mt-4 mb-6">
                    <h2 className="text-xl font-bold text-[var(--text-primary)] mb-1">
                      {greeting}, {userName}.
                    </h2>
                    <p className="text-sm text-[var(--text-muted)]">
                      What would you like me to find?
                    </p>
                  </div>

                  {/* Quick chips */}
                  <div className="flex flex-wrap gap-2 justify-center max-w-md">
                    {QUICK_INTENTS.map(q => (
                      <button
                        key={q.label}
                        onClick={() => handleSubmit(q.text)}
                        className="
                          flex items-center gap-1.5 px-4 py-2
                          bg-[var(--surface)] border border-[var(--border)]
                          rounded-full text-xs font-medium text-[var(--text-secondary)]
                          hover:border-[var(--accent)]/30 hover:text-[var(--accent)]
                          hover:bg-[var(--accent-soft)] hover:shadow-sm
                          transition-all duration-200
                        "
                      >
                        <span>{q.emoji}</span>
                        <span>{q.label}</span>
                      </button>
                    ))}
                  </div>
                </motion.div>
              )}

              {/* ── Chat messages ─────────────────────────────────── */}
              {hasMessages && (
                <div className="py-6 space-y-5">
                  {/* Small orb status indicator when chatting */}
                  <div className="flex justify-center">
                    <div className="flex items-center gap-2 px-3 py-1.5 rounded-full bg-[var(--surface-soft)] border border-[var(--border)]">
                      <div className={`w-2 h-2 rounded-full ${
                        isLoading ? 'bg-[var(--teal-400)] animate-pulse' :
                        step === 'done' ? 'bg-[var(--success)]' :
                        step === 'failed' ? 'bg-[var(--danger)]' :
                        'bg-[var(--accent)]'
                      }`} />
                      <span className="text-[10px] text-[var(--text-muted)] font-medium" aria-live="polite">{stepLabel}</span>
                    </div>
                  </div>

                  <AnimatePresence initial={false}>
                    {messages.map((msg) => (
                      <motion.div
                        key={msg.id}
                        initial={{ opacity: 0, y: 8 }}
                        animate={{ opacity: 1, y: 0 }}
                        transition={{ duration: 0.2 }}
                        className={`flex ${msg.role === 'user' ? 'justify-end' : 'justify-start'}`}
                      >
                        <div className={`max-w-[90%] ${msg.role === 'user' ? 'w-auto' : 'w-full'}`}>
                          {/* User message */}
                          {msg.role === 'user' && (
                            <div className="
                              bg-linear-to-r from-[var(--accent-soft)] to-[var(--green-50)]
                              border border-[var(--accent)]/10
                              rounded-2xl rounded-br-md px-4 py-3
                              text-sm text-[var(--text-primary)]
                            ">
                              {msg.content}
                            </div>
                          )}

                          {/* Agent message */}
                          {msg.role === 'agent' && (
                            <div className="space-y-3">
                              <div className="flex items-start gap-2.5">
                                <div className="
                                  w-7 h-7 rounded-full shrink-0 mt-0.5
                                  bg-linear-to-br from-[var(--green-200)] to-[var(--teal-200)]
                                  flex items-center justify-center shadow-sm
                                ">
                                  <Sparkles size={11} className="text-[var(--accent)]" />
                                </div>
                                <div className="
                                  bg-[var(--surface)] border border-[var(--border)]
                                  rounded-2xl rounded-bl-md px-4 py-3
                                  text-sm text-[var(--text-secondary)] flex-1
                                  shadow-xs
                                ">
                                  {msg.content}
                                </div>
                              </div>

                              {msg.card?.type === 'candidates' && (
                                <div className="ml-9 space-y-3">
                                  <ConstraintChips constraints={msg.card.constraints} />
                                  {msg.card.candidates.map((p, i) => {
                                    const { txn, constraints } = msg.card as Extract<Card, { type: 'candidates' }>
                                    return (
                                      <MerchantCard
                                        key={`${p.merchant_id}/${p.product_id}`}
                                        product={p}
                                        rank={i}
                                        isBest={i === 0}
                                        policy={policy}
                                        initialQuantity={constraints.quantity || 1}
                                        disabled={txn !== currentTxn || step !== 'choosing'}
                                        onAdd={addToBasket}
                                        isSaved={product => saved.includes(savedKey(product))}
                                        onSave={toggleSaved}
                                        onSelect={(product, quantity, code) => handleSelect(txn, product, quantity, code)}
                                      />
                                    )
                                  })}
                                </div>
                              )}

                              {msg.card?.type === 'approval' && msg.id === lastApproval && msg.card.txn === currentTxn
                                && ['approving', 'confirming'].includes(step) && (() => {
                                const { txn, order, canGoBack } = msg.card
                                return (
                                  <div className="ml-9">
                                    <ApprovalSheet
                                      order={order}
                                      busy={step === 'confirming'}
                                      onApprove={() => handleApprove(txn, order)}
                                      onBack={canGoBack ? () => setStep('choosing') : undefined}
                                      onCancel={() => handleCancel(txn)}
                                    />
                                  </div>
                                )
                              })()}

                              {msg.card?.type === 'address' && msg.card.txn === currentTxn && step === 'addressing' && (
                                <div className="ml-9 flex gap-2">
                                  <button onClick={() => setAddressing(a => a && { ...a, open: true })} className="btn-primary text-sm py-2 px-4">
                                    Add address
                                  </button>
                                  <button onClick={() => handleCancel(currentTxn)} className="btn-ghost text-sm py-2 px-4">Cancel order</button>
                                </div>
                              )}

                              {msg.card?.type === 'payment' && (() => {
                                const { txn } = msg.card
                                return (
                                  <div className="ml-9">
                                    <PaymentStatus transactionId={txn} onSettled={state => handleSettled(txn, state)} />
                                  </div>
                                )
                              })()}

                              {msg.card?.type === 'blocked' && (
                                <div className="ml-9 flex flex-wrap gap-1.5 items-center">
                                  <span className="chip chip-danger">Blocked by policy</span>
                                  {msg.card.reasons.map(code => (
                                    <span key={code} className="text-xs bg-[var(--danger-bg)] text-[var(--danger)] border border-[var(--danger-border)] rounded-lg px-2 py-0.5 font-mono">
                                      {code}
                                    </span>
                                  ))}
                                </div>
                              )}
                            </div>
                          )}
                        </div>
                      </motion.div>
                    ))}
                  </AnimatePresence>

                  {/* Loading indicator */}
                  {isLoading && (
                    <motion.div
                      initial={{ opacity: 0 }}
                      animate={{ opacity: 1 }}
                      className="flex items-center gap-3 ml-9"
                    >
                      <div className="w-7 h-7 rounded-full bg-linear-to-br from-[var(--green-200)] to-[var(--teal-200)] flex items-center justify-center shadow-sm">
                        <Loader2 size={11} className="animate-spin text-[var(--accent)]" />
                      </div>
                      <span className="text-xs text-[var(--text-muted)]">
                        {loadingText}
                      </span>
                    </motion.div>
                  )}

                  <div ref={messagesEndRef} />
                </div>
              )}
            </div>
          </div>

          {addressing?.open && step === 'addressing' && (
            <AddressDialog
              transactionId={addressing.txn} submitLabel="Save and continue"
              onClose={() => setAddressing({ ...addressing, open: false })}
              onSaved={async () => {
                setAddressing(null)
                setStep('confirming')
                await pay(addressing.txn, addressing.order)
              }}
            />
          )}

          {/* ── Bottom composer ───────────────────────────────── */}
          <div className="px-6 lg:px-8 pb-5 pt-3 relative z-10">
            <div className="max-w-2xl mx-auto">
              <AgentComposer
                onSubmit={handleSubmit}
                showQuickActions={false}
                placeholder="What would you like to buy?"
                loading={isLoading}
                autoFocus
              />
            </div>
          </div>
        </div>
      </main>
    </div>
    </div>
  )
}

export default function BuyerPage() {
  return (
    <Suspense fallback={
      <div className="h-screen flex items-center justify-center" style={{ background: 'var(--bg)' }}>
        <Loader2 className="animate-spin text-[var(--accent)]" size={24} />
      </div>
    }>
      <title>Shop · AgentSetu</title>
      <BuyerContent />
    </Suspense>
  )
}
