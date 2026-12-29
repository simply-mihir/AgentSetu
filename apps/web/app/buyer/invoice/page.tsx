'use client'

import { Suspense, useCallback, useEffect, useState } from 'react'
import { useSearchParams } from 'next/navigation'
import { Printer } from 'lucide-react'
import AppShell from '@/components/ui/AppShell'
import { EmptyState, ErrorState, LoadingState } from '@/components/ui/StateViews'
import { extractErrorMessage, paymentsApi, type TaxDocument } from '@/lib/api'
import { useAuth } from '@/lib/auth'

const money = (paise: number) => `₹${(paise / 100).toLocaleString('en-IN', { minimumFractionDigits: 2, maximumFractionDigits: 2 })}`
const day = (iso: string) => new Date(iso).toLocaleDateString('en-IN', { dateStyle: 'medium', timeZone: 'Asia/Kolkata' })

/** For the buyer and for the people of the store. */
function Invoices() {
  const { user } = useAuth()
  const txnId = useSearchParams().get('txn')
  const [documents, setDocuments] = useState<TaxDocument[] | null>(null)
  const [error, setError] = useState<string | null>(null)

  const load = useCallback(() => {
    if (!txnId || !user) return
    paymentsApi.getReceipt(txnId)
      .then(({ tax_documents }) => { setError(null); setDocuments(tax_documents) })
      .catch(err => setError(extractErrorMessage(err, 'Could not load this invoice.')))
  }, [txnId, user])
  useEffect(load, [load])

  if (!txnId) return <EmptyState message="Choose an order to see its invoice." action={{ label: 'Your orders', href: '/buyer/orders' }} />
  if (error) return <ErrorState message={error} onRetry={() => { setError(null); load() }} />
  if (!documents) return <LoadingState message="Loading invoice…" />
  if (!documents.length) return <EmptyState message="This order has no GST invoice. The store was not registered for GST when it was paid." />

  return (
    <>
      <button onClick={() => window.print()} className="btn-ghost print:hidden"><Printer size={15} /> Print or save as PDF</button>
      {documents.map(document => <Invoice key={document.number} document={document} transactionId={txnId} />)}
    </>
  )
}

function Invoice({ document, transactionId }: { document: TaxDocument; transactionId: string }) {
  const { supplier, recipient, totals } = document
  const sameState = totals.igst_paise === 0
  const cell = 'py-2 px-2 text-right whitespace-nowrap'
  return (
    <article aria-label={document.title} className="neo-card p-6 text-sm text-[var(--text-secondary)] break-inside-avoid">
      <div className="flex justify-between gap-4 flex-wrap mb-5">
        <div>
          <h2 className="text-lg font-bold text-[var(--text-primary)]">{document.title}{document.cancelled && ' (cancelled)'}</h2>
          <p>{document.number}</p>
          <p>{day(document.issued_at)}</p>
          {document.original && <p>For invoice {document.original.number} of {day(document.original.issued_at)}</p>}
        </div>
        <div className="sm:text-right">
          <p>Order {transactionId}</p>
          <p>Place of supply: {document.place_of_supply}</p>
        </div>
      </div>
      <div className="grid sm:grid-cols-2 gap-5 mb-5">
        <div>
          <h3 className="text-xs text-[var(--text-muted)]">Sold by</h3>
          <p className="font-medium text-[var(--text-primary)]">{supplier.name}</p>
          <p className="whitespace-pre-line">{supplier.address}</p>
          <p>GSTIN {supplier.gstin}</p>
        </div>
        <div>
          <h3 className="text-xs text-[var(--text-muted)]">Delivered to</h3>
          <p className="font-medium text-[var(--text-primary)]">{recipient.name}</p>
          <p>{recipient.address}</p>
          <p>{recipient.state}</p>
        </div>
      </div>
      <div className="overflow-x-auto">
        <table className="w-full text-xs">
          <thead>
            <tr className="border-b border-[var(--border)] text-[var(--text-muted)]">
              <th className="py-2 pr-2 text-left font-medium">Product</th>
              <th className={`${cell} font-medium`}>HSN</th>
              <th className={`${cell} font-medium`}>Quantity</th>
              <th className={`${cell} font-medium`}>Value</th>
              <th className={`${cell} font-medium`}>GST</th>
              {sameState ? (
                <>
                  <th className={`${cell} font-medium`}>CGST</th>
                  <th className={`${cell} font-medium`}>{document.state_tax}</th>
                </>
              ) : <th className={`${cell} font-medium`}>IGST</th>}
              <th className={`${cell} font-medium`}>Total</th>
            </tr>
          </thead>
          <tbody>
            {document.lines.map((line, i) => (
              <tr key={i} className="border-b border-[var(--border)]">
                <td className="py-2 pr-2 text-[var(--text-primary)]">{line.name}</td>
                <td className={cell}>{line.hsn_code || '-'}</td>
                <td className={cell}>{line.quantity}</td>
                <td className={cell}>{money(line.taxable_paise)}</td>
                <td className={cell}>{line.gst_percent}%</td>
                {sameState ? (
                  <><td className={cell}>{money(line.cgst_paise)}</td><td className={cell}>{money(line.sgst_paise)}</td></>
                ) : <td className={cell}>{money(line.igst_paise)}</td>}
                <td className={cell}>{money(line.total_paise)}</td>
              </tr>
            ))}
          </tbody>
          <tfoot>
            <tr className="font-semibold text-[var(--text-primary)]">
              <td className="py-2 pr-2" colSpan={3}>Total</td>
              <td className={cell}>{money(totals.taxable_paise)}</td>
              <td />
              {sameState ? (
                <><td className={cell}>{money(totals.cgst_paise)}</td><td className={cell}>{money(totals.sgst_paise)}</td></>
              ) : <td className={cell}>{money(totals.igst_paise)}</td>}
              <td className={cell}>{money(totals.total_paise)}</td>
            </tr>
          </tfoot>
        </table>
      </div>
      <p className="text-xs text-[var(--text-muted)] mt-4">
        Delivery fee and discount are included in each product&apos;s value. Tax is not payable on reverse charge.
      </p>
    </article>
  )
}

export default function InvoicePage() {
  return (
    <AppShell active="orders" title="GST invoice" place="tax">
      <Suspense fallback={<LoadingState message="Loading invoice…" />}><Invoices /></Suspense>
    </AppShell>
  )
}
