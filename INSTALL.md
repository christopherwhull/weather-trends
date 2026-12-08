# Installation Guide

## Requirements

- **Python 3.8+** — for the local proxy and the import scripts (standard library only, nothing to `pip install`)
- A modern browser (Chrome, Firefox, Edge, Safari)
- **Node.js** — optional, only to run the tests
- A NOAA API token — only for the NOAA CDO, GSOM and nClimDiv sources (free — see below)

---

## 1. Get the files

```bash
git clone https://github.com/christopherwhull/weather-trends.git
cd weather-trends
```

Or download the ZIP from GitHub and unzip it.

---

## 2. Get a NOAA API token (optional)

Required only for **NOAA CDO daily**, **GHCN Monthly (GSOM)** and **nClimDiv**. Open-Meteo, GHCND bulk and ISD-Lite hourly work without one.

1. Go to [www.ncdc.noaa.gov/cdo-web/token](https://www.ncdc.noaa.gov/cdo-web/token)
2. Enter your email address and submit
3. NOAA emails a token within a few minutes
4. Keep it — you will paste it into the app's token field

---

## 3. Start the proxy

The proxy handles CORS for NOAA's API, fetches ISD-Lite hourly data, serves imported GHCND bulk data, and caches responses.

**Windows (PowerShell):**
```powershell
python proxy.py
```

**Mac / Linux:**
```bash
python3 proxy.py
```

Expected output on a fresh install:
```
  Loaded 0 cache entries (0 MB) in 0.0s
NOAA proxy running on http://localhost:8744
Disk cache: C:\path\to\weather-trends\noaa_cache
Caching responses with enddate before 2025-12-08
Thread pool: 10 workers
```

The date is one year before today. If `noaa_cache.zip` exists and the `noaa_cache/` folder is empty, the proxy first restores the cache from the zip.

Leave this terminal open while using the app. **Stop the proxy with Ctrl+C** — that saves the cache to `noaa_cache.zip`.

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

**Windows shortcut:** `launch.bat` does steps 3–5 for you: it opens the proxy in its own window, starts the web server, and opens the app in your browser.

---

## 5. Open the app

Navigate to [http://localhost:8743/](http://localhost:8743/) — it redirects to `weather-chart.html`.

---

## 6. First use

1. **Select a data source** from the dropdown (Open-Meteo and ISD-Lite need no setup)
2. **Add a station** — click a Quick Add button, or type an ICAO code or city name, or enter coordinates
3. **Set the year range** and metric
4. **Paste your NOAA token** into the token field (NOAA CDO, GSOM and nClimDiv only) — it is saved in the browser automatically
5. Click **Fetch & Draw**

The first fetch of a long year range can take up to a minute; after that it comes from the cache.

---

## 7. Import GHCND bulk data (optional)

The **GHCND bulk** source reads only from the proxy's cache, so import the stations you want first. No token is needed.

```powershell
python import_ghcnd.py USW00094846                                # one station (Chicago O'Hare), 1950 to last year
python import_ghcnd.py USW00094846 USW00014819 --start 1980 --end 2024
python import_top_airports.py                                     # the top 100 US airports, 1950–2024
python import_top_airports.py --start 1990 --workers 8            # fewer years, more parallel downloads
```

IDs are GHCND station IDs; airport stations start with `USW000` followed by the 5-digit WBAN number. The full list is NOAA's [ghcnd-stations.txt](https://www.ncei.noaa.gov/pub/data/ghcn/daily/ghcnd-stations.txt). The proxy picks up newly imported stations without a restart.

---

## Proxy cache

- Responses for periods that ended more than 1 year ago are cached (historical data never changes); CAAG/nClimDiv data is always cached
- The cache is held in memory while the proxy runs and also written to the `noaa_cache/` folder, one file per request, named by a SHA-256 hash of the request URL
- Ctrl+C zips the whole cache to `noaa_cache.zip`; on startup, if `noaa_cache/` is empty, the zip is restored
- Neither the folder nor the zip is tracked by git
- **To clear the cache:** stop the proxy, then delete both the `noaa_cache/` folder and `noaa_cache.zip`. Deleting only the folder brings the cache back from the zip on the next start.

The browser also keeps fetched datasets in localStorage; the **Clear Cache** button in the app clears those.

---

## Running the tests

```powershell
node test.js
```

---

## Troubleshooting

| Symptom | Fix |
|---------|-----|
| "CAAG returned non-JSON" or fetches fail | Proxy is not running — start `proxy.py` |
| "No GHCND bulk data found for this station/range" | Import the station first — see step 7 |
| "No NOAA token" | Paste your token into the token field |
| "No USW station found" | Expand the search area or try a nearby city |
| Bars show wrong location | nClimDiv: verify the division label in the legend matches the expected state |
| HTTP 400 from NOAA | Date range too large; the app handles this automatically by chunking |
| Cleared cache comes back | Delete `noaa_cache.zip` too — see Proxy cache |
| Old data after editing files | Hard-refresh the browser (Ctrl+Shift+R / Cmd+Shift+R) |

---

## Updating

```bash
git pull
```

Then restart both the proxy and the web server. The cache is kept.
