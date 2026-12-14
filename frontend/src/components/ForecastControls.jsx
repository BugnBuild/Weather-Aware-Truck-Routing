import { useEffect, useRef } from 'react'
import { RISK_COLORS, RISK_LEVELS, formatTime, riskLabel } from '../lib/format'
import { METRICS } from '../lib/heatField'

export default function ForecastControls({
  heat, heatError, heatLoading, hour, setHour, metric, setMetric, playing, setPlaying, showHeat, setShowHeat,
}) {
  const max = heat ? heat.hours.length - 1 : 48
  const timer = useRef(null)

  useEffect(() => {
    if (!playing) return
    timer.current = setInterval(() => {
      setHour((h) => (h >= max ? 0 : h + 1))
    }, 350)
    return () => clearInterval(timer.current)
  }, [playing, max, setHour])

  const stops = METRICS[metric].stops
  return (
    <div className="forecast">
      <div className="forecast-top">
        <button
          className="play"
          onClick={() => setPlaying((p) => !p)}
          disabled={!heat}
          aria-label={playing ? 'Pause' : 'Play forecast'}
        >
          {playing ? '❚❚' : '▶'}
        </button>
        <div className="forecast-time">
          <strong>+{hour} h</strong>
          <span>{heat ? formatTime(heat.hours[hour]) : heatLoading ? 'Loading forecast…' : heatError || 'Plan a trip to load the forecast'}</span>
        </div>
        <select value={metric} onChange={(e) => setMetric(e.target.value)} aria-label="Heatmap layer">
          {Object.entries(METRICS).map(([k, m]) => (
            <option key={k} value={k}>{m.label}</option>
          ))}
        </select>
        <label className="toggle">
          <input type="checkbox" checked={showHeat} onChange={(e) => setShowHeat(e.target.checked)} /> Heatmap
        </label>
      </div>
      <input
        type="range"
        min="0"
        max={max}
        step="1"
        value={hour}
        onChange={(e) => {
          setPlaying(false)
          setHour(Number(e.target.value))
        }}
        disabled={!heat}
        aria-label="Forecast hour after departure"
      />
      <div className="legend">
        {RISK_LEVELS.map((l, i) => (
          <span key={l}>
            <i style={{ background: RISK_COLORS[l] }} />
            {riskLabel(l)}
            {metric !== 'risk' && (
              <em>
                {i === 0 ? `<${stops[1]}` : i === 4 ? `≥${stops[4]}` : `${stops[i]}–${stops[i + 1]}`}
              </em>
            )}
          </span>
        ))}
        {metric !== 'risk' && <span className="unit">{METRICS[metric].unit}</span>}
      </div>
    </div>
  )
}
