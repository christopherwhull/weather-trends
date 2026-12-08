# Weather Threshold Chart

A local web app for visualizing multi-decade weather trends across multiple stations. Compare daily threshold counts, temperature anomalies, and precipitation trends using free and authenticated NOAA data sources.

![v1.1.2](https://img.shields.io/badge/version-1.1.2-blue)

---

## Features

- **Multi-station comparison** — add stations by name or coordinates, compare side by side
- **Quick Add buttons** — one-click access to major US airports (ORD, MDW, DEN, LAX, JFK, MIA, SEA, ATL, DFW, PHX)
- **Six data sources**
  - **Open-Meteo** — free, no account, daily data back to 1940
  - **GHCND bulk** — official daily station files imported into the local cache, no token
  - **ISD-Lite hourly** — NOAA hourly airport observations, no token (data ends Aug 2025)
  - **NOAA CDO daily (GHCND)** — official NWS/airport stations, raw observed data
  - **GHCN Monthly (GSOM)** — station-level monthly aggregates
  - **nClimDiv** — bias-adjusted climate division data, bias-corrected and homogenized
- **Five daily metrics** — high ≥ threshold, low ≤ threshold, low ≥ threshold, high ≤ threshold, precip ≥ threshold
- **Two hourly metrics** — hours ≤ threshold, hours ≥ threshold (ISD-Lite)
- **Three monthly metrics** — annual temp anomaly (vs 1991–2020 baseline), annual avg monthly high/low, annual precip anomaly
- **Chart overlays** — raw line, 5-yr rolling average, trend line, data dots
- **Statistics table** — period average, peak/mildest year, first→last, trend/yr; monthly-specific stats for GSOM/nClimDiv
- **Local proxy with cache** — CORS bypass for NOAA CDO; responses older than 1 year cached in memory and on disk; cache zipped to `noaa_cache.zip` on shutdown and restored on startup
- **Browser localStorage cache** — avoids re-fetching within a session

---

## Data Sources

| Source | Auth | Coverage | Best for |
|--------|------|----------|----------|
| Open-Meteo | None | Global, 1940+ | Quick exploration, any location |
| GHCND bulk | None (import first) | US + global, 1800s+ | Official daily records without a token |
| ISD-Lite | None | US airports, 1901–Aug 2025 | Hourly temperature counts |
| NOAA GHCND | Token | US + global, 1800s+ | Official daily records, airport stations |
| NOAA GSOM | Token | US + global, 1800s+ | Monthly station aggregates |
| nClimDiv (CAAG) | Token (location lookup only) | Contiguous US, 1895+ | Bias-corrected divisional trends |

A free NOAA API token is available at [www.ncdc.noaa.gov/cdo-web/token](https://www.ncdc.noaa.gov/cdo-web/token).

---

## Architecture

```
Browser (weather-chart.html on :8743)
    │
    └── proxy.py (:8744) — every data source goes through it
            ├── /noaa/*  → NOAA CDO API (token in header)
            ├── /caag/*  → NOAA CAAG divisional API (no auth)
            ├── /ghcnd/* → GHCND bulk data (cache only; fill with import_ghcnd.py)
            ├── /isd/*   → ISD-Lite hourly files on NOAA's S3 bucket (no auth)
            └── /meteo   → Open-Meteo (cached)
                    └── noaa_cache/ (SHA-256-keyed cache, held in memory)
```

### Importing GHCND bulk data

```powershell
python import_ghcnd.py USW00094846 USW00014819   # specific stations
python import_top_airports.py --workers 8          # top 100 US airports
```

### Project manifest

[`project.json`](project.json) lists the commands, ports, files, data sources and cache behavior in machine-readable form, with practical hints and a log of the design choices made while building the app with Claude Code.

---

## License

MIT
