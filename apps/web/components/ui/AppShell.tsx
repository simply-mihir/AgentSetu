'use client'

import { type ReactNode } from 'react'
import Link from 'next/link'
import { ArrowLeft } from 'lucide-react'
import Nav, { type NavKey } from './Nav'
import AmbientBackground from './AmbientBackground'
import { useWorld, type Place } from '@/components/world/place'

const PLACE: Record<NavKey, Place> = { buyer: 'shop', orders: 'orders', merchant: 'store', payouts: 'payouts', audit: 'audit', settings: 'settings' }
const WIDTHS = { narrow: 'max-w-2xl', medium: 'max-w-4xl', wide: 'max-w-6xl' }

interface Props {
  active: NavKey
  title: string
  subtitle?: string
  back?: string
  /** The scene next to the heading. Each page has its own. */
  place?: Place
  actions?: ReactNode
  width?: keyof typeof WIDTHS
  children: ReactNode
}

/** Navigation, page heading and content column shared by every signed-in page. */
export default function AppShell({ active, title, subtitle, back, place = PLACE[active], actions, width = 'medium', children }: Props) {
  useWorld(place, width)
  return (
    <div className="min-h-dvh flex flex-col relative">
      <title>{`${title} · AgentSetu`}</title>
      <AmbientBackground />
      <Nav active={active} />
      <main className={`${WIDTHS[width]} mx-auto w-full px-4 py-6 space-y-6 relative z-10 arrive`}>
        <header className="world-head">
          <div>
            {back && (
              <Link href={back} className="print:hidden inline-flex items-center gap-1.5 text-sm font-medium text-[var(--accent)] hover:underline underline-offset-4 mb-2">
                <ArrowLeft size={14} /> Back
              </Link>
            )}
            <h1 className="text-4xl sm:text-6xl leading-[0.98] font-bold tracking-tight text-[var(--text-primary)] text-balance max-w-[11ch] sm:max-w-[66%]">{title}</h1>
            {subtitle && <p className="mt-2 text-[var(--text-secondary)] text-sm sm:text-base max-w-[56%] sm:max-w-[66%]">{subtitle}</p>}
            {actions && <div className="flex gap-2 flex-wrap mt-4">{actions}</div>}
          </div>
        </header>
        {children}
      </main>
    </div>
  )
}
