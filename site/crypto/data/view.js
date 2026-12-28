// Hand-kept notes and outlook for the crypto page. Prices on the page refresh every day from
// CoinGecko (crypto.js); everything in this file is written by hand from the linked, dated reports
// and should be revised when the picture changes (at least monthly). Forecasts are other firms',
// quoted with their dates; Macro Moonshot does not make price targets.
window.CRYPTO_VIEW = {
  as_of: "2026-12-28",
  sources: {
    reuters: { label: "Reuters, Dec 18", url: "https://live.euronext.com/en/financial-news/bitcoin-likely-remain-subdued-next-year-after-painful-2026" },
    bitfinex: { label: "Bitfinex Alpha, Dec 7", url: "https://blog.bitfinex.com/bitfinex-alpha/in-search-of-bitcoins-low/" },
    stanchart: { label: "The Block on Standard Chartered, Dec 4", url: "https://www.theblock.co/news/markets/2026-12-04-standard-chartered-bitcoin-price-targets-revised-ai-quantum-risks-450663" },
    grayscale: { label: "Bitcoin.com on Grayscale's 2027 outlook, Dec 14", url: "https://news.bitcoin.com/featured/bitcoin-100k-in-2027-grayscale-finds-28-odds-strikingly-conservative/" },
    bit: { label: "BIT 2027 Market Outlook, Dec 28", url: "https://www.bit.com/research/2027-market-outlook" },
    etf: { label: "Crypto Briefing, Dec 17", url: "https://cryptobriefing.com/bitcoin-ether-etf-outflows-2026-recovery/" },
    stables: { label: "Decrypt, Dec 28", url: "https://decrypt.co/385639/the-year-in-stablecoins-2026-wall-street-moves-in-as-supply-shrinks" },
    congress: { label: "Latham & Watkins crypto tracker", url: "https://www.lw.com/en/us-crypto-policy-tracker/legislative-developments" },
    strategy: { label: "Benzinga, Dec 22", url: "https://www.benzinga.com/trading-ideas/movers/26/12/64378442/strategy-stock-rises-with-bitcoin-what-to-know" },
    quantum: { label: "CNBC, Dec 3", url: "https://www.cnbc.com/2026/12/03/bitcoin-btc-crypto-quantum-security-risks.html" }
  },

  // What has happened: facts only, each with its source.
  happening: [
    { head: "The worst year since 2022", text: "Bitcoin set a record of $126,110 on Oct 6, 2025 and fell to $41,310 on Dec 5, 2026, 67% lower and its lowest since January 2024. It was down about 46% for 2026 as of Dec 18.", src: ["bitfinex", "reuters"], tone: "concern", tag: "Prices" },
    { head: "Higher rates did most of the damage", text: "The Fed raised rates in December, to a 4.00% to 4.25% range, and signaled more increases in 2027 to fight inflation lifted by oil after the Iran war. Bitcoin pays no interest, so rising yields on cash and bonds make it harder to hold. Its 2018 and 2022 lows also came while the Fed was raising rates.", src: ["reuters"], tone: "watch", tag: "The Fed" },
    { head: "A quantum computing scare on Dec 3", text: "Bitcoin dropped 12% on Dec 3 after tech companies urged organizations to move to stronger encryption. The worry is that future quantum computers could crack older wallets. Standard Chartered puts about 2 million bitcoin in wallets with exposed public keys most at risk. Developers have pledged draft upgrade proposals by the end of January.", src: ["quantum", "stanchart", "bit"], tone: "concern", tag: "Technology" },
    { head: "ETF investors pulled money, then partly came back", text: "U.S. spot bitcoin ETFs lost $8.2 billion between Oct 30 and Dec 4, then took in about $632 million on Dec 7 and 8, the first back-to-back inflows since October. Outflows returned mid-month. The funds still hold about 1.17 million bitcoin bought at an average of roughly $82,000, so the typical ETF holder is under water.", src: ["reuters", "bitfinex", "etf"], tone: "watch", tag: "Flows" },
    { head: "The biggest corporate holder is still buying, slowly", text: "Strategy owns 855,000 bitcoin at an average cost of about $75,340. Its shares trade at roughly the value of its bitcoin (an mNAV of 1.01), and in the week to Dec 20 it spent more buying back preferred shares ($328 million) than buying bitcoin ($68 million).", src: ["strategy"], tone: "watch", tag: "Companies" },
    { head: "Stablecoins shrank but went mainstream", text: "Dollar stablecoins totaled $277 billion on Dec 22, 12% below their May peak. The GENIUS Act, the 2025 stablecoin law, takes effect Jan 18, 2027, and a group of 21 banks led by Goldman Sachs, Bank of America and Citi plans its own dollar stablecoin by mid-2027.", src: ["stables"], tone: "info", tag: "Stablecoins" },
    { head: "Washington's crypto push has stalled", text: "The CLARITY Act, which would set rules for crypto markets, passed the House in 2025 but fell short of 60 votes in the Senate on Sep 15 (49 to 50) and isn't expected to pass this Congress. Elizabeth Warren, a crypto critic, is slated to chair the Senate Banking Committee from January.", src: ["congress"], tone: "watch", tag: "Policy" },
    { head: "Ether has started to outrun bitcoin", text: "One ether bought about 0.028 bitcoin in early December and 0.033 by Dec 18. Standard Chartered expects that ratio to double in the coming months.", src: ["bit", "stanchart"], tone: "info", tag: "Ether" }
  ],

  // Outlooks by horizon. "views" are other firms' forecasts, dated. Bull and bear cases are the
  // arguments made in those reports. "watch" lists the signals that would tell which case is winning.
  horizons: [
    {
      key: "short", title: "Short term", span: "Next three months (to March 2027)",
      summary: "Forecasters mostly expect a low to form within weeks but a slow climb back, with the risk of one more drop first.",
      views: [
        { who: "Bitfinex", when: "Dec 7", text: "A low may be close, but \"we still have further to go\": a retest of $41,310 or the $36,000 to $40,000 area is possible. A lasting move back above the realised price (about $51,800, the average price at which every coin last moved) could take until mid-April to early June 2027, going by the 2018 and 2022 bear markets.", src: "bitfinex" },
        { who: "BIT", when: "Dec 28", text: "Base case: bitcoin first gets back above about $51,000, then rebounds toward $60,000 in the first half of 2027. The Fed is expected to be a headwind through the first half.", src: "bit" },
        { who: "Derive", when: "Dec 18", text: "Options traders' expected volatility fell from about 106% to 60%: fear is easing, \"but it hasn't disappeared.\"", src: "reuters" }
      ],
      bull: ["ETF buying has started to return after record selling", "Record short bets against the biggest bitcoin ETF (IBIT) could force buyers back in if prices rise", "By early December bitcoin had fallen about two-thirds from its record, close to the depth of past bear markets"],
      bear: ["The Fed has signaled more rate increases in 2027", "ETF outflows returned in mid-December, and the average ETF holder is still at a loss", "No agreement yet on how to protect bitcoin from quantum computers"],
      watch: ["Weekly spot ETF flows", "Whether bitcoin holds above its realised price (about $51,800)", "The Fed's first meeting of 2027 in late January", "Draft quantum upgrade proposals due by end-January", "The GENIUS Act taking effect Jan 18"]
    },
    {
      key: "mid", title: "Mid term", span: "2027",
      summary: "Year-end 2027 forecasts were cut sharply in December. All of them sat well above December's prices, but options markets put low odds on a return to $100,000.",
      views: [
        { who: "Standard Chartered", when: "Dec 4", text: "End-2027 target cut to $100,000 from $200,000 (and end-2026 to $60,000 from $100,000), citing AI and quantum risks to older wallets.", src: "stanchart" },
        { who: "TD Cowen", when: "Dec 18", text: "End-2027 forecast cut by about a third, to $104,038. Its ether target is $2,579, cut from $3,163.", src: "reuters" },
        { who: "BIT", when: "Dec 28", text: "Base case about $80,000 at end-2027. Above $100,000 only if the Fed signals a pause in the first half and a quantum fix wins consensus by mid-year. If rate increases continue, back to $36,000 to $52,000; a bottom as deep as past cycles would mean roughly $19,000 to $29,000.", src: "bit" },
        { who: "Grayscale", when: "Dec 10", text: "Options prices implied a 28% chance of bitcoin touching $100,000 by end-2027 and 73% of touching $50,000 (worked out at a $60,000 price, before the December drop). Grayscale called the 28% \"strikingly conservative.\"", src: "grayscale" },
        { who: "Citi", when: "Dec 2026", text: "12-month ether target: $2,453.", src: "bit" }
      ],
      bull: ["The 2018 and 2022 lows both came while the Fed was still raising rates", "Banks, wealth managers and ETFs make bitcoin easier to own than in past cycles", "The stablecoin law and bank-issued stablecoins arrive in the first half of 2027"],
      bear: ["Rates are still rising, with oil keeping inflation up", "The crypto market bill is stalled, and the next Congress is less friendly", "Stablecoin supply, a gauge of money parked in crypto, has shrunk 12% from its peak", "A bottom as deep as 2018 or 2022 would mean prices well below today's"],
      watch: ["Fed rate decisions and the 10-year yield", "Progress on a quantum-resistant upgrade", "Stablecoin supply", "Whether the CLARITY Act is revived in 2027"]
    },
    {
      key: "long", title: "Long term", span: "2028 to 2030 and beyond",
      summary: "The long-run case rests on fixed supply and wider ownership; the long-run risk is that a nearly 18-year-old network has to change its security in public.",
      views: [
        { who: "Standard Chartered", when: "Dec 4", text: "Year-end targets of $150,000 for 2028, $200,000 for 2029 and $250,000 for 2030, half its earlier path. It expects holders to move to newer wallets over the next two to three years.", src: "stanchart" },
        { who: "Grayscale", when: "Dec 10", text: "Says high public debt should keep demand for scarce assets strong, that core crypto assets \"look cheap,\" and that lower prices are an entry point for medium- to long-term investors.", src: "grayscale" },
        { who: "Grayscale (Zach Pandl)", when: "Dec 18", text: "Bitcoin faces the biggest challenge of the major coins because it is old and widely held, so its move to quantum-safe security could be bumpy.", src: "reuters" }
      ],
      bull: ["Supply is capped at 21 million; new issuance halves again around 2028", "Ownership keeps spreading through ETFs and companies", "Stablecoins and bank tokens are moving money onto crypto networks"],
      bear: ["About 2 million bitcoin sit in wallets most exposed to future quantum attacks", "Bitcoin earns no income, so its value rests entirely on demand and adoption", "Bank-issued stablecoins and tokenized assets could take the role crypto hoped to play", "Rules could tighten under a less friendly Congress"],
      watch: ["Adoption of post-quantum signatures", "Share of supply held by ETFs and companies", "The next halving, expected around spring 2028"]
    }
  ],

  // Every dated forecast quoted above, in one table.
  forecasts: [
    { firm: "Standard Chartered", date: "2026-12-04", asset: "Bitcoin", horizon: "End-2027", target: 100000, prior: 200000, src: "stanchart" },
    { firm: "Standard Chartered", date: "2026-12-04", asset: "Bitcoin", horizon: "End-2028", target: 150000, prior: null, src: "stanchart" },
    { firm: "Standard Chartered", date: "2026-12-04", asset: "Bitcoin", horizon: "End-2030", target: 250000, prior: 500000, src: "stanchart" },
    { firm: "TD Cowen", date: "2026-12-18", asset: "Bitcoin", horizon: "End-2027", target: 104038, prior: null, src: "reuters" },
    { firm: "BIT (base case)", date: "2026-12-28", asset: "Bitcoin", horizon: "End-2027", target: 80000, prior: null, src: "bit" },
    { firm: "TD Cowen", date: "2026-12-28", asset: "Ether", horizon: "End-2027", target: 2579, prior: 3163, src: "bit" },
    { firm: "Citi", date: "2026-12-28", asset: "Ether", horizon: "12 months", target: 2453, prior: null, src: "bit" }
  ],

  // Plain guide: what moves crypto prices.
  primer: [
    { head: "Interest rates and the dollar", text: "Bitcoin pays no interest. When the Fed raises rates and Treasury yields climb, holding it costs more in income given up, and prices have tended to fall. Cuts and a weaker dollar have tended to help." },
    { head: "The four-year cycle", text: "About every four years the number of new bitcoin paid to miners is cut in half. Past cycles peaked 12 to 18 months after a halving and then fell 75% to 85%. The last halving was April 2024; the next is expected around spring 2028. Three cycles are a small sample." },
    { head: "ETF flows", text: "Since January 2024, U.S. funds that hold bitcoin directly have become the biggest new buyers. Their daily inflows and outflows are now one of the best real-time reads on demand." },
    { head: "Stablecoins", text: "Tokens pegged to the dollar, mostly backed by Treasury bills. Their total supply is a rough gauge of cash sitting on crypto networks, ready to buy." },
    { head: "Realised price", text: "The average price at which every bitcoin last changed hands. Trading below it means the typical holder is at a loss, which has marked the late stages of past bear markets." },
    { head: "Volatility", text: "Bitcoin's price has often moved 50% or more in a year, and smaller coins more. A 20% move in a month is ordinary by crypto standards." }
  ],

  links: [
    { label: "Spot bitcoin ETF flows, daily", sub: "Farside Investors", url: "https://farside.co.uk/btc/" },
    { label: "Bitcoin, ether and the wider market", sub: "CoinGecko", url: "https://www.coingecko.com/" },
    { label: "Stablecoins in circulation", sub: "DefiLlama", url: "https://defillama.com/stablecoins" },
    { label: "Halving countdown and block height", sub: "mempool.space", url: "https://mempool.space/" },
    { label: "Crypto bills in Congress", sub: "Latham & Watkins tracker", url: "https://www.lw.com/en/us-crypto-policy-tracker/legislative-developments" },
    { label: "Federal Reserve meeting calendar", sub: "federalreserve.gov", url: "https://www.federalreserve.gov/monetarypolicy/fomccalendars.htm" }
  ]
};
