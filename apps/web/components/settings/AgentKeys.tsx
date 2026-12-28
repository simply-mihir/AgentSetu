'use client'

import { useCallback, useEffect, useState } from 'react'
import { format } from 'date-fns'
import toast from 'react-hot-toast'
import { Bot, Copy } from 'lucide-react'
import Dialog from '@/components/ui/Dialog'
import { ErrorState, LoadingState } from '@/components/ui/StateViews'
import { agentsApi, API_URL, extractErrorMessage, type AgentKey } from '@/lib/api'
import { inr } from '@/lib/orders'

/** Lets AI agents shop for the buyer, each with a key and limits of its own. */
export default function AgentKeys() {
  const [keys, setKeys] = useState<AgentKey[] | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [adding, setAdding] = useState(false)
  const [revoking, setRevoking] = useState<AgentKey | null>(null)
  const [busy, setBusy] = useState(false)

  const load = useCallback(() => {
    agentsApi.list().then(next => { setError(null); setKeys(next) })
      .catch(err => setError(extractErrorMessage(err, 'Could not load your agents.')))
  }, [])
  useEffect(load, [load])

  const revoke = async () => {
    if (!revoking) return
    setBusy(true)
    try {
      await agentsApi.revoke(revoking.key_id)
      toast.success(`${revoking.name} no longer has access.`)
      setRevoking(null)
    } catch (err) {
      toast.error(extractErrorMessage(err, 'Could not remove the agent.'))
    } finally {
      setBusy(false)
      load()
    }
  }

  return (
    <section className="neo-card p-6 space-y-4">
      <h2 className="font-semibold text-[var(--text-primary)]">AI agents</h2>
      <p className="text-sm text-[var(--text-secondary)]">
        Give an agent its own key to shop for you. It sees only the orders it started, and you still pay each one yourself.
      </p>
      {error ? <ErrorState message={error} onRetry={() => { setError(null); load() }} />
        : !keys ? <LoadingState message="" rows={1} />
        : keys.length > 0 && (
          <ul className="divide-y divide-[var(--border)]">
            {keys.map(key => (
              <li key={key.key_id} className="py-3 flex items-center gap-3 flex-wrap">
                <Bot size={16} className="text-[var(--text-muted)]" />
                <div className="flex-1 min-w-[200px]">
                  <p className="text-sm font-medium text-[var(--text-primary)] break-words">{key.name}</p>
                  <p className="text-xs text-[var(--text-muted)]">
                    Up to {inr(key.max_order_inr)} per order, {inr(key.daily_limit_inr)} a day{key.can_approve && ', can approve orders'}
                  </p>
                  <p className="text-xs text-[var(--text-muted)]">
                    Key ends in {key.last_four}, {key.last_used_at ? `last used ${format(new Date(key.last_used_at), 'd MMM, HH:mm')}` : 'not used yet'}
                  </p>
                </div>
                <button type="button" onClick={() => setRevoking(key)} aria-label={`Remove ${key.name}`} className="btn-ghost text-sm py-2 px-4">Remove</button>
              </li>
            ))}
          </ul>
        )}
      <button type="button" onClick={() => setAdding(true)} className="btn-ghost">Add an agent</button>
      {adding && <AddAgent onClose={() => { setAdding(false); load() }} />}
      {revoking && (
        <Dialog title={`Remove ${revoking.name}?`} onClose={() => setRevoking(null)}>
          <p className="text-sm text-[var(--text-secondary)] mb-4">Its key stops working at once. Orders it started stay in your list.</p>
          <button type="button" onClick={revoke} disabled={busy} className="btn-primary w-full">Remove agent</button>
        </Dialog>
      )}
    </section>
  )
}

function AddAgent({ onClose }: { onClose: () => void }) {
  const [created, setCreated] = useState('')
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)

  const create = async (event: React.FormEvent<HTMLFormElement>) => {
    event.preventDefault()
    const form = new FormData(event.currentTarget)
    setBusy(true)
    setError('')
    try {
      const key = await agentsApi.create({
        name: String(form.get('name')),
        max_order_inr: Number(form.get('max_order_inr')),
        daily_limit_inr: Number(form.get('daily_limit_inr')),
        can_approve: form.get('can_approve') === 'on',
        password: String(form.get('password')),
      })
      setCreated(key.key)
    } catch (err) {
      setError(extractErrorMessage(err, 'Could not create a key.'))
    } finally {
      setBusy(false)
    }
  }

  const copy = async () => {
    try {
      await navigator.clipboard.writeText(created)
      toast.success('Key copied.')
    } catch {
      toast.error('Could not copy. Select the key and copy it yourself.')
    }
  }

  if (created) {
    return (
      <Dialog title="Your agent's key" onClose={onClose}>
        <div className="space-y-4">
          <label className="block text-sm text-[var(--text-secondary)]">
            Agent key
            <input readOnly value={created} onFocus={event => event.target.select()} className="neo-input text-sm mt-1.5 font-mono" />
          </label>
          <label className="block text-sm text-[var(--text-secondary)]">
            Server address (MCP)
            <input readOnly value={`${API_URL}/v1/mcp`} onFocus={event => event.target.select()} className="neo-input text-sm mt-1.5 font-mono" />
          </label>
          <p className="text-xs text-[var(--text-muted)]">
            Enter both in your agent, with the key as its bearer token. Copy the key now, because you cannot see it again after closing this.
          </p>
          <button type="button" onClick={copy} className="btn-primary w-full"><Copy size={15} /> Copy key</button>
        </div>
      </Dialog>
    )
  }

  return (
    <Dialog title="Add an agent" onClose={onClose}>
      <form onSubmit={create} className="space-y-4">
        <label className="block text-sm text-[var(--text-secondary)]">
          Name
          <input name="name" required maxLength={60} placeholder="Grocery helper" className="neo-input text-sm mt-1.5" />
        </label>
        <div className="grid grid-cols-2 gap-3">
          <label className="block text-sm text-[var(--text-secondary)]">
            Most per order (₹)
            <input name="max_order_inr" type="number" required min={1} max={10_000_000} defaultValue={500} className="neo-input text-sm mt-1.5" />
          </label>
          <label className="block text-sm text-[var(--text-secondary)]">
            Most per day (₹)
            <input name="daily_limit_inr" type="number" required min={1} max={10_000_000} defaultValue={1000} className="neo-input text-sm mt-1.5" />
          </label>
        </div>
        <p className="text-xs text-[var(--text-muted)]">Your own spending rules still apply. Whichever limit is lower counts.</p>
        <label className="flex items-start gap-3 text-sm text-[var(--text-primary)]">
          <input type="checkbox" name="can_approve" className="mt-1 accent-[var(--accent)]" />
          <span>
            Let it approve orders for me
            <span className="block text-xs text-[var(--text-muted)]">Otherwise you approve larger orders on your Orders page.</span>
          </span>
        </label>
        <label className="block text-sm text-[var(--text-secondary)]">
          Your password
          <input name="password" type="password" required maxLength={128} autoComplete="current-password" className="neo-input text-sm mt-1.5" />
        </label>
        {error && <p role="alert" className="text-sm text-[var(--danger)]">{error}</p>}
        <button type="submit" disabled={busy} className="btn-primary w-full">{busy ? 'Creating…' : 'Create key'}</button>
      </form>
    </Dialog>
  )
}
