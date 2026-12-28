'use client'

import type { ReactNode } from 'react'
import { MotionConfig } from 'framer-motion'

/** Animations fade instead of moving for visitors who asked for less motion. */
export default function CalmMotion({ children }: { children: ReactNode }) {
  return <MotionConfig reducedMotion="user">{children}</MotionConfig>
}
