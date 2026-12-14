# Weather-Aware Truck Routing

A React + Django app that helps a truck driver choose the safest route. It compares three truck routes on forecast weather **at the hour the truck reaches each checkpoint**, applies the brief's wind, rain, snow and load rules, and recommends one route.

- **Live app:** _add your Vercel URL here_
- **API:** _add your Render URL here_
- **Walkthrough:** _add your Loom link here_

## What it does

1. The driver enters origin, destination, departure time, load weight and a checkpoint interval (10, 25 or 50 mi).
2. The backend gets **3 heavy-goods-vehicle routes** from OpenRouteService.
3. Along each route it places a checkpoint every N miles, plus the destination, and works out the **ETA at each one** from the route's own per-step timing.
4. For each checkpoint it reads the Open-Meteo hourly forecast **for that ETA hour** and classifies wind, rain, snow and load risk.
5. It adds up miles per risk level, ranks the routes and explains the choice.
6. The map shows all three routes with summary labels, risk-coloured checkpoints with ETA popups, a risk-coloured line for the selected route, and a **0–48 h weather heatmap** over the trip corridor. The slider also moves a marker showing where each truck would be at that hour.

## Architecture

```
frontend/ (React 19 + Vite + react-leaflet)          backend/ (Django, stateless JSON API)
  TripForm ──POST /api/plan/────────────────────────▶  views.plan
  RouteCards, CheckpointTable, MapView                    ├─ ors.py       geocode + 3 HGV routes (+ forced detours)
  HeatLayer ◀──POST /api/heatmap/ (after routes draw)─    ├─ planner.py   checkpoints, ETAs, risk miles, ranking
  ForecastControls (slider / play / layer)                ├─ weather.py   Open-Meteo, batched + cached, unit conversion
                                                          ├─ risk.py      the brief's rules (pure, unit tested)
                                                          └─ heatmap.py   corridor grid × 49 hours
```

| API | Purpose | Key |
|---|---|---|
| [OpenRouteService](https://openrouteservice.org) | Geocoding, autocomplete, `driving-hgv` directions | Free key required |
| [Open-Meteo](https://open-meteo.com) | Hourly wind, gusts, rain, showers, snowfall (16 days) | None |

## Risk rules (`backend/routing/risk.py`)

| Condition | Low | Moderate | High | Severe | No Travel |
|---|---|---|---|---|---|
| Wind (mph) | < 25 | 25–34 | 35–44 | 45–54 | ≥ 55 |
| Rain (in/hr) | < 0.10 | 0.10–0.25 | 0.25–0.50 | 0.50–1.00 | > 1.00 |
| Snow (in/hr) | < 0.5 | 0.5–1.0 | 1.0–2.0 | 2.0–3.0 | > 3.0 |

Load rules: ≥ 55 mph is No Travel for any load; 45–54 mph with more than 30,000 lb is No Travel; 35–44 mph with more than 40,000 lb is Severe.

A checkpoint's risk is the **worst** of wind, rain, snow and the load rule. The popup lists which factor drove it.

**Shared band edges:** the brief's bands share edges (0.25 is in both Moderate and High). Lower bounds are inclusive, so an edge value goes to the more cautious band. The No-Travel rows written as "> 1.00" and "> 3.0" stay strictly greater-than, as written. "More than 30,000 lb" means exactly 30,000 lb does not trigger the rule.

## Recommendation (`backend/routing/planner.py`)

- **Risk miles:** each mile of road takes the risk of its **nearest checkpoint**. A checkpoint covers half the gap back to the previous one and half the gap forward to the next, so a 10-mile interval gives finer detail than 50.
- **Average risk:** a distance-weighted mean of Low = 0 … No Travel = 4.
- **Ranking**, following the brief: fewest **Severe** miles, then fewest **High** miles, then lowest **average risk**, then shortest **travel time**. No-Travel miles are worse than Severe, so they are compared first. Any route that crosses a No-Travel zone ranks below every route that doesn't.
- The UI explains the result in plain language, e.g. *"Route B is recommended: Route A crosses 50 mi of No-Travel conditions; Route C has a higher average risk (0.06 vs 0.00)."* When every route has No-Travel miles, it suggests using the slider to find a later departure window.

## Design decisions

- **ETAs per checkpoint come from ORS step durations**, spread over each step's vertices by distance and rescaled to the official route time. Slow city legs get more time than the same length of interstate, which a constant average speed would miss.
- **Always 3 routes.** ORS returns alternatives only for some trips. When it returns fewer than 3 distinct routes, the backend forces detours through a waypoint offset 12 % (then 25 %) left and right of the midpoint, and drops near-duplicates (within 1 % on both distance and time).
- **Weather calls are batched and cached.** Checkpoints are rounded to about 1 km and fetched 50 locations per request. Each location's full 16-day series is cached for 30 minutes, so changing the interval or re-planning is close to free.
- **Units are converted in code** (km/h → mph, mm → in, cm of snow → in). Rain is `rain + showers` per hour.
- **The heatmap is smooth and fast.** The backend sends a corridor grid (at most 180 points) with all 49 hours in one response. The browser blends the grid into a Mercator-aligned image with Gaussian-weighted interpolation and fades it out at the corridor edge. It pre-renders every hour in idle time, so dragging the slider through all 49 hours takes about 200 ms in total. The heatmap loads *after* the routes are drawn, so the main result is never kept waiting.
- **One colour scale throughout.** The wind, rain and snow layers map their raw values onto the same Low → No Travel thresholds, so the heatmap colours mean the same as the checkpoint colours. The "Risk" layer includes the load rule.
- **Canvas rendering** (`preferCanvas`) keeps hundreds of checkpoints and route segments responsive.

## Assumptions and limits

- Sustained 10 m wind is used for the thresholds. Gusts are shown but not scored, because the brief gives one wind figure.
- Forecasts cover about 16 days, so a departure must be within about 14 days, and the trip must end inside the forecast.
- The truck is assumed to drive continuously. Hours-of-service breaks are not modelled.
- ORS does not apply weight restrictions, since the brief gives only cargo weight, not gross vehicle weight.
- Open-Meteo's free tier is for non-commercial use. A production version would use a commercial weather plan.

## Run locally

Requirements: Python 3.12+, Node 20+, and a free [OpenRouteService key](https://openrouteservice.org/dev/#/signup).

```bash
# Backend
cd backend
python -m venv .venv && source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env          # then paste your ORS key into .env
python manage.py runserver    # http://127.0.0.1:8000/api/health/

# Frontend (second terminal)
cd frontend
npm install
npm run dev                   # http://localhost:5173 (proxies /api to Django)
```

## Tests

```bash
cd backend && python manage.py test routing
```

22 tests cover every risk band and edge, the load rules, combined risk, nearest-checkpoint mile accounting, the ranking order, the explanation text, ETA parsing from ORS steps, an end-to-end plan where a storm reaches only the later checkpoints, and the API's validation and heatmap shape. The routing and weather APIs are mocked.

## Deploy

**API on Render**

1. Push this repo to GitHub.
2. In Render, choose New → Blueprint, pick the repo, and it will read `render.yaml`.
3. Set `ORS_API_KEY` when prompted.
4. Check `https://<service>.onrender.com/api/health/` returns `{"ok": true}`.

**Frontend on Vercel**

1. Import the repo, set the Root Directory to `frontend`, and keep the Vite preset.
2. Add an environment variable `VITE_API_BASE` set to the Render URL, then deploy.
3. The API already allows CORS from any `*.vercel.app` origin. For a custom domain, add it to `CORS_ALLOWED_ORIGINS` on Render.

Render's free tier sleeps when idle, so the first request after a pause can take about 30 seconds.

## Project layout

```
backend/
  config/            settings (env-driven), urls
  routing/           risk.py, geo.py, ors.py, weather.py, planner.py, heatmap.py, views.py
  routing/tests/     test_risk.py, test_planner.py, test_api.py
frontend/src/
  App.jsx            state + data flow
  components/        TripForm, PlaceInput, RouteCards, CheckpointTable, MapView, HeatLayer, ForecastControls
  lib/               api.js, format.js, heatField.js
docs/LOOM_SCRIPT.md  walkthrough outline
```
