import { RISK_COLORS, RISK_LEVELS, ROUTE_COLORS, formatDuration, formatMiles, formatTime, riskLabel } from '../lib/format'

function RiskBar({ riskMiles, unforecast, total }) {
  return (
    <div className="risk-bar" aria-label="Miles by risk level">
      {RISK_LEVELS.map((l) =>
        riskMiles[l] > 0 ? (
          <span
            key={l}
            style={{ width: `${(riskMiles[l] / total) * 100}%`, background: RISK_COLORS[l] }}
            title={`${riskLabel(l)}: ${riskMiles[l].toFixed(0)} mi`}
          />
        ) : null,
      )}
      {unforecast > 0 && (
        <span style={{ width: `${(unforecast / total) * 100}%`, background: '#adb5bd' }} title="No forecast" />
      )}
    </div>
  )
}

export default function RouteCards({ routes, selectedId, onSelect }) {
  const ordered = [...routes].sort((a, b) => a.rank - b.rank)
  return (
    <div className="route-cards">
      {ordered.map((r) => {
        const m = r.risk_miles
        return (
          <button
            key={r.id}
            className={`route-card ${selectedId === r.id ? 'selected' : ''}`}
            style={{ '--route-color': ROUTE_COLORS[r.id] }}
            onClick={() => onSelect(r.id)}
          >
            <div className="route-card-head">
              <span className="swatch" />
              <strong>{r.name}</strong>
              {r.recommended && <span className="badge">Recommended</span>}
              <span className="rank">#{r.rank}</span>
            </div>
            <div className="route-stats">
              <span>{formatMiles(r.distance_mi)}</span>
              <span>{formatDuration(r.duration_s)}</span>
              <span>Arrive {formatTime(r.arrival)}</span>
            </div>
            <RiskBar riskMiles={m} unforecast={r.unforecast_miles} total={r.distance_mi} />
            <dl className="risk-figures">
              <div><dt>No Travel</dt><dd>{m.NO_TRAVEL.toFixed(0)} mi</dd></div>
              <div><dt>Severe</dt><dd>{m.SEVERE.toFixed(0)} mi</dd></div>
              <div><dt>High</dt><dd>{m.HIGH.toFixed(0)} mi</dd></div>
              <div><dt>Avg risk</dt><dd>{r.avg_risk.toFixed(2)}</dd></div>
            </dl>
            <div className="worst" style={{ color: RISK_COLORS[r.worst_risk] }}>
              Worst checkpoint: {riskLabel(r.worst_risk)}
            </div>
          </button>
        )
      })}
    </div>
  )
}
