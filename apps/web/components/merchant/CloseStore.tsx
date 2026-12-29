'use client'

import { useCallback, useEffect, useState } from 'react'
import HoldButton from '@/components/motion/HoldButton'
import Link from 'next/link'
import toast from 'react-hot-toast'
import Dialog from '@/components/ui/Dialog'
import { ErrorState, LoadingState } from '@/components/ui/StateViews'
import { extractErrorMessage, merchantsApi, type Merchant } from '@/lib/api'

interface Props {
  store: Merchant
  onClosed: () => void
}

/** For the owner: ends the store. Pausing is the way to stop for a while. */
export default function CloseStore({ store, onClosed }: Props) {
  const [open, setOpen] = useState(false)
  return (
    <section className="neo-card p-6 flex items-center gap-4 flex-wrap">
      <div className="flex-1 min-w-[220px]">
        <h2 className="font-semibold text-[var(--text-primary)]">Close this store for good</h2>
        <p className="text-sm text-[var(--text-secondary)] mt-1">To stop selling for a while, pause it instead.</p>
      </div>
      <button type="button" onClick={() => setOpen(true)} className="btn-ghost text-[var(--danger)]!">Close store</button>
      {open && <CloseDialog store={store} onClose={() => setOpen(false)} onClosed={onClosed} />}
    </section>
  )
}

function CloseDialog({ store, onClose, onClosed }: Props & { onClose: () => void }) {
  const [problems, setProblems] = useState<string[] | null>(null)
  const [loadError, setLoadError] = useState('')
  const [password, setPassword] = useState('')
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)

  const load = useCallback(() => {
    merchantsApi.closingProblems(store.merchant_id).then(next => { setLoadError(''); setProblems(next) })
      .catch(err => setLoadError(extractErrorMessage(err, 'Could not check your store.')))
  }, [store.merchant_id])
  useEffect(load, [load])

  const confirm = async () => {
    setBusy(true)
    setError('')
    try {
      await merchantsApi.close(store.merchant_id, password)
      toast.success(`${store.name} is closed.`)
      onClosed()
    } catch (err) {
      setError(extractErrorMessage(err, 'Could not close the store.'))
      setBusy(false)
    }
  }

  if (loadError) return <Dialog title={`Close ${store.name}?`} onClose={onClose}><ErrorState message={loadError} onRetry={load} /></Dialog>
  if (!problems) return <Dialog title={`Close ${store.name}?`} onClose={onClose}><LoadingState message="" rows={2} /></Dialog>
  if (problems.length > 0) {
    return (
      <Dialog title={`You cannot close ${store.name} yet`} onClose={onClose}>
        <ul className="space-y-2 text-sm text-[var(--text-secondary)] list-disc pl-5 mb-5">
          {problems.map(problem => <li key={problem}>{problem}</li>)}
        </ul>
        <p className="text-sm text-[var(--text-secondary)] mb-5">Pause the store now, so that no new orders arrive.</p>
        <button type="button" onClick={onClose} className="btn-primary w-full">OK</button>
      </Dialog>
    )
  }
  return (
    <Dialog key="confirm" title={`Close ${store.name}?`} onClose={onClose}>
      <form onSubmit={event => event.preventDefault()} className="space-y-4">
        <p className="text-sm text-[var(--text-secondary)]">
          This cannot be undone. Your products, pictures and bank account are removed, and you and your team lose access,
          also to past orders. Buyers keep their receipts.
        </p>
        <p className="text-sm text-[var(--text-secondary)]">
          The tax office may still ask for your invoices, so{' '}
          <Link href={`/merchant/tax?id=${encodeURIComponent(store.merchant_id)}`} className="text-[var(--accent)] font-medium">download them</Link> first.
        </p>
        <label className="block text-sm text-[var(--text-secondary)]">
          Your password
          <input type="password" value={password} onChange={e => setPassword(e.target.value)} required maxLength={128} autoComplete="current-password" className="neo-input text-sm mt-1.5" />
        </label>
        {error && <p role="alert" className="text-sm text-[var(--danger)]">{error}</p>}
        <div className="flex gap-3">
          <button type="button" onClick={onClose} className="btn-ghost flex-1 justify-center">Keep it</button>
          <HoldButton onConfirm={confirm} disabled={busy} className="flex-1">{busy ? 'Closing…' : 'Hold to close for good'}</HoldButton>
        </div>
      </form>
    </Dialog>
  )
}
