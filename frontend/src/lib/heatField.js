// Renders the corridor weather grid into a smooth image for one forecast hour.
//
// The backend sends ~100-180 scattered grid points. For each pixel of a small
// canvas we blend nearby points with inverse-distance weighting and fade the
// alpha out past the edge of the corridor, which gives a continuous field
// instead of blobs. Rows are placed in Web-Mercator space so the image lines
// up with Leaflet's tiles at any latitude. Results are cached per
// (metric, hour) as data URLs so scrubbing the slider is a cheap image swap.

import { RISK_COLORS, RISK_LEVELS } from './format'

// Thresholds that map each raw metric onto the 0..4 risk scale used by the
// brief, so every layer uses the same colours as the route risk.
export const METRICS = {
  risk: { label: 'Risk (incl. load)', unit: '', stops: [0, 1, 2, 3, 4] },
  wind_mph: { label: 'Wind', unit: 'mph', stops: [0, 25, 35, 45, 55] },
  rain_in_hr: { label: 'Rain', unit: 'in/hr', stops: [0, 0.1, 0.25, 0.5, 1.0] },
  snow_in_hr: { label: 'Snow', unit: 'in/hr', stops: [0, 0.5, 1.0, 2.0, 3.0] },
}

const PALETTE = RISK_LEVELS.map((l) => hexToRgb(RISK_COLORS[l]))

function hexToRgb(hex) {
  const n = parseInt(hex.slice(1), 16)
  return [(n >> 16) & 255, (n >> 8) & 255, n & 255]
}

export function toRiskScale(metric, v) {
  const s = METRICS[metric].stops
  if (v <= s[0]) return 0
  for (let i = 1; i < s.length; i++) {
    if (v < s[i]) return i - 1 + (v - s[i - 1]) / (s[i] - s[i - 1])
  }
  return 4
}

function colorFor(scale) {
  const i = Math.min(3, Math.floor(scale))
  const t = Math.min(1, scale - i)
  const a = PALETTE[i]
  const b = PALETTE[i + 1]
  return [a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t, a[2] + (b[2] - a[2]) * t]
}

const mercY = (lat) => Math.log(Math.tan(Math.PI / 4 + (lat * Math.PI) / 360))
const invMercY = (y) => (360 / Math.PI) * Math.atan(Math.exp(y)) - 90

export function createHeatField(points, cellDeg) {
  const pad = cellDeg * 1.2
  let latMin = Infinity, latMax = -Infinity, lonMin = Infinity, lonMax = -Infinity
  for (const [lat, lon] of points) {
    latMin = Math.min(latMin, lat); latMax = Math.max(latMax, lat)
    lonMin = Math.min(lonMin, lon); lonMax = Math.max(lonMax, lon)
  }
  const midCos = Math.cos(((latMin + latMax) / 2) * (Math.PI / 180))
  const lonPad = pad / Math.max(midCos, 0.2)
  latMin -= pad; latMax += pad; lonMin -= lonPad; lonMax += lonPad

  const yTop = mercY(latMax)
  const yBot = mercY(latMin)
  const xSpan = ((lonMax - lonMin) * Math.PI) / 180
  const ySpan = yTop - yBot
  const MAX = 320
  const W = xSpan >= ySpan ? MAX : Math.max(32, Math.round((MAX * xSpan) / ySpan))
  const H = ySpan > xSpan ? MAX : Math.max(32, Math.round((MAX * ySpan) / xSpan))

  // Point positions in pixel space.
  const px = points.map(([lat, lon]) => [
    ((lon - lonMin) / (lonMax - lonMin)) * W,
    ((yTop - mercY(lat)) / ySpan) * H,
  ])
  // Typical grid spacing in pixels (a cell is cellDeg of latitude tall).
  const cellPx = Math.max(2, (((cellDeg * Math.PI) / 180) / ySpan) * H)
  const radius = cellPx * 1.6
  // Gaussian weights blend neighbours smoothly (plain 1/d² leaves bullseyes).
  const sigma2 = (cellPx * 0.7) ** 2
  const fadeStart = cellPx * 0.75
  const fadeEnd = cellPx * 1.5

  // Bucket points so each pixel only looks at its neighbourhood.
  const bucket = radius
  const cols = Math.ceil(W / bucket) + 1
  const rows = Math.ceil(H / bucket) + 1
  const buckets = Array.from({ length: cols * rows }, () => [])
  px.forEach(([x, y], i) => {
    const bx = Math.floor(x / bucket), by = Math.floor(y / bucket)
    if (bx >= 0 && by >= 0 && bx < cols && by < rows) buckets[by * cols + bx].push(i)
  })

  // Precompute per-pixel neighbour lists + weights once; every hour reuses them.
  const pixelNeighbours = new Array(W * H)
  const pixelAlpha = new Float32Array(W * H)
  for (let y = 0; y < H; y++) {
    for (let x = 0; x < W; x++) {
      const bx = Math.floor(x / bucket), by = Math.floor(y / bucket)
      const idx = []
      const wts = []
      let dmin = Infinity
      for (let oy = -1; oy <= 1; oy++) {
        for (let ox = -1; ox <= 1; ox++) {
          const cx = bx + ox, cy = by + oy
          if (cx < 0 || cy < 0 || cx >= cols || cy >= rows) continue
          for (const i of buckets[cy * cols + cx]) {
            const dx = px[i][0] - x - 0.5, dy = px[i][1] - y - 0.5
            const d = Math.sqrt(dx * dx + dy * dy)
            if (d < radius) {
              idx.push(i)
              wts.push(Math.exp(-(d * d) / sigma2))
              if (d < dmin) dmin = d
            }
          }
        }
      }
      const p = y * W + x
      if (!idx.length) continue
      pixelNeighbours[p] = [idx, wts]
      const t = Math.min(1, Math.max(0, (dmin - fadeStart) / (fadeEnd - fadeStart)))
      pixelAlpha[p] = 1 - t * t * (3 - 2 * t)
    }
  }

  const canvas = document.createElement('canvas')
  canvas.width = W
  canvas.height = H
  const ctx = canvas.getContext('2d')
  const cache = new Map()

  function render(metric, values, key) {
    if (cache.has(key)) return cache.get(key)
    const img = ctx.createImageData(W, H)
    const data = img.data
    const isRiskLayer = metric === 'risk'
    for (let p = 0; p < W * H; p++) {
      const nb = pixelNeighbours[p]
      if (!nb) continue
      const [idx, wts] = nb
      let sum = 0, wsum = 0
      for (let k = 0; k < idx.length; k++) {
        const v = values[idx[k]]
        if (v == null) continue
        sum += v * wts[k]
        wsum += wts[k]
      }
      if (!wsum) continue
      const scale = isRiskLayer ? sum / wsum : toRiskScale(metric, sum / wsum)
      const [r, g, b] = colorFor(scale)
      // Calm areas stay faint so the routes remain readable.
      const strength = isRiskLayer ? 0.28 + 0.5 * Math.min(1, scale / 2) : Math.min(1, scale * 1.4) * 0.78
      const o = p * 4
      data[o] = r
      data[o + 1] = g
      data[o + 2] = b
      data[o + 3] = Math.round(255 * strength * pixelAlpha[p])
    }
    ctx.putImageData(img, 0, 0)
    const url = canvas.toDataURL('image/png')
    cache.set(key, url)
    return url
  }

  return {
    bounds: [[invMercY(yBot), lonMin], [invMercY(yTop), lonMax]],
    render,
  }
}
