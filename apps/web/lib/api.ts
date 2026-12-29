import axios, { AxiosError, type InternalAxiosRequestConfig } from 'axios'
import { API_URL, apiAnswered, apiAwake } from './wake'
import { clearSession, loadSession, saveSession } from './session'

export { API_URL }

const api = axios.create({
  baseURL: `${API_URL}/v1`,
  headers: { 'Content-Type': 'application/json' },
  timeout: 45000, // an intent can wait up to 30 s for the language model
})

// ── Session handling ──────────────────────────────────────────────────────────
// Installed when this module loads, so even the first request of a page is signed.

let onSessionExpired = () => {}
export const setSessionExpiredHandler = (handler: () => void) => { onSessionExpired = handler }

api.interceptors.request.use(async config => {
  await apiAwake()
  const session = loadSession()
  if (session) config.headers.Authorization = `Bearer ${session.token}`
  return config
})

/**
 * Get a new access token after `staleToken` was refused. Refresh tokens work once
 * and reuse signs the account out, so tabs and parallel requests take turns.
 */
async function refreshAccess(staleToken: string): Promise<boolean> {
  const refresh = async () => {
    const session = loadSession()
    if (!session) return false
    if (session.token !== staleToken) return true // another request already refreshed it
    if (!session.refreshToken) return false
    const { data } = await axios.post(`${API_URL}/v1/auth/refresh`, { refresh_token: session.refreshToken })
    saveSession({ ...session, token: data.access_token, refreshToken: data.refresh_token })
    return true
  }
  if (navigator.locks) return navigator.locks.request('agentsetu-refresh', refresh)
  pendingRefresh ??= refresh().finally(() => { pendingRefresh = null })
  return pendingRefresh
}
let pendingRefresh: Promise<boolean> | null = null

const NO_REFRESH = /\/auth\/(login|signup|demo|refresh|logout|forgot-password|reset-password|verify-email)$/

api.interceptors.response.use(response => { apiAnswered(); return response }, async (error: AxiosError) => {
  if (error.response) apiAnswered()
  const config = error.config as (InternalAxiosRequestConfig & { _retried?: boolean }) | undefined
  if (error.response?.status !== 401 || !config || config._retried || NO_REFRESH.test(config.url || '')) throw error
  const staleToken = String(config.headers.Authorization || '').replace('Bearer ', '')
  try {
    if (await refreshAccess(staleToken)) {
      config._retried = true
      return api(config)
    }
  } catch (refreshError) {
    // Being offline or rate limited is not a reason to sign someone out.
    if ((refreshError as AxiosError).response?.status !== 401) throw error
  }
  if (staleToken) {
    clearSession()
    onSessionExpired()
  }
  throw error
})

export { errorStatus, extractErrorMessage, extractApiError, isApiErrorCode } from './errors'

// ── Types ─────────────────────────────────────────────────────────────────────

export interface Merchant {
  merchant_id: string
  name: string
  currency: string
  description: string
  category: string
  logo_url: string
  max_autonomous_spend_inr: number
  approval_threshold_inr: number
  restricted_categories: string[]
  refund_authority: string
  is_active: boolean
  /** Your role in this store. Only from `merchantsApi.mine`. */
  role?: 'OWNER' | 'ADMIN' | 'OPERATOR'
  product_count?: number
  products?: CatalogProduct[]
}

/** A product as its merchant edits it. */
export interface CatalogProduct {
  product_id: string
  name: string
  category: string
  price_inr: number
  inventory_count: number
  availability: boolean
  delivery_sla_days: number[]
  return_policy: string
  merchant_rating: number
  description: string
  image_url: string
  /** Products with the same group are sizes or colours of one thing. */
  group_id: string | null
  options: Record<string, string>
  /** Null means the store's default rate. */
  gst_percent: number | null
  hsn_code: string
}

/** A product as a buyer sees it in search results. */
export interface Product extends DeliveryFee {
  product_id: string
  merchant_id: string
  merchant_name: string
  name: string
  category: string
  price_inr: number
  inventory_count: number
  delivery_sla_days_min: number
  delivery_sla_days_max: number
  return_policy: string
  merchant_rating: number
  description: string
  image_url?: string
  review_count: number
  review_average: number | null
  max_autonomous_spend_inr: number
  approval_threshold_inr: number
  options?: Record<string, string>
  /** Everything on sale in the same group, this product included. */
  variants?: Pick<CatalogProduct, 'product_id' | 'name' | 'options' | 'price_inr' | 'inventory_count' | 'image_url'>[]
  /** Only the description matches the request, not the name or category. */
  _loose?: boolean
  _score?: number
  _price_score?: number
  _delivery_score?: number
  _rating_score?: number
}

export interface Constraints {
  category?: string | null
  max_budget_inr?: number | null
  delivery_sla_days?: number | null
  quantity?: number
  quality_preferences?: string[]
  confidence?: number
}

export interface IntentResponse {
  transaction_id: string
  state: string
  constraints: Constraints
  candidates: Product[]
  total_found: number
  explanation: string
  no_results: boolean
  relaxation_hint?: string | null
}

export interface PolicyResult {
  decision: 'ALLOW' | 'DENY' | 'NEEDS_APPROVAL'
  reason_codes: string[]
  effective_limit_inr?: number
  message: string
  requires_approval_above?: number
  can_proceed: boolean
  needs_approval: boolean
  is_denied: boolean
}

export interface SelectResponse {
  transaction_id: string
  state: string
  amount_inr: number
  selected: { product_id: string; name: string; merchant_name: string; quantity: number; price_inr: number }
  items: OrderLine[]
  charges: Charges
  policy: PolicyResult
}

export interface PaymentLink {
  transaction_id: string
  state: string
  amount_inr: number
  needs_approval: boolean
  payment_link_id?: string
  payment_link_url?: string
  message?: string
  requires_approval_above?: number
  reason_codes?: string[]
}

export interface Refund {
  refund_id: string
  transaction_id: string
  merchant_id: string
  amount_inr: number
  reason: string
  status: 'REQUESTED' | 'PROCESSED' | 'REJECTED' | 'FAILED'
  decision_note: string
  created_at: string
  updated_at: string
  product_name?: string
  merchant_name?: string
  order_amount_inr?: number
}

export interface Address {
  recipient_name: string
  phone: string
  line1: string
  line2: string
  city: string
  state: string
  postal_code: string
}

export interface Shipment { carrier: string; tracking_number: string; tracking_url: string }

export interface Delivery extends Shipment {
  status: 'PENDING' | 'SHIPPED' | 'DELIVERED'
  /** Hidden from the store until the order is paid. */
  address: Address | null
  shipped_at: string | null
  delivered_at: string | null
}

/** What a store adds for delivery, once per order. */
export interface DeliveryFee {
  delivery_fee_inr: number
  /** Free from this value of products, before a discount. */
  free_delivery_from_inr: number | null
}

/** How the amount of an order adds up. */
export interface Charges { items_inr: number; delivery_inr: number; discount_inr: number; discount_code: string | null }

export interface Discount {
  code: string
  /** Either a percentage or a fixed amount. */
  percent: number | null
  amount_inr: number | null
  max_discount_inr: number | null
  min_order_inr: number
  max_uses: number | null
  once_per_buyer: boolean
  /** YYYY-MM-DD, included */
  last_day: string | null
  uses: number
  problem: string | null
}

export interface TaxRegistration {
  gstin: string
  legal_name: string
  address: string
  invoice_prefix: string
  default_gst_percent: number
}

interface TaxAmounts { taxable_paise: number; cgst_paise: number; sgst_paise: number; igst_paise: number; total_paise: number }

export interface TaxDocument {
  kind: 'invoice' | 'credit_note'
  title: string
  number: string
  issued_at: string
  cancelled: boolean
  supplier: { name: string; address: string; gstin: string }
  recipient: { name: string; address: string; state: string }
  place_of_supply: string
  /** What the state's half of the tax is called there. */
  state_tax: 'SGST' | 'UTGST'
  lines: (TaxAmounts & { name: string; quantity: number; hsn_code: string; gst_percent: number })[]
  totals: TaxAmounts
  /** The invoice a credit note belongs to. */
  original?: { number: string; issued_at: string }
}

export interface Pricing extends DeliveryFee { discounts: Discount[] }

export interface OrderLine { product_id: string; name: string; quantity: number; unit_price_inr: number }

export interface Basket {
  count: number
  stores: {
    merchant_id: string; merchant_name: string; items_inr: number; delivery_inr: number; total_inr: number
    items: {
      product_id: string; name: string; quantity: number; price_inr: number
      image_url: string; inventory_count: number
      /** Why this cannot be ordered now. */
      problem: string | null
    }[]
  }[]
}

export interface Transaction {
  transaction_id: string
  correlation_id: string
  state: string
  buyer_intent: string
  merchant_id?: string | null
  merchant_name?: string | null
  product_name?: string | null
  quantity: number
  items: OrderLine[]
  amount_inr?: number | null
  created_at: string
  refund_status?: Refund['status'] | null
  refund_amount_inr?: number | null
  delivery_status?: Delivery['status'] | null
  /** The AI agent that started the order. Only its buyer sees this. */
  agent_name?: string | null
  /** Only orders of stores that are registered for GST have one. */
  invoice_number?: string | null
}

export interface TransactionDetail extends Transaction {
  parsed_constraints: Constraints
  candidates: Product[]
  product_id?: string | null
  policy_reason_codes: string[]
  razorpay_payment_link_id?: string | null
  razorpay_payment_link_url?: string | null
  failure_reason?: string | null
  recovery_action?: string | null
  refund?: Refund | null
  delivery?: Delivery | null
  charges: Charges
}

export interface TransactionQuery {
  scope?: 'purchases' | 'sales'
  state?: string
  merchant_id?: string
  q?: string
  limit?: number
  offset?: number
}

export interface AuditEvent {
  event_id: string
  event_type: string
  actor: string
  timestamp: string
  transaction_id?: string
  input_summary?: Record<string, unknown>
  decision?: string | null
  reason_codes?: string[]
  payment_reference?: string | null
  next_state?: string | null
  result?: string | null
}

export interface BuyerPolicy {
  per_transaction_auto_limit_inr: number
  approval_threshold_inr: number
  daily_limit_inr: number
  blocked_merchants: string[]
  blocked_categories: string[]
  spent_today_inr: number
  remaining_today_inr: number
}

/** Access for one AI agent. The key itself is only in the answer that creates it. */
export interface AgentKey {
  key_id: string
  name: string
  last_four: string
  max_order_inr: number
  daily_limit_inr: number
  can_approve: boolean
  created_at: string
  last_used_at: string | null
}

export interface Overview {
  transactions: {
    total_30d: number; total_7d: number; successful_30d: number
    failed_30d: number; cancelled_30d: number; success_rate_pct: number
  }
  revenue: { total_30d_inr: number; refunded_30d_inr: number; net_30d_inr: number }
  refunds_waiting: number
  visibility_score: { total: number; breakdown: Record<string, number>; tips: string[] }
}

export interface DailySales { date: string; orders: number; paid: number; revenue_inr: number }

export interface Timeseries {
  period_days: number
  series: DailySales[]
  top_products: { name: string; orders: number; revenue_inr: number }[]
}

export type TeamRole = 'ADMIN' | 'OPERATOR'

export interface Team {
  /** Only the owner may invite, change roles and remove people. */
  can_change: boolean
  members: {
    user_id: string; display_name: string; email: string | null
    role: 'OWNER' | TeamRole; joined_at: string; is_you: boolean
  }[]
  invites: { id: number; role: TeamRole; expires_at: string }[]
}

export interface InvitePreview { merchant_id: string; merchant_name: string; role: TeamRole }

export interface Health { mode: string; payments: 'simulated' | 'razorpay'; demo_login: boolean; email: boolean }

// ── Endpoints ─────────────────────────────────────────────────────────────────

const id = encodeURIComponent

async function download(path: string, params: object, filename: string) {
  const { data } = await api.get(path, { params, responseType: 'blob' })
  const url = URL.createObjectURL(data)
  Object.assign(document.createElement('a'), { href: url, download: filename }).click()
  setTimeout(() => URL.revokeObjectURL(url), 1000)
}

export const healthApi = {
  get: async () => {
    await apiAwake(false)
    return (await axios.get<Health>(`${API_URL}/health`, { timeout: 10000 })).data
  },
}

export const merchantsApi = {
  mine: () => api.get<{ merchants: Merchant[] }>('/merchants/mine').then(r => r.data.merchants),
  list: () => api.get<{ merchants: Merchant[] }>('/merchants/', { params: { limit: 100 } }).then(r => r.data.merchants),
  get: (merchantId: string) => api.get<Merchant>(`/merchants/${id(merchantId)}`).then(r => r.data),
  getArm: (merchantId: string) => api.get(`/merchants/${id(merchantId)}/arm`).then(r => r.data),
  import: (data: unknown) => api.post('/merchants/import', data).then(r => r.data),
  update: (merchantId: string, changes: Partial<Pick<Merchant, 'name' | 'description' | 'category' | 'logo_url' | 'is_active'>>) =>
    api.patch<Merchant>(`/merchants/${id(merchantId)}`, changes).then(r => r.data),
  updatePolicy: (merchantId: string, policy: Pick<Merchant,
    'max_autonomous_spend_inr' | 'approval_threshold_inr' | 'restricted_categories' | 'refund_authority'>) =>
    api.put(`/merchants/${id(merchantId)}/policy`, policy).then(r => r.data),
  saveProduct: (merchantId: string, product: Partial<CatalogProduct> & Pick<CatalogProduct, 'product_id' | 'name' | 'category' | 'price_inr'>) =>
    api.put<CatalogProduct>(`/merchants/${id(merchantId)}/products/${id(product.product_id)}`, product).then(r => r.data),
  /** Why the store cannot be closed for good yet. Empty if it can. */
  closingProblems: (merchantId: string) =>
    api.get<{ problems: string[] }>(`/merchants/${id(merchantId)}/closing`).then(r => r.data.problems),
  close: (merchantId: string, password: string) => api.post(`/merchants/${id(merchantId)}/close`, { password }),
  /** Returns the picture's address. */
  uploadImage: (merchantId: string, picture: Blob) =>
    api.post<{ url: string }>(`/merchants/${id(merchantId)}/images`, picture, { headers: { 'Content-Type': picture.type } }).then(r => r.data.url),
  stockAlert: (merchantId: string) =>
    api.get<{ low_stock_at: number | null }>(`/merchants/${id(merchantId)}/stock-alert`).then(r => r.data.low_stock_at),
  setStockAlert: (merchantId: string, low_stock_at: number | null) =>
    api.put<{ low_stock_at: number | null }>(`/merchants/${id(merchantId)}/stock-alert`, { low_stock_at }).then(r => r.data.low_stock_at),
  deleteProduct: (merchantId: string, productId: string) =>
    api.delete(`/merchants/${id(merchantId)}/products/${id(productId)}`).then(r => r.data),
}

const pricing = (merchantId: string) => `/merchants/${id(merchantId)}/pricing`

export const pricingApi = {
  get: (merchantId: string) => api.get<Pricing>(pricing(merchantId)).then(r => r.data),
  setDelivery: (merchantId: string, fee: DeliveryFee) => api.put<Pricing>(`${pricing(merchantId)}/delivery`, fee).then(r => r.data),
  saveDiscount: (merchantId: string, code: string, discount: Omit<Discount, 'code' | 'uses' | 'problem'>) =>
    api.put<Pricing>(`${pricing(merchantId)}/discounts/${id(code)}`, discount).then(r => r.data),
  deleteDiscount: (merchantId: string, code: string) =>
    api.delete<Pricing>(`${pricing(merchantId)}/discounts/${id(code)}`).then(r => r.data),
}

export interface Payout {
  payout_id: string
  amount_inr: number
  status: 'PENDING' | 'PAID' | 'CANCELLED'
  destination: string
  reference: string
  created_at: string
  settled_at: string | null
}

export interface StorePayouts {
  waiting_inr: number
  /** Below zero if an order was refunded after its money was paid out. */
  available_inr: number
  /** What the platform kept from all orders so far. */
  fees_inr: number
  hold_days: number
  fee_percent: number
  /** Transfers are made without a person, by a simulated bank. */
  automatic: boolean
  account: { holder_name: string; ifsc: string; last4: string } | null
  payouts: Payout[]
}

export interface OwedStore {
  merchant_id: string
  name: string
  waiting_inr: number
  available_inr: number
  has_account: boolean
  pending: (Payout & { holder_name: string; ifsc: string; account_number: string | null }) | null
}

export const payoutsApi = {
  forStore: (merchantId: string) => api.get<StorePayouts>(`/merchants/${id(merchantId)}/payouts`).then(r => r.data),
  saveAccount: (merchantId: string, account: { holder_name: string; ifsc: string; account_number: string }) =>
    api.put<StorePayouts>(`/merchants/${id(merchantId)}/payouts/account`, account).then(r => r.data),
  owed: () => api.get<{ stores: OwedStore[] }>('/payouts/').then(r => r.data.stores),
  start: (merchant_id: string) => api.post<Payout>('/payouts/', { merchant_id }),
  paid: (payoutId: string, reference: string) => api.post(`/payouts/${id(payoutId)}/paid`, { reference }),
  cancel: (payoutId: string) => api.post(`/payouts/${id(payoutId)}/cancel`),
}

const tax = (merchantId: string) => `/merchants/${id(merchantId)}/tax`

export const taxApi = {
  get: (merchantId: string) =>
    api.get<{ registration: TaxRegistration | null }>(tax(merchantId)).then(r => r.data.registration),
  save: (merchantId: string, registration: TaxRegistration) =>
    api.put<{ registration: TaxRegistration }>(tax(merchantId), registration).then(r => r.data.registration),
  remove: (merchantId: string) => api.delete(tax(merchantId)),
  exportCsv: (merchantId: string, month: string) => download(`${tax(merchantId)}/documents.csv`, { month }, `gst-${month}.csv`),
}

export const teamApi = {
  get: (merchantId: string) => api.get<Team>(`/merchants/${id(merchantId)}/team`).then(r => r.data),
  invite: (merchantId: string, role: TeamRole) =>
    api.post<{ url: string }>(`/merchants/${id(merchantId)}/team/invites`, { role }).then(r => r.data),
  cancelInvite: (merchantId: string, inviteId: number) => api.delete(`/merchants/${id(merchantId)}/team/invites/${inviteId}`),
  changeRole: (merchantId: string, userId: string, role: TeamRole) =>
    api.patch(`/merchants/${id(merchantId)}/team/${id(userId)}`, { role }),
  makeOwner: (merchantId: string, userId: string) => api.post(`/merchants/${id(merchantId)}/team/${id(userId)}/make-owner`),
  remove: (merchantId: string, userId: string) => api.delete(`/merchants/${id(merchantId)}/team/${id(userId)}`),
  preview: (token: string) => api.post<InvitePreview>('/team/preview', { token }).then(r => r.data),
  join: (token: string) => api.post<InvitePreview & { account_role: string }>('/team/join', { token }).then(r => r.data),
}

export const discoveryApi = {
  categories: () => api.get<{ categories: string[] }>('/discover/categories').then(r => r.data.categories),
}

export const transactionsApi = {
  processIntent: (message: string) =>
    api.post<IntentResponse>('/transactions/intent', { message }).then(r => r.data),
  select: (transaction_id: string, product: Pick<Product, 'product_id' | 'merchant_id'>, quantity: number, discount_code = '') =>
    api.post<SelectResponse>('/transactions/select', {
      transaction_id, product_id: product.product_id, merchant_id: product.merchant_id, quantity, discount_code,
    }).then(r => r.data),
  approve: (transaction_id: string) => api.post('/transactions/approve', { transaction_id }).then(r => r.data),
  reorder: (transactionId: string) =>
    api.post<SelectResponse>(`/transactions/${id(transactionId)}/reorder`).then(r => r.data),
  get: (transactionId: string) => api.get<TransactionDetail>(`/transactions/${id(transactionId)}`).then(r => r.data),
  list: (params: TransactionQuery = {}) =>
    api.get<Transaction[]>('/transactions/', { params }).then(r => ({
      items: r.data,
      total: Number(r.headers['x-total-count'] ?? r.data.length),
    })),
  exportCsv: (params: TransactionQuery = {}) => download('/transactions/export.csv', params, 'agentsetu-transactions.csv'),
}

const basketItem = (merchantId: string, productId: string) => `/basket/${id(merchantId)}/${id(productId)}`

export const basketApi = {
  get: () => api.get<Basket>('/basket').then(r => r.data),
  add: (merchantId: string, productId: string, quantity: number) =>
    api.put<Basket>(basketItem(merchantId, productId), { quantity, add: true }).then(r => r.data),
  setQuantity: (merchantId: string, productId: string, quantity: number) =>
    api.put<Basket>(basketItem(merchantId, productId), { quantity }).then(r => r.data),
  remove: (merchantId: string, productId: string) => api.delete<Basket>(basketItem(merchantId, productId)).then(r => r.data),
  checkOut: (merchantId: string, discount_code: string) =>
    api.post<SelectResponse>(`/basket/${id(merchantId)}/checkout`, { discount_code }).then(r => r.data),
}

export interface Review {
  review_id: string
  product_id: string
  rating: number
  comment: string
  /** From the store. */
  reply: string
  created_at: string
  edited: boolean
  author: string
}

export interface OrderReview { merchant_id: string; product_id: string; name: string; review: Review | null }

const reviewed = (merchantId: string, productId: string) => `/reviews/products/${id(merchantId)}/${id(productId)}`

export const reviewsApi = {
  ofProduct: (merchantId: string, productId: string, offset = 0) =>
    api.get<{ review_count: number; review_average: number | null; reviews: Review[] }>(
      reviewed(merchantId, productId), { params: { offset } }).then(r => r.data),
  ofOrder: (transactionId: string) => api.get<{ items: OrderReview[] }>(`/reviews/orders/${id(transactionId)}`).then(r => r.data.items),
  ofStore: (merchantId: string, offset = 0) =>
    api.get<{ review_count: number; reviews: (Review & { product_name: string })[] }>(
      `/reviews/stores/${id(merchantId)}`, { params: { offset } }).then(r => r.data),
  write: (merchantId: string, productId: string, rating: number, comment: string) =>
    api.put<Review>(reviewed(merchantId, productId), { rating, comment }).then(r => r.data),
  reply: (reviewId: string, reply: string) => api.put<Review>(`/reviews/${id(reviewId)}/reply`, { reply }).then(r => r.data),
  remove: (reviewId: string) => api.delete(`/reviews/${id(reviewId)}`),
}

export interface SavedProduct {
  merchant_id: string
  merchant_name: string
  product_id: string
  name: string
  price_inr: number
  saved_price_inr: number
  image_url: string
  /** Why it cannot be bought now. */
  problem: string | null
  review_count: number
  review_average: number | null
}

const saved = (merchantId: string, productId: string) => `/wishlist/${id(merchantId)}/${id(productId)}`

export const wishlistApi = {
  get: () => api.get<{ items: SavedProduct[] }>('/wishlist').then(r => r.data.items),
  save: (merchantId: string, productId: string) => api.put<{ items: SavedProduct[] }>(saved(merchantId, productId)).then(r => r.data.items),
  remove: (merchantId: string, productId: string) => api.delete<{ items: SavedProduct[] }>(saved(merchantId, productId)).then(r => r.data.items),
}

export const paymentsApi = {
  createPaymentLink: (transaction_id: string) =>
    api.post<PaymentLink>('/payments/payment-link', { transaction_id }).then(r => r.data),
  verify: (transactionId: string) =>
    api.post<{ state: string; recovery_message?: string | null; receipt_available: boolean }>(
      `/payments/verify/${id(transactionId)}`).then(r => r.data),
  cancel: (transactionId: string) => api.post(`/payments/cancel/${id(transactionId)}`).then(r => r.data),
  getReceipt: (transactionId: string) => api.get(`/payments/receipt/${id(transactionId)}`).then(r => r.data),
  simulate: (transactionId: string, outcome: 'paid' | 'failed' | 'expired') =>
    api.post<{ state: string }>(`/payments/simulate/${id(transactionId)}`, { outcome }).then(r => r.data),
}

export const deliveryApi = {
  savedAddress: () => api.get<{ address: Address | null }>('/delivery/address').then(r => r.data.address),
  get: (transactionId: string) =>
    api.get<{ delivery: Delivery | null }>(`/delivery/${id(transactionId)}`).then(r => r.data.delivery),
  setAddress: (transactionId: string, address: Address) =>
    api.put<Delivery>(`/delivery/${id(transactionId)}/address`, address).then(r => r.data),
  ship: (transactionId: string, shipment: Shipment) =>
    api.post<Delivery>(`/delivery/${id(transactionId)}/ship`, shipment).then(r => r.data),
  confirmDelivered: (transactionId: string) =>
    api.post<Delivery>(`/delivery/${id(transactionId)}/delivered`).then(r => r.data),
}

export const refundsApi = {
  request: (transaction_id: string, reason: string, amount_inr: number) =>
    api.post<Refund>('/refunds/', { transaction_id, reason, amount_inr }).then(r => r.data),
  /** Requests that wait for the store's decision. Failed ones count too, because they can be tried again. */
  waiting: (merchant_id: string) =>
    api.get<{ refunds: Refund[] }>('/refunds/', {
      params: { merchant_id, status: ['REQUESTED', 'FAILED'], limit: 200 },
      paramsSerializer: { indexes: null }, // status=A&status=B
    }).then(r => ({ items: r.data.refunds, total: Number(r.headers['x-total-count'] ?? r.data.refunds.length) })),
  approve: (refundId: string, amount_inr: number, note = '') =>
    api.post<Refund>(`/refunds/${id(refundId)}/approve`, { amount_inr, note }).then(r => r.data),
  reject: (refundId: string, note: string) =>
    api.post<Refund>(`/refunds/${id(refundId)}/reject`, { note }).then(r => r.data),
}

export const buyerApi = {
  getPolicy: () => api.get<BuyerPolicy>('/buyers/me/policy').then(r => r.data),
  updatePolicy: (policy: Omit<BuyerPolicy, 'spent_today_inr' | 'remaining_today_inr'>) =>
    api.put<BuyerPolicy>('/buyers/me/policy', policy).then(r => r.data),
}

export const agentsApi = {
  list: () => api.get<{ keys: AgentKey[] }>('/agents/keys').then(r => r.data.keys),
  create: (data: Pick<AgentKey, 'name' | 'max_order_inr' | 'daily_limit_inr' | 'can_approve'> & { password: string }) =>
    api.post<AgentKey & { key: string }>('/agents/keys', data).then(r => r.data),
  revoke: (keyId: string) => api.delete(`/agents/keys/${id(keyId)}`),
}

export const analyticsApi = {
  overview: (merchantId: string) => api.get<Overview>(`/analytics/${id(merchantId)}/overview`).then(r => r.data),
  timeseries: (merchantId: string, days: number) =>
    api.get<Timeseries>(`/analytics/${id(merchantId)}/timeseries`, { params: { days } }).then(r => r.data),
}

export interface AuditIntegrity {
  status: 'intact' | 'changed' | 'unsealed' | 'unknown_key'
  sealed: number
  unsealed: number
  redacted: number
  changed_event_id: string | null
  seal: string | null
}

export const auditApi = {
  getTimeline: (reference: string) =>
    api.get<{ events: AuditEvent[]; integrity: AuditIntegrity | null }>(`/audit/${id(reference)}`).then(r => r.data),
}

/** A demo store has invented sales behind it and can also buy. */
export type DemoRole = 'buyer' | 'store'

export interface TokenResponse {
  access_token: string
  refresh_token: string
  user_id: string
  role: string
  display_name: string
}

export interface TwoStepStatus {
  enabled: boolean
  recovery_codes_left: number
}

export const twoStepApi = {
  status: () => api.get<TwoStepStatus>('/auth/two-step').then(r => r.data),
  start: (password: string) => api.post<{ secret: string; uri: string }>('/auth/two-step/start', { password }).then(r => r.data),
  confirm: (code: string) =>
    api.post<{ recovery_codes: string[] }>('/auth/two-step/confirm', { code }).then(r => r.data.recovery_codes),
  renewCodes: (password: string, code: string) =>
    api.post<{ recovery_codes: string[] }>('/auth/two-step/recovery-codes', { password, code }).then(r => r.data.recovery_codes),
  disable: (password: string, code: string) => api.post('/auth/two-step/disable', { password, code }),
}

export const authApi = {
  login: (email: string, password: string, code = '') =>
    api.post<TokenResponse>('/auth/login', { email, password, code }).then(r => r.data),
  signup: (data: { email: string; password: string; role: string; display_name: string }) =>
    api.post<TokenResponse>('/auth/signup', data).then(r => r.data),
  demo: (role: DemoRole) => api.post<TokenResponse>('/auth/demo', { role }).then(r => r.data),
  logout: () => api.post('/auth/logout'),
  updateProfile: (display_name: string) =>
    api.patch<{ display_name: string }>('/auth/me', { display_name }).then(r => r.data),
  emailVerified: () => api.get<{ email_verified: boolean }>('/auth/me').then(r => r.data.email_verified),
  forgotPassword: (email: string) => api.post<{ message: string }>('/auth/forgot-password', { email }).then(r => r.data.message),
  resetPassword: (token: string, new_password: string) => api.post('/auth/reset-password', { token, new_password }),
  verifyEmail: (token: string) => api.post('/auth/verify-email', { token }),
  resendVerification: () => api.post<{ message: string }>('/auth/resend-verification').then(r => r.data.message),
  deleteAccount: (password: string) => api.post('/auth/delete-account', { password }),
  changePassword: (current_password: string, new_password: string) =>
    api.post<TokenResponse>('/auth/change-password', { current_password, new_password }).then(r => r.data),
}

export default api
