import type { ReactNode } from 'react'
import Link from 'next/link'
import AmbientBackground from '@/components/ui/AmbientBackground'
import Object3D from '@/components/ui/Object3D'

/** One short step around signing in, such as choosing a new password. */
export default function AuthCard({ title, children }: { title: string; children: ReactNode }) {
  return (
    <div className="min-h-dvh flex items-center justify-center p-4 relative">
      <title>{`${title} · AgentSetu`}</title>
      <AmbientBackground />
      <main className="glass-panel relative z-10 w-full max-w-md p-8 pt-14 mt-16 space-y-5">
        <Object3D name="gate" size={136} float className="absolute -top-[88px] right-8" />
        <Link href="/" className="text-lg font-bold text-[var(--text-primary)]">AgentSetu</Link>
        <h1 className="mt-5 text-2xl font-bold text-[var(--text-primary)]">{title}</h1>
        {children}
      </main>
    </div>
  )
}
