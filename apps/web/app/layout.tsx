import type { Metadata } from 'next'
import { Anek_Latin, Inter, JetBrains_Mono } from 'next/font/google'
import './globals.css'
import { Toaster } from 'react-hot-toast'
import WakeScreen from '@/components/wake/WakeScreen'
import { AuthProvider } from '@/lib/auth'
import World from '@/components/world/World'
import CalmMotion from '@/components/ui/CalmMotion'
import { ErrorBoundary } from '@/components/ui/ErrorBoundary'

// "latin-ext" has the rupee sign.
const inter = Inter({ subsets: ['latin', 'latin-ext'], variable: '--font-inter' })
const anek = Anek_Latin({ subsets: ['latin', 'latin-ext'], axes: ['wdth'], variable: '--font-anek' })
const mono = JetBrains_Mono({ subsets: ['latin'], variable: '--font-jetbrains', preload: false })

export const metadata: Metadata = {
  // Each page renders its own <title>. One here would be a second title and win over it.
  description: 'The authorization and interoperability layer for agentic commerce. Make Razorpay merchants machine-readable, discoverable, and safely transactable by AI agents.',
}

export default function RootLayout({
  children,
}: {
  children: React.ReactNode
}) {
  return (
    <html lang="en" data-scroll-behavior="smooth" className={`${inter.variable} ${anek.variable} ${mono.variable}`}>
      <body>
        <ErrorBoundary>
          <AuthProvider>
            <CalmMotion><World />{children}</CalmMotion>
          </AuthProvider>
        </ErrorBoundary>
        <WakeScreen />
        <Toaster
          position="bottom-right"
          toastOptions={{
            duration: 4000,
            style: {
              background: 'var(--surface)',
              color: 'var(--text-primary)',
              border: '1px solid var(--border)',
              borderRadius: 'var(--radius-md)',
              boxShadow: 'var(--shadow-lg)',
              fontSize: '14px',
            },
            success: {
              iconTheme: { primary: 'var(--success)', secondary: '#FFFFFF' },
            },
            error: {
              iconTheme: { primary: 'var(--danger)', secondary: '#FFFFFF' },
            },
          }}
        />
      </body>
    </html>
  )
}
