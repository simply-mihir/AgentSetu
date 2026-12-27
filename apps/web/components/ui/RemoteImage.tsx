'use client'

import { useEffect, useState } from 'react'

/** A merchant's own image, hosted anywhere. Shows nothing when there is none or it fails to load. */
export default function RemoteImage({ src, className = '' }: { src?: string; className?: string }) {
  const [failed, setFailed] = useState(false)
  useEffect(() => setFailed(false), [src])
  if (!src || failed) return null
  return (
    // next/image needs a fixed list of hosts, and merchants can use any host.
    // eslint-disable-next-line @next/next/no-img-element
    <img
      src={src} alt="" loading="lazy" referrerPolicy="no-referrer" onError={() => setFailed(true)}
      className={`object-cover rounded-xl border border-[var(--border)] shrink-0 ${className}`}
    />
  )
}
