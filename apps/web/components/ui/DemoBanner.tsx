'use client'

import Link from 'next/link'
import { useRouter } from 'next/navigation'
import toast from 'react-hot-toast'
import { extractErrorMessage } from '@/lib/api'
import { useAuth } from '@/lib/auth'

/** Shown to demo visitors only. A demo buyer can switch to a store, which can shop as well.
 *  Scrolls away with the page: the menu below it sticks to the same edge. */
export default function DemoBanner() {
  const { user, isDemoMode, startDemo } = useAuth()
  const router = useRouter()
  if (!isDemoMode) return null

  const openStore = () => startDemo('store').then(
    () => router.push('/merchant'),
    err => { toast.error(extractErrorMessage(err, 'The demo is not available right now.')) },
  )
  return (
    <div className="print:hidden shrink-0 relative z-[60] bg-linear-to-r from-[var(--sea-green)] to-[var(--mint)] text-white text-xs py-1.5 px-4 flex items-center justify-center gap-3">
      <span>Demo mode</span>
      {user?.role === 'BUYER' && (
        <button type="button" onClick={openStore} className="underline font-semibold cursor-pointer">See the store side</button>
      )}
      <Link href="/auth?mode=signup" className="underline font-semibold">Create a free account</Link>
    </div>
  )
}
