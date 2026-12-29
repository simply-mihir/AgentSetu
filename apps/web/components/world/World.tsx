'use client'

import { Component, useEffect, useRef, useState, type ReactNode } from 'react'
import dynamic from 'next/dynamic'
import { useToasterStore } from 'react-hot-toast'
import Object3D from '@/components/ui/Object3D'
import { hasWebGL, webGLDelay } from '@/lib/webgl'
import { PLACES, useCheers, useScene, type Scene } from './place'

const load = () => import('./WorldScene')
const WorldScene = dynamic(load, { ssr: false })

/** If the scene fails, the picture takes its place and the page works as before. */
class Quiet extends Component<{ children: ReactNode; instead: ReactNode }, { failed: boolean }> {
  state = { failed: false }
  static getDerivedStateFromError() { return { failed: true } }
  render() { return this.state.failed ? this.props.instead : this.props.children }
}

/**
 * The 3D world behind the pages of the app. It stays when the page changes, so the camera can travel
 * from one page to the next. Pages say where they are with `useWorld`.
 */
export default function World() {
  const scene = useScene()
  const [last, setLast] = useState<Scene | null>(null)
  if (scene && scene !== last) setLast(scene)
  if (!last) return null
  return <Stage scene={last} shown={!!scene} />
}

function Stage({ scene, shown }: { scene: Scene; shown: boolean }) {
  const [kind, setKind] = useState<'nothing' | 'scene' | 'picture'>('nothing')
  const [ready, setReady] = useState(false)
  const [seen, setSeen] = useState(true)
  const box = useRef<HTMLDivElement>(null)
  const window = !['narrow', 'medium', 'wide'].includes(scene.layout)

  useEffect(() => {
    load().catch(() => {}) // the component below reports it
    const timer = setTimeout(() => setKind(hasWebGL() ? 'scene' : 'picture'), webGLDelay())
    return () => clearTimeout(timer)
  }, [])
  useEffect(() => {
    const watch = new IntersectionObserver(([entry]) => setSeen(entry.isIntersecting))
    watch.observe(box.current!)
    return () => watch.disconnect()
  }, [])

  // Whatever succeeds in the app is celebrated on the pier.
  const good = useToasterStore().toasts.filter(toast => toast.type === 'success').map(toast => toast.createdAt)
  const cheer = Math.max(useCheers(), ...good)

  const picture = <Object3D name={PLACES[scene.place]} size={184} float className="world-picture" />
  return (
    <div ref={box} data-place={scene.place} data-layout={scene.layout} className={`world print:hidden ${window ? 'world-window' : 'world-band'}`} hidden={!shown} aria-hidden="true">
      {kind === 'picture' && picture}
      {kind === 'scene' && (
        <div className={`absolute inset-0 transition-opacity duration-700 ${ready ? 'opacity-100' : 'opacity-0'}`}>
          <Quiet instead={picture}><WorldScene scene={scene} active={shown && seen} cheer={cheer} onReady={() => setReady(true)} /></Quiet>
        </div>
      )}
      <div className="world-veil" />
    </div>
  )
}
