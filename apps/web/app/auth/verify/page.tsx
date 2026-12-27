'use client'

import { useEffect, useState } from 'react'
import Link from 'next/link'
import AuthCard from '@/components/ui/AuthCard'
import { authApi, extractErrorMessage } from '@/lib/api'
import { useAuth } from '@/lib/auth'
import { useLinkToken } from '@/lib/useLinkToken'

export default function VerifyEmailPage() {
  const { isAuthenticated } = useAuth()
  const token = useLinkToken()
  const [result, setResult] = useState<{ ok: boolean; message: string } | null>(null)

  useEffect(() => {
    if (!token) return
    authApi.verifyEmail(token)
      .then(() => setResult({ ok: true, message: 'Your email address is confirmed.' }))
      .catch(err => setResult({ ok: false, message: extractErrorMessage(err, 'Could not confirm your address.') }))
  }, [token])

  const shown = token === '' ? { ok: false, message: 'This link is incomplete. Open it from the email again.' } : result

  return (
    <AuthCard title={!shown ? 'Confirming your address…' : shown.ok ? 'Thank you' : 'That did not work'}>
      {shown && (
        <>
          <p role="status" className="text-sm text-[var(--text-secondary)]">
            {shown.message}{!shown.ok && ' You can get a new link in your settings.'}
          </p>
          <Link href={shown.ok ? (isAuthenticated ? '/buyer' : '/auth') : '/settings'} className="btn-primary w-full">
            {shown.ok ? (isAuthenticated ? 'Start shopping' : 'Sign in') : 'Open settings'}
          </Link>
        </>
      )}
    </AuthCard>
  )
}
