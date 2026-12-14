import { useCallback, useRef, useState } from 'react'
import CheckpointTable from './components/CheckpointTable'
import ForecastControls from './components/ForecastControls'
import MapView from './components/MapView'
import RouteCards from './components/RouteCards'
import TripForm from './components/TripForm'
import { autocomplete, fetchHeatmap, planTrip } from './lib/api'
import { localInputToIso } from './lib/format'

export default function App() {
  const [plan, setPlan] = useState(null)
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState('')
  const [selectedId, setSelectedId] = useState(null)
  const [focus, setFocus] = useState(null)

  const [heat, setHeat] = useState(null)
  const [heatLoading, setHeatLoading] = useState(false)
  const [heatError, setHeatError] = useState('')
  const [hour, setHour] = useState(0)
  const [metric, setMetric] = useState('risk')
  const [playing, setPlaying] = useState(false)
  const [showHeat, setShowHeat] = useState(true)

  const ctrlRef = useRef(null)

  const submit = useCallback(async (form) => {
    ctrlRef.current?.abort()
    const ctrl = new AbortController()
    ctrlRef.current = ctrl
    setLoading(true)
    setError('')
    setPlaying(false)
    setHour(0)
    setHeat(null)
    setHeatError('')
    setFocus(null)

    // Fly to the origin region immediately while the plan loads.
    try {
      const geo = await autocomplete(form.origin, ctrl.signal)
      const first = geo?.results?.[0]
      if (first) setFocus({ lat: first.lat, lon: first.lon })
    } catch { /* non-critical */ }

    try {
      const departure = localInputToIso(form.departure)
      const result = await planTrip({ ...form, departure }, ctrl.signal)
      setPlan(result)
      setSelectedId(result.recommended_id)
      setLoading(false)

      // Heatmap loads after the routes are already on screen.
      setHeatLoading(true)
      try {
        const grid = await fetchHeatmap(
          { routes: result.routes.map((r) => r.geometry), departure: result.departure, loadLb: form.loadLb },
          ctrl.signal,
        )
        setHeat(grid)
      } catch (e) {
        if (e.name !== 'AbortError') setHeatError(e.message)
      } finally {
        setHeatLoading(false)
      }
    } catch (e) {
      if (e.name !== 'AbortError') {
        setError(e.message)
        setLoading(false)
      }
    }
  }, [])

  const selected = plan?.routes.find((r) => r.id === selectedId)

  return (
    <div className="app">
      <aside className="sidebar">
        <header>
          <h1>Weather-Aware Truck Routing</h1>
          <p>Three truck routes, scored on forecast weather at the hour you reach each checkpoint.</p>
        </header>
        <TripForm onSubmit={submit} loading={loading} />
        {error && <div className="error" role="alert">{error}</div>}
        {plan && (
          <>
            <div className="recommendation">
              <strong>Recommendation</strong>
              <p>{plan.explanation}</p>
            </div>
            <RouteCards routes={plan.routes} selectedId={selectedId} onSelect={setSelectedId} />
            {selected && <CheckpointTable route={selected} onFocus={setFocus} />}
          </>
        )}
        <footer className="method">
          Ranking: fewest No-Travel miles, then Severe miles, High miles, average risk, and travel time.
          Each mile takes the risk of its nearest checkpoint.
        </footer>
      </aside>
      <main className="map-wrap">
        <MapView
          plan={plan}
          selectedId={selectedId}
          onSelect={setSelectedId}
          heat={heat}
          metric={metric}
          hour={hour}
          showHeat={showHeat}
          focus={focus}
        />
        {loading && <div className="map-loading">Finding routes and reading forecasts…</div>}
        <ForecastControls
          heat={heat}
          heatError={heatError}
          heatLoading={heatLoading}
          hour={hour}
          setHour={setHour}
          metric={metric}
          setMetric={setMetric}
          playing={playing}
          setPlaying={setPlaying}
          showHeat={showHeat}
          setShowHeat={setShowHeat}
        />
      </main>
    </div>
  )
}
