'use client'

import { useState } from 'react'

/** A merchant's own image, hosted anywhere. Shows nothing when there is none or it fails to load. */
export default function RemoteImage({ src, className = '' }: { src?: string; className?: string }) {
  const [failedSrc, setFailedSrc] = useState<string>()
  if (!src || src === failedSrc) return null
  return (
    // next/image needs a fixed list of hosts, and merchants can use any host.
    // eslint-disable-next-line @next/next/no-img-element
    <img
      src={src} alt="" loading="lazy" referrerPolicy="no-referrer" onError={() => setFailedSrc(src)}
      className={`object-cover rounded-xl border border-[var(--border)] shrink-0 ${className}`}
    />
  )
}
