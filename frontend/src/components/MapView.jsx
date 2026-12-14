import { Fragment, useEffect, useMemo } from 'react'
import { CircleMarker, MapContainer, Polyline, Popup, TileLayer, Tooltip, useMap } from 'react-leaflet'
import { RISK_COLORS, ROUTE_COLORS, formatDuration, formatMiles, formatTime, riskLabel } from '../lib/format'
import HeatLayer from './HeatLayer'

const haversine = (a, b) => {
  const R = 3958.76, toRad = Math.PI / 180
  const dLat = (b[0] - a[0]) * toRad, dLon = (b[1] - a[1]) * toRad
  const h = Math.sin(dLat / 2) ** 2 + Math.cos(a[0] * toRad) * Math.cos(b[0] * toRad) * Math.sin(dLon / 2) ** 2
  return 2 * R * Math.asin(Math.min(1, Math.sqrt(h)))
}

// Split a route line into pieces coloured by the nearest checkpoint's risk,
// matching how the backend counts risk miles.
function riskSegments(route) {
  const pts = route.geometry
  const cum = [0]
  for (let i = 1; i < pts.length; i++) cum.push(cum[i - 1] + haversine(pts[i - 1], pts[i]))
  const scale = cum[cum.length - 1] ? route.distance_mi / cum[cum.length - 1] : 1
  const cps = route.checkpoints
  const owner = (mile) => {
    let k = 0
    while (k < cps.length - 1 && mile > (cps[k].mile + cps[k + 1].mile) / 2) k++
    return cps[k]?.risk?.level || null
  }
  const segs = []
  let cur = { level: owner(0), positions: [pts[0]] }
  for (let i = 1; i < pts.length; i++) {
    const level = owner(cum[i] * scale)
    cur.positions.push(pts[i])
    if (level !== cur.level) {
      segs.push(cur)
      cur = { level, positions: [pts[i]] }
    }
  }
  segs.push(cur)
  return segs
}

// Where each truck is `hour` hours after departure (linear between checkpoints).
function truckPosition(route, hour) {
  const cps = route.checkpoints
  if (hour <= 0) return null
  for (let i = 1; i < cps.length; i++) {
    const a = cps[i - 1], b = cps[i]
    if (hour <= b.hours_from_departure) {
      const span = b.hours_from_departure - a.hours_from_departure || 1
      const t = (hour - a.hours_from_departure) / span
      return [a.lat + (b.lat - a.lat) * t, a.lon + (b.lon - a.lon) * t]
    }
  }
  return null // already arrived
}

function FitToPlan({ plan }) {
  const map = useMap()
  useEffect(() => {
    if (!plan) return
    const all = plan.routes.flatMap((r) => r.geometry)
    if (all.length) map.fitBounds(all, { padding: [40, 40] })
  }, [map, plan])
  return null
}

function FlyTo({ target }) {
  const map = useMap()
  useEffect(() => {
    if (target) map.flyTo([target.lat, target.lon], Math.max(map.getZoom(), 9), { duration: 0.6 })
  }, [map, target])
  return null
}

function CheckpointPopup({ route, c }) {
  return (
    <div className="cp-popup">
      <strong>{route.name} · mile {c.mile.toFixed(0)}</strong>
      <div>ETA {formatTime(c.eta)} (+{c.hours_from_departure.toFixed(1)} h)</div>
      {c.conditions ? (
        <>
          <div>Wind {c.conditions.wind_mph.toFixed(0)} mph (gusts {c.conditions.gust_mph.toFixed(0)})</div>
          <div>Rain {c.conditions.rain_in_hr.toFixed(2)} in/hr · Snow {c.conditions.snow_in_hr.toFixed(2)} in/hr</div>
          <div style={{ color: RISK_COLORS[c.risk.level], fontWeight: 600 }}>
            {riskLabel(c.risk.level)}
            {c.risk.drivers.length ? ` — ${c.risk.drivers.join(', ')}` : ''}
          </div>
        </>
      ) : (
        <div>No forecast for this hour</div>
      )}
    </div>
  )
}

export default function MapView({ plan, selectedId, onSelect, heat, metric, hour, showHeat, focus }) {
  const segmentsById = useMemo(() => {
    const out = {}
    plan?.routes.forEach((r) => (out[r.id] = riskSegments(r)))
    return out
  }, [plan])

  // Draw the selected route last so it sits on top.
  const routes = plan ? [...plan.routes].sort((a, b) => (a.id === selectedId) - (b.id === selectedId)) : []

  return (
    <MapContainer center={[39.5, -98.35]} zoom={4} preferCanvas className="map" zoomControl>
      <TileLayer
        attribution='&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors'
        url="https://tile.openstreetmap.org/{z}/{x}/{y}.png"
        maxZoom={19}
      />
      <HeatLayer heat={heat} metric={metric} hour={hour} visible={showHeat} />
      <FitToPlan plan={plan} />
      <FlyTo target={focus} />

      {routes.map((r) => {
        const selected = r.id === selectedId
        const color = ROUTE_COLORS[r.id]
        return (
          <Fragment key={r.id}>
            <Polyline
              positions={r.geometry}
              pathOptions={{ color, weight: selected ? 10 : 6, opacity: selected ? 0.9 : 0.45 }}
              eventHandlers={{ click: () => onSelect(r.id) }}
            >
              <Tooltip permanent direction="center" className={`route-label ${selected ? 'sel' : ''}`}>
                {r.recommended ? '★ ' : ''}
                {r.name} · {formatMiles(r.distance_mi)} · {formatDuration(r.duration_s)} · Severe {r.risk_miles.SEVERE.toFixed(0)} mi
              </Tooltip>
            </Polyline>
            {selected &&
              segmentsById[r.id].map((s, i) => (
                <Polyline
                  key={i}
                  positions={s.positions}
                  pathOptions={{ color: s.level ? RISK_COLORS[s.level] : '#adb5bd', weight: 4, opacity: 1 }}
                  interactive={false}
                />
              ))}
            {r.checkpoints.map((c) => (
              <CircleMarker
                key={c.mile}
                center={[c.lat, c.lon]}
                radius={selected ? 7 : 4}
                pathOptions={{
                  color: selected ? '#fff' : color,
                  weight: selected ? 2 : 1,
                  fillColor: c.risk ? RISK_COLORS[c.risk.level] : '#adb5bd',
                  fillOpacity: selected ? 1 : 0.7,
                }}
                eventHandlers={{ click: () => onSelect(r.id) }}
              >
                <Popup>
                  <CheckpointPopup route={r} c={c} />
                </Popup>
              </CircleMarker>
            ))}
            {(() => {
              const pos = truckPosition(r, hour)
              return pos ? (
                <CircleMarker
                  center={pos}
                  radius={selected ? 9 : 6}
                  pathOptions={{ color: '#111', weight: 3, fillColor: color, fillOpacity: 1 }}
                  interactive={false}
                />
              ) : null
            })()}
          </Fragment>
        )
      })}

      {plan && (
        <>
          <CircleMarker center={[plan.origin.lat, plan.origin.lon]} radius={8} pathOptions={{ color: '#111', fillColor: '#fff', fillOpacity: 1, weight: 3 }}>
            <Tooltip>Origin: {plan.origin.label}</Tooltip>
          </CircleMarker>
          <CircleMarker center={[plan.destination.lat, plan.destination.lon]} radius={8} pathOptions={{ color: '#fff', fillColor: '#111', fillOpacity: 1, weight: 3 }}>
            <Tooltip>Destination: {plan.destination.label}</Tooltip>
          </CircleMarker>
        </>
      )}
    </MapContainer>
  )
}
