import Image from 'next/image'

export type ObjectName =
  'agent' | 'basket' | 'bowl' | 'cable' | 'chain' | 'coins' | 'gate' | 'heart' | 'jar' | 'parcel' | 'shelf' | 'star' | 'store'

/** A decorative picture of a 3D object. art/ObjectStudio.tsx makes them, so that working pages need no 3D graphics. */
export default function Object3D({ name, size, float, className = '' }: { name: ObjectName; size: number; float?: boolean; className?: string }) {
  return (
    <Image
      src={`/objects/${name}.webp`} alt="" width={size} height={size} unoptimized
      className={`object-3d print:hidden pointer-events-none select-none ${float ? 'object-float' : ''} ${className}`}
    />
  )
}
