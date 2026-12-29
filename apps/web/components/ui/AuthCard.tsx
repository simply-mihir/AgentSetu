'use client'

import type { ReactNode } from 'react'
import Link from 'next/link'
import AmbientBackground from '@/components/ui/AmbientBackground'
import { useWorld, type Place } from '@/components/world/place'

/** One short step around signing in, such as choosing a new password. */
export default function AuthCard({ title, place = 'sign-in', children }: { title: string; place?: Place; children: ReactNode }) {
  useWorld(place, 'card')
  return (
    <div className="min-h-dvh flex items-center justify-center p-4 relative">
      <title>{`${title} · AgentSetu`}</title>
      <AmbientBackground />
      <main className="glass-panel relative z-10 w-full max-w-md p-8 mt-40 lg:mt-0 space-y-5 backdrop-blur-xl">
        <Link href="/" className="text-lg font-bold text-[var(--text-primary)]">AgentSetu</Link>
        <h1 className="mt-5 text-2xl font-bold text-[var(--text-primary)]">{title}</h1>
        {children}
      </main>
    </div>
  )
}
