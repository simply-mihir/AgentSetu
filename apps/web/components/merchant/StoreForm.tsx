'use client'

import { useState } from 'react'
import toast from 'react-hot-toast'
import Dialog from '@/components/ui/Dialog'
import { extractErrorMessage, merchantsApi, type Merchant } from '@/lib/api'

interface Props {
  store: Merchant
  onClose: () => void
  onSaved: () => void
}

/** Name, description and logo: what agents tell buyers about the store. */
export default function StoreForm({ store, onClose, onSaved }: Props) {
  const [saving, setSaving] = useState(false)
  const [error, setError] = useState<string | null>(null)

  const save = async (event: React.FormEvent<HTMLFormElement>) => {
    event.preventDefault()
    const form = new FormData(event.currentTarget)
    const text = (name: string) => String(form.get(name) ?? '').trim()
    setSaving(true)
    setError(null)
    try {
      await merchantsApi.update(store.merchant_id, {
        name: text('name'), category: text('category'), description: text('description'), logo_url: text('logo_url'),
      })
      toast.success('Store details saved.')
      onSaved()
    } catch (err) {
      setError(extractErrorMessage(err, 'Could not save the store details.'))
      setSaving(false)
    }
  }

  const label = 'block text-xs text-[var(--text-secondary)]'
  return (
    <Dialog title="Store details" onClose={onClose}>
      <form onSubmit={save} className="space-y-3">
        <label className={label}>
          Store name
          <input name="name" required maxLength={200} defaultValue={store.name} className="neo-input text-sm mt-1" />
        </label>
        <label className={label}>
          Category
          <input name="category" maxLength={60} defaultValue={store.category} className="neo-input text-sm mt-1" />
        </label>
        <label className={label}>
          Description
          <textarea name="description" rows={3} maxLength={2000} defaultValue={store.description} className="neo-input text-sm mt-1" />
        </label>
        <label className={label}>
          Logo link (optional)
          <input
            name="logo_url" type="url" pattern="https?://.+" maxLength={2000} placeholder="https://…"
            defaultValue={store.logo_url} className="neo-input text-sm mt-1"
          />
        </label>
        {error && <p role="alert" className="text-sm text-[var(--danger)]">{error}</p>}
        <button type="submit" disabled={saving} className="btn-primary w-full">{saving ? 'Saving…' : 'Save details'}</button>
      </form>
    </Dialog>
  )
}
