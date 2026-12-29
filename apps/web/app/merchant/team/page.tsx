'use client'

import { useCallback, useEffect, useState } from 'react'
import HoldButton from '@/components/motion/HoldButton'
import { useRouter } from 'next/navigation'
import { format } from 'date-fns'
import toast from 'react-hot-toast'
import { Copy, Link2, UserPlus } from 'lucide-react'
import StorePage from '@/components/merchant/StorePage'
import Dialog from '@/components/ui/Dialog'
import { ErrorState, LoadingState } from '@/components/ui/StateViews'
import { extractErrorMessage, teamApi, type Merchant, type Team, type TeamRole } from '@/lib/api'
import { TEAM_ROLES } from '@/lib/team'

export default function TeamPage() {
  return (
    <StorePage place="team" title="Team" subtitle="People who work for your store" back="/merchant">
      {store => <TeamList store={store} />}
    </StorePage>
  )
}

function TeamList({ store }: { store: Merchant }) {
  const router = useRouter()
  const [team, setTeam] = useState<Team | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [inviting, setInviting] = useState(false)
  const [removing, setRemoving] = useState<Team['members'][number] | null>(null)
  const [promoting, setPromoting] = useState<Team['members'][number] | null>(null)
  const [busy, setBusy] = useState(false)

  const load = useCallback(() => {
    teamApi.get(store.merchant_id).then(next => { setError(null); setTeam(next) })
      .catch(err => setError(extractErrorMessage(err, 'Could not load the team.')))
  }, [store.merchant_id])
  useEffect(load, [load])

  const run = async (action: () => Promise<unknown>, done: string) => {
    setBusy(true)
    try {
      await action()
      toast.success(done)
      return true
    } catch (err) {
      toast.error(extractErrorMessage(err, 'Could not save that.'))
      return false
    } finally {
      setBusy(false)
    }
  }

  if (error) return <ErrorState message={error} onRetry={() => { setError(null); load() }} />
  if (!team) return <LoadingState message="Loading the team…" />

  const remove = async () => {
    if (!removing) return
    const left = removing.is_you
    if (!await run(() => teamApi.remove(store.merchant_id, removing.user_id), left ? 'You left the store.' : 'Removed from the team.')) return
    setRemoving(null)
    if (left) router.push('/merchant')
    else load()
  }

  return (
    <>
      <ul className="neo-card sheet handoff">
        {team.members.map(member => (
          <li key={member.user_id} className="p-4 flex items-center gap-3 flex-wrap">
            <div className="flex-1 min-w-[200px]">
              <p className="text-sm font-medium text-[var(--text-primary)]">
                {member.display_name}{member.is_you && <span className="text-[var(--text-muted)] font-normal"> (you)</span>}
              </p>
              {member.email && <p className="text-xs text-[var(--text-muted)] break-all">{member.email}</p>}
            </div>
            {team.can_change && member.role !== 'OWNER' ? (
              <select
                value={member.role} disabled={busy} aria-label={`Role of ${member.display_name}`} className="neo-input text-sm w-auto!"
                onChange={async event => {
                  const role = event.target.value as TeamRole
                  await run(() => teamApi.changeRole(store.merchant_id, member.user_id, role), 'Role changed.')
                  load()
                }}
              >
                {(['ADMIN', 'OPERATOR'] as const).map(role => <option key={role} value={role}>{TEAM_ROLES[role].label}</option>)}
              </select>
            ) : <span className="chip chip-neutral">{TEAM_ROLES[member.role].label}</span>}
            {member.role !== 'OWNER' && team.can_change && (
              <button onClick={() => setPromoting(member)} disabled={busy} className="btn-ghost text-sm py-2 px-4">Make owner</button>
            )}
            {member.role !== 'OWNER' && (team.can_change || member.is_you) && (
              <button onClick={() => setRemoving(member)} disabled={busy} className="btn-ghost text-sm py-2 px-4">
                {member.is_you ? 'Leave store' : 'Remove'}
              </button>
            )}
          </li>
        ))}
      </ul>

      {team.invites.length > 0 && (
        <section className="space-y-2">
          <h2 className="text-sm font-semibold text-[var(--text-primary)]">Unused invitation links</h2>
          <ul className="neo-card divide-y divide-[var(--border)]">
            {team.invites.map(invite => (
              <li key={invite.id} className="p-4 flex items-center gap-3 flex-wrap text-sm">
                <Link2 size={15} className="text-[var(--text-muted)]" />
                <span className="flex-1 min-w-[180px] text-[var(--text-secondary)]">
                  {TEAM_ROLES[invite.role].label}, works until {format(new Date(invite.expires_at), 'd MMM, HH:mm')}
                </span>
                <button
                  onClick={async () => { await run(() => teamApi.cancelInvite(store.merchant_id, invite.id), 'Link cancelled.'); load() }}
                  disabled={busy} className="btn-ghost text-sm py-2 px-4"
                >
                  Cancel link
                </button>
              </li>
            ))}
          </ul>
        </section>
      )}

      {team.can_change
        ? <button onClick={() => setInviting(true)} className="btn-primary"><UserPlus size={15} /> Invite someone</button>
        : <p className="text-sm text-[var(--text-muted)]">Only the store owner can change the team.</p>}

      {inviting && <InviteDialog store={store} onClose={() => { setInviting(false); load() }} />}
      {promoting && (
        <Dialog title={`Make ${promoting.display_name} the owner?`} onClose={() => setPromoting(null)}>
          <p className="text-sm text-[var(--text-secondary)] mb-4">
            They will control {store.name} and its team. You stay as a manager, and only they can change that.
          </p>
          <button
            onClick={async () => {
              if (await run(() => teamApi.makeOwner(store.merchant_id, promoting.user_id), 'The store has a new owner.')) setPromoting(null)
              load()
            }}
            disabled={busy} className="btn-primary w-full"
          >
            Make owner
          </button>
        </Dialog>
      )}
      {removing && (
        <Dialog title={removing.is_you ? 'Leave this store?' : `Remove ${removing.display_name}?`} onClose={() => setRemoving(null)}>
          <p className="text-sm text-[var(--text-secondary)] mb-4">
            {removing.is_you ? 'You lose' : 'They lose'} access to {store.name} at once. Only a new invitation gives it back.
          </p>
          <HoldButton onConfirm={remove} disabled={busy} className="w-full">{removing.is_you ? 'Hold to leave store' : 'Hold to remove'}</HoldButton>
        </Dialog>
      )}
    </>
  )
}

function InviteDialog({ store, onClose }: { store: Merchant; onClose: () => void }) {
  const [role, setRole] = useState<TeamRole>('OPERATOR')
  const [url, setUrl] = useState('')
  const [busy, setBusy] = useState(false)

  const create = async (event: React.FormEvent) => {
    event.preventDefault()
    setBusy(true)
    try {
      setUrl((await teamApi.invite(store.merchant_id, role)).url)
    } catch (err) {
      toast.error(extractErrorMessage(err, 'Could not create a link.'))
    } finally {
      setBusy(false)
    }
  }

  const copy = async () => {
    try {
      await navigator.clipboard.writeText(url)
      toast.success('Link copied.')
    } catch {
      toast.error('Could not copy. Select the link and copy it yourself.')
    }
  }

  return (
    <Dialog title="Invite someone" onClose={onClose}>
      {url ? (
        <div className="space-y-4">
          <label className="block text-sm text-[var(--text-secondary)]">
            Send this link to one person
            <input readOnly value={url} onFocus={event => event.target.select()} className="neo-input text-sm mt-1.5 font-mono" />
          </label>
          <p className="text-xs text-[var(--text-muted)]">
            It works once, for 7 days. Whoever opens it can join, so send it privately. You cannot see it again after closing this.
          </p>
          <button onClick={copy} className="btn-primary w-full"><Copy size={15} /> Copy link</button>
        </div>
      ) : (
        <form onSubmit={create} className="space-y-4">
          <fieldset className="space-y-2">
            <legend className="text-sm text-[var(--text-secondary)] mb-1.5">What may they do?</legend>
            {(['OPERATOR', 'ADMIN'] as const).map(option => (
              <label key={option} className="flex items-start gap-3 text-sm text-[var(--text-primary)]">
                <input type="radio" name="role" checked={role === option} onChange={() => setRole(option)} className="mt-1 accent-[var(--accent)]" />
                <span>{TEAM_ROLES[option].label}<span className="block text-xs text-[var(--text-muted)]">{TEAM_ROLES[option].description}</span></span>
              </label>
            ))}
          </fieldset>
          <button type="submit" disabled={busy} className="btn-primary w-full">{busy ? 'Creating…' : 'Create link'}</button>
        </form>
      )}
    </Dialog>
  )
}
