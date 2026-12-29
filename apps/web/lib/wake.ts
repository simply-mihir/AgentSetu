import { useSyncExternalStore } from 'react'

/**
 * Free hosts stop a server that nobody uses and need about a minute to start it again.
 * Requests wait here until it answers, instead of failing.
 */
export const API_URL = process.env.NEXT_PUBLIC_API_URL || 'http://localhost:8000'

const MAY_SLEEP = process.env.NEXT_PUBLIC_API_SLEEPS === '1' || !/^https?:\/\/(localhost|127\.0\.0\.1)(:|\/|$)/.test(API_URL)
const AWAKE_FOR = 10 * 60_000 // hosts wait 15 minutes or longer
const GIVE_UP_AFTER = 3 * 60_000
const SHOW_AFTER = 2_500

export interface Wake {
  /** `quiet`: nothing to say. `ready`: it was asleep and has just answered. `failed`: it did not answer for three minutes. */
  phase: 'quiet' | 'waking' | 'failed' | 'ready'
  /** When the waiting began. */
  since: number
  /** Whether a request waits for the server, or it is only started early. */
  wanted: boolean
}

const QUIET: Wake = { phase: 'quiet', since: 0, wanted: false }
let wake = QUIET
const listeners = new Set<() => void>()
const show = (changes: Partial<Wake>) => { wake = { ...wake, ...changes }; listeners.forEach(changed => changed()) }
const listen = (changed: () => void) => { listeners.add(changed); return () => { listeners.delete(changed) } }
export const useWake = () => useSyncExternalStore(listen, () => wake, () => QUIET)

let lastAnswer = 0
export const apiAnswered = () => { lastAnswer = Date.now() }

/** True once the server answers. False after three minutes, or without an internet connection. */
async function answers(since: number): Promise<boolean> {
  while (navigator.onLine && Date.now() - since < GIVE_UP_AFTER) {
    try {
      // While it starts, the host may hold the request or answer with a page of its own.
      const response = await fetch(`${API_URL}/health`, { cache: 'no-store', signal: AbortSignal.timeout(30_000) })
      if (response.ok) return true
    } catch {}
    await new Promise(resolve => setTimeout(resolve, 1500))
  }
  return false
}

let again = () => {}
export const tryAgain = () => again()

async function wait() {
  let since = Date.now()
  const notice = setTimeout(() => show({ phase: 'waking', since }), SHOW_AFTER)
  while (!await answers(since)) {
    if (!navigator.onLine) { // the requests go on, and say that there is no connection
      clearTimeout(notice)
      return show(QUIET)
    }
    show({ phase: 'failed' })
    await new Promise<void>(resolve => { again = resolve })
    since = Date.now()
    show({ phase: 'waking', since })
  }
  clearTimeout(notice)
  apiAnswered()
  show({ phase: wake.phase === 'quiet' ? 'quiet' : 'ready', wanted: false })
}

let pending: Promise<void> | null = null

/** Resolves once the server answers. `wanted` is false when nobody waits for it yet. */
export async function apiAwake(wanted = true): Promise<void> {
  if (!MAY_SLEEP || Date.now() - lastAnswer < AWAKE_FOR) return
  pending ??= wait().finally(() => { pending = null })
  if (wanted && !wake.wanted) {
    if (wake.phase === 'failed') tryAgain() // someone needs it now, so it gets another three minutes
    show({ wanted: true })
  }
  return pending
}
