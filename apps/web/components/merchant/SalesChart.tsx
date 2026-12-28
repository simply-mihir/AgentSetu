'use client'

import { useEffect, useState } from 'react'
import { format, parseISO } from 'date-fns'
import { analyticsApi, extractErrorMessage, type DailySales, type Timeseries } from '@/lib/api'
import { ErrorState } from '@/components/ui/StateViews'
import { inr } from '@/lib/orders'

const RANGES = [7, 30, 90]

/** Round up to 1, 2 or 5 times a power of ten, so the axis has readable numbers. */
function niceMax(value: number): number {
  if (value <= 0) return 100
  const power = 10 ** Math.floor(Math.log10(value))
  return [1, 2, 5, 10].map(step => step * power).find(step => step >= value)!
}

const day = (sales: DailySales) => format(parseISO(sales.date), 'd MMM')

export default function SalesChart({ merchantId }: { merchantId: string }) {
  const [days, setDays] = useState(30)
  const [data, setData] = useState<Timeseries | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [hovered, setHovered] = useState<number | null>(null)

  useEffect(() => {
    let current = true
    analyticsApi.timeseries(merchantId, days)
      .then(result => { if (current) setData(result) })
      .catch(err => { if (current) setError(extractErrorMessage(err, 'Could not load sales.')) })
    return () => { current = false }
  }, [merchantId, days])

  const choose = (range: number) => {
    if (range === days) return
    setDays(range)
    setError(null)
    setHovered(null)
  }

  const series = data?.series ?? []
  const max = niceMax(Math.max(0, ...series.map(d => d.revenue_inr)))
  const total = series.reduce((sum, d) => sum + d.revenue_inr, 0)
  const active = hovered !== null ? series[hovered] : undefined

  return (
    <section className="neo-card p-6">
      <div className="flex items-start justify-between gap-3 flex-wrap mb-5">
        <div>
          <h2 className="font-semibold text-[var(--text-primary)]">Revenue per day</h2>
          <p className="text-sm text-[var(--text-muted)]">{inr(total)} in {data?.period_days ?? days} days, before refunds</p>
        </div>
        <div className="flex gap-1" role="group" aria-label="Period">
          {RANGES.map(range => (
            <button
              key={range} onClick={() => choose(range)} aria-pressed={days === range}
              className={`text-xs px-3 py-1.5 rounded-lg ${days === range
                ? 'bg-[var(--accent-soft)] text-[var(--accent)] font-semibold' : 'text-[var(--text-muted)] hover:bg-[var(--surface-soft)]'}`}
            >
              {range} days
            </button>
          ))}
        </div>
      </div>

      {error ? <ErrorState message={error} inline /> : !data ? <div className="h-44 shimmer rounded-xl" /> : total === 0 ? (
        <p className="h-44 flex items-center justify-center text-sm text-[var(--text-muted)]">No paid orders in this period.</p>
      ) : (
        <>
          <div className="flex gap-2">
            <div className="flex flex-col justify-between h-44 -my-2 text-[10px] text-[var(--text-muted)] text-right tabular-nums" aria-hidden>
              <span>{inr(max)}</span><span>{inr(max / 2)}</span><span>₹0</span>
            </div>
            <div className="relative flex-1 h-40" onMouseLeave={() => setHovered(null)}>
              {[0, 50, 100].map(top => (
                <div key={top} className="absolute inset-x-0 border-t border-[var(--border)]" style={{ top: `${top}%` }} />
              ))}
              <div className="absolute inset-0 flex" role="img" aria-label={`Revenue per day for ${data.period_days} days, ${inr(total)} in total. The table below has every value.`}>
                {series.map((d, i) => (
                  <div
                    key={d.date} onMouseEnter={() => setHovered(i)} onClick={() => setHovered(i)}
                    className="flex-1 h-full flex items-end justify-center" style={{ padding: days > 30 ? '0 0.5px' : '0 1px' }}
                  >
                    <div
                      className="grow-bar w-full max-w-[24px] rounded-t-[4px] bg-[var(--accent)] transition-opacity"
                      style={{ animationDelay: `${(i / series.length) * 0.5}s`, height: `${(d.revenue_inr / max) * 100}%`, opacity: hovered === null || hovered === i ? 1 : 0.45 }}
                    />
                  </div>
                ))}
              </div>
              {active && hovered !== null && (
                <div
                  className="absolute -top-3 z-10 pointer-events-none bg-[var(--surface)] border border-[var(--border)] rounded-xl shadow-md px-3 py-2 text-xs whitespace-nowrap"
                  style={hovered < series.length / 2
                    ? { left: `${((hovered + 1) / series.length) * 100}%` }
                    : { right: `${((series.length - hovered) / series.length) * 100}%` }}
                >
                  <div className="text-[var(--text-muted)]">{day(active)}</div>
                  <div className="font-semibold text-[var(--text-primary)]">{inr(active.revenue_inr)}</div>
                  <div className="text-[var(--text-secondary)]">{active.paid} paid of {active.orders} orders</div>
                </div>
              )}
            </div>
          </div>
          <div className="flex justify-between text-[10px] text-[var(--text-muted)] mt-2 pl-10" aria-hidden>
            <span>{day(series[0])}</span><span>{day(series[Math.floor(series.length / 2)])}</span><span>{day(series[series.length - 1])}</span>
          </div>
        </>
      )}

      {data && data.top_products.length > 0 && (
        <div className="mt-6">
          <h3 className="text-sm font-medium text-[var(--text-primary)] mb-2">Best sellers</h3>
          <ul className="space-y-1.5 text-sm">
            {data.top_products.map(p => (
              <li key={p.name} className="flex justify-between gap-4">
                <span className="text-[var(--text-secondary)] truncate">{p.name}</span>
                <span className="text-[var(--text-primary)] whitespace-nowrap">{inr(p.revenue_inr)} · {p.orders} order{p.orders === 1 ? '' : 's'}</span>
              </li>
            ))}
          </ul>
        </div>
      )}

      {total > 0 && (
        <details className="mt-5 text-xs text-[var(--text-secondary)]">
          <summary className="cursor-pointer text-[var(--text-muted)]">Show as a table</summary>
          <div className="max-h-56 overflow-y-auto mt-2">
            <table className="w-full text-left tabular-nums">
              <thead><tr><th className="py-1">Day</th><th>Orders</th><th>Paid</th><th className="text-right">Revenue</th></tr></thead>
              <tbody>
                {[...series].reverse().filter(d => d.orders > 0).map(d => (
                  <tr key={d.date} className="border-t border-[var(--border)]">
                    <td className="py-1">{day(d)}</td><td>{d.orders}</td><td>{d.paid}</td><td className="text-right">{inr(d.revenue_inr)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </details>
      )}
    </section>
  )
}
