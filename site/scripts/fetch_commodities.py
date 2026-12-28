"""Build the Commodities & metals page data (site/commodities/data/commodities.js).

Prices: the World Bank's monthly commodity price data ("The Pink Sheet"), published early each
month under CC BY 4.0, so it can be shown publicly with credit. The script finds the newest
monthly workbook on the World Bank's commodity-markets page and reads it with the standard
library only (an .xlsx file is a zip of XML).

Forecasts and market notes: site/commodities/data/outlook.json, kept by hand from the dated,
linked reports it names (World Bank Commodity Markets Outlook, WGC, ICSG, IEA and others).

Everything written about the numbers (moves, distance from the peak, how far the latest price
sits from the World Bank's forecast) is worked out here from the data, so it rewrites itself.
Run: python site/scripts/fetch_commodities.py   (no key needed)
"""
from __future__ import annotations

import datetime as dt
import io
import json
import re
import sys
import urllib.request
import xml.etree.ElementTree as ET
import zipfile
from pathlib import Path

SITE = Path(__file__).resolve().parent.parent
OUT = SITE / "commodities" / "data" / "commodities.js"
OUTLOOK = SITE / "commodities" / "data" / "outlook.json"

PAGE = "https://www.worldbank.org/en/research/commodity-markets"
FALLBACK = ("https://thedocs.worldbank.org/en/doc/74e8be41ceb20fa0da750cda2f6b9e4e-0050012026/"
            "related/CMO-Historical-Data-Monthly.xlsx")
UA = {"User-Agent": "macromoonshot-site-refresh/1.0"}

# key, column header in the "Monthly Prices" sheet, name, group, unit label, decimals
METALS = [
    ("gold", "Gold", "Gold", "precious", "$ per troy ounce", 0),
    ("silver", "Silver", "Silver", "precious", "$ per troy ounce", 2),
    ("platinum", "Platinum", "Platinum", "precious", "$ per troy ounce", 0),
    ("copper", "Copper", "Copper", "industrial", "$ per metric ton", 0),
    ("aluminum", "Aluminum", "Aluminum", "industrial", "$ per metric ton", 0),
    ("nickel", "Nickel", "Nickel", "industrial", "$ per metric ton", 0),
    ("zinc", "Zinc", "Zinc", "industrial", "$ per metric ton", 0),
    ("tin", "Tin", "Tin", "industrial", "$ per metric ton", 0),
    ("lead", "Lead", "Lead", "industrial", "$ per metric ton", 0),
    ("iron_ore", "Iron ore, cfr spot", "Iron ore", "industrial", "$ per dry metric ton", 1),
    ("brent", "Crude oil, Brent", "Brent crude oil", "energy", "$ per barrel", 1),
]
START_YEAR = 2000
NS = {"m": "http://schemas.openxmlformats.org/spreadsheetml/2006/main",
      "r": "http://schemas.openxmlformats.org/officeDocument/2006/relationships",
      "pr": "http://schemas.openxmlformats.org/package/2006/relationships"}


def get(url: str, timeout: int = 60) -> bytes:
    req = urllib.request.Request(url, headers=UA)
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read()


def workbook_url() -> str:
    try:
        html = get(PAGE).decode("utf-8", "replace")
        m = re.search(r'https://thedocs\.worldbank\.org/[^"\']+CMO-Historical-Data-Monthly\.xlsx', html)
        if m:
            return m.group(0)
    except Exception as e:  # the fallback link usually still works for a few months
        print(f"commodity-markets page unavailable ({e}); using the saved link", file=sys.stderr)
    return FALLBACK


def col_index(ref: str) -> int:
    n = 0
    for ch in re.match(r"[A-Z]+", ref).group(0):
        n = n * 26 + ord(ch) - 64
    return n - 1


def read_sheet(data: bytes, name: str) -> list[list]:
    """Rows of one worksheet as lists (strings or floats), stdlib only."""
    z = zipfile.ZipFile(io.BytesIO(data))
    shared = []
    if "xl/sharedStrings.xml" in z.namelist():
        for si in ET.fromstring(z.read("xl/sharedStrings.xml")).findall("m:si", NS):
            shared.append("".join(t.text or "" for t in si.iter(f"{{{NS['m']}}}t")))
    wb = ET.fromstring(z.read("xl/workbook.xml"))
    rels = {r.get("Id"): r.get("Target") for r in ET.fromstring(z.read("xl/_rels/workbook.xml.rels")).findall("pr:Relationship", NS)}
    target = None
    for s in wb.find("m:sheets", NS):
        if s.get("name") == name:
            target = rels[s.get(f"{{{NS['r']}}}id")]
    if not target:
        raise SystemExit(f"sheet {name!r} not found")
    path = target.lstrip("/") if target.startswith("/") else "xl/" + target
    rows = []
    for row in ET.fromstring(z.read(path)).iter(f"{{{NS['m']}}}row"):
        out = []
        for c in row.findall("m:c", NS):
            i = col_index(c.get("r"))
            while len(out) < i:
                out.append(None)
            v = c.find("m:v", NS)
            t = c.get("t")
            if t == "s" and v is not None:
                val = shared[int(v.text)]
            elif t == "inlineStr":
                val = "".join(x.text or "" for x in c.iter(f"{{{NS['m']}}}t"))
            elif v is not None:
                try:
                    val = float(v.text)
                except ValueError:
                    val = v.text
            else:
                val = None
            out.append(val)
        rows.append(out)
    return rows


def parse_prices(rows: list[list]) -> tuple[dict, str]:
    updated = next((str(r[0]) for r in rows[:6] if r and isinstance(r[0], str) and r[0].startswith("Updated")), "")
    hdr_i = next(i for i, r in enumerate(rows[:12]) if r and any(isinstance(x, str) and x.strip() == "Copper" for x in r))
    hdr = [(x or "").strip() if isinstance(x, str) else "" for x in rows[hdr_i]]
    series = {}
    for key, col, *_ in METALS:
        j = hdr.index(col)
        obs = []
        for r in rows[hdr_i + 1:]:
            if not r or not isinstance(r[0], str) or not re.match(r"\d{4}M\d{2}$", r[0]):
                continue
            y, m = int(r[0][:4]), int(r[0][5:])
            v = r[j] if j < len(r) else None
            if y >= START_YEAR and isinstance(v, float):
                obs.append([f"{y}-{m:02d}-01", round(v, 2)])
        series[key] = obs
    return series, updated


def pct(a, b):
    return None if a is None or not b else round((a / b - 1) * 100, 1)


def month_label(d: str) -> str:
    return dt.date.fromisoformat(d).strftime("%B %Y")


def money(v: float, dec: int) -> str:
    return f"${v:,.{dec}f}"


def stats(obs: list, dec: int) -> dict:
    last_d, last = obs[-1]
    by = dict((d, v) for d, v in obs)
    y, m = int(last_d[:4]), int(last_d[5:7])
    prev = obs[-2][1] if len(obs) > 1 else None
    dec_prev = by.get(f"{y - 1}-12-01")
    yr_ago = by.get(f"{y - 1}-{m:02d}-01")
    recent = [o for o in obs if o[0] >= f"{y - 2}-01-01"]
    peak_d, peak = max(recent, key=lambda o: o[1])
    hi_all_d, hi_all = max(obs, key=lambda o: o[1])
    return {"date": last_d, "value": last, "m1": pct(last, prev), "ytd": pct(last, dec_prev), "y1": pct(last, yr_ago),
            "peak": peak, "peak_date": peak_d, "from_peak": pct(last, peak),
            "record": last >= hi_all, "high": hi_all, "high_date": hi_all_d}


def describe(name: str, s: dict, dec: int) -> str:
    """One plain sentence on where the price stands, from the numbers."""
    when = month_label(s["date"])
    head = f"{name} averaged {money(s['value'], dec)} in {when}"
    if s["record"]:
        return head + ", a record monthly average in this data set."
    bits = []
    if s["m1"] is not None:
        bits.append(f"{'up' if s['m1'] >= 0 else 'down'} {abs(s['m1']):.1f}% from the month before")
    if s["from_peak"] is not None and s["from_peak"] <= -5 and s["peak_date"] != s["date"]:
        bits.append(f"{abs(s['from_peak']):.0f}% below its {month_label(s['peak_date'])} peak")
    if s["y1"] is not None:
        bits.append(f"{'up' if s['y1'] >= 0 else 'down'} {abs(s['y1']):.0f}% from a year earlier")
    return head + (", " + ", ".join(bits[:-1]) + (" and " if len(bits) > 1 else "") + bits[-1] if bits else "") + "."


def forecast_line(name: str, s: dict, fc: dict, dec: int, label: str) -> str | None:
    nxt = fc.get("2027")
    if not nxt:
        return None
    gap = pct(nxt, s["value"])
    lname = name if name.startswith("Brent") else name.lower()
    where = ("about the same as" if abs(gap) < 1.5 else
             f"{abs(gap):.0f}% {'above' if gap > 0 else 'below'}")
    return (f"The World Bank's {label} forecast has {lname} averaging {money(nxt, dec)} in 2027, "
            f"{where} the {month_label(s['date'])} average.")


def verdict(metals: dict) -> dict:
    prec = [metals[k]["stats"] for k in ("gold", "silver", "platinum")]
    ind = [metals[k]["stats"] for k in ("copper", "aluminum", "nickel", "zinc", "tin")]
    avg = lambda xs: sum(xs) / len(xs)
    p_peak = avg([s["from_peak"] for s in prec])
    i_peak = avg([s["from_peak"] for s in ind])
    p_y1 = avg([s["y1"] for s in prec if s["y1"] is not None])
    i_y1 = avg([s["y1"] for s in ind if s["y1"] is not None])
    when = month_label(prec[0]["date"])
    if p_peak <= -15 and i_peak <= -8:
        head, tone = "Metals are coming off their 2026 highs", "watch"
    elif p_peak <= -15:
        head, tone = "Precious metals have pulled back hard; industrial metals are holding up better", "watch"
    elif i_peak <= -15:
        head, tone = "Industrial metals have pulled back; precious metals are holding up", "watch"
    elif p_y1 > 15 or i_y1 > 15:
        head, tone = "Metals prices are running well above a year ago", "good"
    else:
        head, tone = "Metals prices are steady", "good"
    text = (f"As of {when}, gold, silver and platinum sit {abs(p_peak):.0f}% below their recent peaks on average "
            f"({'up' if p_y1 >= 0 else 'down'} {abs(p_y1):.0f}% from a year earlier), and the main industrial metals "
            f"{abs(i_peak):.0f}% below theirs ({'up' if i_y1 >= 0 else 'down'} {abs(i_y1):.0f}% from a year earlier).")
    return {"head": head, "text": text, "tone": tone}


def main() -> None:
    outlook = json.loads(OUTLOOK.read_text())
    url = workbook_url()
    rows = read_sheet(get(url, timeout=120), "Monthly Prices")
    series, updated_note = parse_prices(rows)
    label = outlook.get("wb_forecast_label", "")
    metals = {}
    for key, col, name, group, unit, dec in METALS:
        obs = series[key]
        if len(obs) < 24:
            raise SystemExit(f"{name}: too little data ({len(obs)} months)")
        s = stats(obs, dec)
        fc = outlook.get("wb_forecasts", {}).get(key, {})
        auto = [describe(name, s, dec)]
        fl = forecast_line(name, s, fc, dec, label)
        if fl:
            auto.append(fl)
        metals[key] = {"key": key, "name": name, "group": group, "unit": unit, "decimals": dec,
                       "obs": obs, "stats": s, "forecast": fc, "auto": auto}
    data = {
        "updated": dt.date.today().isoformat(),
        "source_note": updated_note,
        "source_url": url,
        "verdict": verdict(metals),
        "metals": metals,
        "outlook": outlook,
    }
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text("window.COMMODITIES = " + json.dumps(data, separators=(",", ":")) + ";\n")
    last = metals["gold"]["stats"]["date"]
    print(f"wrote {OUT.relative_to(SITE.parent)}: {len(metals)} series through {last} ({updated_note})")


if __name__ == "__main__":
    main()
