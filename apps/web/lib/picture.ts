const LONGEST_SIDE = 1200

/**
 * Photos from a phone are far larger than any page shows them. Drawing a smaller
 * copy also leaves out what the file says about where and when it was taken.
 */
export async function toSmallPicture(file: File): Promise<Blob> {
  let picture: ImageBitmap
  try {
    picture = await createImageBitmap(file)
  } catch {
    throw new Error('Your browser cannot open this file as a picture. Try a JPEG or PNG.')
  }
  const scale = Math.min(1, LONGEST_SIDE / Math.max(picture.width, picture.height))
  const canvas = document.createElement('canvas')
  canvas.width = Math.max(1, Math.round(picture.width * scale))
  canvas.height = Math.max(1, Math.round(picture.height * scale))
  const context = canvas.getContext('2d')!
  context.drawImage(picture, 0, 0, canvas.width, canvas.height)
  picture.close()

  const write = (type: string) => new Promise<Blob | null>(resolve => canvas.toBlob(resolve, type, 0.85))
  const webp = await write('image/webp')
  if (webp?.type === 'image/webp') return webp
  // Some browsers cannot write WebP. JPEG has no transparency, so put white behind it.
  context.globalCompositeOperation = 'destination-over'
  context.fillStyle = '#fff'
  context.fillRect(0, 0, canvas.width, canvas.height)
  const jpeg = await write('image/jpeg')
  if (!jpeg) throw new Error('Could not read the picture.')
  return jpeg
}
