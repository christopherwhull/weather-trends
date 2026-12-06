"""
Local proxy for NOAA CDO API — bypasses CORS restriction.
Listens on localhost:8744, forwards /noaa/* to ncdc.noaa.gov/cdo-web/api/v2/*
with the token passed as a query param (?token=...) converted to a header.
"""
from http.server import HTTPServer, BaseHTTPRequestHandler
from urllib.request import urlopen, Request
from urllib.parse import urlparse, parse_qs, urlencode, urlunparse
from urllib.error import HTTPError
import json

NOAA_BASE = "https://www.ncdc.noaa.gov/cdo-web/api/v2"

class ProxyHandler(BaseHTTPRequestHandler):
    def log_message(self, fmt, *args):
        pass  # silence access log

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

        # rebuild query without token
        new_qs = {k: v[0] for k, v in qs.items()}
        noaa_path = parsed.path[len("/noaa"):]  # strip /noaa prefix
        noaa_url = NOAA_BASE + noaa_path
        if new_qs:
            noaa_url += "?" + urlencode(new_qs)

        try:
            req = Request(noaa_url, headers={"token": token})
            with urlopen(req, timeout=30) as resp:
                data = resp.read()
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self._cors()
            self.end_headers()
            self.wfile.write(data)
        except HTTPError as e:
            body = e.read()
            self.send_response(e.code)
            self.send_header("Content-Type", "application/json")
            self._cors()
            self.end_headers()
            self.wfile.write(body)
        except Exception as e:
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
    print("NOAA proxy running on http://localhost:8744")
    server.serve_forever()
