'use client'

import { useRef } from 'react'
import { Search, X } from 'lucide-react'

interface Props { value: string; onChange: (value: string) => void; label: string; placeholder: string; maxLength?: number }

/** A magnifier that opens into a field. It stays open while it holds text. */
export default function SearchField({ value, onChange, label, placeholder, maxLength = 100 }: Props) {
  const input = useRef<HTMLInputElement>(null)
  return (
    <div className="search-field" data-filled={value !== '' || undefined}>
      <Search size={17} aria-hidden className="search-glass" />
      <input
        ref={input} value={value} onChange={event => onChange(event.target.value)} aria-label={label} title={label}
        placeholder={placeholder} maxLength={maxLength} autoComplete="off"
        onKeyDown={event => {
          if (event.key !== 'Escape') return
          onChange('')
          input.current?.blur()
        }}
      />
      {value && (
        <button type="button" aria-label="Clear search" className="btn-quiet" onClick={() => { onChange(''); input.current?.focus() }}><X size={15} /></button>
      )}
    </div>
  )
}
