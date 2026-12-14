const BASE = (import.meta.env.VITE_API_BASE || '').replace(/\/$/, '')

async function request(path, options = {}) {
  let resp
  try {
    resp = await fetch(`${BASE}${path}`, {
      headers: { 'Content-Type': 'application/json' },
      ...options,
    })
  } catch {
    throw new Error('Cannot reach the server. Check your connection and try again.')
  }
  let data = null
  try {
    data = await resp.json()
  } catch {
    /* non-JSON error page */
  }
  if (!resp.ok) {
    throw new Error(data?.error || `Server error (${resp.status}).`)
  }
  return data
}

export function planTrip({ origin, destination, departure, loadLb, intervalMi }, signal) {
  return request('/api/plan/', {
    method: 'POST',
    signal,
    body: JSON.stringify({
      origin,
      destination,
      departure,
      load_lb: Number(loadLb),
      interval_mi: Number(intervalMi),
    }),
  })
}

export function fetchHeatmap({ routes, departure, loadLb }, signal) {
  return request('/api/heatmap/', {
    method: 'POST',
    signal,
    body: JSON.stringify({ routes, departure, load_lb: Number(loadLb) }),
  })
}

export function autocomplete(q, signal) {
  return request(`/api/autocomplete/?q=${encodeURIComponent(q)}`, { signal })
}
