'use client'

import { useEffect, useState } from 'react'
import dynamic from 'next/dynamic'
import Image from 'next/image'
import type { MotionValue } from 'framer-motion'
import type { Traffic } from './traffic'
import bridge from './images/bridge.webp'

const load = () => import('./BridgeScene')
const BridgeScene = dynamic(load, { ssr: false })

let webgl: boolean | undefined
// Not on a device that would draw with its processor: the page would stutter.
const hasWebGL = () => webgl ??= !!document.createElement('canvas').getContext('webgl2', { failIfMajorPerformanceCaveat: true })

interface Props {
  progress: MotionValue<number>
  active: boolean
  traffic: Traffic
}

/** Loads the 3D scene and fades it in. Without 3D graphics there is a still picture of it. */
export default function SceneStage(scene: Props) {
  const [shown, setShown] = useState<'nothing' | 'scene' | 'picture'>('nothing')
  const [ready, setReady] = useState(false)
  useEffect(() => {
    load().catch(() => {}) // the component below reports it
    // While the browser draws the page for the first time, the question for WebGL would block it for up to a second.
    const timer = setTimeout(() => setShown(hasWebGL() ? 'scene' : 'picture'), webgl === undefined ? 900 : 0)
    return () => clearTimeout(timer)
  }, [])
  const { traffic } = scene
  useEffect(() => { if (shown === 'picture') traffic.pose() }, [shown, traffic]) // the order that waits in the picture
  if (shown === 'nothing') return null
  if (shown === 'picture') return <Image src={bridge} alt="" fill sizes="100vw" className="object-cover object-bottom" />
  return (
    <div className={`touch-pan-y absolute inset-0 transition-opacity duration-700 ${ready ? 'opacity-100' : 'opacity-0'}`} aria-hidden="true">
      <BridgeScene {...scene} onReady={() => setReady(true)} />
    </div>
  )
}
