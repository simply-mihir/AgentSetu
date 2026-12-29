import type { Charges, DeliveryFee, Transaction } from './api'

/** Shared labels and formatting for orders, used by every page that shows one. */

export const ORDER_STATES: Record<string, { label: string; chip: string }> = {
  DRAFT: { label: 'Draft', chip: 'chip chip-neutral' },
  PENDING_APPROVAL: { label: 'Not paid yet', chip: 'chip chip-warning' },
  APPROVED: { label: 'Approved', chip: 'chip chip-mint' },
  PAYMENT_LINK_CREATED: { label: 'Awaiting payment', chip: 'chip chip-mint' },
  PAYMENT_SUCCESS: { label: 'Paid', chip: 'chip chip-success' },
  PAYMENT_FAILED: { label: 'Payment failed', chip: 'chip chip-danger' },
  PAYMENT_UNKNOWN: { label: 'Payment unclear', chip: 'chip chip-warning' },
  VERIFIED_SUCCESS: { label: 'Paid', chip: 'chip chip-success' },
  VERIFIED_FAILED: { label: 'Payment failed', chip: 'chip chip-danger' },
  RECEIPT_ISSUED: { label: 'Paid', chip: 'chip chip-success' },
  RECOVERY_PROPOSED: { label: 'Link closed', chip: 'chip chip-warning' },
  CANCELLED: { label: 'Cancelled', chip: 'chip chip-danger' },
}

const REFUND_STATES: Record<string, { label: string; chip: string }> = {
  REQUESTED: { label: 'Refund requested', chip: 'chip chip-warning' },
  PROCESSED: { label: 'Refunded', chip: 'chip chip-info' },
  REJECTED: { label: 'Refund declined', chip: 'chip chip-danger' },
  FAILED: { label: 'Refund failed', chip: 'chip chip-danger' },
}

/** A refund's label and color. Paying back less than the order's total is a part refund. */
export const refundState = (status: string, refunded?: number | null, paid?: number | null) =>
  status === 'PROCESSED' && !fullyRefunded(status, refunded, paid)
    ? { ...REFUND_STATES.PROCESSED, label: 'Partly refunded' } : REFUND_STATES[status]

/** A fully refunded order needs no delivery any more. */
export const fullyRefunded = (status?: string | null, refunded?: number | null, paid?: number | null) =>
  status === 'PROCESSED' && (refunded ?? 0) >= (paid ?? 0)

export const DELIVERY_STATES: Record<string, { label: string; chip: string }> = {
  PENDING: { label: 'Not sent yet', chip: 'chip chip-warning' },
  SHIPPED: { label: 'On its way', chip: 'chip chip-info' },
  DELIVERED: { label: 'Delivered', chip: 'chip chip-success' },
}

export const UNPAID_STATES = ['DRAFT', 'PENDING_APPROVAL', 'APPROVED', 'PAYMENT_LINK_CREATED']
export const REORDER_STATES = ['RECEIPT_ISSUED', 'RECOVERY_PROPOSED', 'CANCELLED', 'PAYMENT_FAILED']

/** States offered in filter menus, without the ones an order only passes through. */
export const FILTER_STATES = [
  'RECEIPT_ISSUED', 'PAYMENT_LINK_CREATED', 'PENDING_APPROVAL', 'APPROVED',
  'DRAFT', 'PAYMENT_UNKNOWN', 'RECOVERY_PROPOSED', 'CANCELLED',
]

export const orderState = (state: string) =>
  ORDER_STATES[state] || { label: state.replace(/_/g, ' ').toLowerCase(), chip: 'chip chip-neutral' }

export const GST_PERCENTS = [0, 0.25, 1.5, 3, 5, 12, 18, 28, 40]

export const INDIAN_STATES = [
  'Andaman and Nicobar Islands', 'Andhra Pradesh', 'Arunachal Pradesh', 'Assam', 'Bihar', 'Chandigarh', 'Chhattisgarh',
  'Dadra and Nagar Haveli and Daman and Diu', 'Delhi', 'Goa', 'Gujarat', 'Haryana', 'Himachal Pradesh', 'Jammu and Kashmir',
  'Jharkhand', 'Karnataka', 'Kerala', 'Ladakh', 'Lakshadweep', 'Madhya Pradesh', 'Maharashtra', 'Manipur', 'Meghalaya',
  'Mizoram', 'Nagaland', 'Odisha', 'Puducherry', 'Punjab', 'Rajasthan', 'Sikkim', 'Tamil Nadu', 'Telangana', 'Tripura',
  'Uttar Pradesh', 'Uttarakhand', 'West Bengal',
]

/** 'M, Red' */
export const optionText = (options?: Record<string, string>) => Object.values(options ?? {}).join(', ')

/** '2 × Honey, 1 × Ghee', or just 'Honey' */
export const itemsText = (order: Pick<Transaction, 'items' | 'product_name'>) =>
  order.items.length === 1 && order.items[0].quantity === 1 ? order.items[0].name
    : order.items.map(item => `${item.quantity} × ${item.name}`).join(', ') || order.product_name || ''

export const inr = (amount: number | null | undefined) =>
  amount == null ? '-' : `₹${amount.toLocaleString('en-IN')}`

export const deliveryCost = (fee: DeliveryFee, items: number) =>
  fee.free_delivery_from_inr != null && items >= fee.free_delivery_from_inr ? 0 : fee.delivery_fee_inr

/** Label and amount for each part of a total. Empty if it is just the products. */
export const chargeRows = (charges?: Charges): [string, string][] => !charges || (!charges.delivery_inr && !charges.discount_inr) ? [] : [
  ['Products', inr(charges.items_inr)],
  ['Delivery fee', charges.delivery_inr ? inr(charges.delivery_inr) : 'Free'],
  ...(charges.discount_inr ? [[`Discount ${charges.discount_code}`, `−${inr(charges.discount_inr)}`] as [string, string]] : []),
]

export const deliveryText = (min?: number, max?: number) => {
  if (min == null || max == null) return '-'
  if (max === 0) return 'Same day'
  return min === max ? `${max} day${max === 1 ? '' : 's'}` : `${min} to ${max} days`
}

export const returnText = (policy?: string | null) => {
  if (!policy) return '-'
  const days = policy.match(/^(\d+)[_ -]?days?$/i)?.[1]
  return days ? `${days}-day returns` : policy.replace(/_/g, ' ').replace(/^./, c => c.toUpperCase())
}
