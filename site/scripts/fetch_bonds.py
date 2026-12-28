"""Build the Bond market page (site/bonds/) from public data.

Writes site/bonds/data/bonds.js: stress gauges, a write-up for each part of the bond market
generated from the newest numbers, chart data and tables.

Sources, all free to republish:
  FRED            Treasury yields (H.15), TIPS yields and breakevens, the Fed's term premium
                  estimate, Treasury's High Quality Market corporate bond curve, the Chicago
                  Fed's credit subindex, Fed and foreign holdings, corporate debt outstanding
  Federal Reserve the GZ corporate credit spread and the excess bond premium (FEDS Notes CSV)
  Treasury        auction results (TreasuryDirect, Fiscal Data as fallback) and the average interest rate on federal debt (Fiscal Data API)

ICE BofA and Moody's spreads are not republished here: their licences on FRED forbid it.
The page links to them instead.

Usage:
    FRED_API_KEY=... python site/scripts/fetch_bonds.py

A source that fails keeps what the existing file had for that part of the page, so one outage
never blanks it. Hand-kept market notes (deals, headlines, private credit) live in
site/bonds/data/desk.json and are copied in as they are.
Uses only the Python standard library.
"""

import csv
import datetime as dt
import io
import json
import statistics
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from fetch_data import observations  # noqa: E402

SITE = Path(__file__).resolve().parent.parent
OUT = SITE / "bonds" / "data" / "bonds.js"
DESK = SITE / "bonds" / "data" / "desk.json"
TODAY = dt.date.today()
LONG = "2007-01-01"
EBP_CSV = "https://www.federalreserve.gov/econres/notes/feds-notes/ebp_csv.csv"
FISCAL = "https://api.fiscaldata.treasury.gov/services/api/fiscal_service"
TREASURYDIRECT = "https://www.treasurydirect.gov/TA_WS/securities/auctioned"

TENORS = [("1m", "DGS1MO"), ("3m", "DGS3MO"), ("6m", "DGS6MO"), ("1y", "DGS1"), ("2y", "DGS2"),
          ("3y", "DGS3"), ("5y", "DGS5"), ("7y", "DGS7"), ("10y", "DGS10"), ("20y", "DGS20"), ("30y", "DGS30")]


# ---------------------------------------------------------------- fetching

def get(url, as_json=True):
    headers = {"User-Agent": "macro-moonshot-data-refresh"}
    for attempt in range(3):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers=headers), timeout=60) as r:
                body = r.read().decode("utf-8-sig")
                return json.loads(body) if as_json else body
        except urllib.error.HTTPError as err:
            if err.code < 500 or attempt == 2:
                raise
        except urllib.error.URLError:
            if attempt == 2:
                raise
        time.sleep(5 * (attempt + 1))


def fred(sid, start=LONG, freq="m", agg="avg", units="lin"):
    """[(date, value)] with missing values dropped."""
    for attempt in range(3):  # FRED sometimes answers 500 for a moment
        try:
            obs = observations(sid, start, units, freq, agg)
            break
        except urllib.error.HTTPError as err:
            if err.code < 500 or attempt == 2:
                raise
            time.sleep(5 * (attempt + 1))
    out = [(d, v) for d, v in obs if v is not None]
    print(f"  {sid}: {len(out)} observations", flush=True)
    return out


def ebp_data():
    """GZ spread, excess bond premium and the model's recession probability, monthly."""
    rows = list(csv.DictReader(io.StringIO(get(EBP_CSV, as_json=False))))
    if not rows:
        raise ValueError("empty EBP file")
    cols = {k.strip().lower(): k for k in rows[0].keys()}
    print(f"  EBP columns: {list(cols)}", flush=True)
    pick = lambda *names: next((cols[n] for n in names if n in cols), None)  # noqa: E731
    dcol, gz, ebp, prob = pick("date"), pick("gz_spread", "gz"), pick("ebp"), pick("est_prob", "prob")
    out = {"gz": [], "ebp": [], "prob": []}
    for r in rows:
        d = r[dcol].strip()
        try:
            d = dt.date.fromisoformat(d[:10]).replace(day=1).isoformat()
        except ValueError:
            d = dt.datetime.strptime(d, "%m/%d/%Y").date().replace(day=1).isoformat()
        for key, col in (("gz", gz), ("ebp", ebp), ("prob", prob)):
            if col and r.get(col) not in (None, "", "NA", "."):
                v = float(r[col])
                out[key].append((d, v * 100 if key == "prob" and v <= 1 else v))
    print(f"  EBP: {len(out['ebp'])} months, last {out['ebp'][-1][0] if out['ebp'] else 'none'}", flush=True)
    return out


CMDI_XLSX = "https://www.newyorkfed.org/medialibrary/research/interactives/cmdi/downloads/Market%20CMDI.xlsx"


def xlsx_rows(blob):
    """Rows of every sheet in an .xlsx file, as {sheet name: [[cell, ...], ...]} (standard library only)."""
    import re
    import zipfile
    import xml.etree.ElementTree as ET
    ns = {"m": "http://schemas.openxmlformats.org/spreadsheetml/2006/main"}
    z = zipfile.ZipFile(io.BytesIO(blob))
    shared = []
    if "xl/sharedStrings.xml" in z.namelist():
        for si in ET.fromstring(z.read("xl/sharedStrings.xml")).findall("m:si", ns):
            shared.append("".join(t.text or "" for t in si.iter("{%s}t" % ns["m"])))
    wb = ET.fromstring(z.read("xl/workbook.xml"))
    rels = ET.fromstring(z.read("xl/_rels/workbook.xml.rels"))
    target = {r.get("Id"): r.get("Target") for r in rels}
    out = {}
    for sh in wb.find("m:sheets", ns):
        rid = sh.get("{http://schemas.openxmlformats.org/officeDocument/2006/relationships}id")
        path = "xl/" + target[rid].lstrip("/").replace("xl/", "", 1)
        rows = []
        for row in ET.fromstring(z.read(path)).iter("{%s}row" % ns["m"]):
            cells = {}
            for c in row.findall("m:c", ns):
                col = re.match(r"[A-Z]+", c.get("r")).group()
                idx = 0
                for ch in col:
                    idx = idx * 26 + ord(ch) - 64
                v = c.find("m:v", ns)
                val = None if v is None else v.text
                if c.get("t") == "s" and val is not None:
                    val = shared[int(val)]
                elif c.get("t") == "inlineStr":
                    val = "".join(t.text or "" for t in c.iter("{%s}t" % ns["m"]))
                cells[idx - 1] = val
            rows.append([cells.get(i) for i in range(max(cells) + 1)] if cells else [])
        out[sh.get("name")] = rows
    return out


def cmdi_data():
    """The New York Fed's Corporate Bond Market Distress Index: {"market": [...], "ig": [...], "hy": [...]}, weekly."""
    req = urllib.request.Request(CMDI_XLSX, headers={"User-Agent": "macro-moonshot-data-refresh"})
    with urllib.request.urlopen(req, timeout=60) as r:
        sheets = xlsx_rows(r.read())
    out = {}
    for name, rows in sheets.items():
        head_i = next((i for i, r in enumerate(rows[:15]) if r and any(isinstance(c, str) and ("date" in c.lower() or c.lower().startswith("eow")) for c in r)), None)
        if head_i is None:
            continue
        head = [(c or "").strip().lower() for c in rows[head_i]]
        dcol = next(i for i, c in enumerate(head) if "date" in c or c.startswith("eow"))
        for i, h in enumerate(head):
            key = ("hy" if ("hy" in h or "high" in h) else "ig" if ("ig" in h or "investment" in h)
                   else "market" if ("cmdi" in h or "market" in h or "index" in h) else None)
            if i == dcol or key is None or key in out:
                continue
            series = []
            for r in rows[head_i + 1:]:
                if len(r) <= max(i, dcol) or r[dcol] in (None, "") or num(r[i]) is None:
                    continue
                d = r[dcol]
                if num(d) is not None:  # Excel serial date
                    d = (dt.date(1899, 12, 30) + dt.timedelta(days=int(float(d)))).isoformat()
                else:
                    d = str(d)[:10]
                series.append((d, num(r[i])))
            if series:
                out[key] = sorted(series)
    print(f"  CMDI: { {k: (len(v), v[-1]) for k, v in out.items()} }", flush=True)
    if "market" not in out:
        raise ValueError("no CMDI column found")
    return out


def fiscal(path, **params):
    url = f"{FISCAL}/{path}?{urllib.parse.urlencode(params)}"
    return get(url)["data"]


def num(x):
    try:
        return float(x)
    except (TypeError, ValueError):
        return None


def first(rec, *names):
    for n in names:
        if rec.get(n) not in (None, "", "null"):
            return rec[n]
    return None


def td_auctions(since):
    """Coupon auctions from TreasuryDirect's auction web service, newest first. Fiscal Data's
    auctions_query stopped at Oct 22, 2026 (checked Dec 28), while TreasuryDirect has same-day results."""
    seen, out = set(), []
    for kind in ("Note", "Bond", "TIPS"):
        for r in get(f"{TREASURYDIRECT}?{urllib.parse.urlencode({'format': 'json', 'type': kind, 'pagesize': 80})}"):
            date = (r.get("auctionDate") or r.get("competitiveAuctionCloseDate") or "")[:10]
            hy = num(r.get("highYield"))
            if not date or date < since or hy is None or (r.get("floatingRate") or "").lower() == "yes":
                continue
            key = (r.get("cusip"), date)
            if key in seen:
                continue
            seen.add(key)
            comp = num(r.get("subtotalCompetitiveParAwardedInsideOfOfferingAmount"))
            share = lambda k: (num(r.get(k)) / comp * 100) if comp and num(r.get(k)) is not None else None  # noqa: E731
            tips = (r.get("inflationProtected") or r.get("inflationIndexSecurity") or "").lower() == "yes"
            term = (r.get("originalSecurityTerm") or r.get("securityTerm") or "").strip()
            reopen = (r.get("reopening") or "").lower() == "yes"
            label = f"{term} {'TIPS' if tips else (r.get('securityType') or '').lower()}{' (reopening)' if reopen else ''}".strip()
            size = num(r.get("offeringAmount"))
            out.append(dict(date=date, label=label, term=term, tips=tips, size=size / 1e9 if size else None,
                            high_yield=hy, btc=num(r.get("bidToCoverRatio")),
                            indirect=share("indirectBiddersCompetitiveParAwarded"),
                            direct=share("directBiddersCompetitiveParAwarded"),
                            dealer=share("primaryDealersCompetitiveParAwarded")))
    out.sort(key=lambda a: a["date"], reverse=True)
    return out


def auctions():
    """The most recent coupon auctions (notes, bonds, TIPS), newest first."""
    since = (TODAY - dt.timedelta(days=200)).isoformat()
    try:
        out = td_auctions(since)
        if out:
            print(f"  auctions: {len(out)} coupon auctions since {since} from TreasuryDirect, newest {out[0]['date']}", flush=True)
            return out
    except Exception as err:  # fall back to Fiscal Data
        print(f"  WARNING TreasuryDirect auctions: {err}", flush=True)
    # held auctions only: announced ones have no results yet
    # Notes and bonds only (TIPS are notes or bonds too): with bills included, 200 days is more than one
    # page, and the API returned the oldest page, so the table stuck at early October.
    rows = fiscal("v1/accounting/od/auctions_query", sort="-auction_date", **{
        "page[size]": "1000", "filter": f"auction_date:gte:{since},auction_date:lte:{TODAY.isoformat()},security_type:in:(Note,Bond)"})
    newest = max((r.get("auction_date") or "" for r in rows), default="")
    if len(rows) < 20 or newest < (TODAY - dt.timedelta(days=21)).isoformat():
        # the filter misbehaved: take the newest records of all kinds and filter here
        rows = [r for r in fiscal("v1/accounting/od/auctions_query", sort="-auction_date", **{"page[size]": "2000"})
                if since <= (r.get("auction_date") or "") <= TODAY.isoformat()]
    rows.sort(key=lambda r: r.get("auction_date") or "", reverse=True)
    out = []
    for r in rows:
        kind = (r.get("security_type") or "").strip()
        tips = (r.get("inflation_index_security") or "").strip().lower() == "yes" or "TIPS" in kind
        frn = (r.get("floating_rate") or "").strip().lower() == "yes" or "FRN" in kind
        if frn or kind.lower() in ("bill", "cmb") or (r.get("cash_management_bill_cmb") or "").lower() == "yes":
            continue
        hy = num(first(r, "high_yield", "high_investment_rate"))
        if hy is None:
            continue  # announced, not yet held
        comp = num(first(r, "comp_accepted", "total_accepted"))
        share = lambda k: (num(r.get(k)) / comp * 100) if comp and num(r.get(k)) is not None else None  # noqa: E731
        term = (first(r, "original_security_term", "security_term") or "").strip()
        reopen = (r.get("reopening") or "").strip().lower() == "yes"
        label = f"{term} {'TIPS' if tips else kind.lower()}{' (reopening)' if reopen else ''}".strip()
        out.append(dict(date=r.get("auction_date"), label=label, term=term, tips=tips,
                        size=num(first(r, "offering_amt", "total_accepted")), high_yield=hy,
                        btc=num(r.get("bid_to_cover_ratio")),
                        indirect=share("indirect_bidder_accepted"), direct=share("direct_bidder_accepted"),
                        dealer=share("primary_dealer_accepted")))
    print(f"  auctions: {len(out)} coupon auctions since {since}, newest {out[0]['date'] if out else 'none'}", flush=True)
    return out


def avg_rate():
    """Average interest rate on all interest-bearing federal debt, monthly."""
    rows = fiscal("v2/accounting/od/avg_interest_rates", sort="record_date",
                  **{"page[size]": "10000", "filter": "security_desc:eq:Total Interest-bearing Debt,record_date:gte:2007-01-01"})
    out = [(r["record_date"][:8] + "01", num(r.get("avg_interest_rate_amt"))) for r in rows]
    out = [o for o in out if o[1] is not None]
    print(f"  average interest rate: {len(out)} months", flush=True)
    return out


# ---------------------------------------------------------------- helpers

def mon(d):
    return dt.date.fromisoformat(d).strftime("%b %Y")


def day(d):
    t = dt.date.fromisoformat(d)
    return t.strftime("%b ") + str(t.day) + t.strftime(", %Y")


def last(s):
    return s[-1] if s else (None, None)


def back(s, months):
    """Observation at or before `months` months before the last one."""
    if not s:
        return (None, None)
    t = dt.date.fromisoformat(s[-1][0])
    y, m = divmod(t.year * 12 + t.month - 1 - months, 12)
    target = dt.date(y, m + 1, min(t.day, 28)).isoformat()
    for d, v in reversed(s):
        if d <= target:
            return (d, v)
    return (None, None)


def ser(label, s, nd=3):
    return {"label": label, "obs": [[d, round(v, nd)] for d, v in s]}


def bp(x):
    return f"{round(x * 100):+d} bp"


def pct(x, d=2):
    return f"{x:.{d}f}%"


def diff(a, b):
    """a minus b on matching dates."""
    mb = dict(b)
    return [(d, v - mb[d]) for d, v in a if d in mb]


def curve_label(x):
    return "Inverted" if x < 0 else "Flat" if x < 0.5 else "Upward"


def tone_of(x, calm, stress):
    """good below calm, concern above stress, watch between (for gauges where higher is worse)."""
    return "good" if x < calm else "concern" if x >= stress else "watch"


# ---------------------------------------------------------------- sections

def treasury_section(d):
    curve_now = [(lab, last(d["daily"][sid])) for lab, sid in TENORS]
    asof = max(v[0] for _, v in curve_now if v[0])
    ago = lambda n: [back(d["daily"][sid], n)[1] for _, sid in TENORS]  # noqa: E731
    now = [v[1] for _, v in curve_now]
    y10, y2, y3m, y30 = now[8], now[4], now[1], now[10]
    y10_1y = ago(12)[8]
    ff = last(d["DFF_d"])[1]
    s210, s3m = y10 - y2, y10 - y3m
    real = last(d["DFII10"])[1]
    be = last(d["T10YIE"])[1]
    tp = last(d["THREEFYTP10"])
    top = max(range(len(now)), key=lambda i: now[i])
    text = [
        f"The 10-year Treasury yield closed at {pct(y10)} on {day(asof)}, "
        f"{'up' if y10 >= y10_1y else 'down'} {abs(round((y10 - y10_1y) * 100))} bp from a year earlier.",
        f"The curve is {'upward sloping' if s210 > 0 and s3m > 0 else 'inverted' if s210 < 0 and s3m < 0 else 'mixed'}: "
        f"the 10-year is {bp(s210)} over the 2-year and {bp(s3m)} over the 3-month bill. "
        f"{'Both spreads were below zero for much of 2022 to 2024, a classic recession signal that so far has not been followed by one.' if s210 > 0 else 'An inverted curve has preceded most US recessions.'}",
        f"Short rates sit near the fed funds rate of {pct(ff)}; the highest point on the curve is the {TENORS[top][0]} at {pct(now[top])}.",
        f"Of the 10-year yield, about {pct(real)} is a real (inflation-adjusted) return, from TIPS, and {pct(be)} is the inflation investors expect over the decade.",
    ]
    if tp[1] is not None:
        text.append(f"The Fed's term-premium estimate, the extra pay for locking money up for 10 years, is {pct(tp[1])} ({mon(tp[0])}). "
                    f"It was below zero for most of 2016 to 2021.")
    curve = {"kind": "curve", "title": "The Treasury yield curve", "unit": "%", "x": [lab for lab, _ in TENORS],
             "series": [{"label": day(asof), "values": [round(v, 2) if v is not None else None for v in now]},
                        {"label": "6 months earlier", "values": [None if v is None else round(v, 2) for v in ago(6)]},
                        {"label": "A year earlier", "values": [None if v is None else round(v, 2) for v in ago(12)]}],
             "note": "Constant-maturity yields, daily closes. The dashed lines show where the curve sat 6 and 12 months ago."}
    charts = [
        curve,
        {"kind": "line", "title": "Fed policy and Treasury yields", "unit": "%",
         "series": [ser("Fed funds", d["DFF"], 2), ser("2-year", d["DGS2"], 2), ser("10-year", d["DGS10"], 2), ser("30-year", d["DGS30"], 2)],
         "note": "Monthly averages since 2007."},
        {"kind": "line", "title": "Curve slope", "unit": "pts", "target": 0, "target_label": "Inverted below 0",
         "series": [ser("10-year minus 2-year", d["T10Y2Y"], 2), ser("10-year minus 3-month", d["T10Y3M"], 2)],
         "note": "Below zero, short-term rates are higher than long-term ones."},
        {"kind": "line", "title": "Real yield and expected inflation (10-year)", "unit": "%",
         "series": [ser("Real yield (TIPS)", d["DFII10"], 2), ser("Breakeven inflation", d["T10YIE"], 2)],
         "note": "The nominal 10-year yield is roughly the two added together."},
        {"kind": "line", "title": "10-year term premium", "unit": "%", "target": 0, "target_label": "0",
         "series": [ser("Term premium (Kim-Wright, Federal Reserve)", d["THREEFYTP10"], 2)],
         "note": "The part of the 10-year yield that pays for the risk of holding a long bond, rather than expected short rates."},
    ]
    rows = []
    for i, (lab, sid) in enumerate(TENORS):
        n, m1, y1 = now[i], back(d["daily"][sid], 1)[1], ago(12)[i]
        rows.append({"label": lab, "cells": [n, None if m1 is None else (n - m1) * 100, None if y1 is None else (n - y1) * 100]})
    table = {"title": f"Treasury yields on {day(asof)}", "columns": ["Yield %", "1-month change, bp", "1-year change, bp"],
             "decimals": [2, 0, 0], "signed": [False, True, True], "rows": rows}
    gauges = [
        dict(name="10-year Treasury yield", value=pct(y10), tone="info",
             note=f"{'Up' if y10 >= y10_1y else 'Down'} {abs(round((y10 - y10_1y) * 100))} bp from a year ago. The benchmark that mortgages and corporate bonds are priced off.",
             src="DGS10", when=day(asof)),
        dict(name="Curve: 10-year minus 2-year", value=bp(s210), tone="concern" if s210 < 0 else "info", label=curve_label(s210),
             note="Below zero (inverted) has preceded most recessions. Under +50 bp is flat by historical standards.", src="T10Y2Y", when=day(asof)),
        dict(name="Curve: 10-year minus 3-month", value=bp(s3m), tone="concern" if s3m < 0 else "info", label=curve_label(s3m),
             note="The New York Fed's preferred recession signal.", src="T10Y3M", when=day(asof)),
        dict(name="10-year real yield", value=pct(real), tone="info", label="High" if real >= 2 else "",
             note="Inflation-adjusted yield on 10-year TIPS. Above 2% is high by post-2008 standards and squeezes borrowers.", src="DFII10",
             when=day(last(d["DFII10_d"])[0]) if d["DFII10_d"] else ""),
    ]
    return {"key": "treasuries", "title": "Treasuries", "agency": "U.S. Treasury and Federal Reserve (H.15) via FRED",
            "dek": "The risk-free curve that every other bond is priced off.", "ref_label": day(asof),
            "link": "https://www.federalreserve.gov/releases/h15/", "link_label": "The Fed's H.15 release",
            "text": text, "charts": charts, "tables": [table]}, gauges, dict(y10=y10, s210=s210, real=real)


def corporate_section(d, eb, cm=None):
    hqm = diff(d["HQMCB10YR"], d["GS10"])
    text, charts, gauges = [], [], []
    if cm:
        m = last(cm["market"])
        parts = [f"The New York Fed's Corporate Bond Market Distress Index, which runs from 0 (calm) to 1 (2008-style seizure), reads {m[1]:.2f} for the whole market"]
        if cm.get("hy"):
            h, h1 = last(cm["hy"]), back(cm["hy"], 3)[1]
            parts.append(f", {h[1]:.2f} for junk bonds" + (f" ({'up' if h[1] >= h1 else 'down'} from {h1:.2f} three months earlier)" if h1 is not None else ""))
        if cm.get("ig"):
            parts.append(f" and {last(cm['ig'])[1]:.2f} for investment grade")
        text.append("".join(parts) + f" (week of {day(m[0])}).")
        lines = [ser("Whole market", [o for o in cm["market"] if o[0] >= LONG], 3)]
        if cm.get("ig"):
            lines.append(ser("Investment grade", [o for o in cm["ig"] if o[0] >= LONG], 3))
        if cm.get("hy"):
            lines.append(ser("High yield (junk)", [o for o in cm["hy"] if o[0] >= LONG], 3))
        charts.append({"kind": "line", "title": "Corporate bond market distress (New York Fed)", "unit": "index, 0 to 1", "series": lines,
                       "source": "Federal Reserve Bank of New York, Corporate Bond Market Distress Index", "weekly": True,
                       "note": "Weekly. Blends issuance, pricing and trading conditions. It neared 1 in late 2008 and spiked again in March 2020."})
        gauges.append(dict(name="Bond market distress (NY Fed)", value=f"{m[1]:.2f}", tone=tone_of(m[1], 0.2, 0.4),
                           note="0 is calm, 1 is a 2008-style seizure. Below 0.2 calm, above 0.4 stressed.", src="NY Fed CMDI", when=day(m[0])))
        if cm.get("hy"):
            h = last(cm["hy"])
            gauges.append(dict(name="Junk bond distress (NY Fed)", value=f"{h[1]:.2f}", tone=tone_of(h[1], 0.2, 0.4),
                               note="The high-yield part of the same index, where trouble usually shows first.", src="NY Fed CMDI", when=day(h[0])))
    if eb and eb["gz"]:
        gz, ebp_, prob = eb["gz"], eb["ebp"], eb["prob"]
        med = statistics.median(v for _, v in gz)
        g, e = last(gz), last(ebp_)
        g1 = back(gz, 12)[1]
        text.append(f"The Fed's GZ credit spread, the average extra yield on thousands of corporate bonds over matching Treasuries, "
                    f"was {pct(g[1])} in {mon(g[0])}, {'above' if g[1] > med else 'below'} its long-run median of {pct(med)}"
                    + (f" and {'up' if g[1] >= g1 else 'down'} {abs(round((g[1] - g1) * 100))} bp from a year earlier." if g1 is not None else "."))
        text.append(f"The excess bond premium, the slice of that spread not explained by expected defaults, is {e[1]:+.2f} points. "
                    + ("Above zero means investors are more nervous than company finances justify; readings like this have come before slowdowns."
                       if e[1] > 0 else "Below zero means investors are, if anything, relaxed about corporate risk."))
        if prob:
            p = last(prob)
            text.append(f"The Fed staff model built on the premium puts the chance of a recession within a year at about {round(p[1])}% ({mon(p[0])}).")
        charts.append({"kind": "line", "title": "Corporate credit spread (GZ) and excess bond premium", "unit": "pts",
                       "series": [ser("GZ spread", [o for o in gz if o[0] >= "1990-01-01"], 2),
                                  ser("Excess bond premium", [o for o in ebp_ if o[0] >= "1990-01-01"], 2)],
                       "target": 0, "target_label": "0", "source": "Federal Reserve Board (Gilchrist-Zakrajšek)",
                       "note": "Monthly since 1990. Spikes line up with 2001, 2008, 2011, 2016 and 2020."})
        if prob:
            charts.append({"kind": "line", "title": "Recession probability from the bond market", "unit": "%",
                           "series": [ser("Probability of recession in the next 12 months", [o for o in prob if o[0] >= "1990-01-01"], 1)],
                           "source": "Federal Reserve Board", "note": "Fed staff estimate from the excess bond premium and the yield curve."})
        gauges.append(dict(name="Corporate credit spread (GZ)", value=pct(g[1]), tone="good" if g[1] < med else "watch" if g[1] < med + 1 else "concern",
                           note=f"Extra yield on corporate bonds over Treasuries. Long-run median {pct(med)}.", src="Fed GZ", when=mon(g[0])))
        gauges.append(dict(name="Excess bond premium", value=f"{e[1]:+.2f}", tone=tone_of(e[1], 0, 0.5),
                           note="Investor nerves beyond expected defaults. Below 0 calm, 0 to 0.5 elevated, above 0.5 stressed.", src="Fed EBP", when=mon(e[0])))
    if hqm:
        h = last(hqm)
        c10 = last(d["HQMCB10YR"])
        h1 = back(hqm, 12)[1]
        text.append(f"High-grade companies (rated A or better) paid about {pct(c10[1])} to borrow for 10 years in {mon(c10[0])}, "
                    f"{round(h[1] * 100)} bp over the Treasury" + (f", versus {round(h1 * 100)} bp a year earlier." if h1 is not None else "."))
        charts.append({"kind": "line", "title": "High-grade corporate vs Treasury (10-year)", "unit": "%",
                       "series": [ser("High-grade corporate yield", d["HQMCB10YR"], 2), ser("10-year Treasury", d["GS10"], 2),
                                  ser("Spread", hqm, 2)],
                       "source": "U.S. Treasury HQM corporate curve via FRED",
                       "note": "Treasury's High Quality Market curve is built from AAA, AA and A-rated corporate bonds. Monthly."})
        gauges.append(dict(name="High-grade corporate spread", value=f"{round(h[1] * 100)} bp", tone=tone_of(h[1], 1.2, 1.7),
                           note="10-year AAA-A corporate yield minus the 10-year Treasury. Below 120 bp calm, above 170 bp stressed.",
                           src="HQMCB10YR", when=mon(h[0])))
    nf = d["NFCICREDIT"]
    if nf:
        n = last(nf)
        text.append(f"The Chicago Fed's credit conditions gauge reads {n[1]:+.2f}: "
                    + ("credit is about as easy to get as usual." if abs(n[1]) < 0.1 else
                       "credit is easier to get than average." if n[1] < 0 else "credit is tighter than average."))
        charts.append({"kind": "line", "title": "Credit conditions (Chicago Fed)", "unit": "index", "target": 0, "target_label": "Average",
                       "series": [ser("Credit subindex of the NFCI", nf, 2)], "source": "Federal Reserve Bank of Chicago via FRED",
                       "note": "Above zero means tighter than average."})
        gauges.append(dict(name="Credit conditions (Chicago Fed)", value=f"{n[1]:+.2f}", tone=tone_of(n[1], 0.1, 0.5),
                           note="0 is average; below 0 is easier than usual. Under +0.1 calm, above +0.5 stressed.", src="NFCICREDIT", when=day(n[0])))
    debt = d["NCBDBIQ027S"]
    if debt:
        b = last(debt)
        b1 = back(debt, 12)[1]
        text.append(f"US non-financial companies had ${b[1] / 1e6:.1f} trillion of bonds outstanding in {quarter(b[0])}"
                    + (f", {(b[1] / b1 - 1) * 100:+.1f}% from a year earlier." if b1 else "."))
        charts.append({"kind": "line", "title": "Corporate bonds outstanding", "unit": "$ trillion", "quarterly": True,
                       "series": [ser("Non-financial corporate debt securities", [(dd, v / 1e6) for dd, v in debt], 3)],
                       "source": "Federal Reserve Z.1 via FRED", "note": "Quarterly, from the Fed's Financial Accounts."})
    return {"key": "corporate", "title": "Corporate bonds", "agency": "Federal Reserve and U.S. Treasury",
            "dek": "What companies pay to borrow, and how nervous lenders are.", "ref_label": "Corporate credit",
            "link": "https://www.federalreserve.gov/econres/notes/feds-notes/updating-the-recession-risk-and-the-excess-bond-premium-20161006.html",
            "link_label": "The Fed's note on the excess bond premium",
            "text": text, "charts": charts, "tables": []}, gauges


def quarter(d):
    t = dt.date.fromisoformat(d)
    return f"Q{(t.month - 1) // 3 + 1} {t.year}"


def supply_section(d, auc, rate):
    text, charts, tables = [], [], []
    if auc:
        latest10 = next((a for a in auc if a["term"].startswith("10-Year") and not a["tips"]), None)
        a0 = auc[0]
        text.append(f"The most recent coupon auction was the {a0['label']} on {day(a0['date'])}: "
                    f"{'$' + format(round(a0['size'] / 1e9), ',') + ' billion' if a0['size'] else ''} sold at {pct(a0['high_yield'], 3)}"
                    + (f" with {a0['btc']:.2f} dollars bid for every dollar on offer." if a0['btc'] else "."))
        btcs = [a["btc"] for a in auc[:14] if a["btc"]]
        if btcs:
            text.append(f"Across the last {min(len(auc), 14)} note, bond and TIPS auctions, bid-to-cover averaged {statistics.mean(btcs):.2f}; "
                        "around 2.4 to 2.6 is normal, and lower means thinner demand.")
        dl = [a["dealer"] for a in auc[:14] if a["dealer"] is not None]
        if dl:
            text.append(f"Primary dealers, who must bid and take what others don't, were left with {statistics.mean(dl):.1f}% on average. "
                        "A high dealer share is a sign of weak outside demand.")
        if latest10 and latest10 is not a0:
            text.append(f"The last 10-year note sold at {pct(latest10['high_yield'], 3)} on {day(latest10['date'])}.")
        tables.append({"title": "Recent Treasury auctions", "columns": ["Size, $bn", "High yield %", "Bid-to-cover", "Indirect %", "Direct %", "Dealers %"],
                       "decimals": [0, 3, 2, 1, 1, 1],
                       "rows": [{"label": f"{day(a['date'])[:-6]} · {a['label']}",
                                 "cells": [a["size"] / 1e9 if a["size"] else None, a["high_yield"], a["btc"], a["indirect"], a["direct"], a["dealer"]]}
                                for a in auc[:14]],
                       "note": "Notes, bonds and TIPS (TIPS yields are real yields). Indirect bidders are mostly foreign central banks and funds bidding through dealers. Source: U.S. Treasury, TreasuryDirect."})
    hold = [s for s in (d["GFDEBTN"], d["FDHBFIN"], d["TREAST"]) if s]
    if len(hold) == 3:
        tot, fgn, fed = last(d["GFDEBTN"]), last(d["FDHBFIN"]), last(d["TREAST"])
        peak = max(d["TREAST"], key=lambda o: o[1])
        text.append(f"Federal debt reached ${tot[1] / 1e6:.1f} trillion in {quarter(tot[0])}. Foreign investors held ${fgn[1] / 1e3:.1f} trillion "
                    f"({quarter(fgn[0])}) and the Fed ${fed[1] / 1e6:.1f} trillion"
                    + (f", versus a peak of ${peak[1] / 1e6:.1f} trillion in {peak[0][:4]}." if peak[1] > fed[1] * 1.05 else ", its most ever."))
        charts.append({"kind": "line", "title": "Who holds Treasury debt", "unit": "$ trillion", "quarterly": True,
                       "series": [ser("Total federal debt", [(a, v / 1e6) for a, v in d["GFDEBTN"]], 2),
                                  ser("Held by foreign investors", [(a, v / 1e3) for a, v in d["FDHBFIN"]], 2),
                                  ser("Held by the Fed", [(a, v / 1e6) for a, v in d["TREAST"]], 2)],
                       "source": "U.S. Treasury and Federal Reserve via FRED", "note": "Quarterly."})
    if rate:
        r = last(rate)
        r1 = back(rate, 12)[1]
        text.append(f"The average interest rate on all interest-bearing federal debt was {pct(r[1], 2)} in {mon(r[0])}"
                    + (f", up from {pct(r1, 2)} a year earlier, as old low-rate debt is refinanced at today's yields." if r1 and r[1] > r1
                       else f", versus {pct(r1, 2)} a year earlier." if r1 else "."))
        charts.append({"kind": "line", "title": "Average interest rate on federal debt", "unit": "%",
                       "series": [ser("Total interest-bearing debt", rate, 3)], "source": "U.S. Treasury, Fiscal Data",
                       "note": "Monthly. It moves slowly because only part of the debt is refinanced each year."})
    return {"key": "supply", "title": "Auctions and supply", "agency": "U.S. Treasury",
            "dek": "How much Washington borrows, who buys it and what it costs.", "ref_label": "Treasury auctions",
            "link": "https://www.treasurydirect.gov/auctions/announcements-data-results/", "link_label": "TreasuryDirect auction results",
            "text": text, "charts": charts, "tables": tables}


def verdict(treas, gauges):
    credit = [g for g in gauges if g["name"] in ("Excess bond premium", "Corporate credit spread (GZ)", "High-grade corporate spread",
                                                  "Credit conditions (Chicago Fed)", "Bond market distress (NY Fed)", "Junk bond distress (NY Fed)")]
    bad = sum(g["tone"] == "concern" for g in credit)
    watch = sum(g["tone"] == "watch" for g in credit)
    tone = "concern" if bad >= 2 else "watch" if bad or watch >= 2 else "good"
    head = {"good": "Credit is calm; the action is in Treasury yields.",
            "watch": "Credit is showing some strain.",
            "concern": "Credit markets are under stress."}[tone]
    parts = [f"The 10-year Treasury yields {pct(treas['y10'])} and the curve is {'inverted' if treas['s210'] < 0 else 'positively sloped'} "
             f"({bp(treas['s210'])} from 2 to 10 years)."]
    if credit:
        parts.append(f"{len(credit) - bad - watch} of {len(credit)} corporate credit gauges are calm, {watch} elevated and {bad} stressed.")
    parts.append("Lower-rated (junk) bonds and private credit are where trouble usually shows first; see the market notes below.")
    return dict(tone=tone, head=head, text=" ".join(parts))


# ---------------------------------------------------------------- main

def load_existing():
    try:
        text = OUT.read_text()
        return json.loads(text[text.index("=") + 1:].rstrip().rstrip(";"))
    except (OSError, ValueError):
        return {}


def main():
    old = load_existing()
    old_secs = {s["key"]: s for s in old.get("sections", [])}
    d = {}
    try:
        start_daily = (TODAY - dt.timedelta(days=420)).isoformat()
        d["daily"] = {sid: fred(sid, start_daily, freq=None) for _, sid in TENORS}
        for sid in ("DFF", "DGS2", "DGS10", "DGS30", "T10Y2Y", "T10Y3M", "DFII10", "T10YIE", "THREEFYTP10", "GS10", "HQMCB10YR"):
            d[sid] = fred(sid, LONG, freq=None if sid in ("GS10", "HQMCB10YR") else "m")
        d["DFF_d"] = fred("DFF", start_daily, freq=None)
        d["DFII10_d"] = fred("DFII10", start_daily, freq=None)
        d["NFCICREDIT"] = fred("NFCICREDIT", LONG, freq="m")
        for sid in ("NCBDBIQ027S", "GFDEBTN", "FDHBFIN"):
            d[sid] = fred(sid, LONG, freq=None)
        d["TREAST"] = fred("TREAST", LONG, freq="q", agg="eop")
    except Exception as err:  # FRED is down: keep the previous page
        sys.exit(f"FRED download failed ({err}); keeping {OUT.name}")

    def safe(name, fn):
        try:
            return fn()
        except Exception as err:
            print(f"  WARNING {name}: {err}", flush=True)
            return None

    eb = safe("excess bond premium", ebp_data)
    cm = safe("NY Fed distress index", cmdi_data)
    auc = safe("auctions", auctions)
    rate = safe("average interest rate", avg_rate)

    treas, g1, tvals = treasury_section(d)
    corp, g2 = corporate_section(d, eb, cm)
    supply = supply_section(d, auc, rate)
    # a part whose source was down keeps what the last good run had
    if eb is None and "corporate" in old_secs:
        keep = [c for c in old_secs["corporate"]["charts"] if c.get("source", "").startswith("Federal Reserve Board")]
        corp["charts"] = keep + corp["charts"]
        g2 = [g for g in old.get("gauges", []) if g["src"] in ("Fed GZ", "Fed EBP")] + g2
    if cm is None and "corporate" in old_secs:
        corp["charts"] = [c for c in old_secs["corporate"]["charts"] if c.get("source", "").startswith("Federal Reserve Bank of New York")] + corp["charts"]
        g2 = [g for g in old.get("gauges", []) if g["src"] == "NY Fed CMDI"] + g2
    if auc is None and "supply" in old_secs:
        supply["tables"] = old_secs["supply"]["tables"]
    if rate is None and "supply" in old_secs:
        supply["charts"] += [c for c in old_secs["supply"]["charts"] if c["title"].startswith("Average interest")]
    gauges = g1 + g2
    desk = json.loads(DESK.read_text()) if DESK.exists() else {}
    payload = {"updated": TODAY.isoformat(), "verdict": verdict(tvals, gauges), "gauges": gauges,
               "sections": [treas, corp, supply], "desk": desk}
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text("window.BONDS = " + json.dumps(payload, separators=(",", ":")) + ";\n")
    print(f"wrote {OUT} ({len(gauges)} gauges)")


if __name__ == "__main__":
    main()
