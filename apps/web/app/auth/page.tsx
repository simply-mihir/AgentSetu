'use client'

import { useState, useEffect, Suspense } from 'react'
import { useRouter, useSearchParams } from 'next/navigation'
import { motion } from 'framer-motion'
import { Mail, Lock, User, ArrowRight, Loader2, AlertCircle, ShieldCheck } from 'lucide-react'
import Image from 'next/image'
import Link from 'next/link'
import { useAuth } from '@/lib/auth'
import { extractErrorMessage, healthApi, isApiErrorCode } from '@/lib/api'
import { PASSWORD_RULES } from '@/lib/password'
import { homeFor, safeRedirect } from '@/lib/session'
import bridge from '@/components/landing/images/bridge.webp'
import AmbientBackground from '@/components/ui/AmbientBackground'
import Object3D, { type ObjectName } from '@/components/ui/Object3D'

type Mode = 'login' | 'signup'

function AuthForm() {
  const { login, signup, user, isDemoMode } = useAuth()
  const router = useRouter()
  const params = useSearchParams()
  const redirect = params.get('redirect')
  const expired = params.get('expired')

  const [mode, setMode] = useState<Mode>(params.get('mode') === 'signup' ? 'signup' : 'login')
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const [askCode, setAskCode] = useState(false) // the account has two-step sign-in
  const [code, setCode] = useState('')
  const [displayName, setDisplayName] = useState('')
  const [role, setRole] = useState(redirect?.startsWith('/merchant') ? 'MERCHANT_OWNER' : 'BUYER')
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState('')
  const [canReset, setCanReset] = useState(false)

  // Runs after signing in here, or when already signed in. Demo users may stay to sign up.
  useEffect(() => {
    if (user && !isDemoMode) router.replace(safeRedirect(redirect) || homeFor(user.role))
  }, [user, isDemoMode, redirect, router])

  // Without email settings the server cannot send a reset link.
  useEffect(() => { healthApi.get().then(health => setCanReset(health.email)).catch(() => {}) }, [])

  const passwordRules = PASSWORD_RULES.map(rule => ({ label: rule.label, ok: rule.test(password) }))

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault()
    setError('')
    if (mode === 'signup' && !passwordRules.every(rule => rule.ok)) {
      setError(`Your password needs at least ${passwordRules.filter(rule => !rule.ok).map(rule => rule.label).join(', ')}.`)
      return
    }
    setLoading(true)
    try {
      if (mode === 'login') await login(email.trim(), password, code)
      else await signup(email.trim(), password, role, displayName)
    } catch (err) {
      if (isApiErrorCode(err, 'TWO_STEP_REQUIRED') && !askCode) setAskCode(true)
      else setError(extractErrorMessage(err, mode === 'login' ? 'Could not sign in.' : 'Could not create the account.'))
    } finally {
      setLoading(false)
    }
  }

  return (
    <main className="min-h-dvh relative overflow-hidden grid items-center p-4 sm:p-8 lg:px-[max(3rem,calc(50vw-38rem))] lg:grid-cols-[minmax(0,1fr)_28rem] lg:gap-16">
      <AmbientBackground />
      {/* A still picture: starting 3D graphics would hold up typing. */}
      <Image src={bridge} alt="" className="hidden lg:block absolute left-0 inset-y-0 my-auto w-[64%] h-full object-contain object-left" />

      <p className="hidden lg:block relative self-end justify-self-end max-w-[19rem] pb-10 text-3xl font-bold tracking-tight leading-[1.1] text-[var(--text-primary)] text-balance pointer-events-none">
        AI commerce, still under your control.
      </p>

      <motion.div
        initial={{ opacity: 0, y: 24 }} animate={{ opacity: 1, y: 0 }} transition={{ duration: 0.6, ease: [0.16, 1, 0.3, 1] }}
        className="glass-panel relative w-full max-w-md mx-auto backdrop-blur-xl"
      >
        <div className="px-7 sm:px-10 py-10">
          {/* Logo */}
          <Link href="/" className="flex items-center gap-2 mb-8">
            <div className="w-8 h-8 rounded-xl bg-linear-to-br from-[var(--mint)] to-[var(--sea-green)] flex items-center justify-center shadow-sm">
              <svg width="14" height="14" viewBox="0 0 24 24" fill="none">
                <circle cx="12" cy="12" r="5" fill="white" opacity="0.9"/>
                <circle cx="12" cy="12" r="9" stroke="white" strokeWidth="1.5" opacity="0.5"/>
              </svg>
            </div>
            <span className="text-lg font-bold text-[var(--text-primary)]">AgentSetu</span>
          </Link>

          {/* Heading */}
          <h1 className="text-3xl tracking-tight font-bold text-[var(--text-primary)] mb-1">
            {mode === 'login' ? 'Welcome back' : 'Create account'}
          </h1>
          <p className="text-sm text-[var(--text-muted)] mb-7">
            {mode === 'login'
              ? 'Sign in to continue to AgentSetu.'
              : 'Get started with agentic commerce.'}
          </p>

          {/* Session expired notice */}
          {expired && mode === 'login' && (
            <div className="flex items-center gap-2 bg-[var(--warning-bg)] border border-[var(--warning-border)] rounded-2xl p-3 mb-5">
              <AlertCircle size={14} className="text-[var(--warning)] shrink-0" />
              <span className="text-xs text-[var(--warning)]">Your session has expired. Please sign in again.</span>
            </div>
          )}

          {/* Error */}
          {error && (
            <div role="alert" className="flex items-center gap-2 bg-[var(--danger-bg)] border border-[var(--danger-border)] rounded-2xl p-3 mb-5">
              <AlertCircle size={14} className="text-[var(--danger)] shrink-0" />
              <span className="text-xs text-[var(--danger)]">{error}</span>
            </div>
          )}

          <form onSubmit={handleSubmit} className="space-y-4">
            {mode === 'signup' && (
              <div>
                <label htmlFor="name" className="text-xs font-medium text-[var(--text-secondary)] mb-1.5 block">Display Name</label>
                <div className="relative">
                  <User size={15} className="absolute left-4 top-1/2 -translate-y-1/2 text-[var(--text-muted)]" />
                  <input
                    id="name"
                    type="text"
                    maxLength={100}
                    autoComplete="name"
                    value={displayName}
                    onChange={e => setDisplayName(e.target.value)}
                    placeholder="Your name"
                    className="neo-input pl-11 text-sm"
                  />
                </div>
              </div>
            )}

            <div>
              <label htmlFor="email" className="text-xs font-medium text-[var(--text-secondary)] mb-1.5 block">Email</label>
              <div className="relative">
                <Mail size={15} className="absolute left-4 top-1/2 -translate-y-1/2 text-[var(--text-muted)]" />
                <input
                  id="email"
                  type="email"
                  value={email}
                  onChange={e => { setEmail(e.target.value); setAskCode(false); setCode('') }}
                  placeholder="you@example.com"
                  required
                  className="neo-input pl-11 text-sm"
                  autoComplete="email"
                />
              </div>
            </div>

            <div>
              <label htmlFor="password" className="text-xs font-medium text-[var(--text-secondary)] mb-1.5 block">Password</label>
              <div className="relative">
                <Lock size={15} className="absolute left-4 top-1/2 -translate-y-1/2 text-[var(--text-muted)]" />
                <input
                  id="password"
                  type="password"
                  value={password}
                  onChange={e => setPassword(e.target.value)}
                  placeholder="••••••••"
                  required
                  maxLength={128}
                  className="neo-input pl-11 text-sm"
                  autoComplete={mode === 'login' ? 'current-password' : 'new-password'}
                />
              </div>
              {mode === 'login' && canReset && (
                <Link href="/auth/forgot" className="text-xs text-[var(--text-muted)] hover:text-[var(--accent)] mt-1.5 inline-block">
                  Forgot password?
                </Link>
              )}
              {mode === 'signup' && (
                <p className="flex flex-wrap gap-x-3 text-[11px] mt-1.5 text-[var(--text-muted)]">
                  {passwordRules.map(rule => (
                    <span key={rule.label} className={rule.ok ? 'text-[var(--success)]' : ''}>
                      {rule.ok ? '✓' : '•'} {rule.label}
                    </span>
                  ))}
                </p>
              )}
            </div>

            {mode === 'login' && askCode && (
              <div>
                <label htmlFor="code" className="text-xs font-medium text-[var(--text-secondary)] mb-1.5 block">Code from your app</label>
                <div className="relative">
                  <ShieldCheck size={15} className="absolute left-4 top-1/2 -translate-y-1/2 text-[var(--text-muted)]" />
                  <input
                    id="code"
                    value={code}
                    onChange={e => setCode(e.target.value)}
                    required
                    autoFocus
                    maxLength={40}
                    className="neo-input pl-11 text-sm"
                    autoComplete="one-time-code"
                    autoCapitalize="none"
                    spellCheck={false}
                  />
                </div>
                <p className="text-xs text-[var(--text-muted)] mt-1.5">Lost your phone? Enter a recovery code.</p>
              </div>
            )}

            {mode === 'signup' && (
              <div>
                <label className="text-xs font-medium text-[var(--text-secondary)] mb-1.5 block">I am a…</label>
                <div className="grid grid-cols-2 gap-2.5">
                  {[
                    { value: 'BUYER', label: 'Buyer', desc: 'Purchase via AI agent', icon: 'basket' },
                    { value: 'MERCHANT_OWNER', label: 'Merchant', desc: 'List products & policies', icon: 'store' },
                  ].map(opt => (
                    <button
                      key={opt.value}
                      type="button"
                      aria-pressed={role === opt.value}
                      onClick={() => setRole(opt.value)}
                      className={`p-3.5 text-left rounded-2xl border transition-all ${
                        role === opt.value
                          ? 'border-[var(--accent)]/30 bg-[var(--accent-soft)] shadow-sm'
                          : 'border-[var(--border)] hover:border-[var(--border-strong)]'
                      }`}
                    >
                      <Object3D name={opt.icon as ObjectName} size={44} className="mb-2" />
                      <div className="text-sm font-medium text-[var(--text-primary)]">{opt.label}</div>
                      <div className="text-xs text-[var(--text-muted)] mt-0.5">{opt.desc}</div>
                    </button>
                  ))}
                </div>
              </div>
            )}

            <button
              type="submit"
              disabled={loading || !email || !password}
              className="btn-primary w-full justify-center py-3.5 text-sm"
            >
              {loading ? (
                <Loader2 size={16} className="animate-spin" />
              ) : (
                <>
                  {mode === 'login' ? 'Sign in' : 'Create account'}
                  <ArrowRight size={14} />
                </>
              )}
            </button>
          </form>

          <div className="mt-6 text-center">
            <button
              onClick={() => { setMode(mode === 'login' ? 'signup' : 'login'); setError(''); setAskCode(false); setCode('') }}
              className="text-sm text-[var(--text-muted)] hover:text-[var(--accent)] transition-colors"
            >
              {mode === 'login'
                ? "Don't have an account? Sign up"
                : 'Already have an account? Sign in'}
            </button>
          </div>

          {/* Security footer */}
          <div className="mt-8 flex items-center justify-center gap-2 text-xs text-[var(--text-muted)]">
            <ShieldCheck size={11} className="text-[var(--success)]" />
            <span>Protected by authenticated, policy-aware access.</span>
          </div>
        </div>
      </motion.div>
    </main>
  )
}

export default function AuthPage() {
  return (
    <Suspense fallback={
      <div className="min-h-dvh flex items-center justify-center" style={{ background: 'var(--bg)' }}>
        <Loader2 className="animate-spin text-[var(--accent)]" size={24} />
      </div>
    }>
      <title>AgentSetu: Agentic Commerce Infrastructure</title>
      <AuthForm />
    </Suspense>
  )
}
