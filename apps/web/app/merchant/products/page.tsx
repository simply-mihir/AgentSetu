'use client'

import { useCallback, useEffect, useState } from 'react'
import Toggle from '@/components/motion/Toggle'
import HoldButton from '@/components/motion/HoldButton'
import Menu from '@/components/motion/Menu'
import SearchField from '@/components/motion/SearchField'
import toast from 'react-hot-toast'
import { CopyPlus, Ellipsis, Pencil, Plus, Trash2 } from 'lucide-react'
import ImageField from '@/components/merchant/ImageField'
import StockAlert from '@/components/merchant/StockAlert'
import StorePage from '@/components/merchant/StorePage'
import Dialog from '@/components/ui/Dialog'
import RemoteImage from '@/components/ui/RemoteImage'
import { EmptyState, ErrorState, LoadingState } from '@/components/ui/StateViews'
import { extractErrorMessage, merchantsApi, type CatalogProduct, type Merchant } from '@/lib/api'
import { GST_PERCENTS, deliveryText, inr, optionText } from '@/lib/orders'

export default function ProductsPage() {
  return (
    <StorePage title="Products" subtitle="Changes are visible to agents right away" back="/merchant" place="products">
      {store => <Products store={store} />}
    </StorePage>
  )
}

function Products({ store }: { store: Merchant }) {
  const [products, setProducts] = useState<CatalogProduct[] | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [search, setSearch] = useState('')
  const [editing, setEditing] = useState<CatalogProduct | 'new' | null>(null)
  // A new size or colour of this product
  const [extending, setExtending] = useState<CatalogProduct | null>(null)
  const [deleting, setDeleting] = useState<CatalogProduct | null>(null)
  const [lowStockAt, setLowStockAt] = useState<number | null>() // null: no emails
  const canManage = store.role !== 'OPERATOR'

  const load = useCallback(() => {
    merchantsApi.get(store.merchant_id).then(m => { setError(null); setProducts(m.products || []) })
      .catch(err => setError(extractErrorMessage(err, 'Could not load products.')))
    merchantsApi.stockAlert(store.merchant_id).then(setLowStockAt).catch(() => {})
  }, [store.merchant_id])
  useEffect(load, [load])

  if (error) return <ErrorState message={error} onRetry={() => { setError(null); load() }} />

  const remove = async (product: CatalogProduct) => {
    try {
      await merchantsApi.deleteProduct(store.merchant_id, product.product_id)
      toast.success(`${product.name} removed.`)
      setDeleting(null)
      load()
    } catch (err) {
      toast.error(extractErrorMessage(err, 'Could not remove the product.'))
    }
  }

  const query = search.trim().toLowerCase()
  const visible = products?.filter(p => `${p.name} ${optionText(p.options)} ${p.category} ${p.product_id}`.toLowerCase().includes(query))

  return (
    <>
      <div className="flex gap-2">
        <SearchField value={search} onChange={setSearch} label="Search products" placeholder="Name, category or ID" />
        {canManage && (
          <button onClick={() => setEditing('new')} className="btn-primary text-sm py-2 px-4 ml-auto"><Plus size={14} /> Add product</button>
        )}
      </div>

      {canManage && (
        <div className="min-h-9">
          {lowStockAt !== undefined && <StockAlert merchantId={store.merchant_id} lowStockAt={lowStockAt} onSaved={setLowStockAt} />}
        </div>
      )}

      {!visible ? <LoadingState message="Loading products…" rows={6} /> : !visible.length ? (
        <EmptyState message={products?.length ? 'No products match your search.' : 'No products yet.'} />
      ) : (
        <ul className="neo-card sheet handoff">
          {visible.map(p => {
            const available = p.availability && p.inventory_count > 0
            return (
              <li key={p.product_id} className="px-5 py-3.5 flex items-center gap-4 max-sm:gap-2">
                <RemoteImage src={p.image_url} className="w-12 h-12" />
                <div className="flex-1 min-w-0">
                  <div className="flex items-center gap-2 flex-wrap">
                    <span className="font-medium text-[15px] text-[var(--text-primary)]">{title(p)}</span>
                    {!available && <span className="chip chip-danger">{p.availability ? 'Out of stock' : 'Hidden'}</span>}
                    {available && p.inventory_count <= (lowStockAt || 5) && <span className="chip chip-warning">Low stock</span>}
                  </div>
                  <p className="text-[13px] text-[var(--text-muted)] mt-0.5">
                    {p.category}, {p.inventory_count} in stock, delivery {deliveryText(p.delivery_sla_days[0], p.delivery_sla_days[1]).toLowerCase()}
                  </p>
                </div>
                <span className="font-semibold tabular-nums text-[var(--text-primary)]">{inr(p.price_inr)}</span>
                {canManage && (
                  <div className="flex max-sm:-mr-2">
                    <button onClick={() => setEditing(p)} aria-label={`Edit ${title(p)}`} title="Edit" className="btn-quiet"><Pencil size={16} /></button>
                    <Menu
                      label={`More for ${title(p)}`} className="btn-quiet"
                      items={[
                        { label: 'Add a size or colour', icon: <CopyPlus size={16} />, onSelect: () => setExtending(p) },
                        { label: 'Remove', icon: <Trash2 size={16} />, onSelect: () => setDeleting(p), danger: true },
                      ]}
                    >
                      <Ellipsis size={16} />
                    </Menu>
                  </div>
                )}
              </li>
            )
          })}
        </ul>
      )}

      {(editing || extending) && (
        <ProductForm
          merchantId={store.merchant_id}
          product={editing === 'new' ? null : editing}
          sibling={extending}
          existingIds={(products ?? []).map(p => p.product_id)}
          onClose={() => { setEditing(null); setExtending(null) }}
          onSaved={() => { setEditing(null); setExtending(null); load() }}
        />
      )}
      {deleting && (
        <Dialog title={`Remove ${title(deleting)}?`} onClose={() => setDeleting(null)}>
          <p className="text-sm text-[var(--text-secondary)] mb-5">
            Agents will no longer find it. Past orders and receipts are kept. To stop selling it for a while, hide it instead.
          </p>
          <div className="flex gap-3">
            <button onClick={() => setDeleting(null)} className="btn-ghost flex-1 justify-center">Keep it</button>
            <HoldButton onConfirm={() => remove(deleting)} className="flex-1">Hold to remove</HoldButton>
          </div>
        </Dialog>
      )}
    </>
  )
}

const title = (p: CatalogProduct) => p.group_id ? `${p.name} (${optionText(p.options)})` : p.name

/** 'Size: M, Colour: Red' to an object. */
function parseOptions(text: string): Record<string, string> {
  const pairs = text.split(',').filter(part => part.trim()).map(part => part.split(':').map(s => s.trim()))
  if (pairs.some(pair => pair.length !== 2 || !pair[0] || !pair[1])) throw new Error('Write options like this: Size: M, Colour: Red')
  return Object.fromEntries(pairs)
}

const writeOptions = (p: CatalogProduct | null) => Object.entries(p?.options ?? {}).map(([name, value]) => `${name}: ${value}`).join(', ')

const slug = (name: string) => name.toLowerCase().replace(/[^a-z0-9]+/g, '-').replace(/^-+|-+$/g, '').slice(0, 50)

function newId(name: string, taken: string[]): string {
  const base = slug(name) || 'product'
  let id = base
  for (let n = 2; taken.includes(id); n++) id = `${base}-${n}`
  return id
}

interface FormProps {
  merchantId: string
  product: CatalogProduct | null
  /** Set when adding another size or colour of this one. */
  sibling: CatalogProduct | null
  existingIds: string[]
  onClose: () => void
  onSaved: () => void
}

function ProductForm({ merchantId, product, sibling, existingIds, onClose, onSaved }: FormProps) {
  const [saving, setSaving] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const start = product ?? sibling // what the fields show first

  const save = async (event: React.FormEvent<HTMLFormElement>) => {
    event.preventDefault()
    const form = new FormData(event.currentTarget)
    const text = (name: string) => String(form.get(name) ?? '').trim()
    setSaving(true)
    setError(null)
    const stock = Number(text('stock'))
    try {
      const options = parseOptions(text('options'))
      const product_id = product?.product_id ?? newId([text('name'), ...(sibling ? Object.values(options) : [])].join(' '), existingIds)
      const hasOptions = Object.keys(options).length > 0
      const group_id = hasOptions ? start?.group_id ?? start?.product_id ?? product_id : null
      if (sibling && !sibling.group_id) {
        const { product_id, name, category, price_inr } = sibling
        await merchantsApi.saveProduct(merchantId, {
          product_id, name, category, price_inr, group_id, options: parseOptions(text('sibling_options')),
        })
      }
      await merchantsApi.saveProduct(merchantId, {
        product_id, group_id, options,
        name: text('name'),
        category: text('category').toLowerCase(),
        price_inr: Number(text('price')),
        // Left out unless it was edited, so that a sale made in the meantime is not undone.
        ...(stock !== product?.inventory_count && { inventory_count: stock }),
        availability: form.get('available') === 'on',
        delivery_sla_days: [Number(text('days_min')), Number(text('days_max'))],
        return_policy: text('returns') === '0' ? 'no_returns' : `${text('returns')}_days`,
        description: text('description'),
        image_url: text('image_url'),
        gst_percent: text('gst') === '' ? null : Number(text('gst')),
        hsn_code: text('hsn'),
      })
      toast.success(product ? 'Product updated.' : 'Product added.')
      onSaved()
    } catch (err) {
      setError(err instanceof Error && !('response' in err) ? err.message : extractErrorMessage(err, 'Could not save the product.'))
      setSaving(false)
    }
  }

  const returnDays = start ? (start.return_policy.match(/^\d+/)?.[0] ?? '0') : '7'
  const field = (label: string, name: string, props: React.InputHTMLAttributes<HTMLInputElement>) => (
    <label className="block text-xs text-[var(--text-secondary)]">
      {label}
      <input name={name} required className="neo-input text-sm mt-1" {...props} />
    </label>
  )

  return (
    <Dialog title={product ? 'Edit product' : sibling ? `Another ${sibling.name}` : 'Add product'} onClose={onClose}>
      <form onSubmit={save} className="space-y-3">
        {field('Name', 'name', { defaultValue: start?.name, maxLength: 200 })}
        {field('Category', 'category', { defaultValue: start?.category, maxLength: 60, placeholder: 'grocery' })}
        {sibling && !sibling.group_id && field('Options of the product you already have', 'sibling_options', { maxLength: 300, placeholder: 'Size: M, Colour: Red' })}
        {field(sibling ? 'Options of the new one' : 'Options (only if it comes in sizes or colours)', 'options', {
          required: !!sibling, defaultValue: writeOptions(product), maxLength: 300, placeholder: sibling ? writeOptions(sibling) || 'Size: L, Colour: Red' : 'Size: M, Colour: Red',
        })}
        <div className="grid grid-cols-2 gap-3">
          {field('Price (₹)', 'price', { type: 'number', min: 1, max: 10_000_000, step: 1, defaultValue: start?.price_inr })}
          {field('Stock', 'stock', { type: 'number', min: 0, max: 10_000_000, step: 1, defaultValue: product?.inventory_count ?? 10 })}
        </div>
        <div className="grid grid-cols-3 gap-3">
          {field('Delivery from (days)', 'days_min', { type: 'number', min: 0, max: 365, step: 1, defaultValue: start?.delivery_sla_days[0] ?? 1 })}
          {field('Delivery to (days)', 'days_max', { type: 'number', min: 0, max: 365, step: 1, defaultValue: start?.delivery_sla_days[1] ?? 3 })}
          {field('Returns (days)', 'returns', { type: 'number', min: 0, max: 365, step: 1, defaultValue: returnDays })}
        </div>
        <div className="grid grid-cols-2 gap-3">
          <label className="block text-xs text-[var(--text-secondary)]">
            GST rate, included in the price
            <select name="gst" defaultValue={start?.gst_percent ?? ''} className="neo-input text-sm mt-1">
              <option value="">Store default</option>
              {GST_PERCENTS.map(percent => <option key={percent} value={percent}>{percent}%</option>)}
            </select>
          </label>
          {field('HSN code (optional)', 'hsn', {
            required: false, defaultValue: start?.hsn_code, inputMode: 'numeric', maxLength: 8, pattern: '\\d{4}|\\d{6}|\\d{8}', title: '4, 6 or 8 digits',
          })}
        </div>
        <label className="block text-xs text-[var(--text-secondary)]">
          Description
          <textarea name="description" rows={3} maxLength={2000} defaultValue={start?.description} className="neo-input text-sm mt-1" />
        </label>
        <ImageField label="Image link (optional)" name="image_url" merchantId={merchantId} defaultValue={start?.image_url} />
        <Toggle name="available" defaultChecked={product?.availability ?? true}>Visible to agents</Toggle>
        {error && <p role="alert" className="text-sm text-[var(--danger)]">{error}</p>}
        <button type="submit" disabled={saving} className="btn-primary w-full">{saving ? 'Saving…' : 'Save product'}</button>
      </form>
    </Dialog>
  )
}
