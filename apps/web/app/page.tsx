'use client'

import { useState } from 'react'
import Image, { type StaticImageData } from 'next/image'
import Link from 'next/link'
import { useRouter } from 'next/navigation'
import { MotionConfig, motion } from 'framer-motion'
import { ArrowRight, Play } from 'lucide-react'
import toast from 'react-hot-toast'
import AmbientBackground from '@/components/ui/AmbientBackground'
import AgentComposer from '@/components/ui/AgentComposer'
import RuleDemo from '@/components/landing/RuleDemo'
import Story from '@/components/landing/Story'
import auditPicture from '@/components/landing/images/audit.webp'
import buyerPicture from '@/components/landing/images/buyer.webp'
import merchantPicture from '@/components/landing/images/merchant.webp'
import { useAuth } from '@/lib/auth'
import { errorStatus, extractErrorMessage, type DemoRole } from '@/lib/api'
import { homeFor } from '@/lib/session'
import { API_URL } from '@/lib/wake'

const REPO = 'https://github.com/simply-mihir/AgentSetu'

const reveal = {
  initial: { opacity: 0, y: 28 },
  whileInView: { opacity: 1, y: 0 },
  viewport: { once: true, amount: 0.2 },
  transition: { duration: 0.7, ease: [0.16, 1, 0.3, 1] },
} as const

interface Role { title: string; demo: DemoRole; href: string; picture: StaticImageData; alt: string; text: string }

const ROLES: Role[] = [
  {
    title: 'Buyer', demo: 'buyer', href: '/buyer', picture: buyerPicture, alt: 'The shop: a request for organic honey under 500 rupees and the best match',
    text: 'Ask for something, see why it was chosen, and pay on a simulated page. Then change your limits and watch the next order wait for you.',
  },
  {
    title: 'Merchant', demo: 'store', href: '/merchant', picture: merchantPicture, alt: 'The store console with sales, orders and settings',
    text: 'A store with a month of sales. Send an order, decide a refund, and set what agents may buy.',
  },
  {
    title: 'Auditor', demo: 'store', href: '/audit', picture: auditPicture, alt: 'The audit center with a list of paid orders',
    text: 'Open any order and see who did what, when and why, with its seals checked.',
  },
]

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

  const view = (role: Role) => (
    <button type="button" onClick={() => open(role.href, role.demo)} disabled={starting} className="btn-primary text-sm py-2.5 px-5 mt-6 self-start">
      {user && !isDemoMode ? `Open ${role.title.toLowerCase()} view` : `Try as ${role.title.toLowerCase()}`} <ArrowRight size={14} />
    </button>
  )
  const [buyer, ...others] = ROLES

  return (
    <MotionConfig reducedMotion="user">
      {/* "clip", because "hidden" would keep the menu from staying at the top. */}
      <div className="min-h-dvh relative overflow-x-clip">
        <title>AgentSetu: Agentic Commerce Infrastructure</title>
        <AmbientBackground />

        <nav className="sticky top-0 z-50 backdrop-blur-xl bg-[var(--bg)]/80 border-b border-[var(--border)]">
          <div className="max-w-7xl mx-auto px-6 h-[60px] flex items-center justify-between">
            <Link href="/" className="flex items-center gap-2.5 font-bold text-[var(--text-primary)]"><Logo /> AgentSetu</Link>
            <div className="flex items-center gap-6">
              {[['#how-it-works', 'How It Works'], ['#features', 'Features'], ['#get-started', 'Get Started']].map(([href, label]) => (
                <a key={href} href={href} className="hidden md:block text-sm text-[var(--text-secondary)] hover:text-[var(--text-primary)] transition-colors">{label}</a>
              ))}
              <Link href={user && !isDemoMode ? homeFor(user.role) : '/auth'} className="btn-primary text-sm py-2 px-4">
                {user && !isDemoMode ? 'Open app' : 'Sign In'} <ArrowRight size={14} />
              </Link>
            </div>
          </div>
        </nav>

        <main className="relative">
          <Story>
            <h1 className="text-[2.5rem] sm:text-6xl lg:text-[3.3rem] xl:text-[3.6rem] font-extrabold tracking-tight leading-[1.05] text-[var(--text-primary)]">
              Let AI shop. <span className="block text-[var(--sea-green)]">You stay in control.</span>
            </h1>
            <p className="mt-5 text-base sm:text-lg leading-relaxed text-[var(--text-secondary)] max-w-[44ch]">
              Agents find the product. Fixed rules decide if it may be paid. Every step is sealed, so any change shows.
            </p>
            <div className="mt-8 max-w-xl">
              <AgentComposer onSubmit={openBuyer} loading={starting} placeholder="organic honey under ₹500" />
            </div>
            <button type="button" onClick={() => openBuyer()} disabled={starting} className="mt-5 self-start flex items-center gap-2 text-sm font-semibold text-[var(--accent-hover)] hover:underline underline-offset-4">
              <Play size={14} /> {demoLabel}
            </button>
          </Story>

          <section id="features" className="scroll-mt-16 py-24 lg:py-32 px-6">
            <motion.div {...reveal} className="max-w-4xl mx-auto">
              <h2 className="text-3xl lg:text-5xl font-bold tracking-tight text-[var(--text-primary)]">Try the rule yourself</h2>
              <p className="mt-4 mb-10 text-base lg:text-lg text-[var(--text-secondary)] max-w-[60ch]">
                Move the order past each limit. These are example limits; the decision is the one the <a href={`${REPO}/blob/main/services/api/policy/engine.py`} className="font-semibold text-[var(--accent-hover)] underline underline-offset-4">policy engine</a> makes.
              </p>
              <RuleDemo />
            </motion.div>
          </section>

          <section id="get-started" className="scroll-mt-16 py-16 lg:py-24 px-6">
            <div className="max-w-7xl mx-auto">
              <motion.div {...reveal}>
                <h2 className="text-3xl lg:text-5xl font-bold tracking-tight text-[var(--text-primary)]">See it from every side</h2>
                <p className="mt-4 text-base lg:text-lg text-[var(--text-secondary)]">The demo needs no account and moves no real money.</p>
              </motion.div>

              <motion.article {...reveal} className="glass-panel mt-12 overflow-hidden lg:grid lg:grid-cols-[2fr_3fr]">
                <div className="p-7 lg:p-12 flex flex-col justify-center">
                  <h3 className="text-2xl lg:text-3xl font-bold text-[var(--text-primary)]">{buyer.title}</h3>
                  <p className="mt-3 text-[var(--text-secondary)] leading-relaxed">{buyer.text}</p>
                  {view(buyer)}
                </div>
                <div className="tilt-stage px-6 pb-8 lg:p-12 lg:pl-4"><Image src={buyer.picture} alt={buyer.alt} sizes="(min-width: 1024px) 700px, 100vw" className="tilt-picture" /></div>
              </motion.article>

              <div className="mt-6 grid gap-6 md:grid-cols-2">
                {others.map(role => (
                  <motion.article key={role.title} {...reveal} className="glass-panel overflow-hidden flex flex-col">
                    <div className="p-7 lg:p-10 flex flex-col flex-1">
                      <h3 className="text-2xl font-bold text-[var(--text-primary)]">{role.title}</h3>
                      <p className="mt-3 text-[var(--text-secondary)] leading-relaxed flex-1">{role.text}</p>
                      {view(role)}
                    </div>
                    <Image src={role.picture} alt={role.alt} sizes="(min-width: 768px) 600px, 100vw" className="ml-7 lg:ml-10 w-full max-w-none rounded-tl-2xl border-t border-l border-[var(--border)] h-56 lg:h-72 object-cover object-left-top" />
                  </motion.article>
                ))}
              </div>
            </div>
          </section>

          <section className="py-24 lg:py-32 px-6">
            <motion.div {...reveal} className="max-w-3xl mx-auto text-center">
              <h2 className="text-3xl lg:text-5xl font-bold tracking-tight text-[var(--text-primary)]">Bring your own agent</h2>
              <p className="mt-4 text-base lg:text-lg text-[var(--text-secondary)]">
                Create an agent key with its own limits in Settings, then connect any MCP client. It can shop and prepare the payment. A person pays.
              </p>
              <pre tabIndex={0} aria-label="Command for Claude Code" className="mt-8 text-left text-xs sm:text-sm font-mono leading-relaxed text-[var(--text-primary)] bg-[var(--surface-inset)] rounded-2xl p-5 overflow-x-auto">{`claude mcp add --transport http agentsetu \\
  ${API_URL}/v1/mcp \\
  --header "Authorization: Bearer YOUR_AGENT_KEY"`}</pre>
              <a href={REPO} className="btn-ghost text-sm py-2.5 px-5 mt-8">Read the code on GitHub <ArrowRight size={14} /></a>
            </motion.div>
          </section>
        </main>

        <footer className="relative py-10 px-6 border-t border-[var(--border)]">
          <div className="max-w-7xl mx-auto flex flex-col sm:flex-row items-center justify-between gap-4 text-sm text-[var(--text-secondary)]">
            <span className="flex items-center gap-2.5"><Logo size={28} /> <b className="font-semibold text-[var(--text-primary)]">AgentSetu</b> Razorpay AI Buildathon 2025</span>
            <span>Every financial action is auditable and idempotent</span>
          </div>
        </footer>
      </div>
    </MotionConfig>
  )
}
