'use client'

import { useId, useState } from 'react'
import { Plus, X } from 'lucide-react'

interface Props {
  label: string
  value: string[]
  /** Suggestions. Anything else can be typed too. */
  options?: string[]
  placeholder?: string
  onChange: (value: string[]) => void
}

/** A list of short lowercase words, such as categories. */
export default function TagInput({ label, value, options = [], placeholder, onChange }: Props) {
  const [text, setText] = useState('')
  const id = useId()

  const add = () => {
    const tag = text.trim().toLowerCase()
    if (tag && !value.includes(tag)) onChange([...value, tag])
    setText('')
  }

  return (
    <div>
      <label htmlFor={id} className="text-sm text-[var(--text-secondary)]">{label}</label>
      {value.length > 0 && (
        <div className="flex flex-wrap gap-2 mt-2">
          {value.map(tag => (
            <span key={tag} className="chip chip-danger">
              {tag}
              <button type="button" onClick={() => onChange(value.filter(t => t !== tag))} aria-label={`Remove ${tag}`}><X size={11} /></button>
            </span>
          ))}
        </div>
      )}
      <div className="flex gap-2 mt-2">
        <input
          id={id} list={`${id}-options`} value={text} onChange={e => setText(e.target.value)} maxLength={60} placeholder={placeholder}
          onKeyDown={e => { if (e.key === 'Enter') { e.preventDefault(); add() } }}
          className="neo-input text-sm flex-1"
        />
        <datalist id={`${id}-options`}>
          {options.filter(o => !value.includes(o)).map(o => <option key={o} value={o} />)}
        </datalist>
        <button type="button" onClick={add} aria-label="Add" className="btn-ghost text-sm py-2.5 px-4"><Plus size={14} /></button>
      </div>
    </div>
  )
}
