import { gzipSync } from 'node:zlib'
import { readFile } from 'node:fs/promises'
import { fileURLToPath } from 'node:url'
import path from 'node:path'

const webRoot = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..')
const distRoot = path.join(webRoot, 'dist')
const indexHtml = await readFile(path.join(distRoot, 'index.html'), 'utf8')
const referencedAssets = [
  ...indexHtml.matchAll(/(?:src|href)="([^"?]+\.(?:js|css))"/g),
].map((match) => match[1])

if (referencedAssets.length === 0) {
  throw new Error('No initial JavaScript or CSS assets were found in dist/index.html')
}

let gzipBytes = 0
for (const asset of referencedAssets) {
  const relativePath = asset.replace(/^\//, '')
  const data = await readFile(path.join(distRoot, relativePath))
  gzipBytes += gzipSync(data).byteLength
}

const limitBytes = 150 * 1024
const gzipKiB = (gzipBytes / 1024).toFixed(1)
if (gzipBytes > limitBytes) {
  throw new Error(`Initial bundle is ${gzipKiB} KiB gzip; limit is 150 KiB`)
}

console.log(`Initial bundle: ${gzipKiB} KiB gzip (limit: 150 KiB)`)
