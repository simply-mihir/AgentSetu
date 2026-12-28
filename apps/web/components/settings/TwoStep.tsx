'use client'

import { useCallback, useEffect, useState, type FormEvent } from 'react'
import { QRCodeSVG } from 'qrcode.react'
import toast from 'react-hot-toast'
import { Copy } from 'lucide-react'
import Dialog from '@/components/ui/Dialog'
import { ErrorState, LoadingState } from '@/components/ui/StateViews'
import { extractErrorMessage, twoStepApi, type TwoStepStatus } from '@/lib/api'

type Action = 'on' | 'off' | 'codes'

/** A code from an authenticator app, asked at sign-in besides the password. */
export default function TwoStep() {
  const [status, setStatus] = useState<TwoStepStatus | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [action, setAction] = useState<Action | null>(null)

  const load = useCallback(() => {
    twoStepApi.status().then(next => { setError(null); setStatus(next) })
      .catch(err => setError(extractErrorMessage(err, 'Could not load two-step sign-in.')))
  }, [])
  useEffect(load, [load])
  const close = () => { setAction(null); load() }

  return (
    <section className="neo-card p-6 space-y-4">
      <h2 className="font-semibold text-[var(--text-primary)]">
        Two-step sign-in {status?.enabled && <span className="chip chip-success ml-1">On</span>}
      </h2>
      <p className="text-sm text-[var(--text-secondary)]">
        Signing in also asks for a code from an authenticator app on your phone, so a stolen password is not enough.
      </p>
      {error ? <ErrorState message={error} onRetry={() => { setError(null); load() }} />
        : !status ? <LoadingState message="" rows={1} />
        : status.enabled ? (
          <>
            <p className="text-sm text-[var(--text-muted)]">
              {status.recovery_codes_left} recovery {status.recovery_codes_left === 1 ? 'code' : 'codes'} left, for when you lose your phone.
            </p>
            <div className="flex flex-wrap gap-3">
              <button type="button" onClick={() => setAction('codes')} className="btn-ghost">New recovery codes</button>
              <button type="button" onClick={() => setAction('off')} className="btn-ghost text-[var(--danger)]!">Turn off</button>
            </div>
          </>
        ) : <button type="button" onClick={() => setAction('on')} className="btn-ghost">Turn on</button>}
      {action === 'on' && <TurnOn onClose={close} />}
      {action === 'off' && (
        <Confirm title="Turn off two-step sign-in?" label="Turn off" onClose={close}
          run={async (password, code) => {
            await twoStepApi.disable(password, code)
            toast.success('Two-step sign-in is off.')
            close()
          }}>
          Your password alone will be enough to sign in.
        </Confirm>
      )}
      {action === 'codes' && <NewCodes onClose={close} />}
    </section>
  )
}

function TurnOn({ onClose }: { onClose: () => void }) {
  const [setup, setSetup] = useState<{ secret: string; uri: string } | null>(null)
  const [codes, setCodes] = useState<string[] | null>(null)
  const { error, busy, submit } = useSubmit()

  if (codes) return <RecoveryCodes codes={codes} onClose={onClose} />
  if (!setup) {
    return (
      <Dialog title="Turn on two-step sign-in" onClose={onClose}>
        <form onSubmit={submit(async form => setSetup(await twoStepApi.start(String(form.get('password')))))} className="space-y-4">
          <p className="text-sm text-[var(--text-secondary)]">
            You need an authenticator app, such as Google Authenticator, Microsoft Authenticator or your password manager.
          </p>
          <PasswordField />
          {error && <p role="alert" className="text-sm text-[var(--danger)]">{error}</p>}
          <button type="submit" disabled={busy} className="btn-primary w-full">Continue</button>
        </form>
      </Dialog>
    )
  }
  return (
    <Dialog key="scan" title="Scan this with your app" onClose={onClose}>
      <form onSubmit={submit(async form => setCodes(await twoStepApi.confirm(String(form.get('code')))))} className="space-y-4">
        <div className="w-fit mx-auto p-3 rounded-2xl bg-white"><QRCodeSVG value={setup.uri} size={176} title="QR code for your authenticator app" /></div>
        <p className="text-xs text-[var(--text-muted)]">
          On this phone? <a href={setup.uri} className="text-[var(--accent)] font-medium">Open your app</a>, or enter this key in it:
        </p>
        <input readOnly aria-label="Setup key" value={setup.secret} onFocus={event => event.target.select()} className="neo-input text-sm font-mono" />
        <CodeField label="Code from your app" />
        {error && <p role="alert" className="text-sm text-[var(--danger)]">{error}</p>}
        <button type="submit" disabled={busy} className="btn-primary w-full">Turn on</button>
      </form>
    </Dialog>
  )
}

function NewCodes({ onClose }: { onClose: () => void }) {
  const [codes, setCodes] = useState<string[] | null>(null)
  if (codes) return <RecoveryCodes codes={codes} onClose={onClose} />
  return (
    <Confirm title="Get new recovery codes" label="Get new codes" onClose={onClose}
      run={async (password, code) => setCodes(await twoStepApi.renewCodes(password, code))}>
      Your old recovery codes stop working.
    </Confirm>
  )
}

function RecoveryCodes({ codes, onClose }: { codes: string[]; onClose: () => void }) {
  const copy = async () => {
    try {
      await navigator.clipboard.writeText(codes.join('\n'))
      toast.success('Codes copied.')
    } catch {
      toast.error('Could not copy. Select the codes and copy them yourself.')
    }
  }
  return (
    <Dialog key="codes" title="Your recovery codes" onClose={onClose}>
      <div className="space-y-4">
        <p className="text-sm text-[var(--text-secondary)]">
          Two-step sign-in is on. If you lose your phone, each of these signs you in once.
          Keep them somewhere safe now, because you cannot see them again.
        </p>
        <ul aria-label="Recovery codes" className="grid sm:grid-cols-2 gap-2 font-mono text-sm text-[var(--text-primary)]">
          {codes.map(code => <li key={code}>{code}</li>)}
        </ul>
        <div className="flex gap-3">
          <button type="button" onClick={copy} className="btn-ghost flex-1 justify-center"><Copy size={15} /> Copy</button>
          <button type="button" onClick={onClose} className="btn-primary flex-1">I saved them</button>
        </div>
      </div>
    </Dialog>
  )
}

function Confirm({ title, label, run, onClose, children }: {
  title: string
  label: string
  run: (password: string, code: string) => Promise<void>
  onClose: () => void
  children: string
}) {
  const { error, busy, submit } = useSubmit()
  return (
    <Dialog title={title} onClose={onClose}>
      <form onSubmit={submit(form => run(String(form.get('password')), String(form.get('code'))))} className="space-y-4">
        <p className="text-sm text-[var(--text-secondary)]">{children}</p>
        <PasswordField />
        <CodeField label="Code from your app, or a recovery code" />
        {error && <p role="alert" className="text-sm text-[var(--danger)]">{error}</p>}
        <button type="submit" disabled={busy} className="btn-primary w-full">{label}</button>
      </form>
    </Dialog>
  )
}

function PasswordField() {
  return (
    <label className="block text-sm text-[var(--text-secondary)]">
      Your password
      <input name="password" type="password" required maxLength={128} autoComplete="current-password" className="neo-input text-sm mt-1.5" />
    </label>
  )
}

function CodeField({ label }: { label: string }) {
  return (
    <label className="block text-sm text-[var(--text-secondary)]">
      {label}
      <input name="code" required maxLength={40} autoComplete="one-time-code" autoCapitalize="none" spellCheck={false} className="neo-input text-sm mt-1.5" />
    </label>
  )
}

function useSubmit() {
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  const submit = (run: (form: FormData) => Promise<void>) => async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault()
    const form = new FormData(event.currentTarget)
    setBusy(true)
    setError('')
    try {
      await run(form)
    } catch (err) {
      setError(extractErrorMessage(err, 'That did not work.'))
    } finally {
      setBusy(false)
    }
  }
  return { error, busy, submit }
}
