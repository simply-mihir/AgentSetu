'use client'

import { useState } from 'react'
import toast from 'react-hot-toast'
import AmountField from '@/components/ui/AmountField'
import Dialog from '@/components/ui/Dialog'
import { extractErrorMessage, refundsApi, type Refund } from '@/lib/api'
import { inr } from '@/lib/orders'

interface Props {
  transactionId: string
  amount: number
  onClose: () => void
  onDone: (refund: Refund) => void
}

export default function RefundDialog({ transactionId, amount, onClose, onDone }: Props) {
  const [refund, setRefund] = useState(amount)
  const [reason, setReason] = useState('')
  const [busy, setBusy] = useState(false)

  const submit = async (event: React.FormEvent) => {
    event.preventDefault()
    setBusy(true)
    try {
      const result = await refundsApi.request(transactionId, reason, refund)
      if (result.status === 'PROCESSED') toast.success(`${inr(result.amount_inr)} refunded.`)
      else if (result.status === 'FAILED') toast.error('The refund could not be processed. Please try again.')
      else toast.success('Refund requested. The merchant will review it.')
      onDone(result)
    } catch (err) {
      toast.error(extractErrorMessage(err, 'Could not request the refund.'))
      setBusy(false)
    }
  }

  return (
    <Dialog title="Request a refund" onClose={onClose}>
      <form onSubmit={submit} className="space-y-4">
        <AmountField
          label="How much do you want back?" value={refund} max={amount} onChange={setRefund}
          hint={`You paid ${inr(amount)}. You can ask for a refund once per order.`}
        />
        <label className="block text-sm text-[var(--text-secondary)]">
          What went wrong?
          <textarea
            value={reason} onChange={e => setReason(e.target.value)} maxLength={500} rows={3} required
            className="neo-input text-sm mt-1.5"
          />
        </label>
        <button type="submit" disabled={busy} className="btn-primary w-full">{busy ? 'Sending…' : `Request ${Number.isNaN(refund) ? 'refund' : inr(refund)}`}</button>
      </form>
    </Dialog>
  )
}
