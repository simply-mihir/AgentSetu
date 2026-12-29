let webgl: boolean | undefined

/** Not on a device that would draw with its processor: the page would stutter. */
export const hasWebGL = () => webgl ??= !!document.createElement('canvas').getContext('webgl2', { failIfMajorPerformanceCaveat: true })

/** While the browser draws the first page, the question for WebGL would block it for up to a second. So it waits, once. */
export const webGLDelay = () => webgl === undefined ? 900 : 0
