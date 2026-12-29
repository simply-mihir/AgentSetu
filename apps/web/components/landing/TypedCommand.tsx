'use client'

import { useEffect, useRef, useState } from 'react'
import { useInView } from 'framer-motion'
import { Check, Copy } from 'lucide-react'
import { useStill } from '@/lib/still'

/** A command that types itself when it comes into view. The complete text is there for screen readers and for copying. */
export default function TypedCommand({ text, label }: { text: string; label: string }) {
  const box = useRef<HTMLDivElement>(null)
  const seen = useInView(box, { once: true, amount: 0.5 })
  const still = useStill()
  const [length, setLength] = useState(0)
  const [copied, setCopied] = useState(false)
  const done = length >= text.length

  useEffect(() => {
    if (!seen || done) return
    const timer = setTimeout(() => setLength(still ? text.length : length + 2), still ? 0 : text[length] === '\n' ? 220 : 26)
    return () => clearTimeout(timer)
  }, [seen, done, still, length, text])

  const copy = () => navigator.clipboard.writeText(text).then(() => {
    setCopied(true)
    setTimeout(() => setCopied(false), 2000)
  }, () => {})
  return (
    <div ref={box} className="relative rounded-[22px] bg-[#06281F] text-[#D8F7ED]">
      <pre tabIndex={0} aria-label={label} className="px-6 pb-6 pt-16 sm:p-8 sm:pr-16 text-xs sm:text-base font-mono leading-loose overflow-x-auto">
        <span className="sr-only">{text}</span>
        <span aria-hidden="true">
          {done ? text : text.slice(0, length)}{!done && <span className="typed-cursor" />}
          {!done && <span className="invisible">{text.slice(length)}</span>}
        </span>
      </pre>
      <button type="button" onClick={copy} aria-label={copied ? 'Copied' : 'Copy the command'} className="absolute top-4 right-4 w-10 h-10 rounded-xl flex items-center justify-center text-[#A5EBD3] hover:bg-white/10 transition-colors">
        {copied ? <Check size={17} /> : <Copy size={17} />}
      </button>
    </div>
  )
}
