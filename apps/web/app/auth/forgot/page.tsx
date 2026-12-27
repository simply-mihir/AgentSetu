'use client'

import { useState } from 'react'
import Link from 'next/link'
import AuthCard from '@/components/ui/AuthCard'
import { authApi, extractErrorMessage } from '@/lib/api'

export default function ForgotPasswordPage() {
  const [email, setEmail] = useState('')
  const [sent, setSent] = useState('')
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)

  const submit = async (event: React.FormEvent) => {
    event.preventDefault()
    setBusy(true)
    setError('')
    try {
      setSent(await authApi.forgotPassword(email.trim()))
    } catch (err) {
      setError(extractErrorMessage(err, 'Could not send the email.'))
    } finally {
      setBusy(false)
    }
  }

  return (
    <AuthCard title={sent ? 'Check your inbox' : 'Forgot your password?'}>
      {sent ? (
        <p role="status" className="text-sm text-[var(--text-secondary)]">{sent} It works for one hour. If nothing arrives, look in your spam folder.</p>
      ) : (
        <form onSubmit={submit} className="space-y-4">
          <label className="block text-sm text-[var(--text-secondary)]">
            Email
            <input type="email" value={email} onChange={e => setEmail(e.target.value)} required maxLength={254} autoComplete="email" autoFocus className="neo-input text-sm mt-1.5" />
          </label>
          {error && <p role="alert" className="text-sm text-[var(--danger)]">{error}</p>}
          <button type="submit" disabled={busy} className="btn-primary w-full">{busy ? 'Sending…' : 'Email me a link'}</button>
        </form>
      )}
      <Link href="/auth" className="block text-center text-sm text-[var(--text-muted)] hover:text-[var(--accent)]">Back to sign in</Link>
    </AuthCard>
  )
}
