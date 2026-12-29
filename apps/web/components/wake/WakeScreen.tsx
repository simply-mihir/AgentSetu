'use client'

import { useEffect, useRef, useState } from 'react'
import dynamic from 'next/dynamic'
import { Loader2, RotateCw } from 'lucide-react'
import Object3D from '@/components/ui/Object3D'
import { apiAwake, tryAgain, useWake, type Wake } from '@/lib/wake'
import { hasWebGL } from '@/lib/webgl'
import { useStill } from '@/lib/still'
import { Quiet } from '@/components/world/Quiet'

const load = () => import('./WakeScene')
const WakeScene = dynamic(load, { ssr: false })

/** The agent crosses the finished bridge before the page appears. */
const CROSSING = 1900

/**
 * Starts a sleeping server as soon as someone opens the app. While nobody needs it, a note says so.
 * When something waits for it, this screen covers the page until the server answers.
 */
export default function WakeScreen() {
  const wake = useWake()
  const still = useStill()
  const [open, setOpen] = useState(false)
  const needed = wake.wanted && (wake.phase === 'waking' || wake.phase === 'failed')
  if (needed && !open) setOpen(true)

  useEffect(() => { void apiAwake(false) }, [])
  useEffect(() => { if (wake.phase === 'waking') load().catch(() => {}) }, [wake.phase])
  useEffect(() => {
    if (!open || needed) return
    const timer = setTimeout(() => setOpen(false), still || wake.phase === 'quiet' ? 0 : CROSSING)
    return () => clearTimeout(timer)
  }, [open, needed, still, wake.phase])

  return (
    <>
      <div role="status" className="print:hidden fixed inset-x-0 bottom-4 z-[70] flex justify-center px-4 pointer-events-none">
        {wake.phase === 'waking' && !open && (
          <p className="flex items-center gap-2 rounded-full border border-[var(--border)] bg-[var(--surface)] px-4 py-2 text-sm text-[var(--text-primary)] shadow-lg">
            <Loader2 size={16} className="animate-spin shrink-0" aria-hidden />
            The demo server is starting. This takes about a minute.
          </p>
        )}
      </div>
      {open && <Screen wake={wake} still={still} />}
    </>
  )
}

function Screen({ wake, still }: { wake: Wake; still: boolean }) {
  const dialog = useRef<HTMLDialogElement>(null)
  const [ready, setReady] = useState(false)
  const [graphics] = useState(hasWebGL)
  const failed = wake.phase === 'failed'
  const done = !failed && wake.phase !== 'waking'
  useEffect(() => {
    const element = dialog.current!
    element.showModal() // in front of everything, also of other dialogs, and the page behind it cannot be used
    return () => element.close()
  }, [])

  const picture = <Object3D name="agent" size={220} float={!failed} className="absolute bottom-[14%] left-1/2 -translate-x-1/2" />
  return (
    <dialog
      ref={dialog} aria-labelledby="wake-title" onCancel={event => event.preventDefault()}
      className={`wake-screen print:hidden ${done ? 'wake-done' : ''}`}
    >
      <div className="absolute inset-0" aria-hidden="true">
        {!graphics ? picture : (
          <div className={`absolute inset-0 transition-opacity duration-700 ${ready ? 'opacity-100' : 'opacity-0'}`}>
            <Quiet instead={picture}><WakeScene since={wake.since} phase={wake.phase} still={still} onReady={() => setReady(true)} /></Quiet>
          </div>
        )}
      </div>
      <div className="relative pointer-events-none mx-auto w-full max-w-[1400px] px-5 sm:px-10 pt-16 sm:pt-20">
        <div role="status">
          <h2 id="wake-title" className="font-display text-4xl sm:text-6xl font-bold tracking-[-0.02em] leading-none text-[var(--text-primary)]">
            {failed ? 'The server is not answering' : done ? 'The server is ready' : 'Starting the server'}
          </h2>
          <p className="mt-4 max-w-[46ch] text-base sm:text-lg leading-relaxed text-[#2F3F39]">
            {failed ? 'We waited three minutes. It may be down for now, so try again or come back later.'
              : done ? 'Opening your page.'
                : 'It sleeps when nobody visits. Starting takes about a minute, then your page opens by itself.'}
          </p>
        </div>
        {failed ? (
          <div className="pointer-events-auto mt-6 flex flex-wrap items-center gap-3">
            <button type="button" onClick={tryAgain} className="btn-primary"><RotateCw size={16} /> Try again</button>
            {/* A full page load, because requests still wait on this one. */}
            {/* eslint-disable-next-line @next/next/no-html-link-for-pages */}
            <a href="/" className="btn-ghost">Home page</a>
          </div>
        ) : !done && <Elapsed since={wake.since} />}
      </div>
    </dialog>
  )
}

function Elapsed({ since }: { since: number }) {
  const [now, setNow] = useState(Date.now)
  useEffect(() => {
    const timer = setInterval(() => setNow(Date.now()), 1000)
    return () => clearInterval(timer)
  }, [])
  const seconds = Math.max(0, Math.round((now - since) / 1000))
  return (
    <p className="mt-5 text-base text-[#2F3F39]">
      <span role="timer" className="font-semibold tabular-nums text-[var(--accent-hover)]">{seconds} seconds</span>
      {seconds > 75 ? ' so far. It takes longer than usual today.' : ' so far'}
    </p>
  )
}
