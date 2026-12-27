'use client'

import { useEffect, type ReactNode } from 'react'
import Link from 'next/link'
import { ArrowLeft } from 'lucide-react'
import Nav, { type NavKey } from './Nav'
import AmbientBackground from './AmbientBackground'

const WIDTHS = { narrow: 'max-w-2xl', medium: 'max-w-4xl', wide: 'max-w-6xl' }

interface Props {
  active: NavKey
  title: string
  subtitle?: string
  back?: string
  actions?: ReactNode
  width?: keyof typeof WIDTHS
  children: ReactNode
}

/** Navigation, page heading and content column shared by every signed-in page. */
export default function AppShell({ active, title, subtitle, back, actions, width = 'medium', children }: Props) {
  useEffect(() => { document.title = `${title} · AgentSetu` }, [title])

  return (
    <div className="min-h-screen flex flex-col relative">
      <AmbientBackground variant="subtle" />
      <Nav active={active} />
      <main className={`${WIDTHS[width]} mx-auto w-full px-4 py-6 space-y-6 relative z-10`}>
        <div className="flex items-center gap-3 flex-wrap">
          {back && (
            <Link href={back} className="btn-ghost text-sm py-1.5 px-3">
              <ArrowLeft size={14} /> Back
            </Link>
          )}
          <div className="flex-1 min-w-[200px]">
            <h1 className="text-xl font-bold text-[var(--text-primary)]">{title}</h1>
            {subtitle && <p className="text-[var(--text-muted)] text-sm">{subtitle}</p>}
          </div>
          {actions && <div className="flex gap-2 flex-wrap">{actions}</div>}
        </div>
        {children}
      </main>
    </div>
  )
}
