# Weather-Aware Truck Routing

A React + Django app that helps a truck driver pick the safest route. It fetches three route options, checks the forecast at each checkpoint **for the time the truck will reach it**, scores the weather against the risk and load rules, and recommends a route that balances weather risk against travel time.

- **Live app:** https://truck-routing-web-t8wo.onrender.com (API: https://truck-routing-api-j69p.onrender.com/api/health/; the free API sleeps when idle, so the first request can take ~50 s)
- **Walkthrough (Loom):** _add link_

![Stack](https://img.shields.io/badge/stack-Django%205%20%C2%B7%20DRF%20%C2%B7%20React%2019%20%C2%B7%20Leaflet-0b5d6e)

---

## What it does

| Requirement | Where |
|---|---|
| Origin, destination, departure time, load weight | `frontend/src/components/TripForm.tsx` (place autocomplete, 10 / 25 / 50 mi checkpoint interval) |
| 3 route options from a routing API | `backend/planner/clients/osrm.py` |
| Weather every 10 / 25 / 50 mi at the **ETA** | `backend/planner/domain/track.py`, `services/trip_planner.py`, `domain/forecast.py` |
| Risk from the threshold table and load rules | `backend/planner/domain/risk.py` |
| Best route: weather risk vs. travel time | `backend/planner/domain/recommend.py` |
| Map with routes, checkpoints, risk, ETAs, summaries | `frontend/src/components/map/*`, `RouteList.tsx`, `CheckpointTable.tsx` |
| Corridor heatmap with a 0–48 h slider | `backend/planner/services/corridor.py`, `heatmap.py`, `frontend/src/lib/FieldHeatLayer.ts` |

All third-party services are free and need no API keys:

| Purpose | Service |
|---|---|
| Routing | [OSRM](https://project-osrm.org/) public server |
| Geocoding / autocomplete | [Photon](https://photon.komoot.io/) (OpenStreetMap data) |
| Hourly forecast | [Open-Meteo](https://open-meteo.com/) |
| Basemap | Esri Light Gray Canvas |

---

## How the logic works

### 1. Routes
OSRM is asked for up to three alternatives. It often returns fewer, so the missing options come from routing **through a via point** pushed sideways from the middle of the main route (±15% and then ±30% of the trip length). A candidate is kept only if:
- it takes at most 1.6× the fastest route's time (no absurd detours), and
- at least 20% of it runs on different roads from the routes already kept (compared on a coarse grid).

The cards label each route as either a router alternative or a via-point alternative.

### 2. Truck travel time
OSRM's public server only has a car profile. Each road segment keeps OSRM's own time, **except that no segment is driven faster than 65 mph** (`TRUCK_MAX_SPEED_MPH`). This keeps congestion and slow roads from the router while making interstate segments realistic for a truck.

### 3. Checkpoints and ETAs
The route polyline becomes a **track** with cumulative miles and cumulative seconds at every vertex. Checkpoints sit at mile 0, N, 2N, … and at the destination, where N is 10, 25 or 50. Each checkpoint's position and ETA are interpolated along the track. A marker less than N/4 from the destination is dropped, so the last two checkpoints don't sample the same spot.

### 4. Weather at the ETA
All checkpoints of all three routes are fetched together. Points are snapped to a 0.05° grid (about the forecast model's resolution), de-duplicated, and batched 100 locations per request.

**Why the browser fetches the forecast.** Open-Meteo's free tier limits requests per IP address, and free hosting shares one outbound IP among many apps. On Render that IP had already used up its daily quota (`Daily API request limit exceeded`). So the server never calls Open-Meteo itself. Instead the API acts as a relay (`planner/clients/open_meteo.py`, `frontend/src/api/client.ts`):

1. `POST /api/plan/` works out the routes and checkpoints, and answers `{"weather_requests": [url, …]}` with the exact Open-Meteo URLs it needs.
2. The browser fetches those URLs from the visitor's own IP and posts the same request again with `{"forecasts": {url: response}}`.
3. The API parses the responses and does all the sampling, risk scoring and ranking. The browser only relays data; no weather logic lives in the frontend.

Routes are cached on the server, so the second call doesn't hit the router again. `/api/heatmap/` uses the same relay.

Open-Meteo reports precipitation as the **total for the hour ending at the timestamp**, and wind as an instantaneous value. For a truck passing at 14:20:
- **rain and snow** come from the 15:00 value (the 14:00–15:00 hour, which contains 14:20);
- **wind** is linearly interpolated between the 14:00 and 15:00 values.

Rain is `rain + showers` (all liquid precipitation). Snow is the hourly snowfall depth. Both are converted to inches.

### 5. Risk rules
Thresholds from the brief, with edges going to the riskier band. The brief writes the top rain and snow bands as "0.50–1.00" and ">1.00", so exactly 1.00 in/hr is still Severe.

| | Low | Moderate | High | Severe | No Travel |
|---|---|---|---|---|---|
| Wind (mph) | < 25 | 25 – < 35 | 35 – < 45 | 45 – < 55 | ≥ 55 |
| Rain (in/hr) | < 0.10 | 0.10 – < 0.25 | 0.25 – < 0.50 | 0.50 – 1.00 | > 1.00 |
| Snow (in/hr) | < 0.5 | 0.5 – < 1.0 | 1.0 – < 2.0 | 2.0 – 3.0 | > 3.0 |

Load rules change the **wind** level before combining:
- ≥ 55 mph → No Travel (any load);
- 45–54 mph with load **over** 30,000 lb → No Travel;
- 35–44 mph with load **over** 40,000 lb → Severe.

The checkpoint's level is the worst of wind, rain and snow. The popup and table show which factor drove it, and when a load rule applied.

### 6. Miles at each level
Each checkpoint covers the road **nearer to it than to any other checkpoint**: half-way to the previous checkpoint and half-way to the next. Summing those stretches gives Severe / High / … miles. The distance-weighted mean of levels (Low 0 … No Travel 4) is the **average risk**. The map colours the selected route the same way, so the line, the risk strip on each card, and the mileage figures always agree.

### 7. Recommendation
The brief's order of preference, applied as a sieve (`domain/recommend.py`):

0. fewest **No Travel** miles (stricter than Severe: a route through a No Travel zone never beats one with only Severe miles);
1. fewest **Severe** miles;
2. fewest **High** miles;
3. lowest **average risk**;
4. shortest **travel time**.

At each step, routes worse than the best by more than a small tolerance are dropped: 1 mile for mileage, 0.1 for average risk. That tolerance is what balances risk against time. A 0.3-mile or 0.02-point difference shouldn't cost a driver three extra hours, so near-ties go on to the next criterion and eventually to travel time. The UI explains the result, e.g. *"Beats Route C on fewest High miles (0 mi vs 25 mi)"*.

### 8. Corridor heatmap (0–48 h)
- **Grid:** each route is walked at a spacing scaled to the trip length (~40 steps). At each step the backend also samples ±½ and ±1 corridor half-widths sideways, perpendicular to the direction of travel. Points that fall in the same grid cell are merged, capped at 450.
- **Data:** one request returns all 49 hours of risk (including load rules), wind, rain and snow for every point. Moving the slider **never touches the network**.
- **Rendering:** a custom Leaflet canvas layer (`FieldHeatLayer.ts`). Each sample spreads its value with a Gaussian kernel, and each pixel shows the **weighted average** of nearby samples, classified into the same five risk colours. This is a true interpolated field: overlapping points don't add up as they would in a density heatmap. The field is computed on a coarse grid with a separable kernel and scaled up with bilinear smoothing. Values are also interpolated **between hours**, so playback is continuous.
- **Measured:** a slider update (React render, trucks and heatmap) takes a median **~7 ms** in the production build, comfortably within a 60 fps frame.
- **Trucks on the timeline:** a marker per route shows where that truck is at the slider time. Clicking a checkpoint row flies to it, opens its forecast and moves the slider to its ETA, so the heatmap and the checkpoint's data line up.

---

## Assumptions and limitations

- **No hours-of-service breaks.** ETAs assume continuous driving. Adding the 30-minute break after 8 h and the 10-hour reset after 11 h would be a small extension of the `Track` timing.
- **Car-profile routing.** The public OSRM server doesn't know about truck restrictions (bridge heights, hazmat routes). The 65 mph cap approximates truck speed only.
- **Sustained wind is what gets scored.** Gusts are shown for context but not scored, matching the single "Wind" row in the brief.
- **Forecast horizon.** Departures can be up to 7 days ahead, so even long trips stay within Open-Meteo's 16-day forecast. Checkpoints without forecast data show as "No data" and are left out of the average.
- **Public free services** have rate limits. Requests are cached and de-duplicated, and Open-Meteo is called from the visitor's browser (see section 4). Errors from these services show as clear messages rather than crashes.

---

## Run locally

Requirements: Python 3.12+, Node 20+.

```bash
# API: http://127.0.0.1:8000
cd backend
python -m venv .venv
.venv/Scripts/activate        # Windows; on macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt
python manage.py runserver
```

```bash
# Web: http://localhost:5173 (proxies /api to the Django server)
cd frontend
npm install
npm run dev
```

### Tests

```bash
cd backend && python manage.py test planner      # 43 tests: risk rules, ETA, exposure, ranking, weather relay, API (network stubbed)
cd frontend && npm test                           # threshold mirror, timeline interpolation
cd frontend && npm run build                      # strict TypeScript + production bundle
```

## Deploy (Render)

`render.yaml` is a Blueprint with two services:

1. **truck-routing-api** – Django with Gunicorn (`/api/health/` health check).
2. **truck-routing-web** – the Vite build served as a static site, with SPA rewrites.

After the first deploy, set `CORS_ALLOWED_ORIGINS` on the API to the web URL, and `VITE_API_BASE_URL` on the web service to the API URL, then redeploy the web service. The free API service sleeps when idle, so the frontend pings `/api/health/` on load to wake it while the user fills in the form.

## Project layout

```
backend/
  config/                 settings (env-driven), urls, wsgi
  planner/
    domain/               pure logic, no I/O: risk, geo, track, exposure, forecast, recommend
    clients/              OSRM, Photon, Open-Meteo, shared HTTP (retry + cache)
    services/             trip_planner (orchestration), corridor, heatmap
    serializers.py        request validation
    views.py, urls.py     /api/plan/, /api/heatmap/, /api/geocode/, /api/health/
    tests/
frontend/src/
  api/                    typed client and response types
  components/             form, route cards, checkpoint table
  components/map/         map, route and checkpoint layers, trucks, timeline, heatmap wrapper
  lib/                    risk scale, canvas heat layer, timeline interpolation, formatting
```
