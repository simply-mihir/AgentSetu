'use client'

import { useEffect, useId, useRef, useState, type KeyboardEvent, type ReactNode } from 'react'
import { useRouter } from 'next/navigation'

interface Item { label: string; icon?: ReactNode; href?: string; onSelect?: () => void; danger?: boolean }
interface Props { label: string; items: Item[]; children: ReactNode; className?: string }

const WIDTH = 216, ROW = 42, EDGE = 8

/** A menu that grows out of the button that opened it, upwards when there is no room below. */
export default function Menu({ label, items, children, className }: Props) {
  const id = useId()
  const router = useRouter()
  const button = useRef<HTMLButtonElement>(null)
  const menu = useRef<HTMLDivElement>(null)
  const [open, setOpen] = useState(false)

  const place = () => {
    // The browser moves the focus here while it opens the menu, so not even a quick arrow key gets lost.
    menu.current!.querySelector('button')!.setAttribute('autofocus', '')
    const from = button.current!.getBoundingClientRect(), height = items.length * ROW + 12
    const below = from.bottom + 6 + height < innerHeight || from.top < height
    const left = Math.max(EDGE, Math.min(from.right - WIDTH, innerWidth - WIDTH - EDGE))
    Object.assign(menu.current!.style, {
      left: `${left}px`, top: `${below ? from.bottom + 6 : from.top - 6 - height}px`,
      transformOrigin: `${from.left + from.width / 2 - left}px ${below ? '0%' : '100%'}`,
    })
  }

  // The menu does not move with the page, so it closes instead of floating away from its button.
  useEffect(() => {
    if (!open) return
    const close = () => menu.current?.hidePopover()
    addEventListener('scroll', close, { once: true, passive: true })
    addEventListener('resize', close, { once: true })
    return () => { removeEventListener('scroll', close); removeEventListener('resize', close) }
  }, [open])

  const onKeyDown = (event: KeyboardEvent) => {
    const rows = [...menu.current!.querySelectorAll('button')], at = rows.indexOf(document.activeElement as HTMLButtonElement)
    const next = { ArrowDown: at + 1, ArrowUp: at - 1 + rows.length, Home: 0, End: rows.length - 1 }[event.key]
    if (event.key === 'Tab') menu.current!.hidePopover()
    if (next === undefined) return
    event.preventDefault()
    rows[next % rows.length].focus()
  }

  return (
    <>
      <button ref={button} type="button" popoverTarget={id} aria-haspopup="menu" aria-expanded={open} aria-label={label} title={label} className={className}>
        {children}
      </button>
      <div
        ref={menu} id={id} popover="auto" role="menu" aria-label={label} className="origin-menu" style={{ width: WIDTH }} onKeyDown={onKeyDown}
        onBeforeToggle={event => { if (event.newState === 'open') place() }}
        onToggle={event => setOpen(event.newState === 'open')}
      >
        {items.map(item => (
          <button
            key={item.label} type="button" role="menuitem" tabIndex={-1} style={{ height: ROW }}
            className={item.danger ? 'text-[var(--danger)]' : 'text-[var(--text-primary)]'}
            onClick={() => { menu.current?.hidePopover(); if (item.href) router.push(item.href); else item.onSelect?.() }}
          >
            {item.icon} {item.label}
          </button>
        ))}
      </div>
    </>
  )
}
