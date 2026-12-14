import L from 'leaflet'
import { useEffect, useMemo, useRef } from 'react'
import { useMap } from 'react-leaflet'
import { createHeatField } from '../lib/heatField'

// Image overlay that shows the corridor weather for the selected hour.
// All 49 hours are rendered in idle time right after the data arrives,
// so dragging or playing the slider only swaps a cached image.
export default function HeatLayer({ heat, metric, hour, visible }) {
  const map = useMap()
  const overlayRef = useRef(null)
  const field = useMemo(() => (heat ? createHeatField(heat.points, heat.cell_deg) : null), [heat])

  useEffect(() => {
    if (!field) return
    if (!map.getPane('heat')) {
      map.createPane('heat')
      map.getPane('heat').style.zIndex = 350 // above tiles, below routes
      map.getPane('heat').style.pointerEvents = 'none'
    }
    const overlay = L.imageOverlay('data:,', field.bounds, { pane: 'heat', opacity: 0.85, className: 'heat-image' })
    overlay.addTo(map)
    overlayRef.current = overlay
    return () => {
      overlay.remove()
      overlayRef.current = null
    }
  }, [map, field])

  // Pre-render every hour for the current metric in the background.
  useEffect(() => {
    if (!field || !heat) return
    let cancelled = false
    let h = 0
    const values = heat.layers[metric]
    const work = () => {
      if (cancelled || h >= values.length) return
      field.render(metric, values[h], `${metric}:${h}`)
      h += 1
      const idle = window.requestIdleCallback || ((cb) => setTimeout(cb, 16))
      idle(work)
    }
    work()
    return () => {
      cancelled = true
    }
  }, [field, heat, metric])

  useEffect(() => {
    const overlay = overlayRef.current
    if (!overlay || !field || !heat) return
    const values = heat.layers[metric][hour]
    if (!values) return
    overlay.setUrl(field.render(metric, values, `${metric}:${hour}`))
    overlay.setOpacity(visible ? 0.85 : 0)
  }, [field, heat, metric, hour, visible])

  return null
}
