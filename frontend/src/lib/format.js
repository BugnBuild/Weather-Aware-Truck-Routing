export const RISK_LEVELS = ['LOW', 'MODERATE', 'HIGH', 'SEVERE', 'NO_TRAVEL']

export const RISK_COLORS = {
  LOW: '#2f9e44',
  MODERATE: '#f2c200',
  HIGH: '#f76707',
  SEVERE: '#e03131',
  NO_TRAVEL: '#7b1fa2',
}

export const ROUTE_COLORS = ['#1c7ed6', '#0ca678', '#ae3ec9']

export function riskLabel(level) {
  if (!level) return 'No forecast'
  return level === 'NO_TRAVEL' ? 'No Travel' : level[0] + level.slice(1).toLowerCase()
}

export function formatDuration(seconds) {
  const mins = Math.round(seconds / 60)
  const h = Math.floor(mins / 60)
  const m = mins % 60
  return h ? `${h} h ${String(m).padStart(2, '0')} m` : `${m} m`
}

const timeFmt = new Intl.DateTimeFormat(undefined, {
  weekday: 'short',
  hour: 'numeric',
  minute: '2-digit',
})

export function formatTime(iso) {
  return timeFmt.format(new Date(iso))
}

export function formatMiles(mi) {
  return `${Math.round(mi).toLocaleString()} mi`
}

// <input type="datetime-local"> value -> ISO string with the browser's offset
export function localInputToIso(value) {
  const d = new Date(value)
  const off = -d.getTimezoneOffset()
  const sign = off >= 0 ? '+' : '-'
  const pad = (n) => String(Math.floor(Math.abs(n))).padStart(2, '0')
  return `${value.length === 16 ? value + ':00' : value}${sign}${pad(off / 60)}:${pad(off % 60)}`
}

export function defaultDeparture() {
  const d = new Date(Date.now() + 60 * 60 * 1000)
  d.setMinutes(0, 0, 0)
  const pad = (n) => String(n).padStart(2, '0')
  return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}T${pad(d.getHours())}:00`
}
