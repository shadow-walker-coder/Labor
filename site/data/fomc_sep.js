// FOMC Summary of Economic Projections: median of Fed officials' projections.
// Update by hand after each projection meeting (March, June, September, December).
// Inflation and GDP are fourth quarter over fourth quarter; unemployment is the Q4 average;
// the federal funds rate is the year-end midpoint.
window.FOMC_SEP = {
  "meeting": "2026-12-09",
  "label": "December 2026",
  "url": "https://www.federalreserve.gov/monetarypolicy/fomcprojtabl20261209.htm",
  "years": ["2026", "2027", "2028", "2029"],
  "median": {
    "gdp":      [2.9, 2.5, 2.2, 2.3],
    "unrate":   [4.1, 4.2, 4.2, 4.2],
    "pce":      [3.7, 2.4, 2.2, 2.0],
    "core_pce": [3.3, 2.7, 2.3, 2.0],
    "fedfunds": [4.1, 4.6, 4.1, 3.6]
  },
  "longer_run": {"gdp": 2.2, "unrate": 4.2, "pce": 2.0, "fedfunds": 3.4}
};
