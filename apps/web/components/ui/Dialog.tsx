'use client'

import { useEffect, useRef, type ReactNode } from 'react'
import { X } from 'lucide-react'

interface Props {
  title: string
  onClose: () => void
  children: ReactNode
}

/** A modal built on <dialog>, which traps focus and closes on Escape. Mount it to open it. */
export default function Dialog({ title, onClose, children }: Props) {
  const ref = useRef<HTMLDialogElement>(null)

  useEffect(() => {
    const dialog = ref.current
    dialog?.showModal()
    // showModal() focuses the close button; the first field is more useful.
    dialog?.querySelector<HTMLElement>('form input:not([readonly]), form textarea')?.focus()
    return () => dialog?.close()
  }, [])

  return (
    <dialog
      ref={ref}
      aria-label={title}
      onCancel={event => { event.preventDefault(); onClose() }}
      className="fixed inset-0 m-auto h-fit max-h-[90vh] overflow-y-auto w-[calc(100%-2rem)] max-w-lg rounded-3xl border border-white bg-[var(--surface)] p-0 shadow-xl backdrop:bg-[#0B2F28]/35 backdrop:backdrop-blur-sm"
    >
      <div className="p-6">
        <div className="flex items-center justify-between mb-4">
          <h2 className="font-semibold text-[var(--text-primary)]">{title}</h2>
          <button type="button" onClick={onClose} aria-label="Close" className="text-[var(--text-muted)] hover:text-[var(--text-primary)]">
            <X size={18} />
          </button>
        </div>
        {children}
      </div>
    </dialog>
  )
}
