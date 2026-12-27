"""Pull the newest readings straight from the agencies that publish them (BLS, BEA, Census).

FRED republishes these series, usually within an hour or two of release, so it stays the
base for every chart's long history. For the series in AGENCY_SERIES this module also asks
the agency itself for the last few years. When the agency's numbers line up with FRED's on
the months both have, the agency's numbers replace FRED's for those months. That way a
release shows up on the site even if FRED has not posted it yet, and each card can say
where its latest reading came from. If an agency is down, refuses, or returns numbers that
do not match FRED's, the card simply keeps FRED's data.

Keys (all free; add them as GitHub Actions secrets):
  BLS_API_KEY     optional. Without it the BLS allows 25 requests a day per address, which
                  is enough for this site (one request a run) but shared GitHub runners can
                  use that up. Sign up: https://data.bls.gov/registrationEngine/
  BEA_API_KEY     required for the BEA series (PCE prices, real spending, income, saving).
                  Without it those cards keep FRED's data. Sign up: https://apps.bea.gov/API/signup/
  CENSUS_API_KEY  required for retail sales (Census now redirects keyless requests).
                  Sign up: https://api.census.gov/data/key_signup.html

Set AGENCY_SOURCES=off to skip all of this and use FRED alone.
Uses only the Python standard library.
"""

import datetime as dt
import json
import os
import statistics
import time
import urllib.error
import urllib.parse
import urllib.request

YEARS_BACK = 3  # how much recent history to ask the agencies for (FRED supplies the rest)

# FRED id -> where the agency publishes the same numbers.
#   BLS:    the BLS series id
#   BEA:    (NIPA table, line description to match, or line number as an int)
#   Census: (program, category_code, data_type_code)
AGENCY_SERIES = {
    # Bureau of Labor Statistics
    "CPIAUCSL": ("BLS", "CUSR0000SA0"),          # CPI-U, all items, seasonally adjusted
    "CPILFESL": ("BLS", "CUSR0000SA0L1E"),       # CPI-U less food and energy
    "CUSR0000SAH1": ("BLS", "CUSR0000SAH1"),     # CPI shelter
    "CUSR0000SACL1E": ("BLS", "CUSR0000SACL1E"),  # CPI core goods
    "UNRATE": ("BLS", "LNS14000000"),
    "UNEMPLOY": ("BLS", "LNS13000000"),
    "LNS14000036": ("BLS", "LNS14000036"),
    "LNS14027662": ("BLS", "LNS14027662"),
    "PAYEMS": ("BLS", "CES0000000001"),
    "CES0500000003": ("BLS", "CES0500000003"),
    "CES6054150001": ("BLS", "CES6054150001"),
    "USINFO": ("BLS", "CES5000000001"),
    "JTSJOL": ("BLS", "JTS000000000000000JOL"),
    "JTSHIR": ("BLS", "JTS000000000000000HIR"),
    "JTSQUR": ("BLS", "JTS000000000000000QUR"),
    "JTSLDR": ("BLS", "JTS000000000000000LDR"),
    # Bureau of Economic Analysis (monthly NIPA tables)
    "PCEPI": ("BEA", ("T20804", 1)),
    "PCEPILFE": ("BEA", ("T20804", "PCE excluding food and energy")),
    "PCEC96": ("BEA", ("T20806", 1)),
    "DSPI": ("BEA", ("T20600", "Equals: Disposable personal income")),
    "PSAVERT": ("BEA", ("T20600", "Personal saving as a percentage of disposable personal income")),
    # Census Bureau, advance monthly retail trade (millions of dollars, seasonally adjusted)
    "RSAFS": ("Census", ("marts", "44X72", "SM")),
}

# BEA's API reports these in millions; FRED (and the site) use billions.
SCALE = {"PCEC96": 1000, "DSPI": 1000}

AGENCY_PAGES = {
    "BLS": "https://data.bls.gov/timeseries/{id}",
    "BEA": "https://apps.bea.gov/iTable/?reqid=19&step=2&isuri=1&categories=survey",
    "Census": "https://www.census.gov/retail/index.html",
}

_cache = {}     # source name -> its parsed data (or the error it raised) for this run
USED = {}       # FRED id -> {"agency", "id", "latest"} for series where agency data was used


def enabled():
    return os.environ.get("AGENCY_SOURCES", "on").lower() != "off"


def _get_json(url, data=None):
    headers = {"User-Agent": "macro-moonshot-data-refresh"}
    if data is not None:
        data = json.dumps(data).encode()
        headers["Content-Type"] = "application/json"
    req = urllib.request.Request(url, data=data, headers=headers)
    with urllib.request.urlopen(req, timeout=40) as resp:
        return json.load(resp)


def _num(text):
    try:
        return float(str(text).replace(",", ""))
    except ValueError:
        return None


def _years():
    this = dt.date.today().year
    return this - YEARS_BACK, this


# ---- BLS --------------------------------------------------------------------------------

def _fetch_bls():
    ids = sorted({sid for agency, sid in AGENCY_SERIES.values() if agency == "BLS"})
    first, last = _years()
    key = os.environ.get("BLS_API_KEY")
    body = {"seriesid": ids, "startyear": str(first), "endyear": str(last)}
    if key:
        body["registrationkey"] = key
        url = "https://api.bls.gov/publicAPI/v2/timeseries/data/"
    else:
        url = "https://api.bls.gov/publicAPI/v1/timeseries/data/"
    resp = _get_json(url, body)
    if resp.get("status") != "REQUEST_SUCCEEDED":
        raise RuntimeError(f"BLS: {resp.get('status')} {resp.get('message')}")
    print(f"  BLS answered ({'with BLS_API_KEY' if key else 'no key, keyless limits'})"
          + (f": {'; '.join(resp['message'])}" if resp.get("message") else ""), flush=True)
    out = {}
    for s in resp["Results"]["series"]:
        levels = {}
        for row in s.get("data", []):
            period = row.get("period", "")
            value = _num(row.get("value"))
            if period.startswith("M") and period != "M13" and value is not None:
                levels[f"{row['year']}-{period[1:]}-01"] = value
        out[s["seriesID"]] = levels
    return out


# ---- BEA --------------------------------------------------------------------------------

def _fetch_bea_table(table):
    """{(line number, lower-case description): {date: value}} for one monthly NIPA table."""
    key = os.environ.get("BEA_API_KEY")
    if not key:
        raise RuntimeError("BEA: no BEA_API_KEY set")
    first, last = _years()
    params = dict(UserID=key, method="GetData", DataSetName="NIPA", TableName=table, Frequency="M",
                  Year=",".join(str(y) for y in range(first, last + 1)), ResultFormat="JSON")
    url = "https://apps.bea.gov/api/data?" + urllib.parse.urlencode(params)
    for attempt in range(3):  # BEA's API sometimes answers 503 for a moment
        try:
            resp = _get_json(url)
            break
        except urllib.error.HTTPError as err:
            if err.code < 500 or attempt == 2:
                raise
            time.sleep(5 * (attempt + 1))
    results = resp.get("BEAAPI", {}).get("Results", {})
    if isinstance(results, list):
        results = results[0] if results else {}
    if "Error" in results or "Data" not in results:
        raise RuntimeError(f"BEA {table}: {results.get('Error') or resp.get('BEAAPI', {}).get('Error')}")
    out = {}
    for row in results["Data"]:
        value = _num(row.get("DataValue"))
        period = row.get("TimePeriod", "")
        if value is None or "M" not in period:
            continue
        line = (int(row["LineNumber"]), row.get("LineDescription", "").strip().lower())
        out.setdefault(line, {})[f"{period[:4]}-{period[5:7]}-01"] = value
    return out


def _bea_levels(table, line):
    rows = _cached("BEA " + table, lambda: _fetch_bea_table(table))
    for (number, desc), levels in rows.items():
        if number == line if isinstance(line, int) else desc == line.lower():
            return levels
    raise KeyError(f"BEA {table}: no line {line!r}")


# ---- Census -----------------------------------------------------------------------------

def _census_levels(program, category, data_type):
    first, _ = _years()
    params = {"get": "cell_value,time_slot_id", "for": "us:*", "category_code": category,
              "data_type_code": data_type, "seasonally_adj": "yes", "time": f"from {first}-01"}
    if not os.environ.get("CENSUS_API_KEY"):
        raise RuntimeError("Census: no CENSUS_API_KEY set")
    params["key"] = os.environ["CENSUS_API_KEY"]
    rows = _get_json(f"https://api.census.gov/data/timeseries/eits/{program}?"
                     + urllib.parse.urlencode(params))
    head, body = rows[0], rows[1:]
    i_val, i_time, i_slot = head.index("cell_value"), head.index("time"), head.index("time_slot_id")
    levels = {}
    for r in body:
        value = _num(r[i_val])
        if value is not None and str(r[i_slot]) == "0":
            levels[f"{r[i_time][:7]}-01"] = value
    return levels


# ---- shared -----------------------------------------------------------------------------

def _cached(name, fetch):
    """Fetch once per run; remember a failure too, so a down agency costs one request."""
    if name not in _cache:
        try:
            _cache[name] = fetch()
        except Exception as err:
            _cache[name] = err
    if isinstance(_cache[name], Exception):
        raise _cache[name]
    return _cache[name]


def levels(fred_id):
    """Monthly levels {YYYY-MM-01: value} from the agency for one FRED id. Raises on failure."""
    agency, spec = AGENCY_SERIES[fred_id]
    if agency == "BLS":
        found = _cached("BLS", _fetch_bls).get(spec)
    elif agency == "BEA":
        found = _bea_levels(*spec)
    else:
        found = _cached("Census " + "/".join(spec), lambda: _census_levels(*spec))
    if not found:
        raise KeyError(f"{agency} returned no data for {spec}")
    div = SCALE.get(fred_id, 1)
    return {d: v / div for d, v in sorted(found.items())}


def _months_before(date, n):
    y, m = int(date[:4]), int(date[5:7]) - n
    while m <= 0:
        y, m = y - 1, m + 12
    return f"{y}-{m:02d}-01"


def transform(lv, units):
    """Apply a FRED units code to monthly levels. Returns [(date, value)] or None if unsupported."""
    if units == "lin":
        return list(lv.items())
    lag = {"pc1": 12, "chg": 1, "pch": 1}.get(units)
    if lag is None:
        return None
    out = []
    for d, v in lv.items():
        prev = lv.get(_months_before(d, lag))
        if prev is None:
            continue
        out.append((d, v - prev if units == "chg" else (v / prev - 1) * 100))
    return out


def agrees(ours, fred):
    """True when the agency's numbers match FRED's on the months both have."""
    fred = dict(fred)
    pairs = [(v, fred[d]) for d, v in ours if fred.get(d) is not None]
    if len(pairs) < 6:
        return False
    diffs = [abs(a - b) for a, b in pairs]
    scale = statistics.median(abs(b) for _, b in pairs)
    return statistics.median(diffs) <= max(0.05, 0.002 * scale)


def merge(fred_id, units, fred_obs, freq=None):
    """Return fred_obs with recent months replaced by the agency's own numbers, when they check out."""
    if not enabled() or fred_id not in AGENCY_SERIES or freq:
        return fred_obs
    agency, spec = AGENCY_SERIES[fred_id]
    try:
        ours = transform(levels(fred_id), units)
    except Exception as err:
        print(f"  note {fred_id}: {agency} unavailable ({err}); using FRED", flush=True)
        return fred_obs
    if not ours:
        return fred_obs
    if fred_obs and not agrees(ours, fred_obs):
        print(f"  note {fred_id}: {agency} numbers differ from FRED's; using FRED", flush=True)
        return fred_obs
    first = ours[0][0]
    merged = [o for o in fred_obs if o[0] < first] + [(d, round(v, 6)) for d, v in ours]
    fred_latest = max((d for d, v in fred_obs if v is not None), default="none")
    latest = ours[-1][0]
    newer = " (newer than FRED's " + fred_latest + ")" if latest > fred_latest else ""
    print(f"  {fred_id}: latest {latest} from {agency}{newer}", flush=True)
    USED[fred_id] = {"agency": agency, "id": spec if agency == "BLS" else fred_id, "latest": latest,
                     "url": AGENCY_PAGES[agency].format(id=spec)}
    return merged
