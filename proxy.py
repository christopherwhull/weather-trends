"""
Local proxy for NOAA CDO API — bypasses CORS restriction.
Listens on localhost:8744, forwards /noaa/* to ncdc.noaa.gov/cdo-web/api/v2/*
with the token passed as a query param (?token=...) converted to a header.

Caches responses to disk when the request's enddate is more than 1 year ago
(historical data never changes). Cache lives next to this script in noaa_cache/.
"""
from http.server import HTTPServer, BaseHTTPRequestHandler
from urllib.request import urlopen, Request
from urllib.parse import urlparse, parse_qs, urlencode
from urllib.error import HTTPError
from concurrent.futures import ThreadPoolExecutor
import socketserver, json, time, sys, os, hashlib, re
from datetime import date, timedelta, datetime, timezone

NOAA_BASE = "https://www.ncdc.noaa.gov/cdo-web/api/v2"
CAAG_BASE = "https://www.ncei.noaa.gov/access/monitoring/climate-at-a-glance/divisional/time-series"
CACHE_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "noaa_cache")
os.makedirs(CACHE_DIR, exist_ok=True)

CUTOFF = date.today() - timedelta(days=365)

def _now():
    return datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")

def _rate(nbytes, elapsed):
    if elapsed <= 0 or nbytes == 0:
        return ""
    kb = nbytes / 1024
    if elapsed < 0.001:
        return ""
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

def _cache_path(noaa_url: str) -> str:
    key = hashlib.sha256(noaa_url.encode()).hexdigest()
    return os.path.join(CACHE_DIR, key + ".json")

class ProxyHandler(BaseHTTPRequestHandler):
    def log_message(self, fmt, *args):
        pass  # handled manually

    def do_OPTIONS(self):
        self.send_response(200)
        self._cors()
        self.end_headers()

    def do_GET(self):
        parsed = urlparse(self.path)
        if not (parsed.path.startswith("/noaa/") or parsed.path.startswith("/caag/")):
            self.send_response(404)
            self.end_headers()
            return

        # ---- CAAG (nClimDiv) route — no token required, all responses cached ----
        # Client calls /caag/{stateDiv}/{param}/{timescale}/{month}
        # Proxy maps to .../time-series/{path}/data.json?raw=1
        if parsed.path.startswith("/caag/"):
            caag_path = parsed.path[len("/caag/"):]
            caag_url = f"{CAAG_BASE}/{caag_path}/data.json?raw=1"
            cache_file = _cache_path(caag_url)
            if os.path.exists(cache_file):
                with open(cache_file, "rb") as f:
                    data = f.read()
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
                with open(cache_file, "wb") as f:
                    f.write(data)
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
        cache_file = _cache_path(noaa_url) if cacheable else None

        # Serve from disk cache if available
        if cache_file and os.path.exists(cache_file):
            with open(cache_file, "rb") as f:
                data = f.read()
            try:
                count = len(json.loads(data).get("results", []))
                results_tag = f"  {count} results"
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
            if cacheable and cache_file:
                with open(cache_file, "wb") as f:
                    f.write(data)
                cache_tag = "  (→ disk cache)"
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

if __name__ == "__main__":
    server = ThreadedHTTPServer(("localhost", 8744), ProxyHandler)
    log("NOAA proxy running on http://localhost:8744")
    log(f"Disk cache: {CACHE_DIR}")
    log(f"Caching responses with enddate before {CUTOFF}")
    log(f"Thread pool: {MAX_WORKERS} workers\n")
    server.serve_forever()
