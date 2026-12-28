'use client'

import { useState, useSyncExternalStore } from 'react'
import dynamic from 'next/dynamic'
import Image from 'next/image'
import type { MotionValue } from 'framer-motion'
import bridge from './images/bridge.webp'

const BridgeScene = dynamic(() => import('./BridgeScene'), { ssr: false })

const never = () => () => {}
let webgl: boolean | undefined
// Not on a device that would draw with its processor: the page would stutter.
const hasWebGL = () => webgl ??= !!document.createElement('canvas').getContext('webgl2', { failIfMajorPerformanceCaveat: true })

interface Props {
  progress: MotionValue<number>
  active: boolean
}

/** Loads the 3D scene and fades it in. Without 3D graphics there is a still picture of it. */
export default function SceneStage(scene: Props) {
  const shown = useSyncExternalStore(never, () => hasWebGL() ? 'scene' : 'picture', () => 'nothing')
  const [ready, setReady] = useState(false)
  if (shown === 'nothing') return null
  if (shown === 'picture') return <Image src={bridge} alt="" className="absolute inset-y-0 right-0 my-auto w-full lg:w-[62%] h-full object-contain" />
  return (
    <div className={`absolute inset-0 transition-opacity duration-700 ${ready ? 'opacity-100' : 'opacity-0'}`} aria-hidden="true">
      <BridgeScene {...scene} onReady={() => setReady(true)} />
    </div>
  )
}
