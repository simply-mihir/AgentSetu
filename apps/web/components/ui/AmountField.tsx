interface Props {
  label: string
  hint: string
  value: number
  max: number
  onChange: (value: number) => void
}

/** Whole rupees, from 1 up to `max`. The value is NaN while the field is empty. */
export default function AmountField({ label, hint, value, max, onChange }: Props) {
  return (
    <label className="block text-sm text-[var(--text-secondary)]">
      {label}
      <span className="relative block mt-1.5">
        <span className="absolute left-4 top-1/2 -translate-y-1/2 text-[var(--text-muted)]">₹</span>
        <input
          type="number" min={1} max={max} step={1} required
          value={Number.isNaN(value) ? '' : value} onChange={e => onChange(e.target.valueAsNumber)}
          className="neo-input pl-9 text-sm"
        />
      </span>
      <span className="block text-xs text-[var(--text-muted)] mt-1">{hint}</span>
    </label>
  )
}
