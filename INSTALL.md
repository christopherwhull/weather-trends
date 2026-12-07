# Installation Guide

## Requirements

- **Python 3.8+** — for the local proxy server
- A modern browser (Chrome, Firefox, Edge, Safari)
- A NOAA API token if using NOAA data sources (free — see below)

---

## 1. Get the files

```bash
git clone https://github.com/christopherwhull/weather-trends.git
cd weather-trends
```

Or download the ZIP from GitHub and unzip it.

---

## 2. Get a NOAA API token (optional)

Required only for NOAA CDO daily, GSOM monthly, and nClimDiv sources. Open-Meteo works without one.

1. Go to [www.ncdc.noaa.gov/cdo-web/token](https://www.ncdc.noaa.gov/cdo-web/token)
2. Enter your email address and submit
3. NOAA emails a token within a few minutes
4. Keep it — you will paste it into the app's token field

---

## 3. Start the proxy

The proxy handles CORS for NOAA's API and caches responses to disk.

**Windows (PowerShell):**
```powershell
python proxy.py
```

**Mac / Linux:**
```bash
python3 proxy.py
```

Expected output:
```
NOAA proxy running on http://localhost:8744
Disk cache: /path/to/weather-trends/noaa_cache
Caching responses with enddate before 2024-12-07
```

Leave this terminal open while using the app. The proxy must be running whenever you fetch NOAA or nClimDiv data.

---

## 4. Start the web server

Open a **second terminal** in the same folder:

**Windows (PowerShell):**
```powershell
python -m http.server 8743
```

**Mac / Linux:**
```bash
python3 -m http.server 8743
```

---

## 5. Open the app

Navigate to [http://localhost:8743/weather-chart.html](http://localhost:8743/weather-chart.html)

---

## 6. First use

1. **Select a data source** from the dropdown (Open-Meteo requires no token)
2. **Add a station** — click a Quick Add button, or type a city name and click Search, or enter coordinates manually
3. **Set the year range** and metric
4. **Paste your NOAA token** into the token field (if using a NOAA source) — it is saved to localStorage automatically
5. Click **Fetch & Draw**

---

## Proxy disk cache

Fetched NOAA responses are cached in the `noaa_cache/` folder next to `proxy.py`:

- **NOAA CDO data** is cached when the request end date is more than 1 year ago (historical data never changes)
- **CAAG/nClimDiv data** is always cached
- Cache files are keyed by a SHA-256 hash of the request URL
- To clear the cache: delete the contents of `noaa_cache/`

---

## Troubleshooting

| Symptom | Fix |
|---------|-----|
| "CAAG returned non-JSON" | Proxy is not running — start `proxy.py` |
| "No NOAA token" | Paste your token into the token field |
| "No USW station found" | Expand the search area or try a nearby city |
| Bars show wrong location | nClimDiv: verify the division label in the legend matches the expected state |
| HTTP 400 from NOAA | Date range too large; the app handles this automatically by chunking |
| Old data after editing files | Hard-refresh the browser (Ctrl+Shift+R / Cmd+Shift+R) |

---

## Updating

```bash
git pull
```

Then restart both the proxy and the web server.
