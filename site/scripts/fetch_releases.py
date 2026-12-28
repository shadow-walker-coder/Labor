"""Build the release deep dives (site/releases/) straight from BLS and BEA.

Writes site/releases/data/releases.js: for each release (CPI, jobs, JOLTS, PCE and GDP) a
short write-up generated from the newest numbers, chart data and detail tables.

Usage:
    BLS_API_KEY=... BEA_API_KEY=... python site/scripts/fetch_releases.py

BLS_API_KEY is optional (without it the BLS allows fewer, smaller requests a day);
BEA_API_KEY is needed for the PCE and GDP section. A section whose data can't be fetched
keeps what the existing file had, so one agency's outage never blanks the page.
Uses only the Python standard library.
"""

import datetime as dt
import json
import os
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

OUT = Path(__file__).resolve().parent.parent / "releases" / "data" / "releases.js"
TODAY = dt.date.today()
START_YEAR = TODAY.year - 9          # keyless BLS requests can span at most 10 years
SHOW_FROM = f"{TODAY.year - 7}-01-01"  # charts show the last several years
RECENT = f"{TODAY.year - 4}-01-01"     # detail charts start after the 2020-21 swings

# ---------------------------------------------------------------- series lists

# CPI items: (label, BLS item code, group). SA ("CUSR") for monthly change, NSA ("CUUR")
# for 12-month change, which is how the BLS itself reports them.
CPI_ITEMS = [
    ("All items", "SA0", "Headline"),
    ("Core (less food and energy)", "SA0L1E", "Headline"),
    ("Food", "SAF1", "Food"),
    ("Food at home", "SAF11", "Food"),
    ("Food away from home", "SEFV", "Food"),
    ("Meats, poultry, fish and eggs", "SAF112", "Food"),
    ("Eggs", "SEFH", "Food"),
    ("Energy", "SA0E", "Energy"),
    ("Gasoline", "SETB01", "Energy"),
    ("Electricity", "SEHF01", "Energy"),
    ("Utility (piped) gas", "SEHF02", "Energy"),
    ("Core goods", "SACL1E", "Core goods"),
    ("New vehicles", "SETA01", "Core goods"),
    ("Used cars and trucks", "SETA02", "Core goods"),
    ("Apparel", "SAA", "Core goods"),
    ("Household furnishings and operations", "SAH3", "Core goods"),
    ("Core services", "SASLE", "Core services"),
    ("Shelter", "SAH1", "Core services"),
    ("Rent of primary residence", "SEHA", "Core services"),
    ("Owners' equivalent rent", "SEHC", "Core services"),
    ("Lodging away from home", "SEHB", "Core services"),
    ("Medical care services", "SAM2", "Core services"),
    ("Transportation services", "SAS4", "Core services"),
    ("Motor vehicle insurance", "SETE", "Core services"),
    ("Motor vehicle maintenance and repair", "SETD", "Core services"),
    ("Airline fares", "SETG01", "Core services"),
    ("Recreation", "SAR", "Other"),
]

# BLS relative importance (CPI-U, U.S. city average, December of each year), in percent.
# The December table of year Y weights data for year Y+1. Add a row each February when the
# BLS publishes the new table: https://www.bls.gov/cpi/tables/relative-importance/
RELATIVE_IMPORTANCE = {
    2023: {"Food": 13.474, "Energy": 6.936, "Core goods": 20.705, "Core services": 58.885, "Shelter": 35.314},
    2025: {"Food": 13.698, "Energy": 6.383, "Core goods": 19.176, "Core services": 60.744, "Shelter": 35.625},
}

INDUSTRIES = [  # CES supersectors: (label, series)
    ("Construction", "CES2000000001"), ("Manufacturing", "CES3000000001"),
    ("Trade, transportation and utilities", "CES4000000001"), ("Information", "CES5000000001"),
    ("Financial activities", "CES5500000001"), ("Professional and business services", "CES6000000001"),
    ("Health care and social assistance", "CES6562000001"), ("Private education", "CES6561000001"),
    ("Leisure and hospitality", "CES7000000001"), ("Other services", "CES8000000001"),
    ("Mining and logging", "CES1000000001"), ("Government", "CES9000000001"),
]
JOBS = {
    "payrolls": "CES0000000001", "private": "CES0500000001", "health": "CES6562000001",
    "unrate": "LNS14000000", "household": "LNS12000000", "prime_epop": "LNS12300060",
    "pt_econ": "LNS12032194", "labor_force": "LNS11000000",
    "u_16_19": "LNS14000012", "u_20_24": "LNS14000036", "u_25_54": "LNS14000060",
    "losers_temp": "LNS13023653", "losers_perm": "LNS13026638", "leavers": "LNS13023705",
    "reentrants": "LNS13023557", "new_entrants": "LNS13023569", "unemployed": "LNS13000000",
    "ahe": "CES0500000003",
}
JOLTS = {"openings": "JTS000000000000000JOL", "jo_rate": "JTS000000000000000JOR",
         "hires_rate": "JTS000000000000000HIR", "quits_rate": "JTS000000000000000QUR",
         "layoffs_rate": "JTS000000000000000LDR"}
JOLTS_INDUSTRIES = [
    ("Construction", "230000"), ("Manufacturing", "300000"), ("Wholesale trade", "420000"),
    ("Retail trade", "440000"), ("Transportation, warehousing and utilities", "480099"),
    ("Information", "510000"), ("Finance and insurance", "520000"), ("Real estate", "530000"),
    ("Professional and business services", "540099"), ("Health care and social assistance", "620000"),
    ("Leisure and hospitality", "700000"), ("Other services", "810000"),
    ("Federal government", "910000"), ("State and local government", "920000"),
]
JOLTS_SIZES = [("1 to 9 employees", "1"), ("10 to 49", "2"), ("50 to 249", "3"),
               ("250 to 999", "4"), ("1,000 to 4,999", "5"), ("5,000 or more", "6")]


def jolts_id(industry, element="JOL", size="0"):
    """JTS + industry (6) + state and area (7) + size class (2) + data element and level."""
    return f"JTS{industry}0000000{size:0>2}{element}"


# Unemployment rate by broad occupation group (CPS, not seasonally adjusted), for the AI
# exposure section. Weights come from releases/data/ai_exposure_weights.json (build_ai_weights.py).
OCCUPATION_RATES = {
    "Management, business, and financial operations": "LNU04032216",
    "Professional and related": "LNU04032217", "Service": "LNU04032218",
    "Sales and related": "LNU04032220", "Office and administrative support": "LNU04032221",
    "Farming, fishing, and forestry": "LNU04032223", "Construction and extraction": "LNU04032224",
    "Installation, maintenance, and repair": "LNU04032225", "Production": "LNU04032227",
    "Transportation and material moving": "LNU04032228",
}
AI_WEIGHTS = OUT.parent / "ai_exposure_weights.json"


# ---------------------------------------------------------------- download

def get_json(url, body=None):
    headers = {"User-Agent": "macro-moonshot-data-refresh"}
    data = None
    if body is not None:
        data = json.dumps(body).encode()
        headers["Content-Type"] = "application/json"
    for attempt in range(4):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, data=data, headers=headers), timeout=60) as r:
                return json.load(r)
        except urllib.error.HTTPError as err:
            if err.code < 500 or attempt == 3:
                raise
            time.sleep(10 * (attempt + 1))


def bls(ids):
    """{series id: {YYYY-MM-01: value}} for monthly BLS series."""
    key = os.environ.get("BLS_API_KEY")
    url = "https://api.bls.gov/publicAPI/" + ("v2" if key else "v1") + "/timeseries/data/"
    per = 50 if key else 25
    out = {}
    ids = sorted(set(ids))
    for i in range(0, len(ids), per):
        body = {"seriesid": ids[i:i + per], "startyear": str(START_YEAR), "endyear": str(TODAY.year)}
        if key:
            body["registrationkey"] = key
        resp = get_json(url, body)
        if resp.get("status") != "REQUEST_SUCCEEDED":
            raise RuntimeError(f"BLS: {resp.get('status')} {resp.get('message')}")
        for s in resp["Results"]["series"]:
            lv = {}
            for row in s.get("data", []):
                p = row.get("period", "")
                try:
                    v = float(row["value"])
                except (KeyError, ValueError):
                    continue
                if p.startswith("M") and p != "M13":
                    lv[f"{row['year']}-{p[1:]}-01"] = v
            out[s["seriesID"]] = dict(sorted(lv.items()))
        print(f"  BLS ({'with BLS_API_KEY' if key else 'no key'}): {min(i + per, len(ids))} of {len(ids)} series"
              + (f" ({'; '.join(resp['message'])[:200]})" if resp.get("message") else ""), flush=True)
    return out


def bea(table, freq):
    """{line number: {date: value}} for one NIPA table; quarterly dates are the quarter's first month."""
    key = os.environ.get("BEA_API_KEY")
    if not key:
        raise RuntimeError("no BEA_API_KEY set")
    years = ",".join(str(y) for y in range(min(START_YEAR, 2016), TODAY.year + 1))  # from 2016 for 2017-19 averages
    params = dict(UserID=key, method="GetData", DataSetName="NIPA", TableName=table,
                  Frequency=freq, Year=years, ResultFormat="JSON")
    resp = get_json("https://apps.bea.gov/api/data?" + urllib.parse.urlencode(params))
    res = resp.get("BEAAPI", {}).get("Results", {})
    res = res[0] if isinstance(res, list) and res else res
    if not isinstance(res, dict) or "Data" not in res:
        raise RuntimeError(f"BEA {table}: {res.get('Error') if isinstance(res, dict) else res}")
    out, names = {}, {}
    for row in res["Data"]:
        try:
            v = float(str(row["DataValue"]).replace(",", ""))
        except ValueError:
            continue
        tp = row["TimePeriod"]
        date = f"{tp[:4]}-{tp[5:7]}-01" if "M" in tp else f"{tp[:4]}-{(int(tp[-1]) - 1) * 3 + 1:02d}-01"
        n = int(row["LineNumber"])
        out.setdefault(n, {})[date] = v
        names[n] = row.get("LineDescription", "")
    print(f"  BEA {table}: {len(out)} lines", flush=True)
    return {n: dict(sorted(v.items())) for n, v in out.items()}, names


# ---------------------------------------------------------------- math helpers

def shift(date, months):
    y, m = int(date[:4]), int(date[5:7]) + months
    y, m = y + (m - 1) // 12, (m - 1) % 12 + 1
    return f"{y}-{m:02d}-01"


def pct(lv, months, annualize=False):
    out = {}
    for d, v in lv.items():
        p = lv.get(shift(d, -months))
        if p:
            r = v / p
            out[d] = ((r ** (12 / months) if annualize else r) - 1) * 100
    return out


def diff(lv, months=1):
    return {d: v - lv[shift(d, -months)] for d, v in lv.items() if shift(d, -months) in lv}


def rolling(series, n):
    ds = list(series)
    return {d: sum(series[x] for x in ds[i - n + 1:i + 1]) / n
            for i, d in enumerate(ds) if i >= n - 1 and all(shift(d, -k) in series for k in range(n))}


def last(series):
    return next(iter(reversed(series.items())), (None, None))


def at(series, date):
    return series.get(date)


def obs(series, start=SHOW_FROM, nd=3):
    return [[d, round(v, nd)] for d, v in series.items() if d >= start]


def month(date):
    return dt.date.fromisoformat(date).strftime("%B %Y")


def mon(date):
    return dt.date.fromisoformat(date).strftime("%b %Y")


def quarter(date):
    return f"Q{(int(date[5:7]) - 1) // 3 + 1} {date[:4]}"


def f1(x):
    return f"{x:.1f}"


def signed(x, d=1):
    return f"{x:+.{d}f}".replace("-", "−")


def updown(x, unit="", d=1, flat=0.05):
    if x is None:
        return "unchanged"
    if abs(x) < flat:
        return "about unchanged"
    return f"{'up' if x > 0 else 'down'} {abs(x):.{d}f}{unit}"


def moved(x):
    if x is None:
        return "were unchanged"
    if abs(x) < 0.05:
        return "were about unchanged"
    return f"{'rose' if x > 0 else 'fell'} {abs(x):.1f}%"


def weights(year):
    have = [y for y in RELATIVE_IMPORTANCE if y <= year - 1]
    return {k: v / 100 for k, v in RELATIVE_IMPORTANCE[max(have) if have else min(RELATIVE_IMPORTANCE)].items()}


# ---------------------------------------------------------------- sections

def cpi_section(data):
    sa = {code: data.get("CUSR0000" + code, {}) for _, code, _ in CPI_ITEMS}
    nsa = {code: data.get("CUUR0000" + code, {}) for _, code, _ in CPI_ITEMS}
    yoy = {c: pct(nsa[c], 12) for c in nsa}
    mom = {c: pct(sa[c], 1) for c in sa}
    ann3 = {c: pct(sa[c], 3, annualize=True) for c in sa}
    ref, head_y = last(yoy["SA0"])
    if ref is None:
        raise RuntimeError("no CPI data")

    # contributions to the 12-month rate, rescaled so the bars add up to the headline
    contrib = {k: [] for k in ("Food", "Energy", "Core goods", "Shelter", "Core services ex shelter")}
    for d, h in yoy["SA0"].items():
        if d < SHOW_FROM:
            continue
        w = weights(int(d[:4]))
        parts = [yoy[c].get(d) for c in ("SAF1", "SA0E", "SACL1E", "SAH1", "SASLE")]
        if None in parts:
            continue
        food, energy, goods, shelter, services = parts
        raw = {"Food": food * w["Food"], "Energy": energy * w["Energy"], "Core goods": goods * w["Core goods"],
               "Shelter": shelter * w["Shelter"],
               "Core services ex shelter": services * w["Core services"] - shelter * w["Shelter"]}
        total = sum(raw.values())
        k = h / total if abs(total) > 0.05 else 1
        for name, v in raw.items():
            contrib[name].append([d, round(v * k, 3)])
    latest_c = {k: v[-1][1] for k, v in contrib.items() if v and v[-1][0] == ref}

    # "supercore": core services less shelter, chain-linked each December with the relative-importance weights
    sc = {}
    cs, sh = nsa["SASLE"], nsa["SAH1"]
    level = None
    for d in cs:
        if d[5:7] == "12" and level is None and d in sh:
            level, base = 100.0, d
            sc[d] = level
        elif level is not None and d in sh:
            w = weights(int(base[:4]) + 1)
            val = sc[base] * (w["Core services"] * cs[d] / cs[base] - w["Shelter"] * sh[d] / sh[base]) / (w["Core services"] - w["Shelter"])
            sc[d] = val
            if d[5:7] == "12":
                base = d
    sc_y = pct(sc, 12)

    core_y = yoy["SA0L1E"].get(ref)
    prev = shift(ref, -1)
    m_head, m_core = mom["SA0"].get(ref), mom["SA0L1E"].get(ref)
    text = [
        f"Consumer prices {change_phrase(m_head, True)} in {month(ref)} after seasonal adjustment and were "
        f"{f1(head_y)}% higher than a year earlier"
        + (f", {updown(head_y - yoy['SA0'][prev], ' points')} from {mon(prev)}'s pace." if prev in yoy["SA0"] else "."),
        f"Core prices, which leave out food and energy, {change_phrase(m_core, True)} on the month and were up {f1(core_y)}% over the year."
        if core_y is not None else "",
    ]
    if latest_c:
        top = max(latest_c, key=lambda k: latest_c[k])
        rest = sorted((k for k in latest_c if k != top), key=lambda k: -latest_c[k])[0]
        text.append(f"{top} added the most to the 12-month rate, about {f1(latest_c[top])} of the {f1(head_y)} "
                    f"percentage points, followed by {rest.lower()} at {f1(latest_c[rest])}.")
    if ref in sc_y:
        text.append(f"Core services outside housing, the slice the Fed watches for wage-driven inflation, "
                    f"were up {f1(sc_y[ref])}% from a year earlier.")
    if ref in ann3["SA0"] and ref in ann3["SA0L1E"]:
        text.insert(2, f"Over the last three months, headline prices rose at a {f1(ann3['SA0'][ref])}% annual pace and core at "
                       f"{f1(ann3['SA0L1E'][ref])}%, {'faster' if ann3['SA0L1E'][ref] > core_y + 0.05 else 'slower' if ann3['SA0L1E'][ref] < core_y - 0.05 else 'about the same'} "
                       f"than core's 12-month rate.")
    ahe_lv = data.get(JOBS["ahe"], {})
    ahe = pct(ahe_lv, 12)
    if ref in ahe:
        gap = ahe[ref] - head_y
        text.append(f"Average hourly pay grew {f1(ahe[ref])}%, so paychecks are "
                    + (f"outpacing prices by {f1(gap)} points." if gap > 0.05 else
                       f"trailing prices by {f1(-gap)} points." if gap < -0.05 else "keeping pace with prices."))
        # real pay: hourly earnings deflated by CPI (both seasonally adjusted), 12-month change
        real = pct({d: v / sa["SA0"][d] for d, v in ahe_lv.items() if d in sa["SA0"]}, 12)
        if ref in real:
            sign, n, d, skipped = real[ref] > 0, 0, ref, []
            while d >= min(real):
                if d not in real:
                    skipped.append(d)
                elif (real[d] > 0) == sign:
                    n += 1
                else:
                    break
                d = shift(d, -1)
            text.append(f"Real hourly pay was {'up' if sign else 'down'} {f1(abs(real[ref]))}% from a year earlier, the "
                        f"{n}{'th' if 10 <= n % 100 <= 20 else {1: 'st', 2: 'nd', 3: 'rd'}.get(n % 10, 'th')} month in a row it has "
                        f"{'risen' if sign else 'fallen'}" + (f" (skipping {', '.join(month(x) for x in skipped)}, which {'has' if len(skipped) == 1 else 'have'} no 12-month comparison because a month wasn't published)" if skipped else "") + ".")
    text.append(gap_note(sa["SA0"], "BLS"))

    rows = []
    for label, code, group in CPI_ITEMS:
        rows.append({"label": label, "group": group, "cells": [
            rnd(mom[code].get(ref)), rnd(mom[code].get(prev)), rnd(ann3[code].get(ref)),
            rnd(yoy[code].get(ref)), rnd(yoy[code].get(shift(ref, -12)))]})
    charts = [
        {"kind": "line", "title": "Headline and core CPI", "unit": "% y/y", "target": 2,
         "target_label": "2%", "series": [{"label": "All items", "obs": obs(yoy["SA0"])},
                                          {"label": "Core", "obs": obs(yoy["SA0L1E"])}]},
        {"kind": "stack", "title": "What's driving the 12-month rate", "unit": "pp of y/y",
         "series": [{"label": k, "obs": v} for k, v in contrib.items()],
         "overlay": [{"label": "All items", "obs": obs(yoy["SA0"])}],
         "note": "Each bar is a category's 12-month change times its BLS relative-importance weight, scaled so the bars add up to the headline rate."},
        {"kind": "line", "title": "Core services ex shelter (\"supercore\")", "unit": "% y/y",
         "series": [{"label": "Core services ex shelter", "obs": obs(sc_y)},
                    {"label": "Shelter", "obs": obs(yoy["SAH1"])}],
         "note": "Built from the BLS core services and shelter indexes with relative-importance weights; the BLS doesn't publish it directly."},
        {"kind": "line", "title": "Prices vs. paychecks", "unit": "% y/y",
         "series": [{"label": "CPI", "obs": obs(yoy["SA0"])}, {"label": "Average hourly earnings", "obs": obs(ahe)}]},
        {"kind": "line", "title": "New and used vehicles", "unit": "% y/y",
         "series": [{"label": "New vehicles", "obs": obs(yoy["SETA01"])}, {"label": "Used cars and trucks", "obs": obs(yoy["SETA02"])}]},
        {"kind": "line", "title": "Motor vehicle insurance", "unit": "% y/y",
         "series": [{"label": "Motor vehicle insurance", "obs": obs(yoy["SETE"])}]},
    ]
    headline = (f"CPI inflation {trend_word(head_y, before(yoy['SA0'], ref))} {f1(head_y)}% in {month(ref)}; "
                f"core {trend_word(core_y, before(yoy['SA0L1E'], ref))} {f1(core_y)}%")
    return {"key": "cpi", "title": "Consumer prices (CPI)", "agency": "BLS", "ref": ref, "ref_label": month(ref), "headline": headline,
            "dek": "Where inflation is coming from, item by item.",
            "text": [t for t in text if t], "charts": charts,
            "tables": [{"title": f"CPI detail, {month(ref)}", "columns": [
                f"{mon(ref)} m/m", f"{mon(prev)} m/m", "3-mo annualized", f"{mon(ref)} y/y", "Year earlier y/y"],
                "rows": rows, "unit": "%", "decimals": [1, 1, 1, 1, 1], "signed": True, "note": "Monthly figures are seasonally adjusted; 12-month figures are not, matching the BLS release."}],
            "link": "https://www.bls.gov/cpi/"}


def rnd(x, d=2):
    return None if x is None else round(x, d)


def jobs_section(data):
    pay = data[JOBS["payrolls"]]
    chg = diff(pay)
    ref, added = last(chg)
    ur = data[JOBS["unrate"]]
    avg3 = rolling(chg, 3)
    prev = shift(ref, -1)
    text = [(f"Over the last three months, employers added an average of {avg3[ref]:,.0f} thousand jobs a month." if ref in avg3 else ""),
            f"The unemployment rate was {f1(ur[ref])}%" + (f", {updown(ur[ref] - ur[prev], ' points')} from {mon(prev)}" if prev in ur else "")
            + (f" and {updown(ur[ref] - ur[shift(ref, -12)], ' points')} from a year earlier." if shift(ref, -12) in ur else ".")]
    health = diff(data[JOBS["health"]], 12)
    private = diff(data[JOBS["private"]], 12)
    if ref in health and ref in private and private[ref] > 0:
        share = health[ref] / private[ref] * 100
        text.append(f"Health care and social assistance added {health[ref]:,.0f} thousand jobs over the past year, "
                    f"{share:.0f}% of all private-sector job growth.")
    hh = data[JOBS["household"]]
    base = next((d for d in pay if d >= f"{TODAY.year - 3}-01-01"), None)
    cum = lambda lv: {d: (v / lv[base] - 1) * 100 for d, v in lv.items() if base in lv and d >= base}
    epop = data[JOBS["prime_epop"]]
    if ref in epop:
        text.append(f"The share of people aged 25 to 54 with a job is {f1(epop[ref])}%, "
                    f"{updown(epop[ref] - epop.get(shift(ref, -12), epop[ref]), ' points')} from a year earlier.")
    lf = data[JOBS["labor_force"]]
    share = lambda sid: {d: v / lf[d] * 100 for d, v in data.get(sid, {}).items() if d in lf}
    text.append(gap_note(ur, "BLS"))
    causes = [("Lost job, temporary layoff", "losers_temp"), ("Lost job, permanent", "losers_perm"),
              ("Quit", "leavers"), ("Re-entering the labor force", "reentrants"), ("New to the labor force", "new_entrants")]

    rows = []
    for label, sid in INDUSTRIES:
        c = diff(data.get(sid, {}))
        a3 = rolling(c, 3)
        y = diff(data.get(sid, {}), 12)
        rows.append({"label": label, "cells": [rnd(c.get(ref), 0), rnd(a3.get(ref), 0), rnd(y.get(ref), 0)]})
    rows.sort(key=lambda r: -(r["cells"][2] or 0))
    charts = [
        {"kind": "bars", "title": "Monthly payroll change", "unit": "thousands",
         "series": [{"label": "Jobs added", "obs": obs(chg, f"{TODAY.year - 3}-01-01", 0)}],
         "overlay": [{"label": "3-month average", "obs": obs(avg3, f"{TODAY.year - 3}-01-01", 0)}]},
        {"kind": "line", "title": "Unemployment rate", "unit": "%", "series": [{"label": "Unemployment rate", "obs": obs(ur)}]},
        {"kind": "line", "title": "Health care vs. the rest of the private sector", "unit": "k / month, 12-mo avg",
         "series": [{"label": "Health care and social assistance", "obs": obs(rolling(diff(data[JOBS['health']]), 12), RECENT, 1)},
                    {"label": "Rest of private sector", "obs": obs(rolling({d: v - diff(data[JOBS['health']]).get(d, 0) for d, v in diff(data[JOBS['private']]).items()}, 12), RECENT, 1)}]},
        {"kind": "line", "title": f"Two job surveys since {mon(base)}", "unit": "% change",
         "series": [{"label": "Payroll survey (employers)", "obs": obs(cum(pay), base, 2)},
                    {"label": "Household survey (people)", "obs": obs(cum(hh), base, 2)}],
         "note": "The payroll survey counts jobs at employers; the household survey counts employed people, including the self-employed."},
        {"kind": "line", "title": "Prime-age employment rate", "unit": "% of ages 25-54",
         "series": [{"label": "Employed, ages 25-54", "obs": obs(epop)}]},
        {"kind": "line", "title": "Unemployment by age", "unit": "%",
         "series": [{"label": "16 to 19", "obs": obs(data[JOBS["u_16_19"]])}, {"label": "20 to 24", "obs": obs(data[JOBS["u_20_24"]])},
                    {"label": "25 to 54", "obs": obs(data[JOBS["u_25_54"]])}]},
        {"kind": "line", "title": "Why people are unemployed", "unit": "% of labor force",
         "series": [{"label": lab, "obs": obs(share(JOBS[k]), RECENT, 2)} for lab, k in causes]},
        {"kind": "line", "title": "Part time but want full time", "unit": "% of labor force",
         "series": [{"label": "Part time for economic reasons", "obs": obs(share(JOBS["pt_econ"]), RECENT, 2)}]},
    ]
    headline = (f"Payrolls {'grew by' if added >= 0 else 'fell by'} {abs(added):,.0f} thousand in {month(ref)}; "
                f"unemployment {trend_word(ur[ref], ur.get(prev))} {f1(ur[ref])}%")
    return {"key": "jobs", "title": "The jobs report", "agency": "BLS", "ref": ref, "ref_label": month(ref), "headline": headline,
            "dek": "Who is hiring, and who is looking for work.", "text": [t for t in text if t], "charts": charts,
            "tables": [{"title": f"Jobs by industry, {month(ref)}", "unit": "k",
                        "columns": [f"{mon(ref)} change", "3-month average", "12-month change"], "rows": rows, "decimals": [0, 0, 0]}],
            "link": "https://www.bls.gov/ces/"}


def jolts_section(data):
    jo = data[JOLTS["openings"]]
    ref, openings = last(jo)
    unemployed = data[JOBS["unemployed"]]
    ratio = {d: v / unemployed[d] for d, v in jo.items() if d in unemployed}
    yr = shift(ref, -12)
    rates = {k: data[JOLTS[k]] for k in ("hires_rate", "quits_rate", "layoffs_rate", "jo_rate")}
    pre = lambda lv: sum(v for d, v in lv.items() if d.startswith("2019")) / max(1, sum(1 for d in lv if d.startswith("2019")))
    text = [f"Employers had {openings / 1000:.1f} million job openings at the end of {month(ref)}"
            + (f", {updown((openings - jo[yr]) / 1000, ' million', 2)} from a year earlier." if yr in jo else "."),
            f"That is {ratio[ref]:.2f} openings for every unemployed person"
            + (f", compared with {ratio[yr]:.2f} a year before." if yr in ratio else ".") if ref in ratio else ""]
    h, q, l = (rates[k] for k in ("hires_rate", "quits_rate", "layoffs_rate"))
    if ref in h and ref in q:
        h3 = sum(h[shift(ref, -k)] for k in range(3) if shift(ref, -k) in h) / 3
        h3y = sum(h.get(shift(yr, -k), 0) for k in range(3)) / 3
        text.append(f"The hiring rate was {f1(h[ref])}% of employment (three-month average {updown(h3 - h3y, ' points')} from a year earlier), "
                    f"and {f1(q[ref])}% of workers quit, a sign of how confident people are about finding something better.")
    if ref in l:
        text.append(f"Layoffs ran at {f1(l[ref])}% of employment, {'above' if l[ref] > pre(l) + 0.05 else 'below' if l[ref] < pre(l) - 0.05 else 'near'} "
                    f"the 2019 average of {f1(pre(l))}%.")
    text.append(gap_note(jo, "BLS"))
    rows = []
    for label, ind in JOLTS_INDUSTRIES:
        lv = data.get(jolts_id(ind), {})
        cur, ago = lv.get(ref), lv.get(yr)
        rows.append({"label": label, "cells": [rnd(cur, 0), rnd(ago, 0), rnd(None if cur is None or ago is None else (cur / ago - 1) * 100, 1)]})
    rows.sort(key=lambda r: -(r["cells"][0] or 0))
    sizes = []
    for label, s in JOLTS_SIZES:
        lv = data.get(jolts_id("100000", size=s), {})
        cur, ago = lv.get(ref), lv.get(yr)
        sizes.append({"label": label, "cells": [rnd(cur, 0), rnd(ago, 0), rnd(None if cur is None or ago is None else (cur / ago - 1) * 100, 1)]})
    charts = [
        {"kind": "line", "title": "Hires, quits and layoffs", "unit": "% of employment",
         "series": [{"label": "Hires", "obs": obs(h)}, {"label": "Quits", "obs": obs(q)}, {"label": "Layoffs", "obs": obs(l)}]},
        {"kind": "line", "title": "Job openings per unemployed person", "unit": "ratio", "target": 1, "target_label": "1 to 1",
         "series": [{"label": "Openings per unemployed", "obs": obs(ratio, nd=2)}]},
        {"kind": "line", "title": "Job openings rate", "unit": "% of jobs plus openings",
         "series": [{"label": "Openings rate", "obs": obs(rates["jo_rate"])}]},
    ]
    cols = [f"{mon(ref)} (k)", f"{mon(yr)} (k)", "Change %"]
    headline = (f"Job openings {'rose' if openings > jo.get(shift(ref, -1), openings) else 'fell' if openings < jo.get(shift(ref, -1), openings) else 'held'} "
                f"to {openings / 1000:.1f} million in {month(ref)}" + (f"; {ratio[ref]:.2f} per unemployed person" if ref in ratio else ""))
    return {"key": "jolts", "title": "Job openings and turnover (JOLTS)", "agency": "BLS", "ref": ref, "ref_label": month(ref), "headline": headline,
            "dek": "How easy it is to find a job, and how often people leave one.", "text": [t for t in text if t], "charts": charts,
            "tables": [{"title": f"Job openings by industry, {month(ref)}", "columns": cols, "rows": rows, "decimals": [0, 0, 1]},
                       {"title": f"Job openings by employer size, {month(ref)}", "columns": cols, "rows": sizes, "decimals": [0, 0, 1],
                        "note": "Size classes are not seasonally adjusted; compare with the same month a year earlier."}],
            "link": "https://www.bls.gov/jlt/"}


def pre_avg(series, years=("2017", "2018", "2019")):
    vals = [v for d, v in series.items() if d[:4] in years]
    return sum(vals) / len(vals) if len(vals) >= 12 else None


def missing_months(series, since_months=24):
    """Months inside the last two years that the agency did not publish (e.g. October 2025)."""
    if not series:
        return []
    end = max(series)
    out, d = [], shift(end, -since_months)
    while d < end:
        if d not in series and d >= min(series):
            out.append(d)
        d = shift(d, 1)
    return out


def gap_note(series, agency):
    gaps = missing_months(series)
    if not gaps:
        return ""
    names = ", ".join(month(d) for d in gaps)
    return (f"The {agency} did not publish data for {names}, so any change that needs {'that month' if len(gaps) == 1 else 'those months'} is left blank.")


def change_phrase(x, plural=False, unit="%"):
    """'rose 0.3%' / 'fell 0.1%' / 'was flat' / no change when a month is missing."""
    if x is None:
        return f"{'have' if plural else 'has'} no monthly change (a month is missing)"
    if abs(x) < 0.05:
        return "were flat" if plural else "was flat"
    return f"{'rose' if x > 0 else 'fell'} {abs(x):.1f}{unit}"


def before(series, ref):
    """The newest value before ref, skipping months that weren't published."""
    earlier = [d for d in series if d < ref]
    return series[max(earlier)] if earlier else None


def trend_word(now, before):
    if now is None or before is None:
        return "was"
    if now > before + 0.05:
        return "rose to"
    if now < before - 0.05:
        return "eased to"
    return "held at"


PCE_LINES = [("PCE prices", 1), ("Core PCE (ex food and energy)", 25), ("Goods", 2), ("Services", 13),
             ("Energy goods and services", 27), ("Food at home", 9), ("Housing", 29), ("Health care", 16),
             ("Core services ex housing", 28)]


def pce_section():
    prices, _ = bea("T20804", "M")
    yoy = {n: pct(prices[n], 12) for _, n in PCE_LINES}
    mom = {n: pct(prices[n], 1) for _, n in PCE_LINES}
    ann3 = {n: pct(prices[n], 3, annualize=True) for _, n in PCE_LINES}
    ref, h = last(yoy[1])
    prev = shift(ref, -1)
    core = yoy[25]
    head_word = trend_word(h, yoy[1].get(prev))
    headline = f"PCE inflation {head_word} {f1(h)}% in {month(ref)}; core {trend_word(core.get(ref), core.get(prev))} {f1(core.get(ref))}%"
    text = [f"Headline PCE prices {change_phrase(mom[1].get(ref), True)} on the month"
            + (f" (after {signed(mom[1][prev])}% in {mon(prev)})" if prev in mom[1] else "") + " "
            f"and were up {f1(h)}% from a year earlier, against {f1(yoy[1].get(prev))}% a month before and the Fed's 2% target.",
            f"Core PCE, which leaves out food and energy, {change_phrase(mom[25].get(ref))} and was up {f1(core.get(ref))}% over the year; "
            f"over the last three months it ran at a {f1(ann3[25].get(ref))}% annual pace."]
    hot = []
    for label, n in PCE_LINES[2:]:
        base = pre_avg(yoy[n])
        if base is not None and ref in yoy[n]:
            hot.append((yoy[n][ref] - base, label, yoy[n][ref], base))
    hot.sort(reverse=True)
    if hot:
        a = hot[0]
        text.append(f"Compared with its 2017-2019 average, {a[1].lower()} is running hottest: {f1(a[2])}% a year against {f1(a[3])}% before the pandemic.")
        cool = [x for x in hot if x[0] < -0.05]
        if cool:
            b = cool[-1]
            text.append(f"{b[1]} is the coolest relative to normal, at {f1(b[2])}% against a pre-pandemic {f1(b[3])}%.")
    sup = yoy[28]
    base = pre_avg(sup)
    if ref in sup and base is not None:
        text.append(f"Core services excluding housing, a gauge of wage-driven inflation, were up {f1(sup[ref])}%, "
                    f"{'above' if sup[ref] > base + 0.05 else 'below' if sup[ref] < base - 0.05 else 'in line with'} the 2017-2019 average of {f1(base)}%.")
    text.append(gap_note(prices[1], "BEA"))
    rows = [{"label": label, "cells": [rnd(mom[n].get(ref)), rnd(mom[n].get(prev)), rnd(ann3[n].get(ref)), rnd(yoy[n].get(ref)),
                                       rnd(yoy[n].get(prev)), rnd(pre_avg(yoy[n]))]} for label, n in PCE_LINES]
    charts = [
        {"kind": "line", "title": "PCE inflation", "unit": "% y/y", "target": 2, "target_label": "Fed target 2%",
         "series": [{"label": "PCE", "obs": obs(yoy[1])}, {"label": "Core PCE", "obs": obs(core)},
                    {"label": "Core services ex housing", "obs": obs(sup)}]},
        {"kind": "line", "title": "Goods vs. services prices", "unit": "% y/y",
         "series": [{"label": "Goods", "obs": obs(yoy[2])}, {"label": "Services", "obs": obs(yoy[13])}]},
        {"kind": "line", "title": "Housing and health care", "unit": "% y/y",
         "series": [{"label": "Housing", "obs": obs(yoy[29])}, {"label": "Health care", "obs": obs(yoy[16])}]},
    ]
    return {"key": "pce", "title": "PCE prices", "agency": "BEA", "ref": ref, "ref_label": month(ref),
            "headline": headline, "dek": "The Fed's preferred inflation gauge, category by category.",
            "text": [t for t in text if t], "charts": charts,
            "tables": [{"title": f"PCE prices, {month(ref)}", "columns": [f"{mon(ref)} m/m", f"{mon(prev)} m/m", "3-mo annualized",
                        f"{mon(ref)} y/y", f"{mon(prev)} y/y", "2017-19 avg y/y"], "rows": rows, "signed": True,
                        "decimals": [1, 1, 1, 1, 1, 1], "tone": True, "note": "All figures seasonally adjusted. Food at home is BEA's food and beverages bought for off-premises use."}],
            "link": "https://www.bea.gov/data/income-saving/personal-income"}


def income_section():
    inc, names = bea("T20600", "M")
    real, _ = bea("T20806", "M")
    line = lambda text: next(n for n, d in names.items() if d.strip().lower() == text.lower())
    items = [("Personal income", inc[1]), ("Compensation", inc[2]), ("Wages and salaries", inc[3]),
             ("Government social benefits", inc[17]), ("Disposable income", inc[27]),
             ("Real disposable income", inc[line("Total, Billions of chained (2017) dollars")]),
             ("Real consumer spending", real[1]), ("Real spending on goods", real[2]), ("Real spending on services", real[13])]
    m = {k: pct(v, 1) for k, v in items}
    y = {k: pct(v, 12) for k, v in items}
    saving = inc[line("Personal saving as a percentage of disposable personal income")]
    ref = max(inc[1])
    prev = shift(ref, -1)
    rs, ri = m["Real consumer spending"].get(ref), m["Real disposable income"].get(ref)
    headline = (f"Real spending {change_phrase(rs)} in {month(ref)} as real income {change_phrase(ri)}; "
                f"saving rate {f1(saving.get(ref))}%")
    text = [f"Personal income {change_phrase(m['Personal income'].get(ref))}, with compensation {updown(m['Compensation'].get(ref), '%')} "
            f"and government benefits {updown(m['Government social benefits'].get(ref), '%')}.",
            f"After taxes and inflation, disposable income {change_phrase(ri)} on the month and was "
            f"{updown(y['Real disposable income'].get(ref), '%')} from a year earlier.",
            f"Inflation-adjusted spending {change_phrase(rs)}: goods {updown(m['Real spending on goods'].get(ref), '%')} and services "
            f"{updown(m['Real spending on services'].get(ref), '%')}. Over the year, real spending was {updown(y['Real consumer spending'].get(ref), '%')}."]
    s_now, s_prev = saving.get(ref), saving.get(prev)
    base = sum(v for d, v in saving.items() if d[:4] in ("2017", "2018", "2019")) / max(1, sum(1 for d in saving if d[:4] in ("2017", "2018", "2019")))
    if s_now is not None:
        text.append(f"Households saved {f1(s_now)}% of after-tax income, "
                    + (f"{updown(s_now - s_prev, ' points')} from {mon(prev)}" if s_prev is not None else "")
                    + f" and {'below' if s_now < base - 0.05 else 'above'} the 2017-2019 average of {f1(base)}%.")
        if ri is not None and rs is not None and rs > ri + 0.05:
            text.append("Spending grew faster than income, so households dipped further into their savings to keep buying.")
    text.append(gap_note(inc[1], "BEA"))
    rows = [{"label": k, "cells": [rnd(m[k].get(ref)), rnd(m[k].get(prev)), rnd(y[k].get(ref))]} for k, _ in items]
    charts = [
        {"kind": "line", "title": "Real income vs. real spending", "unit": "% y/y",
         "series": [{"label": "Real disposable income", "obs": obs(y["Real disposable income"], RECENT)},
                    {"label": "Real consumer spending", "obs": obs(y["Real consumer spending"], RECENT)}]},
        {"kind": "line", "title": "Personal saving rate", "unit": "% of disposable income",
         "series": [{"label": "Saving rate", "obs": obs(saving, RECENT, 1)}]},
    ]
    return {"key": "income", "title": "Personal income and spending", "agency": "BEA", "ref": ref, "ref_label": month(ref),
            "headline": headline, "dek": "Is spending outrunning paychecks?", "text": [t for t in text if t], "charts": charts,
            "tables": [{"title": f"Income and spending, {month(ref)}", "columns": [f"{mon(ref)} m/m %", f"{mon(prev)} m/m %", "12-month %"],
                        "rows": rows, "signed": True, "decimals": [1, 1, 1]}],
            "link": "https://www.bea.gov/data/income-saving/personal-income"}


def gdp_section():
    gdp, _ = bea("T10102", "Q")
    q, g = last(gdp[1])
    pq = shift(q, -3)
    parts = {"Consumers": gdp[2], "Business and housing investment": gdp[7], "Government": gdp[22], "Net exports": gdp[15]}
    headline = f"Real GDP {'grew' if g >= 0 else 'shrank'} at a {f1(abs(g))}% annual rate in {quarter(q)}"
    text = [f"That compares with {f1(gdp[1][pq])}% in {quarter(pq)}." if pq in gdp[1] else "",
            ("; ".join(f"{k.lower()} {'added' if v[q] >= 0 else 'subtracted'} {f1(abs(v[q]))} points" for k, v in parts.items() if q in v) + ".").capitalize()]
    big = max(parts, key=lambda k: abs(parts[k].get(q, 0)))
    text.append(f"{big} made the biggest difference this quarter.")
    since = f"{TODAY.year - 5}-01-01"
    charts = [{"kind": "stack", "title": "What drove real GDP growth", "unit": "pp, annualized", "quarterly": True,
               "series": [{"label": k, "obs": obs(v, since, 2)} for k, v in parts.items()],
               "overlay": [{"label": "Real GDP", "obs": obs(gdp[1], since, 2)}]}]
    return {"key": "gdp", "title": "GDP", "agency": "BEA", "ref": q, "ref_label": quarter(q), "headline": headline,
            "dek": "What's powering growth, quarter by quarter.", "text": [t for t in text if t], "charts": charts, "tables": [],
            "link": "https://www.bea.gov/data/gdp/gross-domestic-product"}


# Census advance monthly retail trade (MARTS) categories, millions of dollars, seasonally adjusted
RETAIL = [("441", "Motor vehicles and parts"), ("442", "Furniture stores"), ("443", "Electronics and appliances"),
          ("444", "Building materials and garden"), ("445", "Grocery and beverage stores"), ("446", "Health and personal care"),
          ("447", "Gas stations"), ("448", "Clothing and accessories"), ("451", "Sporting goods, hobby, music, books"),
          ("452", "General merchandise"), ("453", "Miscellaneous stores"), ("454", "Nonstore (online) retailers"),
          ("722", "Restaurants and bars")]


def census_marts():
    key = os.environ.get("CENSUS_API_KEY")
    if not key:
        raise RuntimeError("no CENSUS_API_KEY set")
    params = {"get": "cell_value,category_code,time_slot_id", "for": "us:*", "data_type_code": "SM",
              "seasonally_adj": "yes", "time": f"from {START_YEAR}-01", "key": key}
    rows = get_json("https://api.census.gov/data/timeseries/eits/marts?" + urllib.parse.urlencode(params))
    head, body = rows[0], rows[1:]
    iv, ic, it, isl = (head.index(k) for k in ("cell_value", "category_code", "time", "time_slot_id"))
    out = {}
    for r in body:
        if str(r[isl]) != "0":
            continue
        try:
            v = float(r[iv])
        except (TypeError, ValueError):
            continue
        out.setdefault(r[ic], {})[f"{r[it][:7]}-01"] = v
    print(f"  Census MARTS: {len(out)} categories ({', '.join(sorted(out))})", flush=True)
    return {k: dict(sorted(v.items())) for k, v in out.items()}


def retail_section():
    c = census_marts()
    total = c["44X72"]
    minus = lambda *codes: {d: v - sum(c[k][d] for k in codes) for d, v in total.items() if all(d in c.get(k, {}) for k in codes)}
    series = {"Total retail and food services": total, "Excluding autos and gas": minus("441", "447"),
              "Control group": minus("441", "447", "444", "722"), "Gas stations": c.get("447", {}),
              "Motor vehicles and parts": c.get("441", {}), "Restaurants and bars": c.get("722", {})}
    m = {k: pct(v, 1) for k, v in series.items()}
    y = {k: pct(v, 12) for k, v in series.items()}
    ref = max(total)
    prev = shift(ref, -1)
    ctrl = m["Control group"].get(ref)
    headline = f"Retail sales {change_phrase(m['Total retail and food services'].get(ref), True)} in {month(ref)}; the control group {change_phrase(ctrl)}"
    pm = m['Total retail and food services'].get(prev)
    text = [f"Total sales {change_phrase(m['Total retail and food services'].get(ref), True)}"
            + (f" after a {signed(pm)}% change in {mon(prev)}" if pm is not None else "") + ", "
            f"and were {updown(y['Total retail and food services'].get(ref), '%')} from a year earlier. These figures are not adjusted for inflation.",
            f"Excluding autos and gasoline, sales {change_phrase(m['Excluding autos and gas'].get(ref), True)}. The control group, which leaves out autos, gas, "
            f"building materials and restaurants and feeds into GDP, {change_phrase(ctrl)}.",
            f"By store type: gas stations {updown(m['Gas stations'].get(ref), '%')}, auto dealers and parts {updown(m['Motor vehicles and parts'].get(ref), '%')}, "
            f"and restaurants and bars {updown(m['Restaurants and bars'].get(ref), '%')}."]
    moves = sorted(((pct(c[code], 1).get(ref), name) for code, name in RETAIL if code in c and pct(c[code], 1).get(ref) is not None), reverse=True)
    if len(moves) >= 4:
        up = [f"{n.lower()} ({signed(v)}%)" for v, n in moves[:2] if v > 0]
        dn = [f"{n.lower()} ({signed(v)}%)" for v, n in moves[::-1][:2] if v < 0]
        if up:
            text.append("Biggest gains: " + " and ".join(up) + ".")
        if dn:
            text.append("Biggest declines: " + " and ".join(dn) + ".")
    text.append(gap_note(total, "Census Bureau"))
    rows = [{"label": k, "group": "Headline measures", "cells": [rnd(m[k].get(ref)), rnd(m[k].get(prev)), rnd(y[k].get(ref))]}
            for k in ("Total retail and food services", "Excluding autos and gas", "Control group")]
    for code, name in RETAIL:
        if code in c:
            mm, yy = pct(c[code], 1), pct(c[code], 12)
            rows.append({"label": name, "group": "By store type", "cells": [rnd(mm.get(ref)), rnd(mm.get(prev)), rnd(yy.get(ref))]})
    charts = [
        {"kind": "bars", "title": "Monthly change in retail sales", "unit": "% m/m",
         "series": [{"label": "Total", "obs": obs(m["Total retail and food services"], f"{TODAY.year - 3}-01-01", 2)}], "decimals": 1},
        {"kind": "line", "title": "Total vs. control group", "unit": "% y/y",
         "series": [{"label": "Total retail and food services", "obs": obs(y["Total retail and food services"], RECENT)},
                    {"label": "Control group", "obs": obs(y["Control group"], RECENT)}]},
    ]
    return {"key": "retail", "title": "Retail sales", "agency": "Census Bureau", "ref": ref, "ref_label": month(ref),
            "headline": headline, "dek": "What shoppers bought last month, store by store.", "text": [t for t in text if t],
            "charts": charts, "tables": [{"title": f"Retail sales, {month(ref)}", "columns": [f"{mon(ref)} m/m %", f"{mon(prev)} m/m %", "12-month %"],
                                         "rows": rows, "signed": True, "decimals": [1, 1, 1],
                                         "note": "Advance estimates, seasonally adjusted, in current dollars. Control group = total less autos, gas stations, building materials and restaurants."}],
            "link": "https://www.census.gov/retail/index.html"}


def ai_section(data):
    cfg = json.loads(AI_WEIGHTS.read_text())
    cats, weights = cfg["categories"], cfg["weights"]
    rates = {g: data.get(sid, {}) for g, sid in OCCUPATION_RATES.items() if g in weights}
    dates = sorted(set().union(*rates.values()))
    monthly = {c: {} for c in cats}
    for d in dates:
        for c in cats:
            have = [(weights[g][c], lv[d]) for g, lv in rates.items() if d in lv and weights[g][c] > 0]
            den = sum(w for w, _ in have)
            if den:
                monthly[c][d] = sum(w * r for w, r in have) / den
    def avg12(lv):  # tolerate a missing month or two (the BLS skipped October 2025)
        out = {}
        for d in lv:
            vals = [lv[shift(d, -k)] for k in range(12) if shift(d, -k) in lv]
            if len(vals) >= 10:
                out[d] = sum(vals) / len(vals)
        return out
    smooth = {c: avg12(monthly[c]) for c in cats}
    ref = max(smooth[cats[0]])
    yr = shift(ref, -12)
    total = sum(sum(w.values()) for w in weights.values())
    biggest = {c: max(weights, key=lambda g: weights[g][c]) for c in cats}
    share = lambda c, g: weights[g][c] / sum(w[c] for w in weights.values()) * 100
    vh, lo = smooth["Very high"], smooth["Low"]
    chg = {c: smooth[c][ref] - smooth[c][yr] for c in cats if yr in smooth[c]}
    fastest = max(chg, key=chg.get) if chg else None
    text = [f"Over the 12 months to {month(ref)}, the occupation mix behind the most AI-exposed jobs had an unemployment rate of "
            f"{f1(vh[ref])}%, against {f1(lo[ref])}% for the least exposed.",
            ("Compared with a year earlier, the rate was " + "; ".join(
                f"{updown(chg[c], ' points')} for {c.lower()} exposure" for c in cats if c in chg) + "." if chg else ""),
            f"The biggest slice of very-high-exposure jobs is {biggest['Very high'].lower()} "
            f"({share('Very high', biggest['Very high']):.0f}%); for low exposure it is {biggest['Low'].lower()} jobs "
            f"({share('Low', biggest['Low']):.0f}%).",
            "Read this as how the occupations behind each category are faring, not as the measured unemployment of AI-exposed "
            "workers: the BLS publishes jobless rates only for broad occupation groups, so this assumes the rate is the same "
            "for everyone within a group."]
    rows = []
    for c in cats:
        jobs = sum(w[c] for w in weights.values())
        rows.append({"label": c, "cells": [rnd(jobs / total * 100, 1), rnd(smooth[c].get(ref), 2), rnd(smooth[c].get(yr), 2),
                                           rnd(chg.get(c), 2)]})
    charts = [{"kind": "line", "title": "Unemployment rate by AI exposure of the occupation mix", "unit": "%, 12-month average",
               "series": [{"label": c, "obs": obs(smooth[c], f"{TODAY.year - 7}-01-01", 2)} for c in cats],
               "note": "Each line weights the BLS jobless rates for ten occupation groups by how many 2025 jobs in that "
                       "exposure category fall in each group. 12-month averages of unadjusted rates."}]
    headline = f"Unemployment in the most AI-exposed occupation mix: {f1(vh[ref])}%, vs. {f1(lo[ref])}% in the least exposed"
    return {"key": "ai", "title": "AI exposure and unemployment", "agency": "BLS", "ref": ref, "ref_label": f"12 months to {mon(ref)}", "headline": headline,
            "dek": "Are the kinds of jobs most exposed to AI losing ground?", "text": [t for t in text if t], "charts": charts,
            "tables": [{"title": "By BLS AI exposure category", "columns": ["Share of 2025 jobs %", f"Rate, 12 mo to {mon(ref)}",
                        "Year earlier", "Change, points"], "rows": rows, "decimals": [1, 2, 2, 2]}],
            "link": "https://www.bls.gov/emp/publications/ai-exposure-categories.htm"}


# ---------------------------------------------------------------- main

def bls_ids():
    ids = [p + code for _, code, _ in CPI_ITEMS for p in ("CUSR0000", "CUUR0000")]
    ids += [sid for _, sid in INDUSTRIES] + list(JOBS.values()) + list(JOLTS.values())
    ids += [jolts_id(ind) for _, ind in JOLTS_INDUSTRIES] + [jolts_id("100000", size=s) for _, s in JOLTS_SIZES]
    ids += list(OCCUPATION_RATES.values())
    return ids


def load_existing():
    try:
        text = OUT.read_text()
        return {s["key"]: s for s in json.loads(text[text.index("=") + 1:].rstrip().rstrip(";"))["sections"]}
    except Exception:
        return {}


def main():
    old = load_existing()
    sections = {}
    try:
        data = bls(bls_ids())
        for build in (cpi_section, jobs_section, jolts_section, ai_section):
            try:
                s = build(data)
                sections[s["key"]] = s
            except Exception as err:
                print(f"  WARNING {build.__name__}: {err}", flush=True)
    except Exception as err:
        print(f"  WARNING BLS: {err}", flush=True)
    for build in (pce_section, income_section, gdp_section, retail_section):
        try:
            s = build()
            sections[s["key"]] = s
        except Exception as err:
            print(f"  WARNING {build.__name__}: {err}", flush=True)
    order = ["cpi", "pce", "income", "retail", "jobs", "jolts", "gdp", "ai"]
    out = []
    for k in order:
        if k in sections:
            out.append(sections[k])
        elif k in old:
            print(f"  {k}: keeping the previous data", flush=True)
            out.append(old[k])
    if not sections:
        sys.exit("Nothing could be fetched; keeping the existing releases file.")
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text("window.RELEASES = " + json.dumps({"updated": TODAY.isoformat(), "sections": out},
                                                    separators=(",", ":")) + ";\n")
    print(f"wrote {OUT} ({', '.join(s['key'] for s in out)})")


if __name__ == "__main__":
    main()
