"""Write the Daily Insights email from the site's data and hand it to Buttondown.

Usage:
    python scripts/build_newsletter.py                        # today's issue (Eastern time)
    python scripts/build_newsletter.py --date 2026-12-28      # another day's issue
    python scripts/build_newsletter.py --date 2026-12-28 --out /tmp/next.html --no-send --summary

Reads data/series.js (cards, extras and the release calendar), data/news.js,
data/fomc_sep.js and earnings/data/earnings.js, writes the issue to
newsletter/latest.html (or --out) and, when BUTTONDOWN_API_KEY is set, gives it to
Buttondown.

Every day has a theme:
    Monday     The Week Ahead       reports coming out this week and why they matter
    Tuesday    Consumer Check-Up    spending, saving, credit and late payments
    Wednesday  Price Watch          inflation, gasoline, and the distance to the Fed's 2%
    Thursday   Jobs Pulse           hiring, layoffs, wages, young and college workers
    Friday     Company Clues        what retailers, airlines, hotels and restaurants say
    Saturday   Chart of the Week    the series that moved most unusually, drawn as bars
    Sunday     The Big Question     rotates: recession, housing, inflation, the consumer
Each issue opens with "One number to know today" and closes with "One thing to watch".
When a jobs, CPI, PCE or GDP report came out the day before, a "Just out" block leads.
Weekend issues use the latest data on main (the site refreshes on weekdays).

Editor's overrides: newsletter/overrides/YYYY-MM-DD.json can hold
    {"theme": "price", "note": "A line from the editor", "subject": "...", "skip": true,
     "feature": {"kicker": "...", "title": "...", "paragraphs": ["..."], "bullets": ["..."],
                 "link": "https://macromoonshot.com/...", "link_text": "...",
                 "sources": [{"title": "...", "url": "https://..."}]}}
feature is a short hand-written story placed after the day's data section; all of its text
is escaped, and links must start with https://.
theme is one of week, consumer, price, jobs, companies, chart, question, or
question:recession / question:housing / question:inflation / question:consumer.

NEWSLETTER_MODE decides what Buttondown does with it:
    draft (default)  saved as a draft; you review it in Buttondown and press Send
    send             sent to every subscriber at SEND_AT (7:00 AM Eastern) by Buttondown's
                     scheduler, or right away if the run starts after that time
    test             saved as a draft and sent by Buttondown to TEST_TO only (e.g. your own
                     address), so you see the real sender; subscribers get nothing
    off              nothing goes to Buttondown

In send mode each issue gets the slug daily-YYYY-MM-DD, so a second run on the same day
does not create a second issue. Drafts and tests get a preview-... slug, so they never
block the real send. Standard library only.
"""

import argparse
import datetime as dt
import html
import json
import os
import statistics
import sys
import urllib.error
import urllib.request
from pathlib import Path
from zoneinfo import ZoneInfo

ET = ZoneInfo("America/New_York")
SEND_AT = dt.time(7, 0)   # Eastern time, winter and summer alike
OPEN_AT = dt.time(19, 0)  # --next runs before this (and after SEND_AT) do nothing
SITE = Path(__file__).resolve().parent.parent
OUT = SITE / "newsletter" / "latest.html"
OVERRIDES = SITE / "newsletter" / "overrides"
SITE_URL = "https://macromoonshot.com/"
API = "https://api.buttondown.com/v1/emails"
TOPICS = {"Inflation", "Jobs", "Fed & rates", "Growth", "Consumer", "Energy", "Housing", "Trade & tariffs"}
INK, MUTED, RED, LINE, BAR = "#16161a", "#6e6a61", "#c94f22", "#e3ded2", "#1f5fbf"

THEMES = {0: "week", 1: "consumer", 2: "price", 3: "jobs", 4: "companies", 5: "chart", 6: "question"}
THEME_NAMES = {
    "week": "The Week Ahead", "consumer": "Consumer Check-Up", "price": "Price Watch",
    "jobs": "Jobs Pulse", "companies": "Company Clues", "chart": "Chart of the Week",
    "question": "The Big Question"}
QUESTIONS = ["recession", "housing", "inflation", "consumer"]
QUESTION_TITLES = {
    "recession": "Is a recession coming?", "housing": "Can people still afford a home?",
    "inflation": "When will inflation get back to 2%?", "consumer": "Is the consumer running out of steam?"}
# release label (from series_config.CALENDAR_RELEASES) -> theme that explains it
BIG_RELEASES = {"Jobs report": "jobs", "Consumer prices (CPI)": "price",
                "PCE inflation, income and spending": "price", "GDP": "growth"}
WHY = {
    "Jobs report": "how many jobs employers added and the unemployment rate",
    "Consumer prices (CPI)": "the first full read on last month's inflation",
    "PCE inflation, income and spending": "the Fed's preferred inflation gauge, plus income and spending",
    "GDP": "how fast the whole economy grew",
    "Retail sales": "how much shoppers spent in stores and online",
    "Job openings (JOLTS)": "how many jobs are open and how often people quit",
    "Jobless claims": "the weekly count of new layoffs",
    "Producer prices (PPI)": "price pressure at the wholesale level, an early hint for consumer prices",
    "Industrial production": "output at factories, mines and utilities",
    "Housing starts": "how many new homes builders broke ground on",
    "Home prices (Case-Shiller)": "how fast home prices are rising",
    "Consumer sentiment (Michigan)": "how households feel, and what inflation they expect",
    "Bank lending survey": "whether banks are making it harder to borrow",
}


# ---------------------------------------------------------------- data

def load_js(path):
    text = Path(path).read_text()
    return json.loads(text[text.index("{"):text.rindex("}") + 1])


def months_back(iso, n):
    d = dt.date.fromisoformat(iso)
    y, m = divmod(d.month - 1 - n, 12)
    return dt.date(d.year + y, m + 1, 1).isoformat()


def mon(iso):
    return dt.date.fromisoformat(iso).strftime("%B") if iso else ""


def mon_short(iso):
    return dt.date.fromisoformat(iso).strftime("%b") if iso else ""


def quarter(iso):
    return f"Q{(dt.date.fromisoformat(iso).month - 1) // 3 + 1}"


def day_name(iso):
    d = dt.date.fromisoformat(iso)
    return f"{d:%A}, {d:%b} {d.day}"


class Data:
    def __init__(self):
        self.macro = load_js(SITE / "data" / "series.js")
        self.news = load_js(SITE / "data" / "news.js")
        self.sep = load_js(SITE / "data" / "fomc_sep.js")
        try:
            self.earnings = load_js(SITE / "earnings" / "data" / "earnings.js")
        except (OSError, ValueError):
            self.earnings = {}
        self.lines, self.cards = {}, {}
        for card in self.macro["series"]:
            for line in card["lines"]:
                obs = [(d, v) for d, v in line["obs"] if v is not None]
                self.lines.setdefault(line["id"], obs)
                self.lines.setdefault(f'{card["title"]}|{line["label"]}', obs)
                self.cards.setdefault(line["id"], card)
        for key, obs in (self.macro.get("extras") or {}).items():
            self.lines.setdefault(key, [(d, v) for d, v in obs if v is not None])
        self.calendar = [tuple(x) for x in self.macro.get("calendar") or []]
        self.nowcast = (self.macro.get("model") or {}).get("nowcast") or {}

    def last(self, key, back=0):
        obs = self.lines.get(key) or []
        return obs[-1 - back] if len(obs) > back else (None, None)

    def at(self, key, date):
        return dict(self.lines.get(key) or []).get(date)

    def change(self, key, months):
        d, v = self.last(key)
        old = self.at(key, months_back(d, months)) if d else None
        return (v - old) if (v is not None and old is not None) else None

    def sep_target_year(self):
        years, path = self.sep.get("years", []), self.sep.get("median", {}).get("pce", [])
        return next((y for y, v in zip(years, path) if v <= 2.0), None)

    def upcoming(self, start, days):
        end = start + dt.timedelta(days=days)
        return sorted((d, label) for d, label in self.calendar if start <= dt.date.fromisoformat(d) < end)

    def reads(self, n=4):
        seen, out = set(), []
        for item in sorted(self.news.get("items", []), key=lambda i: i.get("published", ""), reverse=True):
            if item.get("source") in seen or not TOPICS.intersection(item.get("topics", [])):
                continue
            if not item.get("link", "").startswith("https://"):
                continue
            seen.add(item["source"])
            out.append(item)
            if len(out) == n:
                break
        return out


def was(new, old, unit="%", nd=1):
    """'up from 3.3%' / 'down from 4.1%' / 'unchanged' (empty if either is missing)."""
    if new is None or old is None:
        return ""
    a, b_ = round(new, nd), round(old, nd)
    return "unchanged" if a == b_ else f"{'up' if a > b_ else 'down'} from {b_:.{nd}f}{unit}"


def b(x):
    return f"<b>{x}</b>"


# ---------------------------------------------------------------- themes
# Each returns a dict: title, intro (html), rows [(label, value, note)], bullets [html],
# chart (html), number (value, caption), watch (html), question.

def theme_week(D, day):
    rel = D.upcoming(day, 7)
    bullets = [f"{b(day_name(d))}: {html.escape(label)}, {html.escape(WHY.get(label, ''))}." for d, label in rel]
    big = [x for x in rel if x[1] in BIG_RELEASES]
    if big:
        intro = (f"The big one this week is the {b(html.escape(big[0][1]))} on {day_name(big[0][0])}. "
                 "Here's everything on the calendar and what each report tells us.")
    elif rel:
        intro = "A quiet week for the economy's big reports. Here's what's on the calendar, and where things stand going in."
    else:
        intro = "The release calendar wasn't available this morning, so here's where things stand going into the week."
    out = dict(title="The Week Ahead", intro=intro, bullets=bullets,
               headline=(f"{big[0][1]} on {dt.date.fromisoformat(big[0][0]):%A}" if big else
                         f"{len(rel)} reports to watch" if rel else "where things stand"))
    if len(rel) < 4:   # a thin calendar: add where things stand so the issue still says something
        out.update(snapshot(D))
    pce_d, pce = D.last("PCEPI")
    ur_d, ur = D.last("UNRATE")
    if big and big[0][1] in ("Consumer prices (CPI)", "PCE inflation, income and spending") and pce is not None:
        out["number"] = (f"{pce:.1f}%", f"headline PCE inflation in {mon(pce_d)}. This week's report shows whether it's cooling")
    elif ur is not None:
        out["number"] = (f"{ur:.1f}%", f"the unemployment rate in {mon(ur_d)}")
    return out


def snapshot(D):
    rows = []
    for key, label in (("PCEPI", "Headline PCE inflation"), ("UNRATE", "Unemployment rate"),
                       ("MORTGAGE30US", "30-year mortgage rate")):
        d, v = D.last(key)
        if v is not None:
            rows.append((f"{label} ({mon_short(d)})", f"{v:.1f}%", was(v, D.last(key, 1)[1])))
    if D.nowcast.get("value") is not None:
        rows.append(("GDP nowcast, this quarter", f"{D.nowcast['value']:.1f}%", "annualized"))
    return {"rows": rows}


def household_credit(D):
    """One sentence on household credit stress from the Federal Reserve Board's delinquency rates
    (credit cards, other consumer loans, mortgages), judged against a year earlier. Same rule as the site."""
    rows = []
    for label in ("Credit cards", "Other consumer", "Mortgages"):
        d, v = D.last(f"Loan delinquency rates|{label}")
        a = D.last(f"Loan delinquency rates|{label}", 4)[1]
        if v is not None and a is not None:
            rows.append((label, d, v, v - a))
    if not rows:
        return None
    card = rows[0] if rows[0][0] == "Credit cards" else None
    worst = max(r[3] for r in rows)
    if (card and card[2] >= 3.5) or worst >= 0.3:
        verdict = "Household credit stress is building"
    elif worst >= 0.15:
        verdict = "Household late payments are edging up"
    elif worst <= -0.1:
        verdict = "Household credit stress is easing"
    else:
        verdict = "Household credit stress remains stable"
    names = {"Credit cards": "card balances", "Other consumer": "other consumer loans", "Mortgages": "mortgages"}
    items = [f"{v:.2f}% of {names[l]}" for l, _, v, _ in rows]
    detail = items[0] if len(items) == 1 else ", ".join(items[:-1]) + " and " + items[-1]
    return f"{verdict}: {detail} were 30+ days past due in {quarter(rows[0][1])} (Federal Reserve Board)."


def theme_consumer(D, day):
    sp_d, sp = D.last("PCEC96")
    inc_d, inc = D.last("DSPIC96")
    rs_d, rs = D.last("RSAFS")
    sv_d, sv = D.last("PSAVERT")
    cc_key = "Loan delinquency rates|Credit cards"
    cc_d, cc = D.last(cc_key)
    cc_prev = D.last(cc_key, 1)[1]
    std = D.last("Credit card loans|Tightening standards")[1]
    dsr_d, dsr = D.last("TDSP")
    parts = []
    if sp is not None:
        s = f"Inflation-adjusted consumer spending was up {b(f'{sp:.1f}%')} from a year earlier in {mon(sp_d)}"
        if inc is not None:
            s += (f", while real disposable income grew {inc:.1f}%."
                  + (" Spending is outrunning income, so households are leaning on savings or credit."
                     if sp > inc + 0.5 else " Income is keeping up, and that's what keeps spending going."))
        parts.append(s if inc is not None else s + ".")
    if sv is not None:
        parts.append(f"The saving rate is {b(f'{sv:.1f}%')}"
                     + (", low by historical standards. Pandemic-era excess savings are long gone and this year's "
                        "tax boost is fading." if sv < 5 else ", which leaves some cushion."))
    rows = []
    for key, label, d, v in (("PCEC96", "Real consumer spending", sp_d, sp), ("DSPIC96", "Real disposable income", inc_d, inc),
                             ("RSAFS", "Retail sales", rs_d, rs)):
        if v is not None:
            rows.append((f"{label} ({mon_short(d)}, y/y)", f"{v:.1f}%", was(v, D.last(key, 1)[1])))
    if sv is not None:
        rows.append((f"Personal saving rate ({mon_short(sv_d)})", f"{sv:.1f}%", was(sv, D.last("PSAVERT", 1)[1])))
    if dsr is not None:
        rows.append((f"Debt payments, share of income ({quarter(dsr_d)})", f"{dsr:.1f}%", was(dsr, D.last("TDSP", 1)[1])))
    if cc is not None:
        rows.append((f"Credit card delinquency rate ({quarter(cc_d)})", f"{cc:.2f}%", was(cc, cc_prev, nd=2)))
    bullets = []
    if std is not None:
        bullets.append(f"{b('Credit.')} A net {std:.0f}% of banks tightened credit card standards in the latest Fed survey"
                       + (", so borrowing is getting a little harder." if std > 0 else ", so cards are getting easier to get."))
    hc = household_credit(D)
    if hc:
        bullets.append(f"{b('Late payments.')} {hc}")
    out = dict(title="Consumer Check-Up", intro=" ".join(parts), rows=rows, bullets=bullets,
               headline=(f"spending up {sp:.1f}%, saving rate {sv:.1f}%" if sp is not None and sv is not None else "how households are doing"))
    if sv is not None:
        out["number"] = (f"{sv:.1f}%", f"the share of after-tax income Americans saved in {mon(sv_d)}")
    return out


def theme_price(D, day):
    pce_d, pce = D.last("PCEPI")
    core_d, core = D.last("PCEPILFE")
    cpi_d, cpi = D.last("CPIAUCSL")
    gas_d, gas = D.last("GASREGCOVM")
    br_d, br = D.last("MCOILBRENTEU")
    sh_d, sh = D.last("SHELTER")
    cg_d, cg = D.last("CORE_GOODS")
    target = D.sep_target_year()
    intro = ""
    if pce is not None:
        intro = (f"Headline PCE prices, the Fed's target measure, were up {b(f'{pce:.1f}%')} from a year earlier in "
                 f"{mon(pce_d)}, {was(pce, D.last('PCEPI', 1)[1])}. That's {pce - 2:.1f} points above the Fed's 2% goal.")
        if target:
            intro += (f" The Fed's {html.escape(D.sep.get('label', 'latest'))} projections see headline PCE "
                      f"back at 2% in {b(target)}.")
    rows = []
    for label, d, v, key in (("Headline PCE", pce_d, pce, "PCEPI"), ("Core PCE", core_d, core, "PCEPILFE"),
                             ("Consumer prices, CPI", cpi_d, cpi, "CPIAUCSL"), ("Shelter", sh_d, sh, "SHELTER"),
                             ("Core goods", cg_d, cg, "CORE_GOODS")):
        if v is not None:
            rows.append((f"{label} ({mon_short(d)}, y/y)", f"{v:.1f}%", was(v, D.last(key, 1)[1])))
    if gas is not None:
        rows.append((f"Gasoline, regular ({mon_short(gas_d)} avg)", f"${gas:.2f}",
                     was(gas, D.last("GASREGCOVM", 1)[1], "", 2).replace("from ", "from $")))
    path, years = D.sep.get("median", {}).get("pce", []), D.sep.get("years", [])
    if path and years:
        rows.append((f"Fed's path for headline PCE, {years[0]} to {years[-1]}", " / ".join(f"{v:.1f}" for v in path), ""))
    bullets = []
    chg = D.change("MCOILBRENTEU", 3)
    if br is not None and chg is not None:
        pct = chg / (br - chg) * 100
        bullets.append(f"{b('Oil.')} Brent averaged ${br:.0f} a barrel in {mon(br_d)}, "
                       f"{'down' if pct < 0 else 'up'} {abs(pct):.0f}% from three months earlier. "
                       + ("Cheaper energy pulls headline inflation down within a few months." if pct < -5 else
                          "Pricier energy pushes headline inflation up within a few months." if pct > 5 else
                          "Energy isn't moving inflation much either way."))
    if core is not None and pce is not None:
        bullets.append(f"{b('Core vs. headline.')} Core PCE, which leaves out food and energy, is {core:.1f}%. "
                       + ("Headline is above core, so energy and food are adding to inflation." if pce > core else
                          "Core is above headline, so the underlying trend is stickier than the headline number."))
    out = dict(title="Price Watch", intro=intro, rows=rows, bullets=bullets,
               headline=(f"inflation at {pce:.1f}%" + (f", 2% not until {target}" if target else "") if pce is not None else "prices"))
    if pce is not None:
        out["number"] = (f"{pce:.1f}%", f"headline PCE inflation in {mon(pce_d)}, against the Fed's 2% goal")
    return out


def theme_jobs(D, day):
    ur_d, ur = D.last("UNRATE")
    pay_d, pay = D.last("PAYEMS")
    p3 = [D.last("PAYEMS", i)[1] for i in range(3)]
    avg = sum(p3) / 3 if None not in p3 else None
    cl_d, cl = D.last("ICSA")
    op_d, op = D.last("JTSJOL")
    qk = "Hires, quits and layoffs|Quits rate"
    q_d, q = D.last(qk)
    ahe_d, ahe = D.last("CES0500000003")
    yg = D.last("UNRATE_20_24")[1]
    co = D.last("UNRATE_COLLEGE")[1]
    pce = D.last("PCEPI")[1]
    intro = ""
    if ur is not None:
        intro = f"Unemployment was {b(f'{ur:.1f}%')} in {mon(ur_d)}, {was(ur, D.last('UNRATE', 1)[1])}."
    if pay is not None:
        intro += (f" Employers {'added' if pay >= 0 else 'cut'} about {b(f'{abs(pay):,.0f},000')} jobs"
                  + (f", and the three-month average is {avg:,.0f},000." if avg is not None else "."))
        if avg is not None and avg < 75 and (cl or 999) < 250:
            intro += " Hiring is slow, but layoffs are still low."
        elif avg is not None and avg >= 150:
            intro += " That's a solid pace."
    rows = []
    if ur is not None:
        rows.append((f"Unemployment rate ({mon_short(ur_d)})", f"{ur:.1f}%", was(ur, D.last("UNRATE", 1)[1])))
    if pay is not None:
        rows.append((f"Payroll jobs added ({mon_short(pay_d)})", f"{pay:+,.0f}K", f"3-month avg {avg:+,.0f}K" if avg is not None else ""))
    if cl is not None:
        rows.append((f"Initial jobless claims ({mon_short(cl_d)} avg)", f"{cl:,.0f}K", was(cl, D.last("ICSA", 1)[1], "K", 0)))
    if op is not None:
        rows.append((f"Job openings per unemployed ({mon_short(op_d)})", f"{op:.2f}", was(op, D.last("JTSJOL", 1)[1], "", 2)))
    if q is not None:
        rows.append((f"Quits rate ({mon_short(q_d)})", f"{q:.1f}%", was(q, D.last(qk, 1)[1])))
    if ahe is not None:
        rows.append((f"Average hourly earnings ({mon_short(ahe_d)}, y/y)", f"{ahe:.1f}%", was(ahe, D.last("CES0500000003", 1)[1])))
    bullets = []
    if ahe is not None and pce is not None:
        real = ahe - pce
        bullets.append(f"{b('Paychecks vs. prices.')} Wages are up {ahe:.1f}% and prices {pce:.1f}%, so the typical "
                       f"paycheck is {'losing' if real < 0 else 'gaining'} about {abs(real):.1f} points a year in buying power.")
    if yg is not None and co is not None and ur is not None:
        bullets.append(f"{b('AI and new grads.')} Unemployment is {yg:.1f}% for 20-to-24-year-olds and {co:.1f}% for "
                       f"college graduates, against {ur:.1f}% overall. Entry-level office jobs are where economists are "
                       "watching for AI's first effects.")
    out = dict(title="Jobs Pulse", intro=intro, rows=rows, bullets=bullets,
               headline=(f"unemployment {ur:.1f}%, payrolls {pay:+,.0f}K" if ur is not None and pay is not None else "the job market"))
    if pay is not None:
        out["number"] = (f"{pay:+,.0f}K", f"jobs added in {mon(pay_d)}")
    return out


def theme_growth(D, day):
    g_d, g = D.last("A191RL1Q225SBEA")
    intro = ""
    if g is not None:
        intro = f"The economy grew at a {b(f'{g:.1f}%')} annual rate in {quarter(g_d)} {g_d[:4]}."
    if D.nowcast.get("value") is not None:
        intro += f" Our model puts this quarter at about {D.nowcast['value']:.1f}%."
    return dict(title="GDP", intro=intro, rows=[], bullets=[])


def theme_companies(D, day):
    br = D.earnings.get("briefing") or {}
    seg = br.get("segments") or {}
    cats = {c["key"]: c["short"] for c in D.earnings.get("categories", [])}
    intro = f"{b(html.escape(br['headline']))}. {html.escape(br.get('summary', ''))}" if br.get("headline") else ""
    if br.get("as_of"):
        a = dt.date.fromisoformat(br["as_of"])
        intro += f' <span style="color:{MUTED}">(Company reports through {a:%B} {a.day}.)</span>'
    bullets = [f"{b(html.escape(cats.get(k, k)))}: {html.escape(v)}" for k, v in list(seg.items())[:6]]
    names = {r["ticker"]: r["name"] for r in D.earnings.get("retailers", [])}
    soon = sorted((v["date"], t, v) for t, v in (D.earnings.get("calendar") or {}).items()
                  if day <= dt.date.fromisoformat(v["date"]) < day + dt.timedelta(days=14))
    out = dict(title="Company Clues", intro=intro, bullets=bullets,
               headline=(br.get("headline", "").split(":")[0].lower() or "what companies are saying"))
    if soon:
        d, t, v = soon[0]
        out["watch"] = (f"{b(html.escape(names.get(t, t)))} reports {html.escape(v.get('label', ''))} results on "
                        f"{day_name(d)}{'' if v.get('confirmed') else ' (expected)'}.")
    rs_d, rs = D.last("RSAFS")
    if rs is not None:
        out["number"] = (f"{rs:.1f}%", f"retail sales growth from a year earlier in {mon(rs_d)}")
    return out


CHART_CANDIDATES = ["PCEPI", "PCEPILFE", "CPIAUCSL", "UNRATE", "PAYEMS", "ICSA", "RSAFS", "PCEC96", "PSAVERT",
                    "GASREGCOVM", "MCOILBRENTEU", "MORTGAGE30US", "DGS10", "T10Y2Y", "INDPRO", "CES0500000003"]


def theme_chart(D, day):
    best = None
    for key in CHART_CANDIDATES:
        obs = D.lines.get(key) or []
        if len(obs) < 40:
            continue
        vals = [v for _, v in obs[-121:]]
        moves = [vals[i] - vals[i - 3] for i in range(3, len(vals))]
        z = abs(moves[-1]) / (statistics.pstdev(moves) or 1)
        if best is None or z > best[0]:
            best = (z, key, obs[-12:])
    if not best:
        return dict(title="Chart of the Week", intro="", bullets=[])
    _, key, obs = best
    card = D.cards.get(key, {})
    title, unit, nd = card.get("title", key), card.get("unit", ""), card.get("decimals", 1)
    last = obs[-1]
    rising = last[1] > obs[-4][1]
    intro = (f"This week's chart: {b(html.escape(title))}. It moved more over the last three readings than it "
             f"usually does, {'rising' if rising else 'falling'} to {b(f'{last[1]:,.{nd}f}')} ({html.escape(unit)}) in "
             f"{mon(last[0])}. {html.escape(card.get('blurb', ''))}")
    return dict(title="Chart of the Week", intro=intro, chart=bars(obs, nd, unit), bullets=[], headline=title,
                number=(f"{last[1]:,.{nd}f}", f"{title} in {mon(last[0])} ({unit})"))


def bars(obs, nd, unit):
    vals = [v for _, v in obs]
    lo, hi = min(0, min(vals)), max(0, max(vals))
    if min(vals) > 0 or max(vals) < 0:
        # all one sign: start the bars just short of the smallest reading so the changes show
        rng = (max(vals) - min(vals)) or abs(max(vals)) or 1
        lo, hi = (min(vals) - rng * 0.6, max(vals)) if min(vals) > 0 else (min(vals), max(vals) + rng * 0.6)
    span = (hi - lo) or 1
    blank = 'style="font-size:0;line-height:0;"'
    rows = []
    for d, v in obs:
        base = min(max(0, lo), hi)
        left = round((min(v, base) - lo) / span * 100)
        width = max(1, round(abs(v - base) / span * 100))
        right = 100 - left - width
        cells = (f'<td width="{left}%" {blank}>&nbsp;</td>' if left > 0 else "") + \
            f'<td width="{width}%" style="background:{BAR if v >= 0 else RED};height:14px;font-size:0;line-height:0;">&nbsp;</td>' + \
            (f'<td width="{right}%" {blank}>&nbsp;</td>' if right > 0 else "")
        rows.append(f'<tr><td width="56" style="font:12px Helvetica,Arial,sans-serif;color:{MUTED};padding:3px 8px 3px 0;white-space:nowrap;">'
                    f'{dt.date.fromisoformat(d):%b %y}</td><td style="padding:3px 0;"><table role="presentation" width="100%" '
                    f'cellpadding="0" cellspacing="0"><tr>{cells}</tr></table></td>'
                    f'<td width="64" align="right" style="font:12px Helvetica,Arial,sans-serif;padding:3px 0 3px 8px;">{v:,.{nd}f}</td></tr>')
    return (f'<table role="presentation" width="100%" cellpadding="0" cellspacing="0" style="margin-top:12px;">{"".join(rows)}</table>'
            f'<div style="font:11px Helvetica,Arial,sans-serif;color:{MUTED};margin-top:4px;">{html.escape(unit)} · last 12 readings · '
            f'{"bars start at " + format(lo, f",.{nd}f") + " · " if lo > 0 or hi < 0 else ""}FRED</div>')


def theme_question(D, day, which=None):
    which = which if which in QUESTIONS else QUESTIONS[day.isocalendar()[1] % len(QUESTIONS)]
    if which in ("inflation", "consumer"):
        t = (theme_price if which == "inflation" else theme_consumer)(D, day)
        t.update(title="The Big Question", question=QUESTION_TITLES[which])
        return t
    rows, bullets, intro, number = [], [], "", None
    if which == "recession":
        ur = D.lines.get("UNRATE") or []
        low = min(v for _, v in ur[-12:]) if ur else None
        cur = ur[-1][1] if ur else None
        curve, cl, nc = D.last("T10Y2Y")[1], D.last("ICSA")[1], D.nowcast.get("value")
        rise = (cur - low) if cur is not None and low is not None else None
        signs = sum([rise is not None and rise >= 0.5, curve is not None and curve < 0,
                     cl is not None and cl > 260, nc is not None and nc < 0.5])
        intro = (f"Short answer: {'not yet' if signs <= 1 else 'the risk is rising'}. Of four classic warning signs, "
                 f"{b(signs)} {'is' if signs == 1 else 'are'} flashing right now.")
        if rise is not None:
            bullets.append(f"{b('Unemployment trend.')} {cur:.1f}% now vs. a 12-month low of {low:.1f}%. A rise of half a "
                           f"point or more has come with every recession since 1970. {'Flashing.' if rise >= 0.5 else 'Not flashing.'}")
        if curve is not None:
            bullets.append(f"{b('Yield curve.')} The 10-year minus 2-year spread is {curve:.2f} points. "
                           f"{'Inverted, a classic warning.' if curve < 0 else 'Positive, so not flashing.'}")
        if cl is not None:
            bullets.append(f"{b('Layoffs.')} Jobless claims average {cl:,.0f}K a week. {'High enough to worry.' if cl > 260 else 'Still low.'}")
        if nc is not None:
            bullets.append(f"{b('Growth.')} Our GDP model puts this quarter at {nc:.1f}%. {'Close to stalling.' if nc < 0.5 else 'Still growing.'}")
        number = (f"{signs} of 4", "recession warning signs flashing")
    elif which == "housing":
        m_d, m = D.last("MORTGAGE30US")
        hp_d, hp = D.last("HOME_PRICES")
        st_d, st = D.last("HOUSING_STARTS")
        mp_d, mp = D.last("MEDIAN_HOME_PRICE")
        ahe = D.last("CES0500000003")[1]
        intro = "For many first-time buyers, it's still a stretch. Here's why."
        if m is not None:
            rows.append((f"30-year mortgage rate ({mon_short(m_d)})", f"{m:.2f}%", was(m, D.last("MORTGAGE30US", 12)[1], "%", 2) + " a year ago"))
            number = (f"{m:.2f}%", "the average 30-year mortgage rate")
        if m is not None and mp is not None:
            r = m / 100 / 12
            pay = mp * 0.9 * r / (1 - (1 + r) ** -360)
            bullets.append(f"{b('The monthly payment.')} At {m:.2f}%, a median-priced home (${mp:,.0f}) with 10% down "
                           f"costs about {b(f'${pay:,.0f}')} a month before taxes and insurance.")
            rows.append((f"Median price of homes sold ({quarter(mp_d)} {mp_d[:4]})", f"${mp:,.0f}", ""))
        if hp is not None:
            rows.append((f"Home prices, Case-Shiller ({mon_short(hp_d)}, y/y)", f"{hp:.1f}%", was(hp, D.last("HOME_PRICES", 1)[1])))
            if ahe is not None:
                bullets.append(f"{b('Prices vs. pay.')} Home prices are up {hp:.1f}% from a year earlier and wages {ahe:.1f}%. "
                               + ("Pay is finally catching up." if ahe > hp else "Prices are still outpacing pay."))
        if st is not None:
            rows.append((f"Housing starts ({mon_short(st_d)}, annual rate)", f"{st:,.0f}K", was(st, D.last("HOUSING_STARTS", 1)[1], "K", 0)))
            bullets.append(f"{b('Supply.')} Builders started homes at a {st / 1000:.2f} million annual pace. "
                           "More building is the slow fix for affordability.")
    return dict(title="The Big Question", question=QUESTION_TITLES[which], intro=intro, rows=rows,
                bullets=bullets, number=number)


BUILDERS = {"week": theme_week, "consumer": theme_consumer, "price": theme_price, "jobs": theme_jobs,
            "companies": theme_companies, "chart": theme_chart, "question": theme_question, "growth": theme_growth}


# ---------------------------------------------------------------- issue

def build(day, override=None):
    D = Data()
    override = override or {}
    theme = override.get("theme") or THEMES[day.weekday()]
    question = None
    if theme.startswith("question:"):
        theme, question = "question", theme.split(":", 1)[1]
    if theme not in BUILDERS:
        sys.exit(f"Unknown theme {theme!r} in the override")
    just = next((label for d, label in D.calendar
                 if label in BIG_RELEASES and dt.date.fromisoformat(d) == day - dt.timedelta(days=1)), None)
    sec = theme_question(D, day, question) if theme == "question" else BUILDERS[theme](D, day)

    sections = []
    if just and BIG_RELEASES[just] != theme:
        js = BUILDERS[BIG_RELEASES[just]](D, day)
        sections.append(("Just out: " + just, js.get("intro", ""), js.get("rows", [])[:4], [], ""))
    sections.append((sec.get("question") or sec["title"], sec.get("intro", ""), sec.get("rows", []),
                     sec.get("bullets", []), sec.get("chart", "")))

    watch = sec.get("watch")
    if not watch:
        nxt = D.upcoming(day + dt.timedelta(days=1), 10)
        pick = next((x for x in nxt if x[1] in BIG_RELEASES), nxt[0] if nxt else None)
        if pick:
            watch = f"{b(html.escape(pick[1]))} on {day_name(pick[0])}: {html.escape(WHY.get(pick[1], ''))}."
    if not watch and sec.get("bullets"):
        watch = sec["bullets"][-1]

    name = THEME_NAMES.get(theme, sec["title"])
    if override.get("subject"):
        subject = override["subject"]
    elif sec.get("question"):
        subject = f"{name}: {sec['question']}"
    elif sec.get("headline"):
        subject = f"{name}: {sec['headline']}"
    else:
        subject = f"{name}, {day:%b} {day.day}"
    if just and not override.get("subject"):
        subject = f"Just out, {just} · {subject}"
    body = render(day, name, override.get("note"), sec.get("number"), sections, watch, D.reads(), D.sep,
                  override.get("feature"))
    summary = dict(date=day.isoformat(), theme=name, question=sec.get("question"), just_out=just,
                   subject=subject, number=sec.get("number"), watch=watch, bullets=sec.get("bullets", []))
    return subject, body, summary


def render(day, theme_name, note, number, sections, watch, reads, sep, feature=None):
    e = html.escape
    url = lambda u: e(u, quote=True) if str(u).startswith("https://") else SITE_URL

    def kicker(text):
        return (f'<div style="font:bold 12px Helvetica,Arial,sans-serif;letter-spacing:2px;'
                f'text-transform:uppercase;color:{RED};">{e(text)}</div>')

    def table(rows):
        return ('<table role="presentation" width="100%" cellpadding="0" cellspacing="0" '
                'style="margin-top:10px;font:14px Helvetica,Arial,sans-serif;border-collapse:collapse;">' + "".join(
                    f'<tr><td style="padding:7px 0;border-bottom:1px solid {LINE};">{e(label)}</td>'
                    f'<td align="right" style="padding:7px 0 7px 8px;border-bottom:1px solid {LINE};white-space:nowrap;">'
                    f'<b>{e(value)}</b>{f" <span style=color:{MUTED}>{e(n)}</span>" if n else ""}</td></tr>'
                    for label, value, n in rows) + "</table>")

    parts = [
        '<!-- buttondown-editor-mode: fancy -->',
        f'<div style="max-width:600px;margin:0 auto;font-family:Georgia,\'Times New Roman\',serif;color:{INK};">',
        f'<div style="text-align:center;padding:8px 0 12px;border-bottom:3px double {INK};">'
        f'<div style="font:12px Helvetica,Arial,sans-serif;letter-spacing:2px;text-transform:uppercase;color:{MUTED};">'
        f'{day:%A}, {day:%B} {day.day}, {day.year} · {e(theme_name)}</div>'
        f'<div style="font-size:32px;font-weight:bold;margin:4px 0 2px;">Macro Moonshot</div>'
        f'<div style="font-size:14px;font-style:italic;color:{MUTED};">Daily Insights: the U.S. economy in five minutes</div></div>',
    ]
    if note:
        parts.append(f'<p style="font-size:16px;line-height:1.55;margin:18px 0 0;font-style:italic;">{e(note)}</p>')
    if number:
        cap = number[1][:1].upper() + number[1][1:]
        parts.append(f'<div style="margin:20px 0 4px;padding:14px 16px;background:#f6f3ec;border-left:4px solid {RED};">'
                     f'<div style="font:bold 11px Helvetica,Arial,sans-serif;letter-spacing:2px;text-transform:uppercase;color:{MUTED};">One number to know today</div>'
                     f'<div style="font-size:30px;font-weight:bold;margin:4px 0 2px;">{e(number[0])}</div>'
                     f'<div style="font-size:15px;">{e(cap)}</div></div>')
    for head, intro, rows, bullets, chart in sections:
        if not (intro or rows or bullets or chart):
            continue
        p = [f'<div style="padding:18px 0 4px;">{kicker(head)}']
        if intro:
            p.append(f'<p style="font-size:17px;line-height:1.55;margin:8px 0 0;">{intro}</p>')
        if chart:
            p.append(chart)
        if rows:
            p.append(table(rows))
        if bullets:
            p.append('<ul style="font-size:16px;line-height:1.5;padding-left:20px;margin:12px 0 0;">'
                     + "".join(f'<li style="margin-bottom:6px;">{x}</li>' for x in bullets) + "</ul>")
        parts.append("".join(p) + "</div>")
    if feature:
        f = feature
        p = [f'<div style="padding:18px 0 4px;">{kicker(f.get("kicker") or "The bigger story")}']
        if f.get("title"):
            p.append(f'<div style="font-size:22px;font-weight:bold;line-height:1.25;margin:6px 0 0;">{e(f["title"])}</div>')
        for para in f.get("paragraphs", []):
            p.append(f'<p style="font-size:16px;line-height:1.55;margin:10px 0 0;">{e(para)}</p>')
        if f.get("bullets"):
            p.append('<ul style="font-size:16px;line-height:1.5;padding-left:20px;margin:10px 0 0;">'
                     + "".join(f'<li style="margin-bottom:6px;">{e(x)}</li>' for x in f["bullets"]) + "</ul>")
        if f.get("link"):
            p.append(f'<p style="font-size:16px;margin:12px 0 0;"><a href="{url(f["link"])}" style="color:{RED};font-weight:bold;">'
                     f'{e(f.get("link_text") or "Read the full story")} →</a></p>')
        if f.get("sources"):
            p.append(f'<p style="font:12px Helvetica,Arial,sans-serif;color:{MUTED};line-height:1.6;margin:10px 0 0;">Sources: '
                     + " · ".join(f'<a href="{url(x["url"])}" style="color:{MUTED};">{e(x["title"])}</a>' for x in f["sources"])
                     + "</p>")
        parts.append("".join(p) + "</div>")
    if watch:
        parts.append(f'<div style="padding:18px 0 4px;">{kicker("One thing to watch")}'
                     f'<p style="font-size:16px;line-height:1.55;margin:8px 0 0;">{watch}</p></div>')
    if reads:
        parts.append(f'<div style="padding:18px 0 4px;">{kicker("Worth reading")}'
                     '<ul style="font-size:15px;line-height:1.5;padding-left:20px;margin:8px 0 0;">' + "".join(
                         f'<li style="margin-bottom:6px;"><a href="{e(r["link"], quote=True)}" style="color:{INK};">{e(r["title"])}</a>'
                         f' <span style="color:{MUTED};">· {e(r["source"])}</span></li>' for r in reads) + "</ul></div>")
    parts.append(
        f'<div style="text-align:center;padding:20px 0;"><a href="{SITE_URL}" style="display:inline-block;background:{INK};'
        f'color:#fffdf9;text-decoration:none;font:14px Helvetica,Arial,sans-serif;padding:10px 20px;">'
        f'See all the charts on macromoonshot.com</a></div>'
        f'<p style="font:12px Helvetica,Arial,sans-serif;color:{MUTED};text-align:center;line-height:1.5;">'
        f'Data from FRED (St. Louis Fed), BEA and BLS. Fed projections are the {e(sep.get("label", "latest"))} FOMC median. '
        f'Written automatically from the numbers on macromoonshot.com. Not investment advice.</p></div>')
    return "\n".join(parts)


# ---------------------------------------------------------------- Buttondown

def already_queued(headers, day):
    """True if Buttondown already has a scheduled, sending or sent email for `day`.
    Buttondown doesn't reject a repeated slug, so the slug alone can't stop a second
    run from scheduling a second copy (it happened on Dec 29)."""
    qs = (f"?publish_date__start={day.isoformat()}&publish_date__end={day.isoformat()}"
          "&status=scheduled&status=about_to_send&status=in_flight&status=sent&status=partially_sent"
          "&ordering=-publish_date")
    live = {"scheduled", "about_to_send", "in_flight", "sent", "partially_sent"}
    req = urllib.request.Request(API + qs, headers=headers, method="GET")
    with urllib.request.urlopen(req, timeout=30) as resp:
        out = json.load(resp)
    found = []
    for e in out.get("results", []):   # check again here in case a filter is ignored
        try:
            when = dt.datetime.fromisoformat(str(e.get("publish_date")).replace("Z", "+00:00")).astimezone(ET).date()
        except ValueError:
            continue
        if e.get("status") in live and when == day:
            found.append(e)
    for e in found:
        print(f"Buttondown: found {e.get('status')} {e.get('id')} '{e.get('subject')}' for {e.get('publish_date')}")
    return bool(found)


def send_to_buttondown(subject, body, slug, mode, now, day):
    headers = {"Authorization": f"Token {os.environ['BUTTONDOWN_API_KEY']}", "Content-Type": "application/json"}
    if mode != "send":   # drafts and tests must never take the slug the real send needs
        slug = f"preview-{day.isoformat()}-{now:%H%M%S}"
        if mode == "test":
            subject = f"[Test] {subject}"
    payload = {"subject": subject, "body": body, "slug": slug, "status": "draft"}
    if mode == "send" and already_queued(headers, day):
        print(f"Buttondown: an issue for {day} is already scheduled or sent, nothing to do")
        return
    if mode == "send":
        headers["X-Buttondown-Live-Dangerously"] = "true"
        send_at = dt.datetime.combine(day, SEND_AT, tzinfo=ET)
        if now < send_at - dt.timedelta(minutes=2):
            payload.update(status="scheduled", publish_date=send_at.isoformat())
        else:
            payload["status"] = "about_to_send"
    req = urllib.request.Request(API, data=json.dumps(payload).encode(), headers=headers, method="POST")
    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
            out = json.load(resp)
        when = f" for {payload['publish_date']}" if "publish_date" in payload else ""
        print(f"Buttondown: created {payload['status']}{when} {out.get('id')} '{subject}'")
        if mode == "test":
            to = [a.strip() for a in os.environ.get("TEST_TO", "").split(",") if a.strip()]
            if not to:
                sys.exit("NEWSLETTER_MODE=test needs TEST_TO (one or more email addresses)")
            req = urllib.request.Request(f"{API}/{out['id']}/send-draft", data=json.dumps({"recipients": to}).encode(),
                                         headers=headers, method="POST")
            with urllib.request.urlopen(req, timeout=30):
                pass
            print(f"Buttondown: sent the test to {', '.join(to)} only")
    except urllib.error.HTTPError as err:
        detail = err.read().decode(errors="replace")[:500]
        if err.code in (400, 409) and any(k in detail.lower() for k in ("slug", "duplicate", "already")):
            print(f"Buttondown: the issue for {day} ({slug}) already exists, nothing to do")
            return
        sys.exit(f"Buttondown refused the issue (HTTP {err.code}): {detail}")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--date", help="issue date, YYYY-MM-DD (default: today, Eastern time)")
    ap.add_argument("--next", action="store_true",
                    help="build the issue for the next 7:00 AM ET send (today before 7, else tomorrow)")
    ap.add_argument("--out", type=Path, default=OUT)
    ap.add_argument("--no-send", action="store_true", help="never contact Buttondown")
    ap.add_argument("--summary", action="store_true", help="print the issue's plan as JSON")
    args = ap.parse_args()

    now = dt.datetime.now(ET)
    if args.date:
        day = dt.date.fromisoformat(args.date)
    elif args.next:
        # GitHub's scheduled runs can start hours late, so the issue is handed to Buttondown
        # the evening before and Buttondown's own scheduler sends it at 7:00 AM ET.
        day = now.date() if now.time() < SEND_AT else now.date() + dt.timedelta(days=1)
        if SEND_AT <= now.time() < OPEN_AT and os.environ.get("GITHUB_EVENT_NAME") == "schedule":
            # between 7 AM and 7 PM ET: too late for today, too early for tomorrow (the
            # evening check-in's changes aren't in yet). A late scheduled run does nothing.
            print(f"Outside the {OPEN_AT:%H:%M}-{SEND_AT:%H:%M} ET window for the next issue; nothing to do")
            return
    else:
        day = now.date()
    ov_path = OVERRIDES / f"{day.isoformat()}.json"
    override = json.loads(ov_path.read_text()) if ov_path.exists() else {}
    if override:
        print(f"Using the editor's override {ov_path.name}: {override}")
    subject, body, summary = build(day, override)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(f"<!doctype html><meta charset=utf-8><meta name=viewport content='width=device-width,initial-scale=1'>"
                        f"<title>{html.escape(subject)}</title><body style='margin:0;padding:24px 12px;background:#f6f3ec;'>"
                        f"<div style='max-width:640px;margin:0 auto;background:#fffdf9;padding:24px 20px;border:1px solid {LINE};'>"
                        f"{body}</div></body>\n")
    print(f"Wrote {args.out}: {subject}")
    if args.summary:
        print(json.dumps(summary, indent=1))

    if override.get("skip"):
        print("Buttondown: skipped (the editor's override says to skip this day)")
        return
    mode = os.environ.get("NEWSLETTER_MODE", "draft").strip().lower() or "draft"
    if mode not in ("draft", "send", "test", "off"):
        sys.exit(f"NEWSLETTER_MODE must be draft, send, test or off, not {mode!r}")
    if args.no_send or mode == "off" or not os.environ.get("BUTTONDOWN_API_KEY"):
        print("Buttondown: skipped")
        return
    send_to_buttondown(subject, body, f"daily-{day.isoformat()}", mode, now, day)


if __name__ == "__main__":
    main()
