# Macro Moonshot

A one-page running check on the U.S. economy. The page has seven sections: growth,
consumer health, jobs, inflation, financial conditions, bank lending and credit, and
the federal budget. Each section shows a
chart card per indicator (some cards compare several lines, such as loan standards vs. demand) with its latest reading, the change from a year earlier,
recession shading and hover values. A sticky bar jumps between sections and
switches every chart between 5Y, 10Y and All.

No framework and no build step: plain HTML, CSS and JavaScript, with charts drawn
as hand-written SVG.

## Files

| Path | What it does |
|---|---|
| `index.html` | Page shell |
| `styles.css` | Light and dark themes, layout |
| `app.js` | Builds the sections and draws the interactive charts |
| `data/series.js` | Data snapshot (generated, do not edit by hand) |
| `scripts/series_config.py` | **The list of indicators.** Add or remove series here |
| `scripts/fetch_data.py` | Pulls every configured series from the FRED API |
| `bonds/` | "Bond market": Treasury yields and the curve, corporate credit (Fed GZ spread, excess bond premium, Treasury HQM curve), auctions and supply, hand-kept market notes and a ratings primer, built by `scripts/fetch_bonds.py` |
| `releases/` | "Inside the releases": CPI, PCE, income and spending, retail sales, jobs, JOLTS, GDP and AI exposure in detail, built by `scripts/fetch_releases.py` straight from the BLS and BEA |
| `scripts/agencies.py` | Gets the newest months of CPI, jobs, PCE and retail sales straight from BLS, BEA and Census |
| `../.github/workflows/site.yml` | Refreshes the data every weekday and deploys to GitHub Pages |

## Run it

Open `site/index.html` in a browser. Nothing else is needed, because the data ships as a
script file.

## Refresh the data

Locally: `python site/scripts/fetch_data.py`. Without a key the script tries FRED's
public graph CSVs; set `FRED_API_KEY` (free at
https://fred.stlouisfed.org/docs/api/api_key.html) to use the official API.

On GitHub, `.github/workflows/site.yml` refreshes the data every weekday, on pushes to
`main` that touch `site/`, on pull requests, and on demand from the Actions tab. It
commits the new data and, outside pull requests, deploys `site/` to GitHub Pages.
If most downloads fail, it keeps the existing data instead of overwriting it.
It runs weekdays at 10:00 UTC (before the 7 AM ET email), 14:00 UTC (after the 8:30 AM ET releases) and 16:00 UTC (after the 10:00 AM ET releases).

### Straight from the agencies

FRED supplies each chart's long history. For CPI, the jobs report, JOLTS, PCE prices, real
spending, income and saving, and retail sales, `scripts/agencies.py` also asks the BLS, BEA
or Census for the last three years. If those numbers match FRED's on the months both have,
they replace FRED's for those months, so a release appears even before FRED posts it, and
the card shows "Latest (month) from BLS". If an agency is down, has no key, or disagrees with
FRED, the card keeps FRED's data. The run log says which source each series used.

Secrets (all free; without one, those cards keep FRED's data):

| Secret | Needed for | Sign up |
|---|---|---|
| `BLS_API_KEY` | BLS works without it, but a key raises the daily limit | https://data.bls.gov/registrationEngine/ |
| `BEA_API_KEY` | Required for the BEA series (PCE, spending, income, saving) | https://apps.bea.gov/API/signup/ |
| `CENSUS_API_KEY` | Required for retail sales (Census refuses keyless requests) | https://api.census.gov/data/key_signup.html |

Set the repository variable or environment `AGENCY_SOURCES=off` to use FRED alone.

### Inside the releases

`scripts/fetch_releases.py` writes `releases/data/releases.js`: every chart, table and sentence
on that page, recomputed from about 120 BLS series, five BEA tables and the Census Bureau's advance
retail sales. It runs on every refresh, so each write-up switches to a new month on the first run
after the release. A month an agency skipped (October 2025) is left blank and named in the text. A section whose agency can't be reached keeps its previous data.
Each February, add the new BLS relative-importance row to `RELATIVE_IMPORTANCE` in that script
(it weights the CPI contributions chart).

### Bond market

`scripts/fetch_bonds.py` writes `bonds/data/bonds.js` every weekday run from FRED (Treasury yields,
TIPS, the Fed's term premium, Treasury's HQM corporate curve, the Chicago Fed credit index, holdings
and Z.1 corporate debt), the Fed Board's excess bond premium CSV and Treasury's Fiscal Data API
(auctions, average interest rate). A source that is down keeps its previous data.
ICE BofA and Moody's spreads are deliberately not republished (their FRED licences forbid it);
the page links to them. Deals, headlines and private credit figures are hand-kept in
`bonds/data/desk.json`: edit it and change `as_of` to update them.

One-time setup:

1. Settings > Secrets and variables > Actions > New repository secret named `FRED_API_KEY`.
   This is required on GitHub: FRED's keyless CSV endpoint does not answer GitHub's runners.
2. Settings > Pages > Build and deployment > Source: **GitHub Actions**.

## The latest and the GDP outlook

The two sections at the top are built in the browser from the same data file:

- **The latest** (`app.js`, `punchlines()` and `risks()`): one punchline each on growth, the labor
  market, inflation, consumer spending, and rates and energy, plus a list of ten risks (yield curve,
  Sahm-rule unemployment, jobless claims, sticky inflation, oil, bank credit, delinquencies, saving rate,
  financial conditions, long rates) flagged Calm, Watch or Concern by simple thresholds. The wording
  updates itself each time the data refreshes; edit the thresholds there.
- **GDP outlook** (`scripts/nowcast.py`): a bridge equation fitted at every refresh. Payrolls,
  industrial production and real consumer spending are averaged by quarter and regressed on real GDP
  growth. Once a quarter has some monthly data, the page shows a nowcast for it. Before then, it shows a
  one-quarter-ahead forecast that also uses the yield curve and the latest GDP print. The typical miss
  shown is the out-of-sample error from refitting on earlier data only. Inputs are set in
  `MODEL_INPUTS` in `series_config.py`.

## Add an indicator

Add one `dict(...)` to `SERIES` in `scripts/series_config.py`. A card can be a single
FRED series (`id=`), several lines on one axis (`lines=[...]`) or a ratio of two series
(`ratio=[numerator, denominator]`). The docstring at the top of that file lists every
option. Then rerun the fetch script. The front end picks it up
automatically.

## Ideas for next steps

- A plain-language summary at the top, generated from the latest readings
- NY Fed household debt by loan type and 90+ day delinquency (published as spreadsheets, not on FRED)
- State-level unemployment from BLS LAUS as a map
- Compare mode: index two series to the same start date on one chart
- Release calendar showing when each number next updates

## Consumer Earnings Monitor (`earnings/`)

A second page that reads the latest quarterly reports from 34 consumer companies (retail, restaurants,
airlines, hotels, cruise lines and car rental) for what they say about the U.S. consumer. The data is a
researched snapshot in `earnings/data/earnings.js`, not refreshed automatically. To add new quarters, put
research files in the same shape as the existing entries and run:

    python scripts/build_earnings.py new/*.json

This merges them, recomputes derived fields and rewrites `data/earnings_summary.js`, which feeds the
"What companies are saying" teaser on the main page.

## Crypto (`crypto/`)

Bitcoin, ether, Solana and XRP prices, the whole market, dollar stablecoins, and a hand-kept read on
what is happening plus short-, mid- and long-term outlooks with bull and bear cases.

- **Prices** (`crypto/data/crypto.js`) come from CoinGecko via `scripts/fetch_crypto.py`, which runs in
  `site.yml` every day, weekends included (a weekend run refreshes crypto only). CoinGecko's terms ask
  for a visible "Price data by CoinGecko" credit (in the page footer) and a refresh at least every 24
  hours. Add a free Demo key as the `COINGECKO_API_KEY` secret for a steady rate limit; without one the
  script uses the keyless public API. If a download fails the previous file stays.
- **The headline reading** at the top is worked out in `crypto/crypto.js` from the prices: distance from
  the record, the 200-day average and the 30-day change.
- **What's happening, the outlooks and the forecast tracker** live in `crypto/data/view.js`, written by
  hand from dated, linked reports. Forecasts are named firms' own; the page sets no price targets.
  Revise `as_of` and the text at least monthly. The page says how far bitcoin has moved since `as_of`.

## Big questions

Plain answers to four questions people ask most: when inflation gets back to 2%, whether AI is taking
jobs, whether growth is holding up, and how healthy the consumer is. Like The latest, each answer is
written in `app.js` from the newest data, so it updates with every refresh. The extra series these
answers use (shelter and core goods CPI, unemployment for ages 20 to 24 and for college graduates,
computer systems design and information jobs, productivity, and the core PCE price level) are listed
in `EXTRAS` in `scripts/series_config.py` and saved under `extras` in `data/series.js`.

The Fed's own projections (median of the FOMC Summary of Economic Projections) are in `data/fomc_sep.js`.
They are not on FRED in a form the refresh can use, so update that file by hand after each projection
meeting (March, June, September and December).

## Latest news

`scripts/fetch_news.py` reads free RSS feeds (WSJ, FT, New York Times, Economist, Washington Post,
banking and housing trade press, Fed and budget research), keeps the past few days' items on U.S.
economy topics, removes duplicate stories, tags each by topic and writes the top 40 to
`data/news.js`. The workflow runs it with every data refresh. Summaries are the outlets' own RSS
blurbs; nothing is rewritten.

## News that could move earnings

`scripts/fetch_earnings_news.py` writes `earnings/data/earnings_news.js`, shown on the earnings
page's "News" tab, in a short "In the news" list on the summary page and on each sector page.
It keeps two kinds of item from the past three days:

- Business headlines from free RSS feeds (WSJ, FT, New York Times, Washington Post, Retail Dive,
  Restaurant Dive, Supply Chain Dive, Banking Dive). Only outlet, headline, time and link are kept.
  A headline stays only if its own words touch a profit channel (outlooks and results, tariffs,
  deals, rules and legal, rates, input costs, demand, AI spending, restructuring and leadership).
- 8-K filings from SEC EDGAR for the companies on the page (results, deals, restructuring,
  impairments, leadership changes). Each CIK is checked against EDGAR's ticker before use.

"Could affect" lists the tracked companies and sectors named in the headline. The "why this kind
of news matters" line is fixed per channel, so it never claims anything about the story itself.
The site workflow runs it on every weekday refresh, plus 1 PM, 4:30 PM and 7 PM ET. "New" marks
items under six hours old when the page is opened, and the page warns when the last check is
more than a day old (GitHub's scheduled runs here often start late).

## Daily Insights newsletter

`scripts/build_newsletter.py` writes the daily email from the same data the site uses. The site workflow saves a preview at `newsletter/latest.html` (macromoonshot.com/newsletter/latest.html).

`.github/workflows/newsletter.yml` sends it: it writes the next morning's issue from fresh FRED data, the release calendar and news, and gives it to Buttondown scheduled for **7:00 AM Eastern**. Because GitHub's scheduled runs here often start hours late, it tries six times between 00:30 and 10:00 UTC (about 7:30 PM to 5 AM ET). The first run that starts does the work, and the daily slug makes the rest no-ops. A run that starts between 7 AM and 7 PM ET does nothing, so nothing is ever sent late by accident. Overrides for an issue need to be on main by about 7 PM ET.

Each day has a theme: Monday The Week Ahead (from FRED's release calendar), Tuesday Consumer Check-Up, Wednesday Price Watch, Thursday Jobs Pulse, Friday Company Clues (from the earnings page), Saturday Chart of the Week, Sunday The Big Question (rotating: recession, housing, inflation, consumer). Every issue opens with "One number to know today" and closes with "One thing to watch". The day after a jobs, CPI, PCE or GDP report, a "Just out" block leads.

To change a coming issue, add `newsletter/overrides/YYYY-MM-DD.json` (see the README there). Preview any day with `python scripts/build_newsletter.py --date YYYY-MM-DD --out /tmp/x.html --no-send --summary`.

- Secret `BUTTONDOWN_API_KEY` (Buttondown → Settings → API) is required.
- Repository variable `NEWSLETTER_MODE` (optional): `send` is the default for the daily run; `draft` saves each issue as a Buttondown draft for you to send by hand; `off` pauses it.
- A manual "Run workflow" asks test, draft or send (default test) plus an optional date. **test** creates a Buttondown draft and has Buttondown email it only to the address you type, so you see the real sender; draft and test issues use a `preview-…` slug so they never block the 7 AM send.
- Each issue has the slug `daily-YYYY-MM-DD`, so a re-run on the same day won't send twice.

## Commodities & metals (`commodities/`)

Gold, silver, platinum, copper, aluminum, plus nickel, zinc, tin, lead and iron ore, with a short,
mid and long-term outlook for the main five and a link to the home page's Energy section.

- Prices: `scripts/fetch_commodities.py` reads the World Bank's monthly price workbook (The Pink
  Sheet, CC BY 4.0, published early each month) and writes `commodities/data/commodities.js`. It
  runs in the weekday refresh; no key needed. The headline, the price tiles and the first line of
  each write-up are worked out from the numbers.
- Outlooks: `commodities/data/outlook.json` is kept by hand from dated, linked reports (World Bank
  Commodity Markets Outlook, WGC, Metals Focus, WPIC, ICSG, IEA). Forecast lines carry a Forecast
  tag. Update the World Bank forecasts each April and October, and the market notes as news moves.
- Daily exchange prices (LME, COMEX, LBMA) are licensed, so the page links to them instead.
