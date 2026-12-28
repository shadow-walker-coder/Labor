"""Data for the Equity market page (site/stocks/): stock market value and valuation,
corporate profits, and profits by industry.

Source: BEA's NIPA Table 6.16D, "Corporate Profits by Industry" (quarterly, seasonally
adjusted annual rates, billions of dollars, with inventory valuation adjustment), read
through FRED. BEA data is public domain. Industries here follow BEA's NAICS groupings,
which are NOT the 11 S&P 500 sectors; the page says so.

Stock market value is the Federal Reserve's Financial Accounts (Z.1) measure of the market
value of nonfinancial companies' shares, also public domain. Licensed index levels (S&P 500,
Dow, Nasdaq) are deliberately not used.

Writes site/stocks/data/profits.js. Needs FRED_API_KEY; without it, keeps the old file.
"""
import json
import os
import sys
import urllib.parse
import urllib.request
from datetime import date
from pathlib import Path

OUT = Path(__file__).resolve().parent.parent / "stocks" / "data" / "profits.js"
API = "https://api.stlouisfed.org/fred/series/observations"
START = "2023-01-01"

# key, FRED id, label, group, closest S&P 500 sectors (a rough guide, not a match)
INDUSTRIES = [
    ("total", "A390RC1Q027SBEA", "All U.S. industries", "total", "The whole S&P 500 and every other U.S. corporation"),
    ("nonfin", "A399RC1Q027SBEA", "Nonfinancial companies", "total", "Everything except banks, insurers and other financial firms"),
    ("comp", "N501RC1Q027SBEA", "Computers and electronics", "industry", "Tech hardware and chips (part of Information Technology)"),
    ("info", "N502RC1Q027SBEA", "Information", "industry", "Software, internet, media and telecom (Tech and Communication Services)"),
    ("petro", "N404RC1Q027SBEA", "Petroleum and coal products", "industry", "Oil refiners (part of Energy; oil and gas producers sit under Other nonfinancial)"),
    ("fin", "N398RC1Q027SBEA", "Financial", "industry", "Banks, insurers, asset managers (Financials); excludes the Federal Reserve banks"),
    ("util", "N419RC1Q027SBEA", "Utilities", "industry", "Utilities"),
    ("elec", "N410RC1Q027SBEA", "Electrical equipment", "industry", "Electrical gear and components (part of Industrials)"),
    ("mfg", "N400RC1Q027SBEA", "All manufacturing", "industry", "Factories of every kind, including the two manufacturing lines above"),
    ("whole", "N414RC1Q027SBEA", "Wholesale trade", "industry", "Distributors (parts of Industrials, Staples and Health Care)"),
    ("retail", "N415RC1Q027SBEA", "Retail trade", "industry", "Store and online retailers (parts of Consumer Discretionary and Staples)"),
    ("trans", "N417RC1Q027SBEA", "Transportation and warehousing", "industry", "Airlines, railroads, trucking, delivery (part of Industrials)"),
    ("other", "N420RC1Q027SBEA", "Other nonfinancial", "industry", "Mining and oil production, health care, real estate, construction and other services"),
    ("row", "B394RC1Q027SBEA", "Earned abroad", "abroad", "Profits U.S. companies earn from their operations in other countries"),
]


# whole-market valuation, from 1990 so the page can show long-run averages
MARKET_START = "1990-01-01"
MARKET = [
    ("equity", "NCBEILQ027S", "Market value of nonfinancial companies' shares", "millions"),  # Fed Z.1, end of quarter
    ("gdp", "GDP", "Gross domestic product", "billions"),                                      # BEA, annual rate
    ("nfprofit", "W328RC1Q027SBEA", "Nonfinancial profits after tax", "billions"),             # BEA, annual rate
]


def series(fred_id, start=START):
    params = dict(series_id=fred_id, observation_start=start, file_type="json", api_key=os.environ["FRED_API_KEY"])
    with urllib.request.urlopen(f"{API}?{urllib.parse.urlencode(params)}", timeout=30) as resp:
        rows = json.load(resp)["observations"]
    return [[r["date"], round(float(r["value"]), 3)] for r in rows if r["value"] != "."]


def write(payload, path=OUT):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("window.PROFITS_DATA = " + json.dumps(payload, separators=(",", ":")) + ";\n")


def main():
    if not os.environ.get("FRED_API_KEY"):
        print("fetch_profits: no FRED_API_KEY; keeping the existing file")
        return 0
    rows = []
    for key, fid, label, group, sp in INDUSTRIES:
        try:
            obs = series(fid)
        except Exception as exc:  # one bad series shouldn't sink the page
            print(f"fetch_profits: {fid} failed: {exc}", file=sys.stderr)
            continue
        rows.append(dict(key=key, id=fid, label=label, group=group, sp=sp, obs=obs))
    if not any(r["key"] == "total" for r in rows):
        print("fetch_profits: total series missing; keeping the existing file", file=sys.stderr)
        return 1
    market = {}
    for key, fid, label, unit in MARKET:
        try:
            obs = series(fid, MARKET_START)
        except Exception as exc:
            print(f"fetch_profits: {fid} failed: {exc}", file=sys.stderr)
            continue
        if unit == "millions":
            obs = [[d, round(v / 1000, 3)] for d, v in obs]
        market[key] = dict(id=fid, label=label, obs=obs)
    write(dict(updated=date.today().isoformat(), source="BEA NIPA Table 6.16D and Federal Reserve Z.1, via FRED",
               industries=rows, market=market))
    print(f"fetch_profits: wrote {len(rows)} industries")
    return 0


if __name__ == "__main__":
    sys.exit(main())
