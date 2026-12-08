"""
import_ghcnd.py — bulk-load GHCND daily station data into the proxy cache.

Downloads per-station .csv.gz files from NOAA's HTTPS mirror of the GHCND
by_station archive, then writes pre-populated cache files in exactly the
format the proxy would cache live API responses. After this runs, the proxy
serves all GHCND/GSOM requests for those stations from disk — no token, no
rate limiting, no network calls.

Usage:
    python import_ghcnd.py GHCND:USW00094846 USW00014733 ...

Optional flags:
    --start YEAR    first year to cache (default: 1950)
    --end   YEAR    last year to cache (default: last full calendar year)
"""

import sys, os, gzip, csv, json, hashlib, io, time
from urllib.request import urlopen, Request
from urllib.error import HTTPError
from collections import defaultdict
from datetime import date, timedelta

NOAA_API_BASE = "https://www.ncdc.noaa.gov/cdo-web/api/v2"
GHCND_HTTPS   = "https://www.ncei.noaa.gov/pub/data/ghcn/daily/by_station"
CACHE_DIR     = os.path.join(os.path.dirname(os.path.abspath(__file__)), "noaa_cache")
os.makedirs(CACHE_DIR, exist_ok=True)

CUTOFF = date.today() - timedelta(days=365)

def cache_path(url):
    return os.path.join(CACHE_DIR, hashlib.sha256(url.encode()).hexdigest() + ".json")

def is_cacheable_end(end_year, end_month=12):
    try:
        return date(end_year, end_month, 28) < CUTOFF
    except ValueError:
        return False

# ---- Download & parse -------------------------------------------------------

def download_station(station_id):
    sid = station_id.split(":")[-1]
    url = f"{GHCND_HTTPS}/{sid}.csv.gz"
    print(f"  GET {url}")
    req = Request(url, headers={"User-Agent": "weather-chart-local/1.0"})
    t0 = time.time()
    with urlopen(req, timeout=180) as resp:
        raw = resp.read()
    elapsed = time.time() - t0
    kb = len(raw) / 1024
    print(f"  {kb:,.0f} KB in {elapsed:.1f}s ({kb/elapsed:,.0f} KB/s), decompressing…")
    with gzip.open(io.BytesIO(raw)) as f:
        content = f.read().decode("utf-8")
    lines = content.splitlines()
    print(f"  {len(lines):,} lines")
    return lines

def parse_ghcnd(lines):
    """
    Parse GHCND by_station CSV (no header row).
    Format: STATION,YYYYMMDD,ELEMENT,DATA_VALUE,M_FLAG,Q_FLAG,S_FLAG,OBS_TIME
    Returns: dict[YYYY-MM-DD] = {TMAX: float_F, TMIN: float_F, PRCP: float_in}
    """
    by_date = defaultdict(dict)
    for line in lines:
        if not line.strip():
            continue
        parts = line.split(",")
        if len(parts) < 7:
            continue
        # _,date8,elem,value,mflag,qflag,sflag,...
        date8  = parts[1].strip()
        elem   = parts[2].strip()
        raw_s  = parts[3].strip()
        qflag  = parts[5].strip()
        if qflag:                          # skip quality-flagged records
            continue
        if elem not in ("TMAX", "TMIN", "PRCP"):
            continue
        if not raw_s or raw_s == "-9999":
            continue
        date_str = f"{date8[:4]}-{date8[4:6]}-{date8[6:8]}"
        raw = int(raw_s)
        if elem in ("TMAX", "TMIN"):
            val = round(raw / 10.0 * 9.0 / 5.0 + 32.0, 3)  # tenths °C → °F
        else:
            val = round(raw / 10.0 / 25.4, 4)               # tenths mm → inches
        by_date[date_str][elem] = val
    print(f"  Parsed {len(by_date):,} day-records "
          f"({min(by_date)[:4] if by_date else '?'}–{max(by_date)[:4] if by_date else '?'})")
    return by_date

# ---- Build cache entries ----------------------------------------------------

def write_cache(url, payload):
    path = cache_path(url)
    with open(path, "wb") as f:
        f.write(json.dumps(payload).encode())

def build_ghcnd_cache(station_id, by_date, start_year, end_year):
    """
    Write per-year per-datatype CDO-format cache entries matching:
      data?datasetid=GHCND&stationid={sid}&startdate={yr}-01-01&enddate={yr}-12-31
        &limit=400&units=standard&datatypeid={ELEM}
    Only years whose enddate is > 1 year ago are cached (proxy skips others).
    """
    sid = station_id
    written = 0
    for yr in range(start_year, end_year + 1):
        if not is_cacheable_end(yr):
            continue
        for elem in ("TMAX", "TMIN", "PRCP"):
            results = []
            d = date(yr, 1, 1)
            while d.year == yr:
                v = by_date.get(d.isoformat(), {}).get(elem)
                if v is not None:
                    results.append({
                        "date": d.isoformat() + "T00:00:00",
                        "datatype": elem,
                        "station": sid,
                        "attributes": ",,",
                        "value": v,
                    })
                d += timedelta(days=1)
            payload = {
                "metadata": {"resultset": {"offset": 1, "count": len(results), "limit": 400}},
                "results": results,
            }
            url = (f"{NOAA_API_BASE}/data?datasetid=GHCND&stationid={sid}"
                   f"&startdate={yr}-01-01&enddate={yr}-12-31"
                   f"&limit=400&units=standard&datatypeid={elem}")
            write_cache(url, payload)
            written += 1
    print(f"  GHCND: {written} cache files written")

def build_gsom_cache(station_id, by_date, start_year, end_year):
    """
    Aggregate daily → monthly and write 10-year CDO-format cache entries matching:
      data?datasetid=GSOM&stationid={sid}&startdate={y}-01-01&enddate={y+9}-12-31
        &limit=1000&units=standard&datatypeid={ELEM}
    """
    sid = station_id
    # Aggregate to monthly averages/sums
    monthly = defaultdict(lambda: defaultdict(list))  # monthly[YYYY-MM][ELEM]
    for ds, elems in by_date.items():
        ym = ds[:7]
        for elem, val in elems.items():
            monthly[ym][elem].append(val)

    def agg(ym, elem):
        vals = monthly[ym].get(elem, [])
        if len(vals) < 20:   # require ≥ 20 days to report a monthly value
            return None
        return round(sum(vals) / len(vals), 2) if elem != "PRCP" else round(sum(vals), 3)

    CHUNK = 10
    written = 0
    for chunk_start in range(start_year, end_year + 1, CHUNK):
        chunk_end = min(chunk_start + CHUNK - 1, end_year)
        if not is_cacheable_end(chunk_end):
            continue
        for elem in ("TMAX", "TMIN", "PRCP"):
            results = []
            for yr in range(chunk_start, chunk_end + 1):
                for mo in range(1, 13):
                    ym = f"{yr}-{mo:02d}"
                    v = agg(ym, elem)
                    if v is None:
                        continue
                    results.append({
                        "date": f"{ym}-01T00:00:00",
                        "datatype": elem,
                        "station": sid,
                        "attributes": ",,",
                        "value": v,
                    })
            payload = {
                "metadata": {"resultset": {"offset": 1, "count": len(results), "limit": 1000}},
                "results": results,
            }
            url = (f"{NOAA_API_BASE}/data?datasetid=GSOM&stationid={sid}"
                   f"&startdate={chunk_start}-01-01&enddate={chunk_end}-12-31"
                   f"&limit=1000&units=standard&datatypeid={elem}")
            write_cache(url, payload)
            written += 1
    print(f"  GSOM:  {written} cache files written")

# ---- Main -------------------------------------------------------------------

def main():
    args = sys.argv[1:]
    start_year = 1950
    end_year = date.today().year - 1

    # Parse optional flags
    cleaned = []
    i = 0
    while i < len(args):
        if args[i] == "--start" and i + 1 < len(args):
            start_year = int(args[i+1]); i += 2
        elif args[i] == "--end" and i + 1 < len(args):
            end_year = int(args[i+1]); i += 2
        else:
            cleaned.append(args[i]); i += 1
    args = cleaned

    if not args:
        print(__doc__)
        sys.exit(1)

    # Bare IDs: the proxy's /ghcnd/ route strips "GHCND:" before computing cache keys
    station_ids = [s.split(":")[-1] for s in args]

    print(f"Cache dir: {CACHE_DIR}")
    print(f"Year range: {start_year}–{end_year}")
    print(f"Stations: {', '.join(station_ids)}\n")

    for sid in station_ids:
        print(f"=== {sid} ===")
        try:
            lines   = download_station(sid)
            by_date = parse_ghcnd(lines)
            build_ghcnd_cache(sid, by_date, start_year, end_year)
            build_gsom_cache(sid, by_date, start_year, end_year)
        except HTTPError as e:
            print(f"  HTTP {e.code} — station not found on GHCND FTP? ({sid})")
        except Exception as e:
            print(f"  ERROR: {e}")

    # Print cache summary
    files = os.listdir(CACHE_DIR)
    total_mb = sum(os.path.getsize(os.path.join(CACHE_DIR, f)) for f in files) / 1024**2
    print(f"\nDone. Cache: {len(files)} files, {total_mb:.1f} MB total")

if __name__ == "__main__":
    main()
