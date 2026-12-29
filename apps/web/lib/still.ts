import { useSyncExternalStore } from 'react'

const query = '(prefers-reduced-motion: reduce)'
const listen = (changed: () => void) => {
  const media = window.matchMedia(query)
  media.addEventListener('change', changed)
  return () => media.removeEventListener('change', changed)
}

/**
 * Whether the visitor asked for less motion. Unlike the hook of framer-motion, it first answers like the
 * server ("no") and then draws again, so nothing from the server's page stays behind.
 */
export const useStill = () => useSyncExternalStore(listen, () => window.matchMedia(query).matches, () => false)
