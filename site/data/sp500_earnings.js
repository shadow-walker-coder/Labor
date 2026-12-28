// S&P 500 earnings estimates: a hand-entered snapshot of FactSet's free weekly
// "Earnings Insight" report (figures are FactSet's; credited and linked on the page).
// Update each week from the newest report: replace as_of, report_url and the numbers.
// Growth figures are calendar-year, year-over-year, in percent. "sep30" is the same
// estimate on Sept 30, 2026, to show which way analysts have been revising.
window.SP500_EARNINGS = {
  as_of: "2026-12-18",
  source: "FactSet Earnings Insight",
  report_url: "https://advantage.factset.com/hubfs/Website/Resources%20Section/Research%20Desk/Earnings%20Insight/EarningsInsight_121826.pdf",
  index: {
    eps_growth: { "2026": 34.3, "2027": 16.4 },
    eps_growth_sep30: { "2026": 32.8, "2027": 15.7 },
    rev_growth: { "2026": 13.7, "2027": 9.9 },
    net_margin: { "2026": 15.5, "2027": 16.4 },
    avg_eps_growth_10y: 8.6,
    avg_rev_growth_10y: 5.3,
    mag7_eps_growth: { "2026": 54.8, "2027": 14.0 },
    other493_eps_growth: { "2026": 27.7, "2027": 17.3 },
    q4_2026: { eps_growth: 29.1, rev_growth: 14.6 },
    quarters_2027: [
      { q: "Q1 2027", eps: 20.5, rev: 12.7 },
      { q: "Q2 2027", eps: 3.9, rev: 8.6 },
      { q: "Q3 2027", eps: 19.9, rev: 8.4 },
      { q: "Q4 2027", eps: 21.4, rev: 8.5 },
    ],
    fwd_pe: 16.9, fwd_pe_5y: 19.7, fwd_pe_10y: 19.1, fwd_pe_sep30: 19.0,
    trailing_pe: 22.6,
    price_since_sep30: -5.9, fwd_eps_since_sep30: 5.4,
    close: 7196.60, target: 9006.76, target_upside: 25.2,
    buy_pct: 60,
    notes: [
      "NVIDIA and Micron are expected to be the two biggest contributors to 2027 growth; without them the index's 2027 growth estimate falls to 9.5%.",
      "The Magnificent 7 are expected to grow 2027 earnings more slowly (14.0%) than the other 493 companies (17.3%), which would be the first time since 2022.",
      "The 16.4% net profit margin expected for 2027 would be the highest since FactSet began tracking it in 2008.",
    ],
  },
  // 11 GICS sectors. fwd_pe_10y is the sector's own 10-year average; upside is the
  // gap between analysts' bottom-up target price and the closing price; buy = % Buy ratings.
  sectors: [
    { key: "it",   name: "Information Technology", short: "Tech",          eps26: 58.9,  eps26_sep30: 54.5, eps27: 43.1,  eps27_sep30: 40.7,  rev26: 35.6, rev27: 30.9, fwd_pe: 15.8, fwd_pe_10y: 23.1, upside: 34.1, buy: 69 },
    { key: "hc",   name: "Health Care",            short: "Health care",   eps26: 1.8,   eps26_sep30: 2.1,  eps27: 23.0,  eps27_sep30: 22.1,  rev26: 6.7,  rev27: 4.2,  fwd_pe: 18.4, fwd_pe_10y: 16.7, upside: 16.7, buy: 61 },
    { key: "ind",  name: "Industrials",            short: "Industrials",   eps26: 12.4,  eps26_sep30: 11.6, eps27: 14.7,  eps27_sep30: 16.3,  rev26: 8.1,  rev27: 8.7,  fwd_pe: 21.4, fwd_pe_10y: 20.1, upside: 22.6, buy: 57 },
    { key: "mat",  name: "Materials",              short: "Materials",     eps26: 34.7,  eps26_sep30: 36.8, eps27: 12.6,  eps27_sep30: 11.7,  rev26: 9.7,  rev27: 7.0,  fwd_pe: 16.0, fwd_pe_10y: 17.8, upside: 23.2, buy: 61 },
    { key: "fin",  name: "Financials",             short: "Financials",    eps26: 15.3,  eps26_sep30: 13.8, eps27: 7.9,   eps27_sep30: 9.3,   rev26: 9.8,  rev27: 4.9,  fwd_pe: 14.0, fwd_pe_10y: 14.0, upside: 17.3, buy: 55 },
    { key: "util", name: "Utilities",              short: "Utilities",     eps26: 14.7,  eps26_sep30: 13.7, eps27: 7.3,   eps27_sep30: 9.0,   rev26: 8.3,  rev27: 4.8,  fwd_pe: 16.7, fwd_pe_10y: 18.0, upside: 16.1, buy: 52 },
    { key: "re",   name: "Real Estate",            short: "Real estate",   eps26: 10.7,  eps26_sep30: 10.2, eps27: 5.9,   eps27_sep30: 6.5,   rev26: 10.9, rev27: 9.1,  fwd_pe: 17.8, fwd_pe_10y: 18.6, upside: 13.2, buy: 55 },
    { key: "stap", name: "Consumer Staples",       short: "Staples",       eps26: 9.4,   eps26_sep30: 9.0,  eps27: 5.9,   eps27_sep30: 7.0,   rev26: 7.0,  rev27: 4.6,  fwd_pe: 22.6, fwd_pe_10y: 20.2, upside: 12.5, buy: 47 },
    { key: "disc", name: "Consumer Discretionary", short: "Discretionary", eps26: 34.7,  eps26_sep30: 34.8, eps27: -4.0,  eps27_sep30: -2.3,  rev26: 7.8,  rev27: 8.4,  fwd_pe: 24.2, fwd_pe_10y: 25.7, upside: 21.5, buy: 57 },
    { key: "comm", name: "Communication Services", short: "Comm. services",eps26: 51.2,  eps26_sep30: 58.4, eps27: -7.9,  eps27_sep30: -11.1, rev26: 16.6, rev27: 18.2, fwd_pe: 17.0, fwd_pe_10y: 17.7, upside: 29.0, buy: 72 },
    { key: "en",   name: "Energy",                 short: "Energy",        eps26: 111.6, eps26_sep30: 91.8, eps27: -12.4, eps27_sep30: -9.2,  rev26: 29.7, rev27: -6.3, fwd_pe: 11.6, fwd_pe_10y: 10.4, upside: 24.2, buy: 64 },
  ],
  // Why some 2026 numbers are so large, so readers don't take them at face value.
  sector_notes: {
    comm: "2026 is inflated by large one-time investment gains at Alphabet, which is why 2027 shows a drop.",
    disc: "2026 includes a large one-time investment gain at Amazon, which is why 2027 shows a drop.",
    en: "2026 rides on higher oil prices; analysts expect some of that to reverse in 2027.",
    hc: "The weakest 2026 of any sector, so 2027 growth starts from a low base.",
  },
};
