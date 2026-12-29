import { useLayoutEffect, useSyncExternalStore } from 'react'
import type { ObjectName } from '@/components/ui/Object3D'

/**
 * All pages of the app stand along one bridge. This is the order of their piers, so that the camera
 * travels to the right for a page further on. The picture is shown where there are no 3D graphics.
 */
export const PLACES = {
  'sign-in': 'gate', shop: 'agent', saved: 'heart', basket: 'basket', payment: 'gate', receipt: 'chain', orders: 'parcel',
  settings: 'gate', audit: 'chain', store: 'store', products: 'shelf', import: 'shelf', sales: 'parcel', policy: 'gate',
  pricing: 'coins', tax: 'coins', payouts: 'coins', reviews: 'star', team: 'store',
} satisfies Record<string, ObjectName>
export type Place = keyof typeof PLACES
export const ORDER = Object.keys(PLACES) as Place[]

/** Where the pier is in the window. */
export type Layout = 'narrow' | 'medium' | 'wide' | 'sign-in' | 'card' | 'shop' | 'chat'
/** What the page is doing, for the scenes that show it. */
export type Mood = 'calm' | 'busy' | 'waiting'
export interface Scene { place: Place; layout: Layout; mood: Mood }

let scene: Scene | null = null
const listeners = new Set<() => void>()
const show = (next: Scene | null) => { scene = next; listeners.forEach(changed => changed()) }
const listen = (changed: () => void) => { listeners.add(changed); return () => { listeners.delete(changed) } }

export const useScene = () => useSyncExternalStore(listen, () => scene, () => null)

let cheers = 0
/** Lets the pier of this page hop and throw coins. Success messages do so as well. */
export const celebrate = () => { cheers = Date.now(); listeners.forEach(changed => changed()) }
export const useCheers = () => useSyncExternalStore(listen, () => cheers, () => 0)

/** Moves the world behind the pages to the pier of this page. Other effects would wait until the page transition is over. */
export function useWorld(place: Place, layout: Layout, mood: Mood = 'calm') {
  useLayoutEffect(() => { show({ place, layout, mood }) }, [place, layout, mood])
  useLayoutEffect(() => () => show(null), [])
}
