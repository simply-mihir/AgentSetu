import { MathUtils } from 'three'

/** The deck of the bridge, from 0 (agent) to 1 (store): where it is, and its slope. */
export const HALF = 4.4
export const deckX = (t: number) => MathUtils.lerp(-HALF, HALF, t)
export const deckY = (t: number) => 1.15 * (1 - (2 * t - 1) ** 2)
export const deckAngle = (t: number) => Math.atan2(-4.6 * (2 * t - 1), 2 * HALF)
