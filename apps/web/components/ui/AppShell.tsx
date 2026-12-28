'use client'

import { type ReactNode } from 'react'
import Link from 'next/link'
import { ArrowLeft } from 'lucide-react'
import Nav, { type NavKey } from './Nav'
import AmbientBackground from './AmbientBackground'
import Object3D, { type ObjectName } from './Object3D'

const ART: Record<NavKey, ObjectName> = { buyer: 'agent', orders: 'parcel', merchant: 'store', payouts: 'coins', audit: 'chain', settings: 'gate' }
const WIDTHS = { narrow: 'max-w-2xl', medium: 'max-w-4xl', wide: 'max-w-6xl' }

interface Props {
  active: NavKey
  title: string
  subtitle?: string
  back?: string
  /** The object next to the heading. Each part of the app has its own. */
  art?: ObjectName
  actions?: ReactNode
  width?: keyof typeof WIDTHS
  children: ReactNode
}

/** Navigation, page heading and content column shared by every signed-in page. */
export default function AppShell({ active, title, subtitle, back, art = ART[active], actions, width = 'medium', children }: Props) {
  return (
    <div className="min-h-dvh flex flex-col relative">
      <title>{`${title} · AgentSetu`}</title>
      <AmbientBackground />
      <Nav active={active} />
      <main className={`${WIDTHS[width]} mx-auto w-full px-4 py-6 space-y-6 relative z-10`}>
        <header className="flex items-center gap-4 sm:gap-8">
          <div className="flex-1 min-w-0">
            {back && (
              <Link href={back} className="print:hidden inline-flex items-center gap-1.5 text-sm font-medium text-[var(--accent)] hover:underline underline-offset-4 mb-2">
                <ArrowLeft size={14} /> Back
              </Link>
            )}
            <h1 className="text-3xl sm:text-4xl font-bold tracking-tight text-[var(--text-primary)] text-balance">{title}</h1>
            {subtitle && <p className="mt-2 text-[var(--text-secondary)] text-sm sm:text-base max-w-[56ch]">{subtitle}</p>}
            {actions && <div className="flex gap-2 flex-wrap mt-4">{actions}</div>}
          </div>
          <Object3D name={art} size={168} float className="shrink-0 w-24 h-24 sm:w-[168px] sm:h-[168px]" />
        </header>
        {children}
      </main>
    </div>
  )
}
