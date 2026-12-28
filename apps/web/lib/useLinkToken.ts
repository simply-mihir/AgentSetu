'use client'

import { useSyncExternalStore } from 'react'

const subscribe = (onChange: () => void) => {
  window.addEventListener('hashchange', onChange)
  return () => window.removeEventListener('hashchange', onChange)
}
const read = () => new URLSearchParams(window.location.hash.slice(1)).get('token') || ''

/** The token of an emailed link. It follows "#", so it never reaches a server log. Null until the page has loaded. */
export const useLinkToken = () => useSyncExternalStore<string | null>(subscribe, read, () => null)
