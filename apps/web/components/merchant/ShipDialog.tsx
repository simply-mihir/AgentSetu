'use client'

import { useEffect, useState } from 'react'
import toast from 'react-hot-toast'
import Dialog from '@/components/ui/Dialog'
import { AddressText } from '@/components/orders/DeliveryCard'
import { deliveryApi, extractErrorMessage, type Delivery, type Shipment, type Transaction } from '@/lib/api'

interface Props {
  order: Transaction
  onClose: () => void
  onDone: () => void
}

/** Shows a store where to send an order, and records that it was sent. */
export default function ShipDialog({ order, onClose, onDone }: Props) {
  const [delivery, setDelivery] = useState<Delivery | null>(null)
  const [shipment, setShipment] = useState<Shipment>({ carrier: '', tracking_number: '', tracking_url: '' })
  const [error, setError] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)
  const sent = order.delivery_status !== 'PENDING'

  useEffect(() => {
    deliveryApi.get(order.transaction_id)
      .then(found => {
        setDelivery(found)
        if (found) setShipment({ carrier: found.carrier, tracking_number: found.tracking_number, tracking_url: found.tracking_url })
      })
      .catch(err => setError(extractErrorMessage(err, 'Could not load the address.')))
  }, [order.transaction_id])

  const submit = async (event: React.FormEvent) => {
    event.preventDefault()
    setBusy(true)
    try {
      await deliveryApi.ship(order.transaction_id, shipment)
      toast.success(sent ? 'Tracking details saved.' : 'Marked as sent.')
      onDone()
    } catch (err) {
      toast.error(extractErrorMessage(err, 'Could not save that.'))
      setBusy(false)
    }
  }

  const field = (name: keyof Shipment, label: string, type = 'text') => (
    <label className="block text-sm text-[var(--text-secondary)]">
      {label}
      <input
        type={type} value={shipment[name]} onChange={e => setShipment({ ...shipment, [name]: e.target.value })}
        maxLength={name === 'tracking_url' ? 500 : 120} className="neo-input text-sm mt-1"
        placeholder={name === 'tracking_url' ? 'https://' : undefined}
      />
    </label>
  )

  return (
    <Dialog title={sent ? 'Tracking details' : 'Send this order'} onClose={onClose}>
      <form onSubmit={submit} className="space-y-4">
        <div className="rounded-2xl bg-[var(--surface-soft)] border border-[var(--border)] p-4 min-h-[112px]">
          <ul className="text-sm text-[var(--text-primary)] mb-2">
            {order.items.map(item => <li key={item.product_id}>{item.quantity} × {item.name}</li>)}
          </ul>
          <p className="text-xs text-[var(--text-muted)] mb-1">to</p>
          {error ? <p className="text-sm text-[var(--danger)]">{error}</p>
            : delivery?.address ? <AddressText address={delivery.address} />
            : <p className="text-sm text-[var(--text-muted)]">Loading address…</p>}
        </div>
        {field('carrier', 'Delivery company (optional)')}
        {field('tracking_number', 'Tracking number (optional)')}
        {field('tracking_url', 'Tracking link (optional)', 'url')}
        <button type="submit" disabled={busy || !delivery} className="btn-primary w-full">
          {busy ? 'Saving…' : sent ? 'Save' : 'Mark as sent'}
        </button>
      </form>
    </Dialog>
  )
}
