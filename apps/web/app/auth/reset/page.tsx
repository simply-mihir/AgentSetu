'use client'

import { useState } from 'react'
import Link from 'next/link'
import AuthCard from '@/components/ui/AuthCard'
import { extractErrorMessage } from '@/lib/api'
import { useAuth } from '@/lib/auth'
import { PASSWORD_RULES } from '@/lib/password'
import { useLinkToken } from '@/lib/useLinkToken'

export default function ResetPasswordPage() {
  const { resetPassword } = useAuth()
  const token = useLinkToken()
  const [password, setPassword] = useState('')
  const [done, setDone] = useState(false)
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)

  const submit = async (event: React.FormEvent) => {
    event.preventDefault()
    const missing = PASSWORD_RULES.filter(rule => !rule.test(password)).map(rule => rule.label)
    if (missing.length) return setError(`Your password needs at least ${missing.join(', ')}.`)
    setBusy(true)
    setError('')
    try {
      await resetPassword(token || '', password)
      setDone(true)
    } catch (err) {
      setError(extractErrorMessage(err, 'Could not change your password.'))
      setBusy(false)
    }
  }

  if (done) {
    return (
      <AuthCard title="Password changed">
        <p role="status" className="text-sm text-[var(--text-secondary)]">All devices were signed out. Sign in with your new password.</p>
        <Link href="/auth" className="btn-primary w-full">Sign in</Link>
      </AuthCard>
    )
  }

  return (
    <AuthCard title="Choose a new password">
      {token === '' ? (
        <p role="alert" className="text-sm text-[var(--danger)]">This link is incomplete. Open it from the email again, or ask for a new one.</p>
      ) : (
        <form onSubmit={submit} className="space-y-4">
          <label className="block text-sm text-[var(--text-secondary)]">
            New password
            <input type="password" value={password} onChange={e => setPassword(e.target.value)} required maxLength={128} autoComplete="new-password" autoFocus className="neo-input text-sm mt-1.5" />
            <span className="block text-xs text-[var(--text-muted)] mt-1">At least 8 characters, with an uppercase letter and a number.</span>
          </label>
          {error && <p role="alert" className="text-sm text-[var(--danger)]">{error}</p>}
          <button type="submit" disabled={busy || !token} className="btn-primary w-full">{busy ? 'Saving…' : 'Change password'}</button>
        </form>
      )}
      <Link href="/auth/forgot" className="block text-center text-sm text-[var(--text-muted)] hover:text-[var(--accent)]">Ask for a new link</Link>
    </AuthCard>
  )
}
