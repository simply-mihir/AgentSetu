/** The signed-in session, kept in localStorage so a payment page in a new tab shares it. */

export interface AuthUser {
  user_id: string
  email: string
  display_name: string
  role: string
}

export interface Session {
  token: string
  refreshToken: string
  user: AuthUser
  /** True for a throwaway account created by "Try demo". */
  demo: boolean
}

const TOKEN_KEY = 'agentsetu_token'
const REFRESH_KEY = 'agentsetu_refresh'
const USER_KEY = 'agentsetu_user'
const DEMO_KEY = 'agentsetu_demo_active'
export const SESSION_KEYS = [TOKEN_KEY, REFRESH_KEY, USER_KEY, DEMO_KEY]

export function loadSession(): Session | null {
  if (typeof window === 'undefined') return null
  try {
    const token = localStorage.getItem(TOKEN_KEY)
    const user = JSON.parse(localStorage.getItem(USER_KEY) || 'null')
    if (!token || !user) return null
    return {
      token,
      user,
      refreshToken: localStorage.getItem(REFRESH_KEY) || '',
      demo: localStorage.getItem(DEMO_KEY) === 'true',
    }
  } catch {
    return null
  }
}

export function saveSession(session: Session) {
  try {
    localStorage.setItem(USER_KEY, JSON.stringify(session.user))
    localStorage.setItem(REFRESH_KEY, session.refreshToken)
    localStorage.setItem(DEMO_KEY, String(session.demo))
    localStorage.setItem(TOKEN_KEY, session.token)
  } catch {}
}

export function clearSession() {
  try {
    SESSION_KEYS.forEach(key => localStorage.removeItem(key))
  } catch {}
}

/** Where each role starts after signing in. */
export function homeFor(role: string | undefined): string {
  return role?.startsWith('MERCHANT') ? '/merchant' : '/buyer'
}

/** Accept only paths on this site, so a crafted sign-in link cannot send people elsewhere. */
export function safeRedirect(path: string | null): string | null {
  if (!path?.startsWith('/')) return null
  try {
    const url = new URL(path, window.location.origin)
    if (url.origin !== window.location.origin || url.pathname === '/auth') return null
    return url.pathname + url.search
  } catch {
    return null
  }
}
