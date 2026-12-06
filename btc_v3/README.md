# BTC-v3: the v3 leveraged-ETF rules, rebuilt for Bitcoin's four-year cycle

This folder applies the method of *"The leveraged ETF strategy: when to switch, and why"* (the v3 rules) to
Bitcoin. It adds Benjamin Cowen's four-year halving-cycle timing, then tests the result over 2012–2026.

**Read the report:** [`report/BTC-v3-strategy-guide.html`](report/BTC-v3-strategy-guide.html) (self-contained; charts embedded)
or [`report/BTC-v3-strategy-guide.pdf`](report/BTC-v3-strategy-guide.pdf) (A4, 37 pages).

## The rules (checked once a day, at the 00:00 UTC close = 08:00 Malaysia time)

| Rule | Trigger | Action |
|---|---|---|
| Get in | 2nd daily close above the 140-day (20-week) average, outside the risk-off window | All cash and accumulated coins into Bitcoin (spot or a 1x ETF) |
| Get out | 2nd daily close below the 140-day average | Sell everything; cash goes into T-bills |
| Stretched | Close at 2.4× the 200-day average, then at 3.0× (once each per trade) | Sell a third of the Bitcoin each time |
| Risk-off window | 1 Oct of the post-halving year (2025, 2029…) to 31 Dec of the midterm year (2026, 2030…) | Ignore the "get in" signal; sales and the weekly accumulation buys still happen |
| Accumulate | 365+ days after the last all-time high, while below the 140-day average | Buy 1/26 of the sleeve every 7 days; hold until "get in" |
| 2x tier | Pre-halving year (not Jul–Sep) or halving year, 20-day vol ≤ 60%, under 2.0× the 200-day; never in the risk-off window. After a step-down: 2x again below 55% vol and 1.8× | Hold a 2x daily fund (BITU or BITX) instead of 1x: all of the trend money, or half of it for a 1.5x version |

Result, 1 Jan 2012 to 5 Dec 2026: **111% a year with a worst fall of −56%**. Buy and hold returned 84% a year
with a worst fall of −85%. Copying v3 unchanged also returned 84% a year, with a worst fall of −77%. For 2020–26 the
figures are 56% a year and −30% for BTC-v3, against 29% and −77% for buy and hold, and 9% and −75% for the literal copy.

With the 2x tier: **150% a year over 2012–26 (worst fall the same −56%), 71% a year over 2020–26 with a worst fall
of −49%**, and 48% against 28% a year since July 2023, when the first 2x Bitcoin fund began trading. Half the tier
(1.5x): 130% over 2012–26, 64% and −40% over 2020–26. `study_2x.py` tests the tier on its own: by period, cycle and
year, wider and narrower uses of 2x, 180 settings walked forward, every monthly start, cost cases, and a replay of
its 2x stretches with the real BITX and BITU prices.

The 2x funds' cost is fitted on total returns: BITX, BITU and BITI pay large cash distributions that are absent
from their split-adjusted prices (`data/etf_distributions.json`). The first version fitted prices alone, which
overstated the 2x funds' cost (about 26% a year above twice Bitcoin's return, against 18% for BITX and 11% for BITU).

## Rebuild

```bash
python3 data_prep.py        # data/*.json|csv  -> data/btc_daily.csv (+ cross-source validation printout)
python3 calibrate_costs.py  # BITX/BITU/IBIT/BITI (total return) vs BTC -> data/cost_calibration.json
python3 report_data.py      # every backtest and table -> output/results.json, output/charts/*.png (~30 s)
python3 study_2x.py         # the 2x-tier study -> output/study_2x.json, output/charts/lev2x_*.png (~15 s)
python3 build_report.py     # results + charts -> report/*.html, and the PDF via make_pdf.js (Node Playwright)
```

Every number in the report is read from `output/results.json` and `output/study_2x.json`; nothing in the text is
typed by hand from a separate run.

## Files

| File | What it does |
|---|---|
| `engine.py` | Day-by-day backtest engine: signals, holdings, costs, cycle masks, action log |
| `strategies.py` | The strategy definitions compared in the report (BTC-v3, BTC-v3 + 2x, v3 copied literally, benchmarks) |
| `cycle.py` | Cycle-phase labels, forward-return tables, cycle anatomy (tops, lows, MVRV) |
| `metrics.py` | CAGR, drawdowns, worst windows, Sharpe, scorecard |
| `calibrate_costs.py` | Fits the 2x fund's cost (fee + T-bill + carry that rises with perp funding) to BITX and BITU, on total returns |
| `report_data.py` | Runs every test: scorecard, ladders, MA sweep, sensitivity, walk-forward, placebo, drills, current state |
| `study_2x.py` | The 2x tier on its own: CAGR difference by period, cycle and year, variants, settings, costs, real-fund replay |
| `build_report.py`, `make_pdf.js` | Writes the HTML report and prints it to PDF |

## Data (raw copies in `data/`)

- CoinMetrics community API: PriceUSD (primary daily close, from 18 Jul 2010), market cap, supply, MVRV (realized price)
- Bitstamp and Kraken daily OHLC: cross-checks of the close (median gaps 0.14% and 0.06%)
- FRED DTB3: 3-month T-bill rate, earned on cash
- Deribit BTC-PERPETUAL funding history (2019–26): drives the 2x fund's carry cost
- TradingView weekly closes for BITX, BITU, IBIT and BITI: cost calibration
- Cash distributions of BITX, BITU and BITI (Volatility Shares, StockAnalysis, Digrin): turn those closes into total returns

## Caveats

Four halving cycles, one unfinished, so every cycle statistic rests on 3–4 observations. Dollar values in the
billions come from compounding 2012–13 gains; read them as multiples. The 2x results before 2023 are
simulated with the calibrated cost model. No taxes. This is a historical test of mechanical rules, not a
forecast and not personal financial advice.
