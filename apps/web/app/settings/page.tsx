'use client'

import { useCallback, useEffect, useState } from 'react'
import toast from 'react-hot-toast'
import AppShell from '@/components/ui/AppShell'
import AgentKeys from '@/components/settings/AgentKeys'
import TwoStep from '@/components/settings/TwoStep'
import Dialog from '@/components/ui/Dialog'
import TagInput from '@/components/ui/TagInput'
import { ErrorState, LoadingState } from '@/components/ui/StateViews'
import {
  authApi, buyerApi, discoveryApi, extractErrorMessage, healthApi, merchantsApi, type BuyerPolicy, type Merchant,
} from '@/lib/api'
import { inr } from '@/lib/orders'
import { useAuth } from '@/lib/auth'

export default function SettingsPage() {
  const { user, isDemoMode } = useAuth()
  return (
    <AppShell active="settings" title="Settings" subtitle="Your spending rules and account" width="narrow">
      {user ? (
        <>
          <SpendingRules />
          {!isDemoMode && <AgentKeys />}
          <Profile key={user.user_id} />
          {!isDemoMode && <Password />}
          {!isDemoMode && <TwoStep />}
          {!isDemoMode && <DeleteAccount />}
        </>
      ) : <LoadingState />}
    </AppShell>
  )
}

function SpendingRules() {
  const [policy, setPolicy] = useState<BuyerPolicy | null>(null)
  const [categories, setCategories] = useState<string[]>([])
  const [merchants, setMerchants] = useState<Merchant[]>([])
  const [error, setError] = useState<string | null>(null)
  const [saving, setSaving] = useState(false)

  const load = useCallback(() => {
    buyerApi.getPolicy().then(next => { setError(null); setPolicy(next) })
      .catch(err => setError(extractErrorMessage(err, 'Could not load your limits.')))
    discoveryApi.categories().then(setCategories).catch(() => {})
    merchantsApi.list().then(setMerchants).catch(() => {})
  }, [])
  useEffect(load, [load])

  if (error) return <ErrorState message={error} onRetry={() => { setError(null); load() }} />
  if (!policy) return <LoadingState message="" rows={2} />

  const save = async (event: React.FormEvent) => {
    event.preventDefault()
    setSaving(true)
    try {
      setPolicy(await buyerApi.updatePolicy(policy))
      toast.success('Spending rules saved.')
    } catch (err) {
      toast.error(extractErrorMessage(err, 'Could not save your rules.'))
    } finally {
      setSaving(false)
    }
  }

  const amounts = [
    { key: 'per_transaction_auto_limit_inr', label: 'Buy without asking me, up to', hint: 'Per order. Use 0 to approve every purchase.' },
    { key: 'approval_threshold_inr', label: 'Let me approve orders up to', hint: 'Anything above this is always blocked.' },
    { key: 'daily_limit_inr', label: 'Daily limit', hint: `${inr(policy.spent_today_inr)} spent or reserved today.` },
  ] as const

  return (
    <form onSubmit={save} className="neo-card p-6 space-y-5">
      <h2 className="font-semibold text-[var(--text-primary)]">Spending rules</h2>
      {amounts.map(({ key, label, hint }) => (
        <label key={key} className="block text-sm text-[var(--text-secondary)]">
          {label}
          <span className="relative block mt-1.5">
            <span className="absolute left-4 top-1/2 -translate-y-1/2 text-[var(--text-muted)]">₹</span>
            <input
              type="number" min={key === 'approval_threshold_inr' ? policy.per_transaction_auto_limit_inr : 0} max={10_000_000} step={1} required
              value={Number.isNaN(policy[key]) ? '' : policy[key]}
              onChange={e => setPolicy({ ...policy, [key]: e.target.valueAsNumber })}
              className="neo-input pl-9 text-sm"
            />
          </span>
          <span className="block text-xs text-[var(--text-muted)] mt-1">{hint}</span>
        </label>
      ))}
      <TagInput
        label="Never buy from these categories" value={policy.blocked_categories} options={categories}
        onChange={blocked_categories => setPolicy({ ...policy, blocked_categories })}
      />
      <fieldset>
        <legend className="text-sm text-[var(--text-secondary)] mb-1.5">Never buy from these merchants</legend>
        <div className="flex flex-wrap gap-x-5 gap-y-2">
          {merchants.map(m => (
            <label key={m.merchant_id} className="flex items-center gap-2 text-sm text-[var(--text-primary)]">
              <input
                type="checkbox" checked={policy.blocked_merchants.includes(m.merchant_id)} className="accent-[var(--accent)]"
                onChange={e => setPolicy({
                  ...policy,
                  blocked_merchants: e.target.checked
                    ? [...policy.blocked_merchants, m.merchant_id]
                    : policy.blocked_merchants.filter(id => id !== m.merchant_id),
                })}
              />
              {m.name}
            </label>
          ))}
        </div>
      </fieldset>
      <button type="submit" disabled={saving} className="btn-primary w-full">{saving ? 'Saving…' : 'Save rules'}</button>
    </form>
  )
}

function Profile() {
  const { user, updateName } = useAuth()
  const [name, setName] = useState(user?.display_name || '')
  const [saving, setSaving] = useState(false)

  const save = async (event: React.FormEvent) => {
    event.preventDefault()
    setSaving(true)
    try {
      await updateName(name)
      toast.success('Name updated.')
    } catch (err) {
      toast.error(extractErrorMessage(err, 'Could not update your name.'))
    } finally {
      setSaving(false)
    }
  }

  return (
    <form onSubmit={save} className="neo-card p-6 space-y-4">
      <h2 className="font-semibold text-[var(--text-primary)]">Profile</h2>
      {user?.email && (
        <div className="text-sm text-[var(--text-muted)]">Signed in as {user.email} <EmailStatus /></div>
      )}
      <label className="block text-sm text-[var(--text-secondary)]">
        Display name
        <input value={name} onChange={e => setName(e.target.value)} required maxLength={100} autoComplete="name" className="neo-input text-sm mt-1.5" />
      </label>
      <button type="submit" disabled={saving || name.trim() === user?.display_name} className="btn-ghost disabled:opacity-50">Save name</button>
    </form>
  )
}

/** Offers a new confirmation email. Shows nothing if the server cannot send one. */
function EmailStatus() {
  const [verified, setVerified] = useState<boolean | null>(null)
  const [canSend, setCanSend] = useState(false)
  const [busy, setBusy] = useState(false)

  useEffect(() => {
    authApi.emailVerified().then(setVerified).catch(() => {})
    healthApi.get().then(health => setCanSend(health.email)).catch(() => {})
  }, [])

  const send = async () => {
    setBusy(true)
    try {
      toast.success(await authApi.resendVerification())
    } catch (err) {
      toast.error(extractErrorMessage(err, 'Could not send the email.'))
    } finally {
      setBusy(false)
    }
  }

  if (verified) return <span className="chip chip-success ml-1">Confirmed</span>
  if (verified === null || !canSend) return null
  return (
    <span className="inline-flex items-center gap-2 flex-wrap">
      <span className="chip chip-warning">Not confirmed</span>
      <button type="button" onClick={send} disabled={busy} className="text-[var(--accent)] font-medium">
        {busy ? 'Sending…' : 'Send the link again'}
      </button>
      <span className="basis-full text-xs">Confirm it to get receipts and order updates by email.</span>
    </span>
  )
}

function Password() {
  const { changePassword } = useAuth()
  const [current, setCurrent] = useState('')
  const [next, setNext] = useState('')
  const [saving, setSaving] = useState(false)

  const save = async (event: React.FormEvent) => {
    event.preventDefault()
    setSaving(true)
    try {
      await changePassword(current, next)
      setCurrent('')
      setNext('')
      toast.success('Password changed. Other devices are signed out and agents need new keys.')
    } catch (err) {
      toast.error(extractErrorMessage(err, 'Could not change your password.'))
    } finally {
      setSaving(false)
    }
  }

  return (
    <form onSubmit={save} className="neo-card p-6 space-y-4">
      <h2 className="font-semibold text-[var(--text-primary)]">Change password</h2>
      <label className="block text-sm text-[var(--text-secondary)]">
        Current password
        <input type="password" value={current} onChange={e => setCurrent(e.target.value)} required maxLength={128} autoComplete="current-password" className="neo-input text-sm mt-1.5" />
      </label>
      <label className="block text-sm text-[var(--text-secondary)]">
        New password
        <input type="password" value={next} onChange={e => setNext(e.target.value)} required minLength={8} maxLength={128} autoComplete="new-password" className="neo-input text-sm mt-1.5" />
        <span className="block text-xs text-[var(--text-muted)] mt-1">At least 8 characters, with an uppercase letter and a number.</span>
      </label>
      <button type="submit" disabled={saving} className="btn-ghost disabled:opacity-50">Change password</button>
    </form>
  )
}

function DeleteAccount() {
  const { deleteAccount } = useAuth()
  const [open, setOpen] = useState(false)
  const [password, setPassword] = useState('')
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)

  const close = () => { setOpen(false); setPassword(''); setError('') }
  const confirm = async (event: React.FormEvent) => {
    event.preventDefault()
    setBusy(true)
    setError('')
    try {
      await deleteAccount(password)
      toast.success('Your account was deleted.')
    } catch (err) {
      setError(extractErrorMessage(err, 'Could not delete your account.'))
      setBusy(false)
    }
  }

  return (
    <section className="neo-card p-6 space-y-4">
      <h2 className="font-semibold text-[var(--text-primary)]">Delete account</h2>
      <p className="text-sm text-[var(--text-secondary)]">
        Removes your name, email, addresses and messages. Stores keep their sales records without them.
      </p>
      <button type="button" onClick={() => setOpen(true)} className="btn-ghost text-[var(--danger)]!">Delete account</button>
      {open && (
        <Dialog title="Delete your account?" onClose={close}>
          <form onSubmit={confirm} className="space-y-4">
            <p className="text-sm text-[var(--text-secondary)]">
              This cannot be undone. You lose your receipts, and can no longer ask for refunds here.
            </p>
            <label className="block text-sm text-[var(--text-secondary)]">
              Your password
              <input type="password" value={password} onChange={e => setPassword(e.target.value)} required maxLength={128} autoComplete="current-password" className="neo-input text-sm mt-1.5" />
            </label>
            {error && <p role="alert" className="text-sm text-[var(--danger)]">{error}</p>}
            <div className="flex gap-3">
              <button type="button" onClick={close} className="btn-ghost flex-1 justify-center">Keep it</button>
              <button type="submit" disabled={busy} className="btn-ghost flex-1 justify-center text-[var(--danger)]!">{busy ? 'Deleting…' : 'Delete for good'}</button>
            </div>
          </form>
        </Dialog>
      )}
    </section>
  )
}
