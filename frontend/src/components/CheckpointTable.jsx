import { RISK_COLORS, formatTime, riskLabel } from '../lib/format'

export default function CheckpointTable({ route, onFocus }) {
  return (
    <div className="checkpoints">
      <h3>{route.name} checkpoints</h3>
      <div className="checkpoints-scroll">
      <table>
        <thead>
          <tr>
            <th>Mile</th>
            <th>ETA</th>
            <th>Wind</th>
            <th>Rain</th>
            <th>Snow</th>
            <th>Risk</th>
          </tr>
        </thead>
        <tbody>
          {route.checkpoints.map((c) => {
            const level = c.risk?.level
            return (
              <tr key={c.mile} onClick={() => onFocus(c)} title={c.risk?.drivers?.join(', ') || ''}>
                <td>{c.mile.toFixed(0)}</td>
                <td>{formatTime(c.eta)}</td>
                <td>{c.conditions ? `${c.conditions.wind_mph.toFixed(0)} mph` : '–'}</td>
                <td>{c.conditions ? c.conditions.rain_in_hr.toFixed(2) : '–'}</td>
                <td>{c.conditions ? c.conditions.snow_in_hr.toFixed(2) : '–'}</td>
                <td>
                  <span className="pill" style={{ background: level ? RISK_COLORS[level] : '#adb5bd' }}>
                    {riskLabel(level)}
                  </span>
                </td>
              </tr>
            )
          })}
        </tbody>
      </table>
      </div>
      <p className="hint">Rain and snow in inches per hour. Click a row to show it on the map.</p>
    </div>
  )
}
