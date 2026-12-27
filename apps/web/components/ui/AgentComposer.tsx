'use client'

import { useState, useRef, useEffect, useSyncExternalStore } from 'react'
import toast from 'react-hot-toast'
import { Send, Mic } from 'lucide-react'

interface QuickAction {
  emoji: string
  label: string
  text: string
}

/** The part of the browser's speech recognition API used here. TypeScript has no types for it. */
interface SpeechRecognition {
  lang: string
  interimResults: boolean
  onresult: (event: { results: ArrayLike<ArrayLike<{ transcript: string }>> }) => void
  onerror: (event: { error: string }) => void
  onend: () => void
  start: () => void
  stop: () => void
}

interface AgentComposerProps {
  onSubmit: (text: string) => void
  quickActions?: QuickAction[]
  placeholder?: string
  disabled?: boolean
  loading?: boolean
  className?: string
  showQuickActions?: boolean
  autoFocus?: boolean
}

const DEFAULT_QUICK_ACTIONS: QuickAction[] = [
  { emoji: '💰', label: 'Find the best price', text: 'Find the best price for organic honey' },
  { emoji: '🛒', label: 'Shop groceries', text: 'Buy turmeric powder under ₹200' },
  { emoji: '📦', label: 'Buy under ₹500', text: 'Buy organic honey under ₹500, deliver in 2 days' },
  { emoji: '🔍', label: 'Compare merchants', text: 'Compare USB-C cables across merchants' },
]

const subscribeNever = () => () => {}
const hasSpeechRecognition = () => 'SpeechRecognition' in window || 'webkitSpeechRecognition' in window

export default function AgentComposer({
  onSubmit,
  quickActions = DEFAULT_QUICK_ACTIONS,
  placeholder = 'Ask AgentSetu to find something...',
  disabled = false,
  loading = false,
  className = '',
  showQuickActions = true,
  autoFocus = false,
}: AgentComposerProps) {
  const [input, setInput] = useState('')
  const inputRef = useRef<HTMLTextAreaElement>(null)
  const canListen = useSyncExternalStore(subscribeNever, hasSpeechRecognition, () => false)
  const [listening, setListening] = useState(false)
  const recognition = useRef<SpeechRecognition | null>(null)

  useEffect(() => () => recognition.current?.stop(), [])

  // Fit the box to its text, including text that voice input or a reset puts there.
  useEffect(() => {
    const el = inputRef.current
    if (!el) return
    el.style.height = 'auto'
    el.style.height = `${Math.min(el.scrollHeight, 128)}px`
  }, [input])

  const toggleVoice = () => {
    if (listening) { recognition.current?.stop(); return }
    const w = window as unknown as Record<string, new () => SpeechRecognition>
    const speech = new (w.SpeechRecognition || w.webkitSpeechRecognition)()
    speech.lang = 'en-IN'
    speech.interimResults = true
    speech.onresult = event => setInput(Array.from(event.results, r => r[0].transcript).join(' '))
    speech.onerror = event => {
      if (event.error === 'not-allowed') toast.error('Allow microphone access to use voice input.')
      else if (event.error !== 'aborted') toast.error('Could not hear that. Please try again.')
    }
    speech.onend = () => { setListening(false); inputRef.current?.focus() }
    recognition.current = speech
    speech.start()
    setListening(true)
  }

  useEffect(() => {
    if (autoFocus) inputRef.current?.focus()
  }, [autoFocus])

  const handleSubmit = () => {
    const text = input.trim()
    if (!text || disabled || loading) return
    recognition.current?.stop()
    onSubmit(text)
    setInput('')
  }

  const handleKeyDown = (e: React.KeyboardEvent) => {
    if (e.key === 'Enter' && !e.shiftKey && !e.nativeEvent.isComposing) {
      e.preventDefault()
      handleSubmit()
    }
  }

  return (
    <div className={`w-full ${className}`}>
      {/* Quick action chips */}
      {showQuickActions && quickActions.length > 0 && (
        <div className="flex flex-wrap gap-2 mb-4 justify-center">
          {quickActions.map(q => (
            <button
              key={q.label}
              onClick={() => onSubmit(q.text)}
              disabled={disabled || loading}
              className="
                flex items-center gap-1.5 px-4 py-2
                bg-[var(--surface)] border border-[var(--border)]
                rounded-full text-xs font-medium text-[var(--text-secondary)]
                hover:border-[var(--accent)]/30 hover:text-[var(--accent)]
                hover:bg-[var(--accent-soft)] hover:shadow-sm
                transition-all duration-200
                disabled:opacity-50 disabled:cursor-not-allowed
              "
            >
              <span>{q.emoji}</span>
              <span>{q.label}</span>
            </button>
          ))}
        </div>
      )}

      {/* Composer input */}
      <div className="
        relative flex items-end gap-2 p-2 pl-4
        bg-[var(--surface)] border border-[var(--border)]
        rounded-2xl shadow-neo
        transition-all duration-200
        focus-within:border-[var(--accent)]/30
        focus-within:shadow-[0_0_0_3px_var(--accent-ring),var(--shadow-neo)]
      ">
        {/* Input */}
        <textarea
          ref={inputRef}
          value={input}
          onChange={e => setInput(e.target.value)}
          onKeyDown={handleKeyDown}
          placeholder={placeholder}
          disabled={disabled || loading}
          rows={1}
          className="
            flex-1 resize-none bg-transparent
            text-sm text-[var(--text-primary)]
            placeholder:text-[var(--text-muted)]
            outline-none py-2 leading-relaxed
            max-h-32 min-h-[36px]
            disabled:opacity-50
          "
          aria-label="What would you like to buy?"
          maxLength={2000}
        />

        {/* Right icons */}
        <div className="flex items-center gap-1 flex-shrink-0 mb-0.5">
          {canListen && (
            <button
              type="button"
              onClick={toggleVoice}
              disabled={disabled || loading}
              aria-pressed={listening}
              aria-label={listening ? 'Stop listening' : 'Speak your request'}
              title={listening ? 'Stop listening' : 'Speak your request'}
              className={`
                w-8 h-8 flex items-center justify-center rounded-xl transition-colors disabled:opacity-50
                ${listening
                  ? 'text-[var(--danger)] bg-[var(--danger-bg)] animate-pulse'
                  : 'text-[var(--text-muted)] hover:text-[var(--text-secondary)] hover:bg-[var(--surface-soft)]'}
              `}
            >
              <Mic size={16} />
            </button>
          )}

          <button
            onClick={handleSubmit}
            disabled={!input.trim() || disabled || loading}
            className="
              w-9 h-9 flex items-center justify-center
              rounded-xl
              bg-gradient-to-br from-[var(--sea-green)] to-[var(--mint)]
              text-white shadow-sm
              hover:shadow-[var(--shadow-glow-accent)]
              hover:scale-105
              active:scale-95
              transition-all duration-200
              disabled:opacity-30 disabled:hover:scale-100 disabled:hover:shadow-sm
            "
            aria-label="Send"
          >
            {loading ? (
              <div className="w-4 h-4 border-2 border-white/30 border-t-white rounded-full animate-spin" />
            ) : (
              <Send size={15} />
            )}
          </button>
        </div>
      </div>
    </div>
  )
}
