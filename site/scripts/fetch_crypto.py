"""Download crypto prices from CoinGecko and write crypto/data/crypto.js.

Usage:
    python scripts/fetch_crypto.py
    COINGECKO_API_KEY=... python scripts/fetch_crypto.py   # free Demo key, recommended

CoinGecko's terms let a website show its data with a visible "Powered by CoinGecko"
credit (the page carries it), ask that stored data be refreshed at least every 24 hours
(site.yml runs this every day, weekends included), and ask that it not be redistributed
as a feed. A free Demo key (https://www.coingecko.com/en/developers/dashboard) gives a
steady rate limit and a year of daily history; without one the script uses the keyless
public API, which is slower and meant for open-source and educational use.

Uses only the Python standard library. If CoinGecko can't be reached the script exits
with an error and the previous crypto.js stays in place.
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

OUT = Path(__file__).resolve().parent.parent / "crypto" / "data" / "crypto.js"
KEY = os.environ.get("COINGECKO_API_KEY", "").strip()
BASE = "https://api.coingecko.com/api/v3"
PAUSE = 2.5 if KEY else 7  # the keyless pool allows roughly 10 calls a minute

# Coins shown as tiles, in order. Stablecoins are summed into one supply line.
COINS = [
    ("bitcoin", "Bitcoin", "BTC"),
    ("ethereum", "Ether", "ETH"),
    ("solana", "Solana", "SOL"),
    ("ripple", "XRP", "XRP"),
]
STABLES = [("tether", "Tether (USDT)"), ("usd-coin", "USD Coin (USDC)")]
HISTORY = ["bitcoin", "ethereum", "tether", "usd-coin"]


def get(path, **params):
    url = f"{BASE}/{path}?{urllib.parse.urlencode(params)}"
    headers = {"Accept": "application/json", "User-Agent": "macro-moonshot-data-refresh"}
    if KEY:
        headers["x-cg-demo-api-key"] = KEY
    for attempt in range(4):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers=headers), timeout=30) as resp:
                data = json.load(resp)
            time.sleep(PAUSE)
            return data
        except urllib.error.HTTPError as e:
            if e.code == 429 and attempt < 3:
                wait = int(e.headers.get("Retry-After") or 0) or 20 * (attempt + 1)
                print(f"  rate limited on {path}; waiting {wait}s", file=sys.stderr)
                time.sleep(wait)
                continue
            raise
    raise RuntimeError(f"gave up on {path}")


def daily(pairs):
    """[[ms, value], ...] -> [[YYYY-MM-DD, value], ...], one point per UTC day (the last one wins)."""
    out = {}
    for ms, v in pairs:
        if v is None:
            continue
        out[dt.datetime.fromtimestamp(ms / 1000, dt.timezone.utc).date().isoformat()] = v
    return [[d, out[d]] for d in sorted(out)]


def rnd(v, places):
    return None if v is None else round(v, places)


def main():
    print(f"CoinGecko {'Demo key' if KEY else 'keyless public API'}")
    ids = ",".join([c[0] for c in COINS] + [s[0] for s in STABLES])
    markets = get("coins/markets", vs_currency="usd", ids=ids, price_change_percentage="24h,7d,30d,1y")
    by_id = {m["id"]: m for m in markets}
    missing = [c for c in ids.split(",") if c not in by_id]
    if missing:
        sys.exit(f"CoinGecko returned no market data for {missing}; keeping the existing file.")

    g = get("global")["data"]
    glob = {
        "total_mcap": g["total_market_cap"]["usd"],
        "mcap_change_24h": rnd(g.get("market_cap_change_percentage_24h_usd"), 2),
        "btc_share": rnd(g["market_cap_percentage"].get("btc"), 2),
        "eth_share": rnd(g["market_cap_percentage"].get("eth"), 2),
        "stable_share": rnd(sum(g["market_cap_percentage"].get(k, 0) for k in ("usdt", "usdc")), 2),
    }

    hist = {}
    for cid in HISTORY:
        days = 365  # the Demo and keyless plans serve one year of daily history
        h = get(f"coins/{cid}/market_chart", vs_currency="usd", days=days, interval="daily")
        hist[cid] = {"price": daily(h["prices"]), "mcap": daily(h["market_caps"])}

    def coin(cid, name, sym):
        m = by_id[cid]
        return {
            "id": cid, "name": name, "symbol": sym,
            "price": m["current_price"], "mcap": m["market_cap"], "rank": m.get("market_cap_rank"),
            "chg_24h": rnd(m.get("price_change_percentage_24h_in_currency"), 2),
            "chg_7d": rnd(m.get("price_change_percentage_7d_in_currency"), 2),
            "chg_30d": rnd(m.get("price_change_percentage_30d_in_currency"), 2),
            "chg_1y": rnd(m.get("price_change_percentage_1y_in_currency"), 2),
            "ath": m.get("ath"), "ath_date": (m.get("ath_date") or "")[:10],
            "ath_change": rnd(m.get("ath_change_percentage"), 2),
            "high_24h": m.get("high_24h"), "low_24h": m.get("low_24h"),
            "as_of": m.get("last_updated"),
        }

    btc, eth = hist["bitcoin"]["price"], hist["ethereum"]["price"]
    eth_map = dict(eth)
    ratio = [[d, round(eth_map[d] / v, 5)] for d, v in btc if d in eth_map and v]
    usdt, usdc = dict(hist["tether"]["mcap"]), dict(hist["usd-coin"]["mcap"])
    stable = [[d, round((usdt[d] + usdc[d]) / 1e9, 2)] for d in sorted(usdt) if d in usdc]

    out = {
        "updated": dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%MZ"),
        "source": "CoinGecko",
        "coins": [coin(*c) for c in COINS],
        "stables": [{"id": s, "name": n, "mcap": by_id[s]["market_cap"], "price": by_id[s]["current_price"]} for s, n in STABLES],
        "global": glob,
        "history": {
            "btc": [[d, round(v, 2)] for d, v in btc],
            "eth": [[d, round(v, 2)] for d, v in eth],
            "eth_btc": ratio,
            "stable_bn": stable,
        },
    }
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text("window.CRYPTO = " + json.dumps(out, separators=(",", ":")) + ";\n")
    b = out["coins"][0]
    print(f"Wrote {OUT.name}: bitcoin ${b['price']:,.0f}, {len(btc)} days of history")


if __name__ == "__main__":
    try:
        main()
    except (urllib.error.URLError, KeyError, ValueError, RuntimeError) as e:
        sys.exit(f"CoinGecko download failed ({e}); keeping the existing file.")
