import { useState } from 'react'
import { defaultDeparture } from '../lib/format'
import PlaceInput from './PlaceInput'

const EXAMPLES = [
  { origin: 'Denver, CO', destination: 'Salt Lake City, UT', loadLb: 42000 },
  { origin: 'Chicago, IL', destination: 'Minneapolis, MN', loadLb: 28000 },
  { origin: 'Mumbai, India', destination: 'Pune, India', loadLb: 35000 },
  { origin: 'Delhi, India', destination: 'Jaipur, India', loadLb: 28000 },
]

// Known destination suffixes that suggest a country/region.
const REGION_HINTS = [
  [/\bindia\b/i, 'India'],
  [/\busa\b|\bUnited States\b|, [A-Z]{2}$/i, 'USA'],
  [/\buk\b|\bUnited Kingdom\b|\bengland\b/i, 'UK'],
  [/\baustralia\b/i, 'Australia'],
]

function detectRegion(text) {
  for (const [re, label] of REGION_HINTS) {
    if (re.test(text)) return label
  }
  return null
}

export default function TripForm({ onSubmit, loading }) {
  const [form, setForm] = useState({
    origin: EXAMPLES[0].origin,
    destination: EXAMPLES[0].destination,
    departure: defaultDeparture(),
    loadLb: EXAMPLES[0].loadLb,
    intervalMi: 25,
  })

  const set = (key) => (value) => setForm((f) => ({ ...f, [key]: value }))

  // When origin changes, clear the destination if it looks like a different region.
  const setOrigin = (value) => {
    setForm((f) => {
      const originRegion = detectRegion(value)
      const destRegion = detectRegion(f.destination)
      const mismatch = originRegion && destRegion && originRegion !== destRegion
      return { ...f, origin: value, destination: mismatch ? '' : f.destination }
    })
  }

  return (
    <form
      className="trip-form"
      onSubmit={(e) => {
        e.preventDefault()
        onSubmit(form)
      }}
    >
      <PlaceInput label="Origin" value={form.origin} onChange={setOrigin} placeholder="City, address or lat,lon" />
      <PlaceInput label="Destination" value={form.destination} onChange={set('destination')} placeholder="City, address or lat,lon" />
      <div className="row">
        <label className="field">
          <span>Departure</span>
          <input
            type="datetime-local"
            value={form.departure}
            onChange={(e) => set('departure')(e.target.value)}
            required
          />
        </label>
        <label className="field narrow">
          <span>Load (lb)</span>
          <input
            type="number"
            min="0"
            max="120000"
            step="500"
            value={form.loadLb}
            onChange={(e) => set('loadLb')(e.target.value)}
            required
          />
        </label>
      </div>
      <div className="field">
        <span>Weather checkpoint every</span>
        <div className="segmented" role="radiogroup" aria-label="Checkpoint interval">
          {[10, 25, 50].map((mi) => (
            <button
              type="button"
              key={mi}
              role="radio"
              aria-checked={form.intervalMi === mi}
              className={form.intervalMi === mi ? 'active' : ''}
              onClick={() => set('intervalMi')(mi)}
            >
              {mi} mi
            </button>
          ))}
        </div>
      </div>
      <button className="primary" type="submit" disabled={loading}>
        {loading ? 'Planning…' : 'Find safest route'}
      </button>
      <div className="examples">
        Try:{' '}
        {EXAMPLES.map((ex) => (
          <button
            type="button"
            className="link"
            key={ex.origin}
            onClick={() => setForm((f) => ({ ...f, ...ex }))}
          >
            {ex.origin.split(',')[0]} → {ex.destination.split(',')[0]}
          </button>
        ))}
      </div>
    </form>
  )
}
