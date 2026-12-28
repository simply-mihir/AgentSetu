'use client'

import { useEffect, useState } from 'react'
import toast from 'react-hot-toast'
import Dialog from '@/components/ui/Dialog'
import { deliveryApi, extractErrorMessage, type Address, type Delivery } from '@/lib/api'
import { INDIAN_STATES } from '@/lib/orders'

interface Props {
  transactionId: string
  /** The address to start from. Without it, the one from the buyer's latest order is used. */
  initial?: Address | null
  submitLabel?: string
  onClose: () => void
  onSaved: (delivery: Delivery) => void
}

const EMPTY: Address = { recipient_name: '', phone: '', line1: '', line2: '', city: '', state: '', postal_code: '' }

const FIELDS: { name: keyof Address; label: string; autoComplete: string; half?: boolean; optional?: boolean; numeric?: boolean }[] = [
  { name: 'recipient_name', label: 'Full name', autoComplete: 'name' },
  { name: 'phone', label: 'Mobile number', autoComplete: 'tel', numeric: true },
  { name: 'line1', label: 'House or flat, building, street', autoComplete: 'address-line1' },
  { name: 'line2', label: 'Area or landmark (optional)', autoComplete: 'address-line2', optional: true },
  { name: 'postal_code', label: 'PIN code', autoComplete: 'postal-code', half: true, numeric: true },
  { name: 'city', label: 'City', autoComplete: 'address-level2', half: true },
  { name: 'state', label: 'State', autoComplete: 'address-level1' },
]

export default function AddressDialog({ transactionId, initial, submitLabel = 'Save address', onClose, onSaved }: Props) {
  const [address, setAddress] = useState<Address>(initial || EMPTY)
  const [busy, setBusy] = useState(false)

  useEffect(() => {
    if (initial) return
    // Fill in the last address, unless the buyer has started typing.
    deliveryApi.savedAddress()
      .then(saved => { if (saved) setAddress(current => (current === EMPTY ? saved : current)) })
      .catch(() => {})
  }, [initial])

  const submit = async (event: React.FormEvent) => {
    event.preventDefault()
    setBusy(true)
    try {
      onSaved(await deliveryApi.setAddress(transactionId, address))
    } catch (err) {
      toast.error(extractErrorMessage(err, 'Could not save the address.'))
      setBusy(false)
    }
  }

  return (
    <Dialog title="Where should it be delivered?" onClose={onClose}>
      <form onSubmit={submit} className="grid grid-cols-2 gap-3">
        {FIELDS.map(field => (
          <label key={field.name} className={`block text-sm text-[var(--text-secondary)] ${field.half ? '' : 'col-span-2'}`}>
            {field.label}
            <input
              value={address[field.name]} onChange={e => setAddress({ ...address, [field.name]: e.target.value })}
              list={field.name === 'state' ? 'indian-states' : undefined}
              autoComplete={field.autoComplete} inputMode={field.numeric ? 'numeric' : undefined}
              required={!field.optional} maxLength={field.name === 'phone' ? 20 : field.name === 'postal_code' ? 10 : 120}
              className="neo-input text-sm mt-1"
            />
          </label>
        ))}
        <datalist id="indian-states">{INDIAN_STATES.map(state => <option key={state} value={state} />)}</datalist>
        <p className="col-span-2 text-xs text-[var(--text-muted)]">
          The store sees this once you have paid. Your next order starts with the same address.
        </p>
        <button type="submit" disabled={busy} className="btn-primary col-span-2">{busy ? 'Saving…' : submitLabel}</button>
      </form>
    </Dialog>
  )
}
