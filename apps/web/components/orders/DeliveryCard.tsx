'use client'

import { useState } from 'react'
import { format } from 'date-fns'
import toast from 'react-hot-toast'
import { ExternalLink, Truck } from 'lucide-react'
import AddressDialog from './AddressDialog'
import { deliveryApi, extractErrorMessage, type Address, type Delivery } from '@/lib/api'
import { DELIVERY_STATES } from '@/lib/orders'

export function AddressText({ address }: { address: Address }) {
  // The buyer deleted their account, and their address with it.
  if (!address.line1) return <p className="text-sm text-[var(--text-secondary)]">{address.recipient_name}</p>
  return (
    <address className="not-italic text-sm text-[var(--text-secondary)] break-words">
      <span className="text-[var(--text-primary)]">{address.recipient_name}</span><br />
      {[address.line1, address.line2].filter(Boolean).join(', ')}<br />
      {address.city}, {address.state} {address.postal_code}<br />
      {address.phone}
    </address>
  )
}

interface Props {
  transactionId: string
  delivery: Delivery | null
  /** Only the buyer changes the address or confirms arrival here. */
  isBuyer: boolean
  onChange: () => void
}

/** Where a paid order goes and how far it got. */
export default function DeliveryCard({ transactionId, delivery, isBuyer, onChange }: Props) {
  const [editing, setEditing] = useState(false)
  const [busy, setBusy] = useState(false)
  const status = DELIVERY_STATES[delivery?.status || 'PENDING']

  const confirm = async () => {
    setBusy(true)
    try {
      await deliveryApi.confirmDelivered(transactionId)
      onChange()
    } catch (err) {
      toast.error(extractErrorMessage(err, 'Could not save that.'))
    } finally {
      setBusy(false)
    }
  }

  return (
    <div className="neo-card p-6 space-y-3">
      <div className="flex items-center gap-2 flex-wrap">
        <Truck size={16} className="text-[var(--accent)]" />
        <h2 className="font-semibold text-[var(--text-primary)]">Delivery</h2>
        {delivery && <span className={`${status.chip} ml-auto`}>{status.label}</span>}
      </div>

      {delivery?.address ? <AddressText address={delivery.address} />
        : <p className="text-sm text-[var(--text-secondary)]">{isBuyer ? 'This order has no address yet, so the store cannot send it.' : 'The buyer has not given an address yet.'}</p>}

      {delivery?.shipped_at && (
        <p className="text-sm text-[var(--text-secondary)]">
          Sent {format(new Date(delivery.shipped_at), 'd MMM yyyy')}
          {delivery.carrier && ` with ${delivery.carrier}`}
          {delivery.tracking_number && <>, tracking number <span className="font-mono">{delivery.tracking_number}</span></>}
          {delivery.delivered_at && `. Delivered ${format(new Date(delivery.delivered_at), 'd MMM yyyy')}`}
        </p>
      )}

      <div className="flex gap-2 flex-wrap print:hidden">
        {delivery?.tracking_url && (
          <a href={delivery.tracking_url} target="_blank" rel="noopener noreferrer" className="btn-ghost text-sm py-2 px-4">
            Track parcel <ExternalLink size={13} />
          </a>
        )}
        {isBuyer && (!delivery || delivery.status === 'PENDING') && (
          <button onClick={() => setEditing(true)} className="btn-ghost text-sm py-2 px-4">
            {delivery ? 'Change address' : 'Add address'}
          </button>
        )}
        {isBuyer && delivery?.status === 'SHIPPED' && (
          <button onClick={confirm} disabled={busy} className="btn-ghost text-sm py-2 px-4">I received it</button>
        )}
      </div>

      {editing && (
        <AddressDialog
          transactionId={transactionId} initial={delivery?.address}
          onClose={() => setEditing(false)}
          onSaved={() => { setEditing(false); onChange() }}
        />
      )}
    </div>
  )
}
