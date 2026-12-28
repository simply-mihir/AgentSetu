'use client'

import { Suspense, useCallback, useEffect, useState, type ReactNode } from 'react'
import { useSearchParams } from 'next/navigation'
import { Store } from 'lucide-react'
import AppShell from '@/components/ui/AppShell'
import type { ObjectName } from '@/components/ui/Object3D'
import { EmptyState, ErrorState, LoadingState } from '@/components/ui/StateViews'
import { extractErrorMessage, merchantsApi, type Merchant } from '@/lib/api'
import { useAuth } from '@/lib/auth'

interface Props {
  title: string
  subtitle?: string
  back?: string
  width?: 'medium' | 'wide'
  art?: ObjectName
  /** `reload` fetches the stores again after a change. */
  children: (store: Merchant, reload: () => void) => ReactNode
}

/** A merchant page for one of your stores. The store is kept in the address as `?id=`. */
export default function StorePage(props: Props) {
  return (
    <AppShell active="merchant" title={props.title} subtitle={props.subtitle} back={props.back} width={props.width} art={props.art}>
      <Suspense fallback={<LoadingState />}><StoreContent {...props} /></Suspense>
    </AppShell>
  )
}

function StoreContent({ children }: Props) {
  const { user } = useAuth()
  const [selectedId, setSelectedId] = useState(useSearchParams().get('id'))
  const [stores, setStores] = useState<Merchant[] | null>(null)
  const [error, setError] = useState<string | null>(null)
  const isBuyer = user?.role === 'BUYER'

  const load = useCallback(() => {
    if (!user || isBuyer) return
    merchantsApi.mine().then(next => { setError(null); setStores(next) })
      .catch(err => setError(extractErrorMessage(err, 'Could not load your stores.')))
  }, [user, isBuyer])
  useEffect(load, [load])

  if (isBuyer) {
    return (
      <EmptyState
        icon={<Store size={32} />} title="This is for merchants"
        message="You are signed in as a buyer. Sign out and create a merchant account to sell products."
        action={{ label: 'Go shopping', href: '/buyer' }}
      />
    )
  }
  if (error) return <ErrorState message={error} onRetry={() => { setError(null); load() }} />
  if (!stores) return <LoadingState message="Loading your stores…" />
  if (!stores.length && user?.role === 'MERCHANT_OPERATOR') {
    return (
      <EmptyState
        icon={<Store size={32} />} title="No store yet"
        message="Ask a store owner for an invitation link. Open it to join their store."
        action={{ label: 'Go shopping', href: '/buyer' }}
      />
    )
  }
  if (!stores.length) {
    return (
      <EmptyState
        icon={<Store size={32} />} title="Create your store"
        message="Import a product catalog to create your store and make it visible to AI agents."
        action={{ label: 'Import catalog', href: '/merchant/import' }}
      />
    )
  }

  const store = stores.find(s => s.merchant_id === selectedId) || stores[0]
  const select = (id: string) => {
    setSelectedId(id)
    window.history.replaceState(null, '', `?id=${encodeURIComponent(id)}`)
  }

  return (
    <>
      {stores.length > 1 && (
        <label className="flex items-center gap-3 text-sm text-[var(--text-secondary)]">
          Store
          <select value={store.merchant_id} onChange={e => select(e.target.value)} className="neo-input text-sm w-auto!">
            {stores.map(s => <option key={s.merchant_id} value={s.merchant_id}>{s.name}</option>)}
          </select>
        </label>
      )}
      <div key={store.merchant_id} className="space-y-6">{children(store, load)}</div>
    </>
  )
}
