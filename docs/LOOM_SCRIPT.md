# Loom walkthrough outline (about 7 minutes)

Speak in your own words. This is just the order to follow.

**1. Intro (30 s)**
What the app does in one sentence. The stack: React + Vite + Leaflet, a Django API, OpenRouteService, Open-Meteo.

**2. Live demo (2.5 min)**
- Enter Denver → Salt Lake City, a departure time, 42,000 lb, 25 mi. Click "Find safest route".
- Read the recommendation box aloud and point to the route cards: miles by risk level, average risk, arrival time.
- Click a checkpoint on the map and show the ETA, wind, rain, snow and the factor that drove the risk.
- Switch routes, either from a card or on the map. The selected route is coloured by risk.
- Switch the interval to 10 mi and re-plan to show finer detail (weather is cached, so it's quick).
- Change the load to 25,000 lb and show how the load rules change the result when it's windy.

**3. Heatmap (1 min)**
Drag the slider from 0 to 48 h, then press play. Show the truck markers moving along each route in time. Switch the layer between Risk, Wind, Rain and Snow, and point out that the colours match the checkpoint colours.

**4. Code tour (2.5 min)**
- `risk.py`: the brief's table as data, the boundary convention, and the load rules.
- `planner.py`: ETAs from ORS step timing, nearest-checkpoint risk miles, and the ranking key `(No Travel, Severe, High, avg risk, time)`.
- `ors.py`: how it guarantees 3 routes with forced detours.
- `weather.py`: batching, caching and unit conversion.
- `heatField.js`: Gaussian interpolation, Mercator alignment, and pre-rendering every hour so the slider is instant.
- Run `python manage.py test routing` and show 22 passing tests.

**5. Trade-offs and next steps (30 s)**
Gusts are shown but not scored, driver breaks are not modelled, and the free weather tier has limits. Next steps would be a departure-time optimiser and caching in Redis.
