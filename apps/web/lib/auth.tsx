'use client'

import { createContext, useCallback, useContext, useEffect, useRef, useState, useSyncExternalStore, type ReactNode } from 'react'
import { usePathname, useRouter } from 'next/navigation'
import { authApi, setSessionExpiredHandler, teamApi, type InvitePreview, type TokenResponse } from './api'
import { SESSION_KEYS, clearSession, loadSession, saveSession, type AuthUser, type Session } from './session'

interface AuthContextType {
  user: AuthUser | null
  loading: boolean
  isAuthenticated: boolean
  /** True while signed in with a throwaway demo account. */
  isDemoMode: boolean
  /** Whether this device can still start a demo. */
  demoAvailable: boolean
  /** `code` is for accounts with two-step sign-in. The server asks for it with TWO_STEP_REQUIRED. */
  login: (email: string, password: string, code?: string) => Promise<void>
  signup: (email: string, password: string, role: string, displayName?: string) => Promise<void>
  /** Creates a demo account and signs in. Throws if the server refuses. */
  startDemo: () => Promise<void>
  logout: () => Promise<void>
  updateName: (displayName: string) => Promise<void>
  /** Accepts an invitation. A buyer's account becomes a merchant account. */
  joinStore: (token: string) => Promise<InvitePreview>
  changePassword: (current: string, next: string) => Promise<void>
  /** Deletes the account for good and signs out. */
  deleteAccount: (password: string) => Promise<void>
  /** Sets a new password with an emailed link. Every device is signed out, this one too. */
  resetPassword: (token: string, next: string) => Promise<void>
}

const AuthContext = createContext<AuthContextType | null>(null)

export function useAuth(): AuthContextType {
  const context = useContext(AuthContext)
  if (!context) throw new Error('useAuth must be used inside AuthProvider')
  return context
}

const DEMO_USED_KEY = 'agentsetu_demo_used'
const PUBLIC_ROUTES = ['/', '/auth', '/auth/forgot', '/auth/reset', '/auth/verify', '/auth/join']

function demoUnused(): boolean {
  try { return typeof window === 'undefined' || !localStorage.getItem(DEMO_USED_KEY) } catch { return true }
}

const subscribeNever = () => () => {}

export function AuthProvider({ children }: { children: ReactNode }) {
  // The server cannot see localStorage, so the first render must look signed out in the browser too.
  const loading = useSyncExternalStore(subscribeNever, () => false, () => true)
  const [storedSession, setSession] = useState(loadSession)
  const [storedDemoAvailable, setDemoAvailable] = useState(demoUnused)
  const session = loading ? null : storedSession
  const demoAvailable = loading || storedDemoAvailable
  const router = useRouter()
  const pathname = usePathname()
  const leaving = useRef(false) // already navigating away, so don't also redirect to sign-in

  useEffect(() => {
    // Follow sign-ins and sign-outs that happen in other tabs.
    const sync = (event: StorageEvent) => {
      if (event.key === null || SESSION_KEYS.includes(event.key)) setSession(loadSession())
    }
    window.addEventListener('storage', sync)
    return () => window.removeEventListener('storage', sync)
  }, [])

  useEffect(() => {
    setSessionExpiredHandler(() => {
      leaving.current = true
      setSession(null)
      const here = window.location.pathname + window.location.search
      router.push(`/auth?expired=1&redirect=${encodeURIComponent(here)}`)
    })
  }, [router])

  useEffect(() => {
    if (PUBLIC_ROUTES.includes(pathname)) leaving.current = false
    else if (!loading && !session && !leaving.current) {
      router.replace(`/auth?redirect=${encodeURIComponent(pathname + window.location.search)}`)
    }
  }, [loading, session, pathname, router])

  const start = useCallback((data: TokenResponse, email: string, demo = false) => {
    const next: Session = {
      token: data.access_token,
      refreshToken: data.refresh_token,
      user: { user_id: data.user_id, email, role: data.role, display_name: data.display_name },
      demo,
    }
    saveSession(next)
    setSession(next)
  }, [])

  const login = useCallback(async (email: string, password: string, code?: string) => {
    start(await authApi.login(email, password, code), email)
  }, [start])

  const signup = useCallback(async (email: string, password: string, role: string, displayName?: string) => {
    start(await authApi.signup({
      email, password, role, display_name: displayName?.trim() || email.split('@')[0],
    }), email)
  }, [start])

  const startDemo = useCallback(async () => {
    if (loadSession()) return
    start(await authApi.demo(), '', true)
    try { localStorage.setItem(DEMO_USED_KEY, new Date().toISOString()) } catch {}
    setDemoAvailable(false)
  }, [start])

  const signOutHere = useCallback(() => {
    clearSession()
    leaving.current = true
    setSession(null)
    router.push('/')
  }, [router])

  const logout = useCallback(async () => {
    // Revoke on the server first; sign out here even if that fails.
    try { await authApi.logout() } catch {}
    signOutHere()
  }, [signOutHere])

  const deleteAccount = useCallback(async (password: string) => {
    await authApi.deleteAccount(password)
    signOutHere()
  }, [signOutHere])

  const updateUser = useCallback((changes: Partial<AuthUser>) => {
    const current = loadSession()
    if (!current) return
    const next = { ...current, user: { ...current.user, ...changes } }
    saveSession(next)
    setSession(next)
  }, [])

  const updateName = useCallback(async (displayName: string) => {
    const { display_name } = await authApi.updateProfile(displayName)
    updateUser({ display_name })
  }, [updateUser])

  const joinStore = useCallback(async (token: string) => {
    const joined = await teamApi.join(token)
    updateUser({ role: joined.account_role })
    return joined
  }, [updateUser])

  const changePassword = useCallback(async (current: string, next: string) => {
    start(await authApi.changePassword(current, next), loadSession()?.user.email || '')
  }, [start])

  const resetPassword = useCallback(async (token: string, next: string) => {
    await authApi.resetPassword(token, next)
    clearSession()
    setSession(null)
  }, [])

  return (
    <AuthContext.Provider value={{
      user: session?.user ?? null,
      loading,
      isAuthenticated: !!session,
      isDemoMode: !!session?.demo,
      demoAvailable,
      login, signup, startDemo, logout, updateName, joinStore, changePassword, deleteAccount, resetPassword,
    }}>
      {children}
    </AuthContext.Provider>
  )
}
