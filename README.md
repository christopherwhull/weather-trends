# Weather Threshold Chart

A local web app for visualizing multi-decade weather trends across multiple stations. Compare daily threshold counts, temperature anomalies, and precipitation trends using free and authenticated NOAA data sources.

![v1.0](https://img.shields.io/badge/version-1.0-blue)

---

## Features

- **Multi-station comparison** — add stations by name or coordinates, compare side by side
- **Quick Add buttons** — one-click access to major US airports (ORD, MDW, DEN, LAX, JFK, MIA, SEA, ATL, DFW, PHX)
- **Four data sources**
  - **Open-Meteo** — free, no account, daily data back to 1940
  - **NOAA CDO daily (GHCND)** — official NWS/airport stations, raw observed data
  - **GHCN Monthly (GSOM)** — station-level monthly aggregates
  - **nClimDiv** — bias-adjusted climate division data, bias-corrected and homogenized
- **Five daily metrics** — high ≥ threshold, low ≤ threshold, low ≥ threshold, high ≤ threshold, precip ≥ threshold
- **Three monthly metrics** — annual temp anomaly (vs 1991–2020 baseline), annual avg monthly high/low, annual precip anomaly
- **Chart overlays** — raw line, 5-yr rolling average, trend line, data dots
- **Statistics table** — period average, peak/mildest year, first→last, trend/yr; monthly-specific stats for GSOM/nClimDiv
- **Local proxy with disk cache** — CORS bypass for NOAA CDO; responses older than 1 year cached to disk; CAAG responses always cached
- **Browser localStorage cache** — avoids re-fetching within a session

---

## Data Sources

| Source | Auth | Coverage | Best for |
|--------|------|----------|----------|
| Open-Meteo | None | Global, 1940+ | Quick exploration, any location |
| NOAA GHCND | Token | US + global, 1800s+ | Official daily records, airport stations |
| NOAA GSOM | Token | US + global, 1800s+ | Monthly station aggregates |
| nClimDiv (CAAG) | Token (location lookup only) | Contiguous US, 1895+ | Bias-corrected divisional trends |

A free NOAA API token is available at [www.ncdc.noaa.gov/cdo-web/token](https://www.ncdc.noaa.gov/cdo-web/token).

---

## Architecture

```
Browser (weather-chart.html on :8743)
    │
    ├── Open-Meteo API ──────────────────── direct (CORS-open)
    │
    └── proxy.py (:8744)
            ├── /noaa/* → NOAA CDO API (token in header)
            └── /caag/* → NOAA CAAG divisional API (no auth)
                    └── noaa_cache/ (SHA-256-keyed disk cache)
```

---

## License

MIT
