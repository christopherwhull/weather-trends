"""
Import GHCND bulk data for the top ~100 US airports by passenger volume.
Station IDs are NOAA GHCND USW identifiers.
Usage: python import_top_airports.py [--start 1950] [--end 2024] [--workers 4]
"""

import sys
import argparse
import concurrent.futures
from import_ghcnd import download_station, parse_ghcnd, build_ghcnd_cache, build_gsom_cache

# Top US airports by passenger volume, with NOAA GHCND station IDs.
# Format: (IATA, City/Airport name, GHCND station ID)
AIRPORTS = [
    ("ATL", "Atlanta Hartsfield-Jackson",          "USW00013874"),
    ("LAX", "Los Angeles International",            "USW00023174"),
    ("ORD", "Chicago O'Hare",                       "USW00094846"),
    ("DFW", "Dallas/Fort Worth",                    "USW00003927"),
    ("DEN", "Denver International",                 "USW00023062"),
    ("JFK", "New York JFK",                         "USW00094789"),
    ("SFO", "San Francisco",                        "USW00023234"),
    ("SEA", "Seattle-Tacoma",                       "USW00024233"),
    ("LAS", "Las Vegas McCarran",                   "USW00023169"),
    ("MCO", "Orlando",                              "USW00012815"),
    ("EWR", "Newark",                               "USW00014734"),
    ("CLT", "Charlotte Douglas",                    "USW00013881"),
    ("PHX", "Phoenix Sky Harbor",                   "USW00023183"),
    ("IAH", "Houston Intercontinental",             "USW00012960"),
    ("MIA", "Miami International",                  "USW00012839"),
    ("BOS", "Boston Logan",                         "USW00014739"),
    ("MSP", "Minneapolis-St. Paul",                 "USW00014922"),
    ("DTW", "Detroit Metro",                        "USW00094847"),
    ("FLL", "Fort Lauderdale",                      "USW00012843"),
    ("PHL", "Philadelphia",                         "USW00013739"),
    ("LGA", "New York LaGuardia",                   "USW00014732"),
    ("BWI", "Baltimore/Washington",                 "USW00093721"),
    ("MDW", "Chicago Midway",                       "USW00014819"),
    ("IAD", "Washington Dulles",                    "USW00093738"),
    ("DCA", "Washington Reagan National",           "USW00013743"),
    ("SLC", "Salt Lake City",                       "USW00024127"),
    ("SAN", "San Diego",                            "USW00023188"),
    ("TPA", "Tampa",                                "USW00012842"),
    ("HOU", "Houston Hobby",                        "USW00012918"),
    ("PDX", "Portland Oregon",                      "USW00024229"),
    ("STL", "St. Louis Lambert",                    "USW00013994"),
    ("BNA", "Nashville",                            "USW00013897"),
    ("AUS", "Austin-Bergstrom",                     "USW00013904"),
    ("MSY", "New Orleans",                          "USW00012916"),
    ("OAK", "Oakland",                              "USW00023230"),
    ("MCI", "Kansas City",                          "USW00013988"),
    ("SJC", "San Jose",                             "USW00023293"),
    ("RDU", "Raleigh-Durham",                       "USW00013722"),
    ("SMF", "Sacramento",                           "USW00023232"),
    ("RSW", "Fort Myers",                           "USW00012894"),
    ("CLE", "Cleveland Hopkins",                    "USW00014820"),
    ("PIT", "Pittsburgh",                           "USW00094823"),
    ("IND", "Indianapolis",                         "USW00093819"),
    ("CMH", "Columbus Ohio",                        "USW00014821"),
    ("CVG", "Cincinnati/N. Kentucky",               "USW00093814"),
    ("MKE", "Milwaukee",                            "USW00014839"),
    ("ABQ", "Albuquerque",                          "USW00023050"),
    ("TUS", "Tucson",                               "USW00023160"),
    ("MEM", "Memphis",                              "USW00013893"),
    ("JAX", "Jacksonville",                         "USW00013889"),
    ("SDF", "Louisville",                           "USW00093821"),
    ("RNO", "Reno",                                 "USW00023185"),
    ("BUF", "Buffalo",                              "USW00014733"),
    ("SAT", "San Antonio",                          "USW00012921"),
    ("ELP", "El Paso",                              "USW00023044"),
    ("TUL", "Tulsa",                                "USW00013968"),
    ("OKC", "Oklahoma City",                        "USW00013967"),
    ("ICT", "Wichita",                              "USW00013985"),
    ("RIC", "Richmond VA",                          "USW00013740"),
    ("BHM", "Birmingham",                           "USW00013876"),
    ("DAY", "Dayton",                               "USW00093815"),
    ("DSM", "Des Moines",                           "USW00014933"),
    ("MSN", "Madison WI",                           "USW00014837"),
    ("FAR", "Fargo",                                "USW00014914"),
    ("BIS", "Bismarck",                             "USW00024011"),
    ("GRR", "Grand Rapids",                         "USW00094860"),
    ("BOI", "Boise",                                "USW00024131"),
    ("GEG", "Spokane",                              "USW00024157"),
    ("HSV", "Huntsville",                           "USW00093867"),
    ("LIT", "Little Rock",                          "USW00013963"),
    ("ONT", "Ontario California",                   "USW00093184"),
    ("ALB", "Albany",                               "USW00014735"),
    ("ROC", "Rochester NY",                         "USW00014768"),
    ("SYR", "Syracuse",                             "USW00014771"),
    ("PWM", "Portland Maine",                       "USW00014764"),
    ("PVD", "Providence",                           "USW00014765"),
    ("GSO", "Greensboro",                           "USW00013723"),
    ("CHS", "Charleston SC",                        "USW00013880"),
    ("SAV", "Savannah",                             "USW00013860"),
    ("PBI", "Palm Beach",                           "USW00012844"),
    ("ORF", "Norfolk",                              "USW00013737"),
    ("OMA", "Omaha",                                "USW00014942"),
    ("BDL", "Hartford/Springfield",                 "USW00014740"),
    ("LEX", "Lexington KY",                         "USW00093820"),
    ("MOB", "Mobile",                               "USW00013894"),
    ("TLH", "Tallahassee",                          "USW00093805"),
    ("PNS", "Pensacola",                            "USW00013899"),
    ("AGS", "Augusta GA",                           "USW00013858"),
    ("CRW", "Charleston WV",                        "USW00003854"),
    ("HLN", "Helena",                               "USW00024144"),
    ("GFK", "Grand Forks",                          "USW00094014"),
    ("RAP", "Rapid City",                           "USW00024090"),
    ("FSD", "Sioux Falls",                          "USW00014944"),
    ("BZN", "Bozeman",                              "USW00024143"),
    ("MSO", "Missoula",                             "USW00024153"),
    ("LBB", "Lubbock",                              "USW00023042"),
    ("AMW", "Ames Iowa",                            "USW00014933"),  # Des Moines covers this area
    ("SHV", "Shreveport",                           "USW00013957"),
    ("BTR", "Baton Rouge",                          "USW00013970"),
    ("GPT", "Gulfport-Biloxi",                      "USW00013895"),
    ("CAE", "Columbia SC",                          "USW00013883"),
    ("GSP", "Greenville-Spartanburg",               "USW00003870"),
]


def import_one(iata, name, station_id, start_year, end_year):
    try:
        print(f"[{iata}] Downloading {station_id} ({name})...")
        raw = download_station(station_id)
        records = parse_ghcnd(raw)
        ghcnd_count = build_ghcnd_cache(station_id, records, start_year, end_year)
        gsom_count  = build_gsom_cache(station_id, records, start_year, end_year)
        print(f"[{iata}] Done — {len(records)} records, {ghcnd_count} GHCND files, {gsom_count} GSOM files")
        return (iata, True, len(records), ghcnd_count, gsom_count)
    except Exception as e:
        print(f"[{iata}] FAILED: {e}", file=sys.stderr)
        return (iata, False, 0, 0, 0)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--start",   type=int, default=1950)
    parser.add_argument("--end",     type=int, default=2024)
    parser.add_argument("--workers", type=int, default=4,
                        help="Parallel download threads (default 4; NOAA throttles at ~10)")
    args = parser.parse_args()

    print(f"Importing {len(AIRPORTS)} airports, years {args.start}–{args.end}, {args.workers} workers\n")

    results = []
    with concurrent.futures.ThreadPoolExecutor(max_workers=args.workers) as ex:
        futures = {
            ex.submit(import_one, iata, name, sid, args.start, args.end): iata
            for iata, name, sid in AIRPORTS
        }
        for f in concurrent.futures.as_completed(futures):
            results.append(f.result())

    ok     = [r for r in results if r[1]]
    failed = [r for r in results if not r[1]]

    print(f"\n{'='*60}")
    print(f"Complete: {len(ok)}/{len(AIRPORTS)} succeeded, {len(failed)} failed")
    if ok:
        total_records = sum(r[2] for r in ok)
        total_ghcnd   = sum(r[3] for r in ok)
        total_gsom    = sum(r[4] for r in ok)
        print(f"Total records: {total_records:,}  GHCND files: {total_ghcnd}  GSOM files: {total_gsom}")
    if failed:
        print(f"Failed: {', '.join(r[0] for r in failed)}")


if __name__ == "__main__":
    main()
