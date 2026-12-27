"""Write the Daily Insights email from the site's data and hand it to Buttondown.

Usage:
    python scripts/build_newsletter.py                 # writes newsletter/latest.html only
    BUTTONDOWN_API_KEY=... python scripts/build_newsletter.py

Reads data/series.js, data/news.js and data/fomc_sep.js (the files the site already
refreshes every weekday), writes the issue to newsletter/latest.html so it can be
previewed on the site, and, when BUTTONDOWN_API_KEY is set, creates the issue in
Buttondown.

NEWSLETTER_MODE decides what Buttondown does with it:
    draft (default)  saved as a draft; you review it in Buttondown and press Send
    send             sent to every subscriber at SEND_AT (7:00 AM Eastern) by Buttondown's
                     scheduler, or right away if the run starts after that time
    off              nothing goes to Buttondown

Each issue gets the slug daily-YYYY-MM-DD, so a second run on the same day does not
create a second issue. Standard library only.
"""

import datetime as dt
import html
import json
import os
import sys
import urllib.error
import urllib.request
from pathlib import Path
from zoneinfo import ZoneInfo

ET = ZoneInfo("America/New_York")
SEND_AT = dt.time(7, 0)   # Eastern time, winter and summer alike
SITE = Path(__file__).resolve().parent.parent
OUT = SITE / "newsletter" / "latest.html"
SITE_URL = "https://macromoonshot.com/"
API = "https://api.buttondown.com/v1/emails"
TOPICS = {"Inflation", "Jobs", "Fed & rates", "Growth", "Consumer", "Energy", "Housing", "Trade & tariffs"}

INK, MUTED, RED, LINE = "#16161a", "#6e6a61", "#c94f22", "#e3ded2"


def load_js(name):
    text = (SITE / "data" / name).read_text()
    return json.loads(text[text.index("{"):text.rindex("}") + 1])


def months_ago(iso, n):
    d = dt.date.fromisoformat(iso)
    y, m = divmod(d.month - 1 - n, 12)
    return dt.date(d.year + y, m + 1, 1).isoformat()


class Data:
    """Latest readings from series.js, looked up by FRED id."""

    def __init__(self, macro):
        self.macro = macro
        self.lines = {}
        for card in macro["series"]:
            for line in card["lines"]:
                obs = [(d, v) for d, v in line["obs"] if v is not None]
                self.lines.setdefault(line["id"], obs)
                self.lines.setdefault(f'{card["title"]}|{line["label"]}', obs)

    def last(self, key, back=0):
        obs = self.lines.get(key) or []
        return obs[-1 - back] if len(obs) > back else (None, None)

    def at(self, key, date):
        return dict(self.lines.get(key) or []).get(date)


def month_name(iso):
    return dt.date.fromisoformat(iso).strftime("%B") if iso else ""


def short_month(iso):
    return dt.date.fromisoformat(iso).strftime("%b") if iso else ""


def direction(new, old, unit="", up="up from", down="down from", same="unchanged at", nd=1):
    if new is None or old is None:
        return ""
    a, b = round(new, nd), round(old, nd)
    if a > b:
        return f"{up} {b:.{nd}f}{unit}"
    if a < b:
        return f"{down} {b:.{nd}f}{unit}"
    return f"{same} {b:.{nd}f}{unit}"


def build(today):
    macro, news, sep = load_js("series.js"), load_js("news.js"), load_js("fomc_sep.js")
    d = Data(macro)

    pce_d, pce = d.last("PCEPI")
    _, pce_prev = d.last("PCEPI", 1)
    core_d, core = d.last("PCEPILFE")
    _, core_prev = d.last("PCEPILFE", 1)
    ur_d, ur = d.last("UNRATE")
    _, ur_prev = d.last("UNRATE", 1)
    pay_d, pay = d.last("PAYEMS")
    pay3 = [d.last("PAYEMS", i)[1] for i in range(3)]
    pay_avg = sum(pay3) / 3 if None not in pay3 else None
    claims_d, claims = d.last("ICSA")
    gas_d, gas = d.last("GASREGCOVM")
    _, gas_prev = d.last("GASREGCOVM", 1)
    brent_d, brent = d.last("MCOILBRENTEU")
    brent_3m = d.at("MCOILBRENTEU", months_ago(brent_d, 3)) if brent_d else None
    mort_d, mort = d.last("MORTGAGE30US")
    curve_d, curve = d.last("T10Y2Y")
    curve_3m = d.at("T10Y2Y", months_ago(curve_d, 2)) if curve_d else None
    spend_d, spend = d.last("PCEC96")
    save_d, save = d.last("PSAVERT")
    now = (macro.get("model") or {}).get("nowcast") or {}

    # SEP: first year whose headline PCE median is at or below 2.0
    years, path = sep.get("years", []), sep.get("median", {}).get("pce", [])
    target_year = next((y for y, v in zip(years, path) if v <= 2.0), None)

    # ---- the big picture
    big = []
    if pce is not None:
        s = (f"Headline PCE prices, the Fed's target measure, were up <b>{pce:.1f}%</b> from a year "
             f"earlier in {month_name(pce_d)}")
        if core is not None:
            s += f", and core PCE was <b>{core:.1f}%</b>"
        s += "."
        gap = pce - 2.0
        if gap > 0.5:
            s += " That's well above the Fed's 2% goal"
            s += (f", and the Fed's {sep.get('label', 'latest')} projections don't see headline PCE back at "
                  f"2% until <b>{target_year}</b>." if target_year else ".")
        elif gap > 0:
            s += " That's close to, but still above, the Fed's 2% goal."
        else:
            s += " That's at or below the Fed's 2% goal."
        big.append(s)
    if ur is not None:
        s = f"Unemployment was <b>{ur:.1f}%</b> in {month_name(ur_d)}"
        if ur_prev is not None and round(ur, 1) != round(ur_prev, 1):
            s += f", {'down' if ur < ur_prev else 'up'} from {ur_prev:.1f}%"
        if pay is not None:
            s += (f", and employers {'added' if pay >= 0 else 'cut'} about "
                  f"<b>{abs(pay):,.0f},000</b> jobs")
            if pay_avg is not None:
                s += f" (a three-month average of {pay_avg:,.0f},000)"
        s += "."
        big.append(s)

    # ---- by the numbers
    rows = []

    def row(label, value, note=""):
        rows.append((label, value, note))

    if pce is not None:
        row(f"Headline PCE inflation ({short_month(pce_d)}, y/y)", f"{pce:.1f}%", direction(pce, pce_prev, "%"))
    if core is not None:
        row(f"Core PCE inflation ({short_month(core_d)}, y/y)", f"{core:.1f}%", direction(core, core_prev, "%"))
    if ur is not None:
        row(f"Unemployment rate ({short_month(ur_d)})", f"{ur:.1f}%", direction(ur, ur_prev, "%"))
    if pay is not None:
        row(f"Payroll jobs added ({short_month(pay_d)})", f"{pay:+,.0f}K",
            f"3-month avg {pay_avg:+,.0f}K" if pay_avg is not None else "")
    if claims is not None:
        row(f"Initial jobless claims ({short_month(claims_d)} avg)", f"{claims:,.0f}K")
    if now.get("value") is not None:
        q = dt.date.fromisoformat(now["quarter"])
        row(f"GDP nowcast, Q{(q.month - 1) // 3 + 1} (annualized)", f"{now['value']:.1f}%",
            f"range {now['low']:.1f} to {now['high']:.1f}%" if now.get("low") is not None else "")
    if mort is not None:
        row("30-year mortgage rate", f"{mort:.2f}%")
    if gas is not None:
        row(f"Gasoline, regular ({short_month(gas_d)} avg)", f"${gas:.2f}",
            direction(gas, gas_prev, "", nd=2).replace("from ", "from $"))

    # ---- what to watch
    watch = []
    if brent is not None and brent_3m:
        chg = (brent / brent_3m - 1) * 100
        if abs(chg) >= 10:
            watch.append(
                f"<b>{'Cheaper' if chg < 0 else 'Pricier'} oil.</b> Brent crude averaged ${brent:.0f} a barrel in "
                f"{month_name(brent_d)}, {'down' if chg < 0 else 'up'} {abs(chg):.0f}% from three months earlier. "
                + ("If that holds, it should pull headline inflation down in the months ahead."
                   if chg < 0 else "That tends to push headline inflation up within a few months."))
    if spend is not None and save is not None:
        watch.append(
            f"<b>Consumers.</b> Inflation-adjusted spending was up {spend:.1f}% from a year earlier in "
            f"{month_name(spend_d)}, while the saving rate is {save:.1f}%. "
            + ("Excess savings are long gone and this year's tax boost is fading, so spending leans on income growth."
               if save < 5 else "That leaves households some cushion."))
    if curve is not None and curve_3m is not None and abs(curve - curve_3m) >= 0.1:
        watch.append(
            f"<b>The yield curve.</b> The 10-year minus 2-year spread was {curve:.2f} points in "
            f"{month_name(curve_d)}, {'narrower' if curve < curve_3m else 'wider'} than {curve_3m:.2f} two months earlier.")
    elif curve is not None and curve < 0:
        watch.append(f"<b>The yield curve.</b> The 10-year yield is below the 2-year ({curve:.2f} points), "
                     "a pattern that has often come before recessions.")

    # ---- worth reading: newest items on core topics, at most one per outlet
    seen, reads = set(), []
    for item in sorted(news.get("items", []), key=lambda i: i.get("published", ""), reverse=True):
        if item.get("source") in seen or not TOPICS.intersection(item.get("topics", [])):
            continue
        if not item.get("link", "").startswith("https://"):
            continue
        seen.add(item["source"])
        reads.append(item)
        if len(reads) == 4:
            break

    subject_bits = []
    if pce is not None:
        subject_bits.append(f"inflation {pce:.1f}%")
    if ur is not None:
        subject_bits.append(f"unemployment {ur:.1f}%")
    subject = f"Daily Insights, {today:%b} {today.day}" + (f": {', '.join(subject_bits)}" if subject_bits else "")

    return subject, render(today, big, rows, watch, reads, sep)


def render(today, big, rows, watch, reads, sep):
    e = html.escape

    def kicker(text):
        return (f'<div style="font:bold 12px Helvetica,Arial,sans-serif;letter-spacing:2px;'
                f'text-transform:uppercase;color:{RED};">{text}</div>')

    table = "".join(
        f'<tr><td style="padding:7px 0;border-bottom:1px solid {LINE};">{e(label)}</td>'
        f'<td align="right" style="padding:7px 0;border-bottom:1px solid {LINE};white-space:nowrap;">'
        f'<b>{e(value)}</b>{" <span style=color:" + MUTED + ">" + e(note) + "</span>" if note else ""}</td></tr>'
        for label, value, note in rows)
    watch_html = "".join(f'<li style="margin-bottom:6px;">{w}</li>' for w in watch)
    reads_html = "".join(
        f'<li style="margin-bottom:6px;"><a href="{e(r["link"], quote=True)}" style="color:{INK};">{e(r["title"])}</a>'
        f' <span style="color:{MUTED};">· {e(r["source"])}</span></li>' for r in reads)

    parts = [
        '<!-- buttondown-editor-mode: fancy -->',
        f'<div style="max-width:600px;margin:0 auto;font-family:Georgia,\'Times New Roman\',serif;color:{INK};">',
        f'<div style="text-align:center;padding:8px 0 12px;border-bottom:3px double {INK};">'
        f'<div style="font:12px Helvetica,Arial,sans-serif;letter-spacing:2px;text-transform:uppercase;color:{MUTED};">'
        f'{today:%A}, {today:%B} {today.day}, {today.year}</div>'
        f'<div style="font-size:32px;font-weight:bold;margin:4px 0 2px;">Macro Moonshot</div>'
        f'<div style="font-size:14px;font-style:italic;color:{MUTED};">Daily Insights: the U.S. economy in five minutes</div></div>',
    ]
    if big:
        parts.append(f'<div style="padding:20px 0 4px;">{kicker("The big picture")}'
                     f'<p style="font-size:17px;line-height:1.55;margin:8px 0 0;">{" ".join(big)}</p></div>')
    if rows:
        parts.append(f'<div style="padding:16px 0 4px;">{kicker("By the numbers")}'
                     f'<table role="presentation" width="100%" cellpadding="0" cellspacing="0" '
                     f'style="margin-top:8px;font:14px Helvetica,Arial,sans-serif;border-collapse:collapse;">{table}</table></div>')
    if watch:
        parts.append(f'<div style="padding:16px 0 4px;">{kicker("What to watch")}'
                     f'<ul style="font-size:16px;line-height:1.5;padding-left:20px;margin:8px 0 0;">{watch_html}</ul></div>')
    if reads:
        parts.append(f'<div style="padding:16px 0 4px;">{kicker("Worth reading")}'
                     f'<ul style="font-size:15px;line-height:1.5;padding-left:20px;margin:8px 0 0;">{reads_html}</ul></div>')
    parts.append(
        f'<div style="text-align:center;padding:20px 0;"><a href="{SITE_URL}" style="display:inline-block;background:{INK};'
        f'color:#fffdf9;text-decoration:none;font:14px Helvetica,Arial,sans-serif;padding:10px 20px;">'
        f'See all the charts on macromoonshot.com</a></div>'
        f'<p style="font:12px Helvetica,Arial,sans-serif;color:{MUTED};text-align:center;line-height:1.5;">'
        f'Data from FRED (St. Louis Fed), BEA and BLS. Fed projections are the {e(sep.get("label", "latest"))} FOMC median. '
        f'Written automatically from the numbers on macromoonshot.com. Not investment advice.</p></div>')
    return "\n".join(parts)


def send_to_buttondown(subject, body, slug, mode, now):
    headers = {"Authorization": f"Token {os.environ['BUTTONDOWN_API_KEY']}", "Content-Type": "application/json"}
    payload = {"subject": subject, "body": body, "slug": slug, "status": "draft"}
    if mode == "send":
        headers["X-Buttondown-Live-Dangerously"] = "true"
        send_at = dt.datetime.combine(now.date(), SEND_AT, tzinfo=ET)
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
    except urllib.error.HTTPError as err:
        detail = err.read().decode(errors="replace")[:500]
        if err.code in (400, 409) and any(k in detail.lower() for k in ("slug", "duplicate", "already")):
            print(f"Buttondown: today's issue ({slug}) already exists, nothing to do")
            return
        sys.exit(f"Buttondown refused the issue (HTTP {err.code}): {detail}")


def main():
    now = dt.datetime.now(ET)
    today = now.date()
    subject, body = build(today)
    OUT.parent.mkdir(exist_ok=True)
    OUT.write_text(f"<!doctype html><meta charset=utf-8><meta name=viewport content='width=device-width,initial-scale=1'>"
                   f"<title>{html.escape(subject)}</title><body style='margin:0;padding:24px 12px;background:#f6f3ec;'>"
                   f"<div style='max-width:640px;margin:0 auto;background:#fffdf9;padding:24px 20px;border:1px solid {LINE};'>"
                   f"{body}</div></body>\n")
    print(f"Wrote {OUT.relative_to(SITE)}: {subject}")

    mode = os.environ.get("NEWSLETTER_MODE", "draft").strip().lower() or "draft"
    if mode not in ("draft", "send", "off"):
        sys.exit(f"NEWSLETTER_MODE must be draft, send or off, not {mode!r}")
    if mode == "off" or not os.environ.get("BUTTONDOWN_API_KEY"):
        print("Buttondown: skipped (" + ("NEWSLETTER_MODE=off" if mode == "off" else "no BUTTONDOWN_API_KEY") + ")")
        return
    send_to_buttondown(subject, body, f"daily-{today.isoformat()}", mode, now)


if __name__ == "__main__":
    main()
