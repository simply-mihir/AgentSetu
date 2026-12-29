/**
 * The orders on the bridge. They are invented, and nothing is bought, but each one is
 * decided like rules 8 and 9 of services/api/policy/engine.py decide a real order.
 */
export const CEILING = 1500
export const EXAMPLE_LIMIT = 500

export type Verdict = 'pay' | 'wait' | 'refuse'
export function decide(price: number, limit: number): Verdict {
  if (price > CEILING) return 'refuse'
  return price > limit ? 'wait' : 'pay'
}
export const WORDS: Record<Verdict, string> = { pay: 'paid', wait: 'waits', refuse: 'refused' }

type Phase = 'off' | 'come' | 'check' | 'lift' | 'hover' | 'land' | 'go' | 'fall' | 'fade'
export interface Order { price: number; verdict: Verdict | null; phase: Phase; age: number; t: number; place: number; approved: boolean }

/** What the label of an order says. An order that waited is paid once a person approved it. */
export const outcome = ({ verdict, approved }: Order): Verdict | null => approved ? 'pay' : verdict

/** Positions on the deck, from 0 (agent) to 1 (store). The gate is at 0.5. */
export const CHECK = 0.4
const PRICES = [349, 120, 898, 449, 2199, 275, 1240, 99, 480, 1799, 620, 210]
const GAP = 0.1

export interface Listener {
  /** An order fell into the water, reached the store, or left the agent. */
  onEvent?: (kind: 'splash' | 'sold' | 'sent') => void
  /** The price that waits for a person, or null. */
  onWaiting?: (price: number | null) => void
}

export class Traffic {
  orders: Order[] = Array.from({ length: 9 }, () => ({ price: 0, verdict: null, phase: 'off', age: 0, t: 0, place: 0, approved: false }))
  private limit = EXAMPLE_LIMIT
  /** True while the visitor is asked to approve. Otherwise somebody approves after some seconds. */
  private manual = false
  private listeners = new Set<Listener>()
  private next = 0
  private pause = 0
  private announced: number | null = null

  set(options: { limit?: number; manual?: boolean }) {
    this.limit = options.limit ?? this.limit
    this.manual = options.manual ?? this.manual
  }

  listen(listener: Listener) {
    this.listeners.add(listener)
    return () => { this.listeners.delete(listener) }
  }

  private emit(kind: 'splash' | 'sold' | 'sent') { this.listeners.forEach(l => l.onEvent?.(kind)) }

  /** A moment with every kind of order, for a still picture. */
  pose() {
    const set = (i: number, price: number, phase: Phase, t: number, place = 0) =>
      Object.assign(this.orders[i], { price, phase, t, place, age: 1, verdict: phase === 'come' ? null : decide(price, this.limit) })
    set(0, 120, 'come', 0.1)
    set(1, 449, 'come', 0.26)
    set(2, 898, 'hover', CHECK)
    set(3, 349, 'go', 0.72)
    this.announce()
  }

  approve(order = this.waiting()) {
    if (order) Object.assign(order, { phase: 'land', age: 0, approved: true })
    this.announce()
  }

  private waiting() {
    return this.orders.filter(o => o.phase === 'lift' || o.phase === 'hover').sort((a, b) => b.age - a.age)[0]
  }

  private announce() {
    const price = this.waiting()?.price ?? null
    if (price === this.announced) return
    this.announced = price
    this.listeners.forEach(l => l.onWaiting?.(price))
  }

  step(dt: number) {
    this.pause -= dt
    const coming = this.orders.filter(o => o.phase === 'come' || o.phase === 'check')
    const free = this.orders.find(o => o.phase === 'off')
    if (free && this.pause <= 0 && coming.every(o => o.t > GAP)) {
      Object.assign(free, { price: PRICES[this.next++ % PRICES.length], verdict: null, phase: 'come', age: 0, t: 0, approved: false })
      this.pause = 1.5
      this.emit('sent')
    }

    for (const order of this.orders) {
      if (order.phase === 'off') continue
      order.age += dt
      const to = (phase: Phase) => { order.phase = phase; order.age = 0 }
      switch (order.phase) {
        case 'come': {
          const ahead = Math.min(CHECK, ...coming.filter(o => o !== order && o.t > order.t).map(o => o.t - GAP))
          order.t = Math.max(order.t, Math.min(order.t + dt * 0.125, ahead))
          if (order.t >= CHECK) to('check')
          break
        }
        case 'check':
          if (order.age < 0.45) break
          order.verdict ??= decide(order.price, this.limit)
          if (order.age < 0.8) break
          if (order.verdict === 'pay') to('go')
          else if (order.verdict === 'refuse') to('fall')
          else {
            // Two may wait. A third makes the oldest approval expire.
            const others = this.orders.filter(o => o.phase === 'lift' || o.phase === 'hover').sort((a, b) => b.age - a.age)
            if (others.length > 1) { others[0].phase = 'fade'; others[0].age = 0 }
            order.place = others.length === 0 ? 0 : 1 - others[others.length - 1].place
            to('lift')
          }
          break
        case 'lift': if (order.age > 0.7) order.phase = 'hover'; break
        case 'hover': if (!this.manual && order.age > 4.5) { to('land'); order.approved = true } break
        case 'land': if (order.age > 0.6) to('go'); break
        case 'go':
          order.t += dt * 0.17
          if (order.t >= 1) { to('off'); this.emit('sold') }
          break
        case 'fall':
          if (order.age > 0.95 && order.age - dt <= 0.95) this.emit('splash')
          if (order.age > 2.4) to('off')
          break
        case 'fade': if (order.age > 0.5) to('off')
      }
    }
    this.announce()
  }
}
