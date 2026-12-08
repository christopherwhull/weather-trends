"""
Local proxy for NOAA CDO API — bypasses CORS restriction.
Listens on localhost:8744, forwards /noaa/* to ncdc.noaa.gov/cdo-web/api/v2/*
with the token passed as a query param (?token=...) converted to a header.

Caches responses to disk when the request's enddate is more than 1 year ago
(historical data never changes). Cache lives next to this script in noaa_cache/.
"""
from __future__ import annotations   # keeps "bytes | None" style hints working on Python 3.8/3.9
from http.server import HTTPServer, BaseHTTPRequestHandler
from urllib.request import urlopen, Request
from urllib.parse import urlparse, parse_qs, urlencode
from urllib.error import HTTPError
from concurrent.futures import ThreadPoolExecutor
import socketserver, json, time, sys, os, hashlib, re, signal, zipfile, atexit, gzip, csv, io, math, threading
from datetime import date, timedelta, datetime, timezone

NOAA_BASE = "https://www.ncdc.noaa.gov/cdo-web/api/v2"
CAAG_BASE = "https://www.ncei.noaa.gov/access/monitoring/climate-at-a-glance/divisional/time-series"
METEO_BASE = "https://archive-api.open-meteo.com/v1/archive"
# ISD-Lite moved from NCEI's file server to NOAA's public S3 bucket; last updated Aug 2025
ISD_BASE = "https://noaa-isd-pds.s3.amazonaws.com/isd-lite/data"
ISD_HISTORY_URL = "https://noaa-isd-pds.s3.amazonaws.com/isd-history.csv"
CACHE_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "noaa_cache")
os.makedirs(CACHE_DIR, exist_ok=True)

CUTOFF = date.today() - timedelta(days=365)

def _now():
    return datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")

def _rate(nbytes, elapsed):
    if elapsed <= 0 or nbytes == 0:
        return ""
    kb = nbytes / 1024
    return f"{kb/elapsed:,.0f} KB/s"

def log(msg):
    print(msg, flush=True)

def _is_cacheable(qs: dict) -> bool:
    """Return True if the request's enddate is more than 1 year ago."""
    enddate = qs.get("enddate", "")
    m = re.match(r"(\d{4}-\d{2}-\d{2})", enddate)
    if not m:
        return False
    try:
        end = date.fromisoformat(m.group(1))
        return end < CUTOFF
    except ValueError:
        return False

MEM_CACHE: dict[str, bytes] = {}   # sha256-hex → raw JSON bytes

def _cache_key(url: str) -> str:
    return hashlib.sha256(url.encode()).hexdigest()

def _cache_path(key: str) -> str:
    return os.path.join(CACHE_DIR, key + ".json")

def mem_get(url: str) -> bytes | None:
    key = _cache_key(url)
    data = MEM_CACHE.get(key)
    if data is None:
        # Fall back to disk so files written by import_ghcnd.py while running are picked up
        path = _cache_path(key)
        if os.path.exists(path):
            with open(path, "rb") as f:
                data = f.read()
            MEM_CACHE[key] = data
    return data

def mem_set(url: str, data: bytes):
    key = _cache_key(url)
    MEM_CACHE[key] = data
    path = _cache_path(key)
    with open(path, "wb") as f:
        f.write(data)

def load_mem_cache():
    if not os.path.isdir(CACHE_DIR):
        return
    t0 = time.time()
    total = 0
    for fname in os.listdir(CACHE_DIR):
        if not fname.endswith(".json"):
            continue
        key = fname[:-5]
        with open(os.path.join(CACHE_DIR, fname), "rb") as f:
            MEM_CACHE[key] = f.read()
        total += 1
    mb = sum(len(v) for v in MEM_CACHE.values()) / 1_048_576
    log(f"  Loaded {total:,} cache entries ({mb:.0f} MB) in {time.time()-t0:.1f}s")

_isd_rows = None
_isd_lock = threading.Lock()

def _isd_stations():
    """US stations from isd-history.csv that have a WBAN number."""
    global _isd_rows
    with _isd_lock:
        if _isd_rows is None:
            data = mem_get(ISD_HISTORY_URL)
            if data is None:
                log(f"[{_now()}] ISD GET\n  URL    {ISD_HISTORY_URL}")
                req = Request(ISD_HISTORY_URL, headers={"User-Agent": "weather-chart-local/1.0"})
                with urlopen(req, timeout=60) as resp:
                    data = resp.read()
                mem_set(ISD_HISTORY_URL, data)
            rows = []
            for r in csv.DictReader(io.StringIO(data.decode("utf-8", "replace"))):
                if r["CTRY"] != "US" or r["WBAN"] == "99999" or not r["BEGIN"] or not r["END"]:
                    continue
                try:
                    lat, lon = float(r["LAT"]), float(r["LON"])
                except ValueError:
                    continue
                if lat == 0 and lon == 0:
                    continue
                rows.append({"id": f"{r['USAF']}-{r['WBAN']}", "wban": r["WBAN"], "icao": r["ICAO"],
                             "name": r["STATION NAME"], "lat": lat, "lon": lon,
                             "begin": int(r["BEGIN"][:4]), "end": int(r["END"][:4])})
            _isd_rows = rows
        return _isd_rows

def isd_find(lat, lon, icao=""):
    """Station IDs to use for a location. An airport's IDs change over time (e.g. Midway is
    999999-14819 until 1972, 725340-14819 after), so return every row for the station."""
    rows = _isd_stations()
    if icao:
        match = [r for r in rows if r["icao"] == icao.upper()]
        if match:
            return sorted(match, key=lambda r: r["begin"])
    by_wban = {}
    for r in rows:
        by_wban.setdefault(r["wban"], []).append(r)
    this_year = date.today().year
    best, best_score = [], None
    for group in by_wban.values():
        latest = max(group, key=lambda r: r["end"])
        km = math.hypot((latest["lat"] - lat) * 111.2,
                        (latest["lon"] - lon) * 111.2 * math.cos(math.radians(lat)))
        if km > 50:
            continue
        # Prefer stations still reporting, then long records, then proximity
        score = (latest["end"] >= this_year - 2, latest["end"] - min(r["begin"] for r in group) - km)
        if best_score is None or score > best_score:
            best, best_score = group, score
    return sorted(best, key=lambda r: r["begin"])

def isd_year(ids, year):
    """Hourly °F for one year indexed by UTC hour of year (None = missing), merged across
    station IDs in order. Returns None if no ID has a file for that year."""
    n = (date(year + 1, 1, 1) - date(year, 1, 1)).days * 24
    temp = [None] * n
    found = False
    jan1 = date(year, 1, 1).toordinal()
    for sid in ids:
        url = f"{ISD_BASE}/{year}/{sid}-{year}.gz"
        try:
            req = Request(url, headers={"User-Agent": "weather-chart-local/1.0"})
            with urlopen(req, timeout=60) as resp:
                raw = resp.read()
        except HTTPError as e:
            if e.code in (403, 404):
                continue
            raise
        found = True
        for line in gzip.decompress(raw).decode("ascii", "replace").splitlines():
            f = line.split()
            if len(f) < 5 or f[4] == "-9999":
                continue
            i = (date(year, int(f[1]), int(f[2])).toordinal() - jan1) * 24 + int(f[3])
            if 0 <= i < n and temp[i] is None:
                temp[i] = round(int(f[4]) / 10 * 1.8 + 32, 1)
    return temp if found else None

class ProxyHandler(BaseHTTPRequestHandler):
    def log_message(self, fmt, *args):
        pass  # handled manually

    def do_OPTIONS(self):
        self.send_response(200)
        self._cors()
        self.end_headers()

    def do_GET(self):
        parsed = urlparse(self.path)
        if not (parsed.path.startswith("/noaa/") or parsed.path.startswith("/caag/") or
                parsed.path.startswith("/ghcnd/") or parsed.path.startswith("/isd/") or
                parsed.path == "/meteo"):
            self.send_response(404)
            self.end_headers()
            return

        # ---- CAAG (nClimDiv) route — no token required, all responses cached ----
        # Client calls /caag/{stateDiv}/{param}/{timescale}/{month}
        # Proxy maps to .../time-series/{path}/data.json?raw=1
        if parsed.path.startswith("/caag/"):
            caag_path = parsed.path[len("/caag/"):]
            caag_url = f"{CAAG_BASE}/{caag_path}/data.json?raw=1"
            data = mem_get(caag_url)
            if data is not None:
                t_send = time.time()
                self._send_json(200, data, cache_hit=True)
                send_elapsed = time.time() - t_send
                log(f"[{_now()}] CAAG CACHE HIT\n"
                    f"  URL    {caag_url}\n"
                    f"  Size   {len(data):,}B  Client↑ {_rate(len(data), send_elapsed)}")
                return
            log(f"[{_now()}] CAAG GET\n  URL    {caag_url}")
            t0 = time.time()
            try:
                req = Request(caag_url, headers={"User-Agent": "weather-chart-local/1.0"})
                with urlopen(req, timeout=30) as resp:
                    data = resp.read()
                fetch_elapsed = time.time() - t0
                mem_set(caag_url, data)
                t_send = time.time()
                self._send_json(200, data)
                send_elapsed = time.time() - t_send
                log(f"  ✓ Size {len(data):,}B  "
                    f"Server↓ {_rate(len(data), fetch_elapsed)}  "
                    f"Client↑ {_rate(len(data), send_elapsed)}  "
                    f"Fetch {fetch_elapsed:.2f}s  (→ disk cache)")
            except HTTPError as e:
                body = e.read()
                log(f"  ✗ HTTP {e.code}  {body[:200]}")
                self._send_json(e.code, body)
            except Exception as e:
                log(f"  ✗ ERROR {e}")
                self._json_error(502, str(e))
            return

        # ---- GHCND bulk route — no token, cache-only, normalizes stationid (strips GHCND: prefix) ----
        if parsed.path.startswith("/ghcnd/"):
            noaa_path = parsed.path[len("/ghcnd"):]
            qs_g = {k: v[0] for k, v in parse_qs(parsed.query).items()}
            if 'stationid' in qs_g:
                qs_g['stationid'] = qs_g['stationid'].split(':')[-1]
            noaa_url = NOAA_BASE + noaa_path + ("?" + urlencode(qs_g) if qs_g else "")
            data = mem_get(noaa_url)
            if data is not None:
                try:
                    results_tag = f"  {len(json.loads(data).get('results', []))} results"
                except Exception:
                    results_tag = ""
                t_send = time.time()
                self._send_json(200, data, cache_hit=True)
                send_elapsed = time.time() - t_send
                log(f"[{_now()}] GHCND CACHE HIT\n"
                    f"  URL    {noaa_url}\n"
                    f"  Size   {len(data):,}B{results_tag}  Client↑ {_rate(len(data), send_elapsed)}")
                return
            self._json_error(404, "Station not in bulk cache")
            return

        # ---- ISD-Lite hourly — no token; station-years fetched from S3, cached when year ended > 1 year ago ----
        if parsed.path == "/isd/find":
            q = {k: v[0] for k, v in parse_qs(parsed.query).items()}
            try:
                rows = isd_find(float(q["lat"]), float(q["lon"]), q.get("icao", ""))
            except (KeyError, ValueError):
                self._json_error(400, "lat and lon required")
                return
            except Exception as e:
                log(f"  ✗ ISD find ERROR {e}")
                self._json_error(502, str(e))
                return
            if not rows:
                self._json_error(404, "No ISD station within 50 km")
                return
            self._send_json(200, json.dumps({"rows": rows}).encode())
            return

        if parsed.path == "/isd/data":
            q = {k: v[0] for k, v in parse_qs(parsed.query).items()}
            ids = [s for s in q.get("ids", "").split(",") if re.fullmatch(r"[A-Z0-9]{6}-\d{5}", s)]
            year = int(q["year"]) if re.fullmatch(r"\d{4}", q.get("year", "")) else 0
            if not ids or not 1901 <= year <= date.today().year:
                self._json_error(400, "ids and year required")
                return
            key_url = f"{ISD_BASE}/{year}/{'+'.join(ids)}.json"
            cacheable = date(year, 12, 31) < CUTOFF
            data = mem_get(key_url) if cacheable else None
            if data is not None:
                t_send = time.time()
                self._send_json(200, data, cache_hit=True)
                log(f"[{_now()}] ISD CACHE HIT {year} {','.join(ids)}  "
                    f"{len(data):,}B  Client↑ {_rate(len(data), time.time() - t_send)}")
                return
            log(f"[{_now()}] ISD GET {year} {','.join(ids)}")
            t0 = time.time()
            try:
                temp = isd_year(ids, year)
            except Exception as e:
                log(f"  ✗ ERROR {e}")
                self._json_error(502, str(e))
                return
            data = json.dumps({"year": year, "ids": ids, "temp": temp}, separators=(",", ":")).encode()
            if cacheable:
                mem_set(key_url, data)  # also caches "no file" (temp null) so missing years aren't re-fetched
            self._send_json(200, data)
            hours = sum(t is not None for t in temp) if temp else 0
            log(f"  ✓ {hours:,} hours  {len(data):,}B  Fetch {time.time() - t0:.2f}s"
                f"{'  (→ cache)' if cacheable else ''}")
            return

        # ---- Open-Meteo (Metro) route — no auth, cache when end_date > 1 year ago ----
        if parsed.path == "/meteo":
            meteo_url = METEO_BASE + ("?" + parsed.query if parsed.query else "")
            qs_m = parse_qs(parsed.query, keep_blank_values=True)
            # Cache only if end_date is more than 1 year old
            end_date_str = qs_m.get("end_date", [""])[0]
            cacheable_m = False
            try:
                if end_date_str:
                    cacheable_m = date.fromisoformat(end_date_str) < CUTOFF
            except ValueError:
                pass
            data = mem_get(meteo_url) if cacheable_m else None
            if data is not None:
                t_send = time.time()
                self._send_json(200, data, cache_hit=True)
                send_elapsed = time.time() - t_send
                log(f"[{_now()}] METEO CACHE HIT\n"
                    f"  URL    {meteo_url}\n"
                    f"  Size   {len(data):,}B  Client↑ {_rate(len(data), send_elapsed)}")
                return
            log(f"[{_now()}] METEO GET\n  URL    {meteo_url}")
            t0 = time.time()
            try:
                req = Request(meteo_url, headers={"User-Agent": "weather-chart-local/1.0"})
                with urlopen(req, timeout=60) as resp:
                    data = resp.read()
                fetch_elapsed = time.time() - t0
                if cacheable_m:
                    mem_set(meteo_url, data)
                    cache_tag = "  (→ cache)"
                else:
                    cache_tag = ""
                t_send = time.time()
                self._send_json(200, data)
                send_elapsed = time.time() - t_send
                log(f"  ✓ Size {len(data):,}B  "
                    f"Server↓ {_rate(len(data), fetch_elapsed)}  "
                    f"Client↑ {_rate(len(data), send_elapsed)}  "
                    f"Fetch {fetch_elapsed:.2f}s{cache_tag}")
            except HTTPError as e:
                body = e.read()
                log(f"  ✗ HTTP {e.code}  {body[:200]}")
                self._send_json(e.code, body)
            except Exception as e:
                log(f"  ✗ ERROR {e}")
                self._json_error(502, str(e))
            return

        # ---- NOAA CDO route ----
        qs = parse_qs(parsed.query, keep_blank_values=True)
        token = qs.pop("token", [None])[0]
        if not token:
            self._json_error(400, "Missing token param")
            return

        new_qs = {k: v[0] for k, v in qs.items()}
        noaa_path = parsed.path[len("/noaa"):]
        noaa_url = NOAA_BASE + noaa_path
        if new_qs:
            noaa_url += "?" + urlencode(new_qs)

        cacheable = _is_cacheable(new_qs)
        data = mem_get(noaa_url) if cacheable else None
        if data is not None:
            try:
                results_tag = f"  {len(json.loads(data).get('results', []))} results"
            except Exception:
                results_tag = ""
            t_send = time.time()
            self._send_json(200, data, cache_hit=True)
            send_elapsed = time.time() - t_send
            log(f"[{_now()}] NOAA CACHE HIT\n"
                f"  URL    {noaa_url}\n"
                f"  Size   {len(data):,}B{results_tag}  Client↑ {_rate(len(data), send_elapsed)}")
            return

        log(f"[{_now()}] NOAA GET\n  URL    {noaa_url}")
        t0 = time.time()
        try:
            req = Request(noaa_url, headers={"token": token})
            with urlopen(req, timeout=30) as resp:
                data = resp.read()
            fetch_elapsed = time.time() - t0
            try:
                count = len(json.loads(data).get("results", []))
                results_tag = f"  {count} results"
            except Exception:
                results_tag = ""
            if cacheable:
                mem_set(noaa_url, data)
                cache_tag = "  (→ cache)"
            else:
                cache_tag = ""
            t_send = time.time()
            self._send_json(200, data)
            send_elapsed = time.time() - t_send
            log(f"  ✓ Size {len(data):,}B{results_tag}  "
                f"Server↓ {_rate(len(data), fetch_elapsed)}  "
                f"Client↑ {_rate(len(data), send_elapsed)}  "
                f"Fetch {fetch_elapsed:.2f}s{cache_tag}")
        except HTTPError as e:
            body = e.read()
            elapsed = time.time() - t0
            log(f"  ✗ HTTP {e.code}  {elapsed:.2f}s  {body[:200]}")
            self._send_json(e.code, body)
        except Exception as e:
            elapsed = time.time() - t0
            log(f"  ✗ ERROR {e}  {elapsed:.2f}s")
            self._json_error(502, str(e))

    def _send_json(self, code, data: bytes, cache_hit=False):
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("X-Cache", "HIT" if cache_hit else "MISS")
        self._cors()
        self.end_headers()
        self.wfile.write(data)

    def _cors(self):
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Headers", "Content-Type")
        self.send_header("Access-Control-Expose-Headers", "X-Cache")

    def _json_error(self, code, msg):
        self._send_json(code, json.dumps({"error": True, "reason": msg}).encode())

MAX_WORKERS = 10

class ThreadedHTTPServer(socketserver.ThreadingMixIn, HTTPServer):
    """Handle up to MAX_WORKERS requests concurrently via a thread pool."""
    daemon_threads = True
    _pool = ThreadPoolExecutor(max_workers=MAX_WORKERS)

    def process_request(self, request, client_address):
        self._pool.submit(self.process_request_thread, request, client_address)

    def process_request_thread(self, request, client_address):
        try:
            self.finish_request(request, client_address)
        except Exception:
            self.handle_error(request, client_address)
        finally:
            self.shutdown_request(request)

CACHE_ZIP = os.path.join(os.path.dirname(os.path.abspath(__file__)), "noaa_cache.zip")

def unzip_cache():
    if not os.path.exists(CACHE_ZIP):
        return
    existing = os.path.exists(CACHE_DIR) and bool(os.listdir(CACHE_DIR))
    if existing:
        log(f"Cache dir already populated — skipping unzip of {CACHE_ZIP}")
        return
    log(f"Unzipping cache from {CACHE_ZIP} …")
    t0 = time.time()
    with zipfile.ZipFile(CACHE_ZIP, "r") as zf:
        zf.extractall(os.path.dirname(CACHE_DIR))
    n = len(os.listdir(CACHE_DIR))
    log(f"  Extracted {n:,} files in {time.time()-t0:.1f}s")

def zip_cache():
    # Memory plus any disk files never loaded (e.g. written by import_ghcnd.py while
    # the proxy was running and not requested since), so the zip is a full backup
    on_disk = set()
    if os.path.isdir(CACHE_DIR):
        on_disk = {f[:-5] for f in os.listdir(CACHE_DIR) if f.endswith(".json")}
    keys = sorted(set(MEM_CACHE) | on_disk)
    if not keys:
        log("Cache empty — nothing to zip")
        return
    log(f"Zipping {len(keys):,} cache entries to {CACHE_ZIP} …")
    t0 = time.time()
    tmp = CACHE_ZIP + ".tmp"
    with zipfile.ZipFile(tmp, "w", zipfile.ZIP_DEFLATED, compresslevel=1) as zf:
        for key in keys:
            data = MEM_CACHE.get(key)
            if data is None:
                with open(_cache_path(key), "rb") as f:
                    data = f.read()
            zf.writestr(f"noaa_cache/{key}.json", data)
    os.replace(tmp, CACHE_ZIP)
    size_mb = os.path.getsize(CACHE_ZIP) / 1_048_576
    log(f"  Done: {size_mb:.1f} MB in {time.time()-t0:.1f}s")

if __name__ == "__main__":
    unzip_cache()
    load_mem_cache()
    server = ThreadedHTTPServer(("localhost", 8744), ProxyHandler)
    atexit.register(zip_cache)

    log("NOAA proxy running on http://localhost:8744")
    log(f"Disk cache: {CACHE_DIR}")
    log(f"Caching responses with enddate before {CUTOFF}")
    log(f"Thread pool: {MAX_WORKERS} workers\n")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        log("\nShutting down…")
        server.shutdown()
