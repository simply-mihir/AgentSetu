'use client'

import { useEffect, useState } from 'react'
import Link from 'next/link'
import { useRouter } from 'next/navigation'
import AuthCard from '@/components/ui/AuthCard'
import { extractErrorMessage, teamApi, type InvitePreview } from '@/lib/api'
import { useAuth } from '@/lib/auth'
import { TEAM_ROLES } from '@/lib/team'
import { useLinkToken } from '@/lib/useLinkToken'

const STORED = 'agentsetu_invite'
const HERE = encodeURIComponent('/auth/join')

/** Signing in leaves this page and loses the link, so this tab remembers it until it is used. */
function remembered(): string {
  try { return sessionStorage.getItem(STORED) || '' } catch { return '' }
}

export default function JoinPage() {
  const { user, isDemoMode, joinStore } = useAuth()
  const router = useRouter()
  const linkToken = useLinkToken()
  const token = linkToken === null ? null : linkToken || remembered()
  const [invite, setInvite] = useState<InvitePreview | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)

  useEffect(() => {
    if (!token) return
    try { sessionStorage.setItem(STORED, token) } catch {}
    teamApi.preview(token).then(setInvite)
      .catch(err => setError(extractErrorMessage(err, 'Could not open this invitation.')))
  }, [token])

  const problem = token === '' ? 'This link is incomplete. Copy all of it and open it again.' : error

  const join = async () => {
    if (!token) return
    setBusy(true)
    try {
      const { merchant_id } = await joinStore(token)
      try { sessionStorage.removeItem(STORED) } catch {}
      router.push(`/merchant?id=${encodeURIComponent(merchant_id)}`)
    } catch (err) {
      setError(extractErrorMessage(err, 'Could not join the store.'))
      setBusy(false)
    }
  }

  if (problem) {
    return (
      <AuthCard place="team" title="That did not work">
        <p role="status" className="text-sm text-[var(--text-secondary)]">{problem}</p>
        <Link href="/" className="btn-primary w-full">Go to the start page</Link>
      </AuthCard>
    )
  }
  if (!invite) return <AuthCard place="team" title="Opening your invitation…"><></></AuthCard>

  return (
    <AuthCard place="team" title={`Join ${invite.merchant_name}`}>
      <p className="text-sm text-[var(--text-secondary)]">
        You are invited as “{TEAM_ROLES[invite.role].label}”. {TEAM_ROLES[invite.role].description}
      </p>
      {user && !isDemoMode ? (
        <>
          <p className="text-sm text-[var(--text-muted)]">You are signed in as {user.email}.</p>
          <button onClick={join} disabled={busy} className="btn-primary w-full">{busy ? 'Joining…' : 'Join the store'}</button>
        </>
      ) : (
        <div className="space-y-3">
          <Link href={`/auth?redirect=${HERE}`} className="btn-primary w-full">Sign in to join</Link>
          <Link href={`/auth?mode=signup&redirect=${HERE}`} className="btn-ghost w-full justify-center">Create an account</Link>
        </div>
      )}
    </AuthCard>
  )
}
