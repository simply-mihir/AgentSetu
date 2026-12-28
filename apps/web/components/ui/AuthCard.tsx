import type { ReactNode } from 'react'
import Link from 'next/link'
import AmbientBackground from '@/components/ui/AmbientBackground'

/** One short step around signing in, such as choosing a new password. */
export default function AuthCard({ title, children }: { title: string; children: ReactNode }) {
  return (
    <div className="min-h-screen flex items-center justify-center p-4 relative">
      <title>{`${title} · AgentSetu`}</title>
      <AmbientBackground variant="auth" />
      <main className="neo-card relative z-10 w-full max-w-md p-8 space-y-5">
        <Link href="/" className="text-lg font-bold text-[var(--text-primary)]">AgentSetu</Link>
        <h1 className="mt-5 text-2xl font-bold text-[var(--text-primary)]">{title}</h1>
        {children}
      </main>
    </div>
  )
}
