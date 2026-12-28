'use client'

import { useRef, useState } from 'react'
import { ImagePlus } from 'lucide-react'
import RemoteImage from '@/components/ui/RemoteImage'
import { extractErrorMessage, merchantsApi } from '@/lib/api'
import { toSmallPicture } from '@/lib/picture'

interface Props {
  label: string
  name: string
  merchantId: string
  defaultValue?: string
}

/** A picture from this device, or a link to one. The form gets its address under `name`. */
export default function ImageField({ label, name, merchantId, defaultValue = '' }: Props) {
  const [url, setUrl] = useState(defaultValue)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const file = useRef<HTMLInputElement>(null)

  const upload = async (chosen: File | undefined) => {
    if (!chosen) return
    setBusy(true)
    setError('')
    try {
      setUrl(await merchantsApi.uploadImage(merchantId, await toSmallPicture(chosen)))
    } catch (err) {
      setError(extractErrorMessage(err, 'Could not upload the picture.'))
    } finally {
      setBusy(false)
      if (file.current) file.current.value = '' // so the same file can be chosen again
    }
  }

  return (
    <div>
      <label className="block text-xs text-[var(--text-secondary)]">
        {label}
        <input
          name={name} type="url" pattern="https?://.+" maxLength={2000} placeholder="https://…"
          value={url} onChange={event => setUrl(event.target.value)} className="neo-input text-sm mt-1"
        />
      </label>
      <div className="flex items-center gap-3 mt-2">
        <RemoteImage src={url} className="w-12 h-12" />
        <button type="button" onClick={() => file.current?.click()} disabled={busy} className="btn-ghost text-sm py-1.5 px-3">
          <ImagePlus size={14} /> {busy ? 'Uploading…' : 'Upload a picture'}
        </button>
        <input ref={file} type="file" accept="image/*" hidden aria-label={`${label}: file`} onChange={event => upload(event.target.files?.[0])} />
      </div>
      {error && <p role="alert" className="text-sm text-[var(--danger)] mt-2">{error}</p>}
    </div>
  )
}
