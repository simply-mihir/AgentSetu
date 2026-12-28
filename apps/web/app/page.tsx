'use client'

import { useState } from 'react'
import Link from 'next/link'
import { useRouter } from 'next/navigation'
import { motion, useScroll } from 'framer-motion'
import { ArrowRight, Play } from 'lucide-react'
import toast from 'react-hot-toast'
import AgentComposer from '@/components/ui/AgentComposer'
import AskBelt from '@/components/landing/AskBelt'
import KineticTitle from '@/components/landing/KineticTitle'
import Roles, { type Role } from '@/components/landing/Roles'
import Story from '@/components/landing/Story'
import TypedCommand from '@/components/landing/TypedCommand'
import Wordmark from '@/components/landing/Wordmark'
import Words from '@/components/landing/Words'
import auditPicture from '@/components/landing/images/audit.webp'
import buyerPicture from '@/components/landing/images/buyer.webp'
import merchantPicture from '@/components/landing/images/merchant.webp'
import { useAuth } from '@/lib/auth'
import { errorStatus, extractErrorMessage, type DemoRole } from '@/lib/api'
import { homeFor } from '@/lib/session'
import { API_URL } from '@/lib/wake'

const REPO = 'https://github.com/simply-mihir/AgentSetu'

function Logo({ size = 36 }: { size?: number }) {
  return (
    <span className="rounded-xl bg-linear-to-br from-[var(--mint)] to-[var(--sea-green)] flex items-center justify-center shadow-sm" style={{ width: size, height: size }}>
      <svg width={size * 0.45} height={size * 0.45} viewBox="0 0 24 24" fill="none" aria-hidden="true">
        <circle cx="12" cy="12" r="5" fill="white" opacity="0.9" />
        <circle cx="12" cy="12" r="9" stroke="white" strokeWidth="1.5" opacity="0.5" />
        <circle cx="12" cy="12" r="11.5" stroke="white" strokeWidth="1" opacity="0.25" />
      </svg>
    </span>
  )
}

export default function Home() {
  const router = useRouter()
  const { user, isDemoMode, startDemo } = useAuth()
  const [starting, setStarting] = useState(false)
  const { scrollYProgress } = useScroll()

  /** Go to a page of the app, with a demo account if nobody is signed in. */
  const open = async (target: string, role: DemoRole = 'buyer') => {
    if (!user || isDemoMode) {
      setStarting(true)
      try {
        await startDemo(role)
        if (!user) toast.success('Demo started. No real money is involved.')
      } catch (err) {
        if (errorStatus(err) !== 404) {
          toast.error(extractErrorMessage(err, 'The demo is not available right now.'))
          return
        }
        toast('Sign in or create a free account to continue.') // this server has no demo
        router.push(`/auth?redirect=${encodeURIComponent(target)}`)
        return
      } finally {
        setStarting(false)
      }
    }
    router.push(target)
  }
  const openBuyer = (intent?: string) => open(intent ? `/buyer?intent=${encodeURIComponent(intent)}` : '/buyer')
  const demoLabel = user ? (isDemoMode ? 'Continue the demo' : 'Open the buyer agent') : 'Try the demo without an account'

  const view = (title: string, href: string, role: DemoRole) => (
    <button type="button" onClick={() => open(href, role)} disabled={starting} className="role-button mt-7">
      {user && !isDemoMode ? `Open ${title.toLowerCase()} view` : `Try as ${title.toLowerCase()}`} <ArrowRight size={16} />
    </button>
  )
  const roles: Role[] = [
    {
      title: 'Buyer', look: 'role-buyer', film: '/films/buyer.mp4', poster: buyerPicture, alt: 'Recording of the shop: a request, the best match, and an order that waits for approval',
      text: 'Ask for something, see why it was chosen, and pay on a simulated page.', action: view('Buyer', '/buyer', 'buyer'),
    },
    {
      title: 'Merchant', look: 'role-merchant', film: '/films/merchant.mp4', poster: merchantPicture, alt: 'Recording of the store console: sales, orders and settings',
      text: 'Run a store with a month of sales. Send an order, decide a refund, set what agents may buy.', action: view('Merchant', '/merchant', 'store'),
    },
    {
      title: 'Auditor', look: 'role-auditor', film: '/films/audit.mp4', poster: auditPicture, alt: 'Recording of the audit center: an order opens and shows its sealed events',
      text: 'Open any order and see who did what, when and why, with its seals checked.', action: view('Auditor', '/audit', 'store'),
    },
  ]

  return (
    <>
      {/* "clip", because "hidden" would keep the menu and the scene from staying in place. */}
      <div className="min-h-dvh relative overflow-x-clip bg-[#E4F6EE]">
        <title>AgentSetu: Agentic Commerce Infrastructure</title>

        <nav className="fixed top-0 inset-x-0 z-50 h-[60px] flex items-center bg-[#E4F6EE]">
          <div className="w-full max-w-[1400px] mx-auto px-5 sm:px-10 flex items-center justify-between">
            <Link href="/" className="flex items-center gap-2.5 font-bold text-[var(--text-primary)]"><Logo /> AgentSetu</Link>
            <div className="flex items-center gap-6">
              {[['#how-it-works', 'How It Works'], ['#features', 'Features'], ['#get-started', 'Get Started']].map(([href, label]) => (
                <a key={href} href={href} className="nav-link hidden md:block text-sm font-medium text-[var(--text-primary)]">{label}</a>
              ))}
              <Link href={user && !isDemoMode ? homeFor(user.role) : '/auth'} className="btn-primary text-sm py-2 px-4">
                {user && !isDemoMode ? 'Open app' : 'Sign In'} <ArrowRight size={14} />
              </Link>
            </div>
          </div>
          <motion.div className="absolute bottom-0 inset-x-0 h-[3px] bg-[var(--sea-green)] origin-left" style={{ scaleX: scrollYProgress }} aria-hidden="true" />
        </nav>

        <main className="relative">
          <Story>
            <KineticTitle lines={[{ text: 'Let AI shop.' }, { text: 'You stay in control.', className: 'text-[var(--accent)]' }]} />
            <p className="mt-4 text-base sm:text-lg leading-relaxed text-[#2F3F39] max-w-[44ch]">
              Agents find the product. Fixed rules decide if it may be paid. Every step is sealed, so any change shows.
            </p>
            <div className="mt-6 max-w-md">
              <AgentComposer onSubmit={openBuyer} loading={starting} placeholder="organic honey under ₹500" />
              <button type="button" onClick={() => openBuyer()} disabled={starting} className="mt-4 flex items-center gap-2 text-sm font-semibold text-[var(--accent-hover)] hover:underline underline-offset-4">
                <Play size={14} /> {demoLabel}
              </button>
            </div>
          </Story>

          <section className="bg-[#0C6B5B] text-white py-20 lg:py-28 overflow-hidden">
            <h2 className="max-w-[1400px] mx-auto px-5 sm:px-10 font-display text-5xl lg:text-8xl font-bold tracking-[-0.03em] leading-[0.95]"><Words text="Send the agent shopping" /></h2>
            <AskBelt onAsk={openBuyer} disabled={starting} />
          </section>

          <section id="get-started" className="scroll-mt-0 pt-24 lg:pt-32">
            <div className="max-w-[1400px] mx-auto px-5 sm:px-10 pb-10">
              <h2 className="font-display text-5xl lg:text-8xl font-bold tracking-[-0.03em] leading-[0.95] text-[var(--text-primary)]"><Words text="See it from every side" /></h2>
              <p className="mt-5 text-base lg:text-lg text-[var(--text-secondary)]">The demo needs no account and moves no real money.</p>
            </div>
            <Roles roles={roles} />
          </section>

          <section className="py-28 lg:py-40 px-5 sm:px-10">
            <div className="max-w-5xl mx-auto">
              <h2 className="font-display text-5xl lg:text-8xl font-bold tracking-[-0.03em] leading-[0.95] text-[var(--text-primary)]"><Words text="Bring your own agent" /></h2>
              <p className="mt-5 mb-10 text-base lg:text-lg leading-relaxed text-[var(--text-secondary)] max-w-[60ch]">
                Create an agent key with its own limits in Settings, then connect any MCP client. It can shop and prepare the payment. A person pays.
              </p>
              <TypedCommand label="Command for Claude Code" text={`claude mcp add --transport http agentsetu \\\n  ${API_URL}/v1/mcp \\\n  --header "Authorization: Bearer YOUR_AGENT_KEY"`} />
              <a href={REPO} className="btn-ghost text-sm py-3 px-6 mt-8">Read the code on GitHub <ArrowRight size={14} /></a>
            </div>
          </section>
        </main>

        <footer className="relative bg-[#0C6B5B] text-white overflow-hidden">
          <div className="max-w-[1400px] mx-auto px-5 sm:px-10 pt-14 flex flex-col sm:flex-row justify-between gap-3 text-sm text-[#D8F7ED]">
            <span>Razorpay AI Buildathon 2025</span>
            <span>Every financial action is auditable and idempotent</span>
          </div>
          <Wordmark />
        </footer>
      </div>
    </>
  )
}
