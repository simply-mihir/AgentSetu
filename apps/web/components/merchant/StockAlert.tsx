'use client'

import { useEffect, useState } from 'react'
import toast from 'react-hot-toast'
import { Bell } from 'lucide-react'
import { extractErrorMessage, merchantsApi } from '@/lib/api'

interface Props {
  merchantId: string
  /** null: no emails */
  lowStockAt: number | null
  onSaved: (lowStockAt: number | null) => void
}

const CHOICES = [0, 1, 2, 3, 5, 10, 20, 50, 100]

/** When the owner and admins get an email about low stock. */
export default function StockAlert({ merchantId, lowStockAt, onSaved }: Props) {
  const [saving, setSaving] = useState(false)
  const choices = lowStockAt === null || CHOICES.includes(lowStockAt) ? CHOICES : [...CHOICES, lowStockAt].sort((a, b) => a - b)

  const save = async (value: string) => {
    setSaving(true)
    try {
      const next = await merchantsApi.setStockAlert(merchantId, value === '' ? null : Number(value))
      onSaved(next)
      toast.success(next === null ? 'You will get no emails about stock.' : 'Saved.')
    } catch (err) {
      toast.error(extractErrorMessage(err, 'Could not save that.'))
    } finally {
      setSaving(false)
    }
  }

  return (
    <label className="flex items-center gap-2 flex-wrap text-sm text-[var(--text-secondary)]">
      <Bell size={14} className="text-[var(--text-muted)]" />
      Email me when a product
      <select value={lowStockAt ?? ''} disabled={saving} onChange={event => save(event.target.value)} className="neo-input text-sm w-auto! py-1.5!">
        <option value="">never</option>
        {choices.map(count => <option key={count} value={count}>{count === 0 ? 'is sold out' : `has ${count} or fewer left`}</option>)}
      </select>
    </label>
  )
}
