"""
Local proxy for NOAA CDO API — bypasses CORS restriction.
Listens on localhost:8744, forwards /noaa/* to ncdc.noaa.gov/cdo-web/api/v2/*
with the token passed as a query param (?token=...) converted to a header.
"""
from http.server import HTTPServer, BaseHTTPRequestHandler
from urllib.request import urlopen, Request
from urllib.parse import urlparse, parse_qs, urlencode
from urllib.error import HTTPError
import json, time, sys

NOAA_BASE = "https://www.ncdc.noaa.gov/cdo-web/api/v2"

def log(msg):
    print(msg, flush=True)

class ProxyHandler(BaseHTTPRequestHandler):
    def log_message(self, fmt, *args):
        pass  # handled manually

    def do_OPTIONS(self):
        self.send_response(200)
        self._cors()
        self.end_headers()

    def do_GET(self):
        parsed = urlparse(self.path)
        if not parsed.path.startswith("/noaa/"):
            self.send_response(404)
            self.end_headers()
            return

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

        log(f"→ GET {noaa_url}")
        t0 = time.time()
        try:
            req = Request(noaa_url, headers={"token": token})
            with urlopen(req, timeout=30) as resp:
                data = resp.read()
            elapsed = time.time() - t0
            try:
                count = len(json.loads(data).get("results", []))
                log(f"  ✓ {len(data)}B  {count} results  {elapsed:.2f}s")
            except Exception:
                log(f"  ✓ {len(data)}B  {elapsed:.2f}s")
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self._cors()
            self.end_headers()
            self.wfile.write(data)
        except HTTPError as e:
            body = e.read()
            elapsed = time.time() - t0
            log(f"  ✗ HTTP {e.code}  {elapsed:.2f}s  {body[:200]}")
            self.send_response(e.code)
            self.send_header("Content-Type", "application/json")
            self._cors()
            self.end_headers()
            self.wfile.write(body)
        except Exception as e:
            elapsed = time.time() - t0
            log(f"  ✗ ERROR {e}  {elapsed:.2f}s")
            self._json_error(502, str(e))

    def _cors(self):
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Headers", "Content-Type")

    def _json_error(self, code, msg):
        body = json.dumps({"error": True, "reason": msg}).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self._cors()
        self.end_headers()
        self.wfile.write(body)

if __name__ == "__main__":
    server = HTTPServer(("localhost", 8744), ProxyHandler)
    log("NOAA proxy running on http://localhost:8744")
    log("Waiting for requests...\n")
    server.serve_forever()
