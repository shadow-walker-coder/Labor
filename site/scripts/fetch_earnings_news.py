"""Collect news that could move company earnings and write earnings/data/earnings_news.js.

Usage:
    python site/scripts/fetch_earnings_news.py

Two kinds of item:

* Headlines from free business RSS feeds, kept only when they touch a channel that
  moves profits (company outlooks, tariffs, deals, rules and lawsuits, rates, input
  costs, demand, AI spending, layoffs and restructuring). Only the outlet, headline,
  time and link are kept; no article text is stored or shown.
* 8-K filings from SEC EDGAR for the companies on the earnings page (results,
  deals, restructuring, impairments, leadership changes). EDGAR is public domain.

Each item is tagged with what it could affect (sectors and any tracked company named
in the headline) and a "why this kind of news matters" line. That line is fixed per
channel and describes the channel, never the story, so it can't claim anything the
article doesn't say.

Standard library only. A source that fails is skipped; if every source fails, the
existing file is kept.
"""

import datetime as dt
import html
import json
import re
import sys
import time
import urllib.request
import xml.etree.ElementTree as ET
from email.utils import parsedate_to_datetime
from pathlib import Path

SITE = Path(__file__).resolve().parent.parent
OUT = SITE / "earnings" / "data" / "earnings_news.js"
COMPANIES = SITE / "earnings" / "data" / "earnings.js"
UA = "MacroMoonshot/1.0 (economic dashboard; https://macromoonshot.com)"
# SEC asks automated clients to name themselves with a contact address.
SEC_UA = "MacroMoonshot dailyinsights@macromoonshot.com"
DAYS = 3
KEEP = 40

# (outlet, url, priority: lower wins when two outlets carry the same story)
FEEDS = [
    ("The Wall Street Journal", "https://feeds.content.dowjones.io/public/rss/RSSMarketsMain", 0),
    ("The Wall Street Journal", "https://feeds.content.dowjones.io/public/rss/WSJcomUSBusiness", 0),
    ("The Wall Street Journal", "https://feeds.content.dowjones.io/public/rss/RSSWSJD", 0),
    ("Financial Times", "https://www.ft.com/companies?format=rss", 1),
    ("Financial Times", "https://www.ft.com/markets?format=rss", 1),
    ("The New York Times", "https://rss.nytimes.com/services/xml/rss/nyt/Business.xml", 2),
    ("The New York Times", "https://rss.nytimes.com/services/xml/rss/nyt/Economy.xml", 2),
    ("The Washington Post", "https://feeds.washingtonpost.com/rss/business", 3),
    ("Retail Dive", "https://www.retaildive.com/feeds/news/", 4),
    ("Restaurant Dive", "https://www.restaurantdive.com/feeds/news/", 4),
    ("Supply Chain Dive", "https://www.supplychaindive.com/feeds/news/", 4),
    ("Banking Dive", "https://www.bankingdive.com/feeds/news/", 4),
]
PREMIUM = {"The Wall Street Journal", "Financial Times", "The New York Times"}

# Channels through which news reaches profits. Matched on the headline only, so a tag
# always rests on words the reader can see. Order = display priority.
CHANNELS = [
    ("outlook", "Outlooks & results",
     r"\bearnings\b|\bprofits?\b|profit warning|\bguidance\b|\boutlook\b|forecasts? (cut|raise|lower)|(cuts?|raises?|lowers?|trims?|lifts?|boosts?) (its |full-year |annual )?(forecast|outlook|guidance)|quarterly (results|sales|revenue)|(beats?|miss(es)?|tops?) (estimates|expectations|forecasts)|same-store sales|comparable sales|\brevenue\b",
     "A company's own results and outlook move analysts' earnings estimates more directly than anything else."),
    ("tariffs", "Tariffs & trade",
     r"tariffs?|\bdut(y|ies)\b on|trade (war|deal|talks|truce|policy)|export (controls|ban|curbs)|import (curbs|ban|quotas?)|sanctions",
     "Tariffs raise costs for companies that import; they either absorb them, which squeezes margins, or pass them on in higher prices."),
    ("deals", "Deals",
     r"merger|\bmerge\b|acqui(re|res|red|sition)|takeover|buyout|\bto buy\b|\bbid for\b|spin-?off|\bipo\b|stake in|\bdeal (for|to)\b",
     "Deals change what a company earns, what it costs to run and how much debt it carries."),
    ("rules", "Rules & legal",
     r"antitrust|regulat(or|ors|ion|ory)|\bftc\b|\bsec\b|\bdoj\b|justice department|lawsuit|\bsues?\b|\bsued\b|settle(s|ment)|\bfined?\b|\bprobe\b|investigation|\bban(s|ned)?\b|recall",
     "Fines, settlements, recalls and new rules can add costs or limit what a company is allowed to sell."),
    ("rates", "Rates & financing",
     r"\bfed\b|federal reserve|interest rates?|rate (cut|hike)s?|treasury yields?|bond yields?|borrowing costs|credit spreads|refinanc|junk bonds?|bond sale",
     "Interest rates set what companies pay on their debt and how much households can borrow for big purchases."),
    ("costs", "Input costs",
     r"\boil\b|\bcrude\b|gasoline|jet fuel|diesel|natural gas|\bopec\b|copper|steel|aluminum|aluminium|commodit|freight|shipping (costs|rates)|container rates|\bwages?\b|labor costs|\bstrikes?\b|\bunion\b|egg prices|beef prices|coffee prices|cocoa",
     "Fuel, materials, freight and wages are costs; when they move, margins move before prices catch up."),
    ("demand", "Demand",
     r"consumer spending|consumers?\b|shoppers?|retail sales|holiday (sales|shopping|season)|black friday|cyber monday|\bbookings\b|travel demand|air travel|passengers|foot traffic|consumer confidence|sentiment|pull(s|ing)? back|trade down|\bdemand\b",
     "What households and businesses buy turns into company sales; shifts show up in results a quarter or two later."),
    ("ai", "AI & tech spending",
     r"\bai\b|artificial intelligence|data cent(er|re)s?|\bchips?\b|semiconductor|nvidia|capex|capital spending",
     "AI spending is revenue for chipmakers, builders and power companies, and a large cost for the companies doing the spending."),
    ("restructuring", "Restructuring & leadership",
     r"layoffs?|job cuts|cuts? (\d[\d,]* )?jobs|restructur|bankrupt|chapter 11|store closures|clos(e|es|ing) (\d+ )?stores|\bceo\b|steps? down|ousted|impairment|write-?down",
     "Job cuts, closures and leadership changes usually come with one-off charges now and a different cost base later."),
]
CH = {k: (name, why) for k, name, _, why in CHANNELS}

# Who it could affect. Matched on the headline only.
SECTORS = [
    ("Retail", r"retail|retailers?|walmart|costco|amazon|home depot|lowe'?s|best buy|dollar (general|tree)|kroger|tj ?x|ross stores|macy'?s|nordstrom|kohl'?s|shoppers?|department stores?|e-?commerce|black friday|cyber monday|holiday (sales|shopping)|nike|adidas|lululemon|apparel|sneakers?"),
    ("Restaurants", r"restaurants?|mcdonald'?s|starbucks|chipotle|darden|fast[- ]food|diners?"),
    ("Travel", r"airlines?|air travel|flights?|passengers|delta|united airlines|american airlines|southwest|hotels?|marriott|hilton|hyatt|cruise|carnival|royal caribbean|norwegian|hertz|avis|car rental|travel|jet fuel|boeing|airbus"),
    ("Luxury", r"luxury|lvmh|tapestry|ralph lauren|capri|hermes|kering|gucci|prada"),
    ("Banks & finance", r"\bbanks?\b|lenders?|jpmorgan|goldman|morgan stanley|citi(group)?|wells fargo|bank of america|private credit|credit cards?|insurers?|asset managers?|fintech"),
    ("Tech & chips", r"\bai\b|artificial intelligence|tech\b|software|\bchips?\b|semiconductor|nvidia|apple|microsoft|alphabet|google|meta\b|intel\b|\bamd\b|broadcom|tsmc|data cent(er|re)s?|cloud"),
    ("Energy", r"\boil\b|\bcrude\b|natural gas|\blng\b|\bopec\b|exxon|chevron|refiner|drillers?|utilities|power (prices|grid|demand)|electricity"),
    ("Autos", r"\bautos?\b|automakers?|carmakers?|\bcars?\b|\bev\b|electric vehicles?|tesla|\bford\b|general motors|\bgm\b|stellantis|toyota|honda|volkswagen"),
    ("Housing", r"housing|homebuilders?|home ?(sales|prices|buyers)|mortgages?|real estate|construction"),
    ("Health care", r"pharma|drugmakers?|drugs?\b|health ?care|hospitals?|insurers?|medicare|medicaid|biotech|vaccines?|glp-1|weight-loss"),
    ("Industrials", r"manufactur|factor(y|ies)|industrial|steel|aluminum|aluminium|copper|freight|shipping|railroads?|trucking|defen[cs]e contractors?|boeing|caterpillar"),
    ("Food & staples", r"food (prices|makers?|companies)|grocer|packaged food|beverages?|coca-cola|pepsi|egg prices|beef|coffee|cocoa|procter|unilever|nestl"),
    ("Media & telecom", r"media|streaming|netflix|disney|warner|paramount|comcast|telecom|verizon|at&t|t-mobile|advertis"),
]
CATEGORY_SECTOR = {"mass": "Retail", "ecom": "Retail", "home": "Retail", "offprice": "Retail", "value": "Retail",
                   "electronics": "Retail", "grocery": "Retail", "luxury": "Luxury", "dining": "Restaurants",
                   "airlines": "Travel", "hotels": "Travel", "cruise": "Travel", "rental": "Travel"}
COMPANY_CHANNELS = {"outlook", "deals", "rules", "restructuring"}
BROAD_CHANNELS = {"tariffs", "rates", "costs"}
MAX_BROAD = 10  # cap economy-wide stories so company news stays on top
SKIP = r"obituar|\bdies\b|\bdied\b|recipe|crossword|wedding|horoscope|sponsored|podcast|^opinion|letters to the editor|newsletter|\bquiz\b|personal finance|how to |what to (buy|watch)"
# Headlines that clearly aren't about companies or the U.S. economy rank lower.
FOREIGN = r"\becb\b|eurozone|bank of (japan|england|canada)|\buk\b|britain|germany|france|italy|spain|japan\b|india\b|australia"
US = r"\bu\.?s\.?\b|united states|america|wall street|\bfed\b|trump|washington"
ATOM = "{http://www.w3.org/2005/Atom}"

# 8-K items worth showing, and the channel each belongs to.
SEC_ITEMS = {
    "1.01": ("Entered a material agreement", "deals"),
    "1.03": ("Bankruptcy or receivership", "restructuring"),
    "2.01": ("Completed an acquisition or sale of assets", "deals"),
    "2.02": ("Results of operations", "outlook"),
    "2.05": ("Exit or restructuring costs", "restructuring"),
    "2.06": ("Material impairment", "restructuring"),
    "4.02": ("Earlier financial statements can no longer be relied on", "rules"),
    "5.02": ("Change in directors or officers", "restructuring"),
}
# CIKs for companies whose entry in earnings.js has none. Each one is checked against
# the ticker EDGAR returns before it is used, so a wrong number is skipped, not shown.
EXTRA_CIK = {
    "MCD": 63908, "SBUX": 829224, "CMG": 1058090, "DRI": 940944, "DAL": 27904, "UAL": 100517,
    "AAL": 6201, "LUV": 92380, "MAR": 1048286, "HLT": 1585689, "H": 1468174, "CCL": 815097,
    "RCL": 884887, "NCLH": 1513761, "HTZ": 1657853, "CAR": 723612,
}


def clean(text, limit=220):
    text = re.sub(r"<[^>]+>", " ", html.unescape(text or ""))
    text = re.sub(r"\s+", " ", text).strip()
    return text if len(text) <= limit else text[:limit].rsplit(" ", 1)[0] + "…"


def parse_time(s):
    if not s:
        return None
    try:
        d = parsedate_to_datetime(s)
    except (TypeError, ValueError):
        try:
            d = dt.datetime.fromisoformat(s.strip().replace("Z", "+00:00"))
        except ValueError:
            return None
    return d if d.tzinfo else d.replace(tzinfo=dt.timezone.utc)


def entries(xml_bytes):
    """Yield (title, link, published) from an RSS or Atom document."""
    root = ET.fromstring(xml_bytes)
    for it in root.iter("item"):
        yield it.findtext("title"), it.findtext("link"), it.findtext("pubDate")
    for it in root.iter(ATOM + "entry"):
        link = next((l.get("href") for l in it.findall(ATOM + "link") if l.get("rel", "alternate") == "alternate"), None)
        yield it.findtext(ATOM + "title"), link, it.findtext(ATOM + "published") or it.findtext(ATOM + "updated")


def fetch(url, ua=UA):
    req = urllib.request.Request(url, headers={"User-Agent": ua, "Accept-Encoding": "identity"})
    with urllib.request.urlopen(req, timeout=20) as r:
        return r.read()


def load_companies():
    s = COMPANIES.read_text()
    d = json.loads(s[s.index("{"):s.rstrip().rstrip(";").rindex("}") + 1])
    out = []
    for r in d["retailers"]:
        name = r["name"]
        # Match the short name people use: "Delta" for "Delta Air Lines", "Hilton" for "Hilton Worldwide".
        short = re.sub(r"\s+(Air Lines|Airlines( Holdings| Group)?|Holdings|Group|Corporation|International|Worldwide|Hotels|Stores|Restaurants|Mexican Grill|Global Holdings|Budget Group|Cruise Line Holdings)$", "", name)
        pats = {re.escape(name), re.escape(short)}
        # Names that are also ordinary words need more context.
        if short in {"Target", "Delta", "United", "American", "Capri", "Ross", "Carnival", "Norwegian"}:
            pats = {{"Target": r"Target Corp|Target(?=.*\b(stores?|retailer|sales|shoppers|earnings|outlook|ceo|shares)\b)",
                     "Delta": r"Delta Air Lines|Delta(?=.*\b(airlines?|air travel|travel|flights?|fares?|bookings|passengers|carrier)\b)",
                     "United": r"United Airlines",
                     "American": r"American Airlines",
                     "Capri": r"Capri Holdings|Capri(?=.*\b(Michael Kors|Versace|Jimmy Choo|Tapestry)\b)",
                     "Ross": r"Ross Stores",
                     "Carnival": r"Carnival Corp|Carnival(?=.*\bcruise)",
                     "Norwegian": r"Norwegian Cruise"}[short]}
        alt = "(?i:" + "|".join(sorted(pats, key=len, reverse=True)) + ")"
        # Tickers only in capitals, and only ones that aren't ordinary words or abbreviations.
        if len(r["ticker"]) >= 3 and r["ticker"] not in {"COST", "LOW", "CAR", "MAR", "LUV", "DAL"}:
            alt += "|" + re.escape(r["ticker"])
        out.append({"ticker": r["ticker"], "name": name, "category": r["category"],
                    "cik": r.get("cik") or EXTRA_CIK.get(r["ticker"]),
                    "re": re.compile(r"\b(" + alt + r")\b(?!-)")})
    return out


def tag_headline(title, companies):
    chans = [k for k, _, pat, _ in CHANNELS if re.search(pat, title, re.I)]
    secs = [name for name, pat in SECTORS if re.search(pat, title, re.I)]
    names = [c for c in companies if c["re"].search(title)]
    return chans, secs, names


def norm_words(t):
    return {w[:6] for w in re.sub(r"[^a-z0-9 ]", "", t.lower()).split() if len(w) > 3}


def same_story(a, b):
    wa, wb = norm_words(a), norm_words(b)
    return bool(wa and wb) and len(wa & wb) / min(len(wa), len(wb)) >= 0.5


def headlines(now, companies):
    items, ok = [], 0
    since = now - dt.timedelta(days=DAYS)
    for outlet, url, prio in FEEDS:
        try:
            got = 0
            for title, link, published in entries(fetch(url)):
                title = clean(title)
                when = parse_time(published)
                if not title or not link or not when or when < since or when > now + dt.timedelta(hours=2):
                    continue
                if re.search(SKIP, title, re.I):
                    continue
                chans, secs, names = tag_headline(title, companies)
                for c in names:  # a named company brings its sector
                    sec = CATEGORY_SECTOR.get(c["category"])
                    if sec and sec not in secs:
                        secs.insert(0, sec)
                # Needs a profit channel, and either someone it affects or a company-level channel
                # (results, deals, legal, restructuring), where the company in the headline is the "who".
                # Tariffs, rates and input costs reach most companies, so they can stand without a named sector.
                if not chans or not (secs or names or (COMPANY_CHANNELS | BROAD_CHANNELS).intersection(chans)):
                    continue
                if not secs and not names and BROAD_CHANNELS.intersection(chans):
                    secs = ["Across sectors"]
                items.append({"kind": "news", "source": outlet, "prio": prio, "title": title, "link": link.strip(),
                              "published": when.isoformat(timespec="minutes"), "channels": chans[:2],
                              "sectors": secs[:3], "companies": [c["ticker"] for c in names][:4]})
                got += 1
            ok += 1
            print(f"  ok  {outlet} {url}: {got} items")
        except Exception as err:  # one bad feed should not stop the run
            print(f"  ERR {outlet} {url}: {err}")
    return items, ok


def filings(now, companies):
    """Recent 8-Ks for the tracked companies, from EDGAR's submissions API."""
    items, ok = [], 0
    since = (now - dt.timedelta(days=DAYS)).date().isoformat()
    for c in companies:
        if not c["cik"]:
            continue
        cik = f"{int(c['cik']):010d}"
        try:
            d = json.loads(fetch(f"https://data.sec.gov/submissions/CIK{cik}.json", SEC_UA))
            time.sleep(0.15)  # SEC allows 10 requests a second; stay well under
            if c["ticker"] not in (d.get("tickers") or []) and c["ticker"] != "LVMH":
                print(f"  SKIP {c['ticker']}: CIK {cik} is {d.get('name')} {d.get('tickers')}")
                continue
            ok += 1
            r = d["filings"]["recent"]
            for i, form in enumerate(r["form"]):
                if form != "8-K" or r["filingDate"][i] < since:
                    continue
                codes = [x.strip() for x in (r.get("items", [""] * len(r["form"]))[i] or "").split(",")]
                hits = [SEC_ITEMS[x] for x in codes if x in SEC_ITEMS]
                if not hits:
                    continue
                acc = r["accessionNumber"][i]
                accept = r.get("acceptanceDateTime", [""] * len(r["form"]))[i]
                when = parse_time(accept) or parse_time(r["filingDate"][i] + "T12:00:00+00:00")
                items.append({"kind": "filing", "source": "SEC filing (8-K)", "prio": -1,
                              "title": f"{c['name']}: " + "; ".join(h[0] for h in hits),
                              "link": f"https://www.sec.gov/Archives/edgar/data/{int(c['cik'])}/{acc.replace('-', '')}/{acc}-index.htm",
                              "published": when.isoformat(timespec="minutes"),
                              "channels": list(dict.fromkeys(h[1] for h in hits))[:2],
                              "sectors": [], "companies": [c["ticker"]]})
        except Exception as err:
            print(f"  ERR SEC {c['ticker']}: {err}")
    print(f"  SEC: {len(items)} filings from {ok} companies")
    return items, ok


def main():
    now = dt.datetime.now(dt.timezone.utc)
    companies = load_companies()
    news, ok_news = headlines(now, companies)
    files, ok_sec = filings(now, companies)
    if not ok_news and not ok_sec:
        sys.exit("No source could be read; keeping the existing earnings_news.js")

    def score(it):
        age_h = (now - dt.datetime.fromisoformat(it["published"])).total_seconds() / 3600
        s = 3 * bool(it["companies"]) + (2 if "outlook" in it["channels"] else 0) + 0.5 * len(it["channels"])
        s += 0.3 * len(it["sectors"]) + (1 if it["source"] in PREMIUM else 0) + (1.5 if it["kind"] == "filing" else 0)
        if it["kind"] == "news" and re.search(FOREIGN, it["title"], re.I) and not re.search(US, it["title"], re.I):
            s -= 2
        return s - age_h / 12

    items = sorted(news, key=lambda it: (it["prio"], it["published"]))
    kept = []
    for it in sorted(items, key=lambda it: (it["prio"], -dt.datetime.fromisoformat(it["published"]).timestamp())):
        if not any(it["link"] == k["link"] or same_story(it["title"], k["title"]) for k in kept):
            kept.append(it)
    ranked, broad = [], 0
    for it in sorted(kept + files, key=score, reverse=True):
        if it["sectors"] == ["Across sectors"]:
            broad += 1
            if broad > MAX_BROAD:
                continue
        ranked.append(it)
    kept = ranked[:KEEP]
    for it in kept:
        it.pop("prio")
    payload = {
        "updated": now.isoformat(timespec="minutes"),
        "window_days": DAYS,
        "sources_ok": {"news_feeds": ok_news, "news_feeds_total": len(FEEDS), "sec_companies": ok_sec},
        "channels": [{"key": k, "name": n, "why": w} for k, n, _, w in CHANNELS],
        "items": kept,
    }
    OUT.write_text("window.EARNINGS_NEWS = " + json.dumps(payload, ensure_ascii=False) + ";\n")
    print(f"wrote {OUT} ({len(kept)} items: {len(news)} headlines, {len(files)} filings)")


if __name__ == "__main__":
    main()
