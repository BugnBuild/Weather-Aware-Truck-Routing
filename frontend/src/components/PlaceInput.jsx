import { useEffect, useId, useState } from 'react'
import { autocomplete } from '../lib/api'

// Text input with address suggestions (debounced, cancelled on each keystroke).
export default function PlaceInput({ label, value, onChange, placeholder }) {
  const listId = useId()
  const [options, setOptions] = useState([])

  useEffect(() => {
    if (!value || value.trim().length < 3) return
    const ctrl = new AbortController()
    const t = setTimeout(() => {
      autocomplete(value, ctrl.signal)
        .then((d) => setOptions(d.results || []))
        .catch(() => {})
    }, 300)
    return () => {
      clearTimeout(t)
      ctrl.abort()
    }
  }, [value])

  return (
    <label className="field">
      <span>{label}</span>
      <input
        list={listId}
        value={value}
        placeholder={placeholder}
        onChange={(e) => onChange(e.target.value)}
        autoComplete="off"
        required
      />
      <datalist id={listId}>
        {(value && value.trim().length >= 3 ? options : []).map((o) => (
          <option key={`${o.lat},${o.lon}`} value={o.label} />
        ))}
      </datalist>
    </label>
  )
}
