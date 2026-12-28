/**
 * Free hosts stop a server that nobody uses and need about a minute to start it again.
 * Requests wait here until it answers, instead of failing.
 */
export const API_URL = process.env.NEXT_PUBLIC_API_URL || 'http://localhost:8000'

const MAY_SLEEP = process.env.NEXT_PUBLIC_API_SLEEPS === '1' || !/^https?:\/\/(localhost|127\.0\.0\.1)(:|\/|$)/.test(API_URL)
const AWAKE_FOR = 10 * 60_000 // hosts wait 15 minutes or longer
const GIVE_UP_AFTER = 3 * 60_000
const SHOW_AFTER = 2_500

let lastAnswer = 0
let pending: Promise<void> | null = null
let waking = false
const listeners = new Set<() => void>()

function setWaking(value: boolean) {
  if (waking === value) return
  waking = value
  listeners.forEach(listener => listener())
}
export const isWaking = () => waking
export const onWaking = (listener: () => void) => {
  listeners.add(listener)
  return () => { listeners.delete(listener) }
}

export const apiAnswered = () => { lastAnswer = Date.now() }

async function wait() {
  const started = Date.now()
  const notice = setTimeout(() => setWaking(true), SHOW_AFTER)
  try {
    while (navigator.onLine && Date.now() - started < GIVE_UP_AFTER) {
      try {
        // While it starts, the host may hold the request or answer with a page of its own.
        const response = await fetch(`${API_URL}/health`, { cache: 'no-store', signal: AbortSignal.timeout(30_000) })
        if (response.ok) return apiAnswered()
      } catch {}
      await new Promise(resolve => setTimeout(resolve, 1500))
    }
  } finally {
    clearTimeout(notice)
    setWaking(false)
  }
}

/** Resolves once the server answers. After three minutes it resolves too, and the request shows its own error. */
export async function apiAwake(): Promise<void> {
  if (!MAY_SLEEP || Date.now() - lastAnswer < AWAKE_FOR) return
  pending ??= wait().finally(() => { pending = null })
  return pending
}
