'use client'

import { useMemo, useRef } from 'react'
import { useFrame, type ThreeEvent } from '@react-three/fiber'
import * as THREE from 'three'

const RIPPLES = 10
export const SEA = -1.44

/** Rings on the water. Newer ones replace the oldest. */
export class Ripples {
  list = Array.from({ length: RIPPLES }, () => new THREE.Vector4(0, 0, -99, 0)) // x, z, start, strength
  now = 0
  private next = 0
  tick(now: number) { this.now = now }
  add(x: number, z: number, strength: number) { this.list[this.next++ % RIPPLES].set(x, z, this.now, strength) }
}

const vertex = /* glsl */`
  varying vec3 p;
  void main() {
    p = (modelMatrix * vec4(position, 1.0)).xyz;
    gl_Position = projectionMatrix * viewMatrix * vec4(p, 1.0);
  }`

const fragment = /* glsl */`
  varying vec3 p;
  uniform float time;
  uniform vec4 ripples[${RIPPLES}];
  uniform vec3 deep, middle, light, foam;

  float waves(vec2 q) {
    q += 0.55 * vec2(sin(q.y * 1.3 + time * 0.55), cos(q.x * 1.1 - time * 0.45));
    q += 0.35 * vec2(sin(q.y * 2.7 - time * 0.8), sin(q.x * 2.3 + time * 0.7));
    return sin(q.x * 1.7 + time * 0.5) * cos(q.y * 2.1 - time * 0.35);
  }

  void main() {
    vec2 q = p.xz;
    float d = distance(p, cameraPosition);
    float rings = 0.0;
    for (int i = 0; i < ${RIPPLES}; i++) {
      float age = time - ripples[i].z;
      if (age > 4.0) continue;
      float r = distance(q, ripples[i].xy) - age * 1.5;
      rings += sin(r * 13.0) * exp(-abs(r) * 5.0) * exp(-age * 1.3) * ripples[i].w;
    }
    float h = waves(q * 0.8) + rings * 1.6;
    vec3 color = mix(deep, middle, smoothstep(-1.0, 1.1, h));

    // Bright lines where the waves focus the light. They fade in the distance, where they would flicker.
    float near = 1.0 - smoothstep(12.0, 30.0, d);
    color = mix(color, light, smoothstep(0.16, 0.0, abs(waves(q * 0.8 + 3.0) + rings * 0.7)) * 0.55 * near);
    color = mix(color, foam, smoothstep(0.35, 0.9, rings) * 0.9);

    // Shadow of the deck. The light comes from (-4, 9, 6).
    float x = q.x - 1.0;
    float height = 1.44 + 1.15 * (1.0 - pow(clamp(x / 4.4, -1.0, 1.0), 2.0));
    float shade = smoothstep(1.0, 0.72, abs(q.y + height * 0.67 + h * 0.05)) * smoothstep(5.6, 5.0, abs(x));
    // Foam around the two piers.
    float pier = min(distance(q, vec2(-5.35, 0.0)), distance(q, vec2(5.38, 0.0)));
    color = mix(color, deep * 0.72, shade * 0.6);
    color = mix(color, foam, smoothstep(0.12, 0.02, abs(pier - 0.95 - 0.07 * sin(time * 1.4 + q.x * 5.0 + q.y * 4.0))) * 0.85);

    gl_FragColor = vec4(color, 1.0 - smoothstep(16.0, 40.0, d));
    #include <colorspace_fragment>
  }`

/** The water. It answers to the pointer and to what falls in. */
export default function Sea({ ripples, still }: { ripples: Ripples; still: boolean }) {
  const last = useRef(0)
  const material = useRef<THREE.ShaderMaterial>(null)
  const uniforms = useMemo(() => ({
      time: { value: 0 }, ripples: { value: ripples.list },
      deep: { value: new THREE.Color('#0B6A5A') }, middle: { value: new THREE.Color('#23A387') },
      light: { value: new THREE.Color('#8FEBCF') }, foam: { value: new THREE.Color('#F2FFFA') },
  }), [ripples])

  useFrame(({ clock }) => {
    const time = still ? 4 : clock.elapsedTime
    ripples.tick(time)
    material.current!.uniforms.time.value = time
  })

  const touch = (event: ThreeEvent<PointerEvent>, strength: number) => {
    if (still || (strength < 1 && ripples.now - last.current < 0.11)) return
    last.current = ripples.now
    ripples.add(event.point.x, event.point.z, strength)
  }
  return (
    <mesh position={[0, SEA, 0]} rotation={[-Math.PI / 2, 0, 0]}
      onPointerMove={event => touch(event, 0.32)} onPointerDown={event => touch(event, 1.1)}>
      <planeGeometry args={[110, 80]} />
      <shaderMaterial ref={material} vertexShader={vertex} fragmentShader={fragment} uniforms={uniforms} transparent />
    </mesh>
  )
}
