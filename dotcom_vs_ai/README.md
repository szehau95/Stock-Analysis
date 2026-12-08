# Dotcom bubble vs the AI rally

Which stocks rallied hardest in the dotcom bubble (1995–2003)? How did five of the leaders do against the
Nasdaq Composite and the S&P 500? Which AI-era names (since the end of 2022) trace the same paths? How
closely do Nvidia and the memory names track them, and where does the market stand now in dotcom time?

Prices run to the **Dec 4, 2026 close**. Valuations were fetched on Dec 8, 2026.

## Results

### The dotcom five against the benchmarks

Each name runs from its start (the last close of 1994, or its first close on record) to its highest close before 2002.
The benchmarks are measured over the same window.

| Name | Start | Peak | Start to peak | Nasdaq, same window | S&P 500, same window | Peak to trough |
|---|---|---|---:|---:|---:|---:|
| JDS Uniphase (JDSU) | Dec 30, 1994 | Mar 6, 2000 | 323x | 6.5x | 3.0x | -98.9% |
| Yahoo! (YHOO) | Apr 12, 1996 (IPO) | Jan 3, 2000 | 86x | 3.8x | 2.3x | -96.6% |
| Qualcomm (QCOM) | Dec 30, 1994 | Jan 3, 2000 | 60x | 5.5x | 3.2x | -86.8% |
| Sun Microsystems (SUNW) | Dec 30, 1994 | Sep 1, 2000 | 58x | 5.6x | 3.3x | -96.2% |
| Cisco (CSCO) | Dec 30, 1994 | Mar 27, 2000 | 41x | 6.6x | 3.3x | -89.3% |

From the end of 1994 to their 2000 peaks, the Nasdaq Composite rose 6.71x, the S&P 500 3.33x and the
SOX 9.51x. To the Oct 9, 2002 low they then fell 77.9%, 49.1% and 83.9%. The wider list of 35 winners
is in `output/dotcom_universe.csv`.

### Nvidia and the memory names against their closest dotcom twin

Each AI name's path since the end of 2022 (or a later start) is slid along each of the five's 1995–2003
history. The closest window gives the twin, and the window's end gives where the name stands in dotcom time.

| Name | Since start | From its 2026 peak | Closest twin | Fit (RMSE) | Window ends | On the twin's timeline | Twin, next 52 weeks |
|---|---:|---:|---|---:|---|---|---:|
| Nvidia | 9.5x | -42.0% | JDSU | 0.315 | Jan 8, 1999 | 60 weeks before its peak | +931.9% |
| Micron | 14.5x | -40.1% | SUNW | 0.282 | Jun 16, 2000 | 11 weeks before its peak | -66.7% |
| SK Hynix | 16.2x | -50.1% | SUNW | 0.323 | Aug 11, 2000 | 3 weeks before its peak | -71.1% |
| Western Digital | 13.2x | -57.7% | SUNW | 0.314 | Jun 16, 2000 | 11 weeks before its peak | -66.7% |
| Seagate | 10.3x | -50.4% | SUNW | 0.195 | Jun 16, 2000 | 11 weeks before its peak | -66.7% |
| SanDisk (from Feb 24, 2025) | 16.9x | -64.9% | QCOM | 0.397 | Jun 9, 2000 | 23 weeks after its peak | -22.5% |
| Samsung Electronics | 3.3x | -39.9% | QCOM | 0.374 | Oct 29, 1999 | 9 weeks before its peak | +34.5% |
| Kioxia (from its Dec 2024 IPO) | 17.4x | -73.0% | JDSU | 0.411 | Aug 18, 2000 | 24 weeks after its peak | -93.7% |

On the same calendar alignment (end of 1994 = end of 2022), Nvidia is up 9.50x where Cisco was up 10.02x.
All 53 AI names, and the fit against each of the five, are in `output/ai_vs_dotcom5_matches.csv`.

### The market in dotcom time

| Index | Since end of 2022 | Same week of the 1990s | Closest 1990s window ends | Fit | Against the 2000 top |
|---|---:|---:|---|---:|---|
| Nasdaq Composite | 2.31x | 2.66x | Dec 4, 1998 | 0.074 | 66 weeks before |
| Nasdaq-100 | 2.46x | 4.03x | Dec 4, 1998 | 0.152 | 68 weeks before |
| S&P 500 | 1.90x | 2.56x | Apr 28, 2000 | 0.069 | 5 weeks after |
| PHLX Semiconductor (SOX) | 3.70x | 2.46x | Jun 2, 2000 | 0.218 | 12 weeks after |

Taken together, the Nasdaq traces late 1998, while the chip index and the memory names trace mid-2000,
after the semiconductor top. The S&P 500 fits three very different windows almost equally well (August
1999, April 2000 and November 2000), so it says little about timing. Valuations are far lower than in 2000. Nvidia trades at
7.9x forward earnings, where Cisco was at about 137x in March 2000. The S&P 500 trades at 17.5x forward,
against about 26x then. Policy runs the other way: the Fed cut rates in late 1998 and is expected to
raise them now.

## Rerunning

Tested with Python 3.13, yfinance 1.8, pandas 3.0 and numpy 2.5.

```bash
pip install yfinance pandas numpy
cd dotcom_vs_ai
python fetch_data.py        # daily prices -> data/ (Yahoo Finance, plus the CMU archive for delisted names)
python analyze.py           # rankings and matches -> output/
python fetch_valuations.py  # valuation snapshot -> data/valuation_snapshot.csv
python build_datasets.py    # the report's datasets -> report/datasets/
cd deck && npm ci && node build_deck.js && python audit_deck.py   # the deck, then its audit
```

`AS_OF` in `analyze.py` sets the "now" date. The CMU archive (about 175 MB) is cached in `$CMU_CACHE`,
which defaults to `/tmp/cmu_stock_history`. The raw daily price files are not committed: they are
third-party data, and `fetch_data.py` rebuilds them.

## Files

| Path | What it holds |
|---|---|
| `fetch_data.py` | Prices. Delisted names (Yahoo!, Sun, EMC, Nortel, Lucent, Broadcom 1998–2003, Juniper) come from the CMU archive's raw closes, split-adjusted from SEC filings (`data/cmu_split_table.csv`). `data/cmu_validation.csv` shows the same procedure reproduces Yahoo's adjusted closes for names in both sources. |
| `analyze.py` | The dotcom universe, the five against the benchmarks, the AI universe, the twin matching, the index windows and the drawdown episodes. |
| `fetch_valuations.py` | P/E, price to sales and revenue growth from Yahoo Finance. |
| `build_datasets.py` | Turns the outputs into `report/datasets/*.json` (`{rows, meta}`, with the code that made them in `meta`). |
| `output/` | `dotcom_universe.csv`, `ai_universe.csv`, `ai_vs_dotcom5_matches.csv` and `ai_best_analog.csv`. |
| `deck/` | The PowerPoint deck (`dotcom_vs_ai.pptx`), its generator (`build_deck.js`, which records every number it places in `deck_manifest.json`) and an audit written apart from it (`audit_deck.py`) that rebuilds the numbers, tables and charts from the datasets and, when the raw prices are present, from the prices. |
| `report/` | The report page (`index.html`, `app.js`, `style.css`) and its datasets. It is written for Claude's dashboard artifact, which supplies the `dash` API and d3. |

## Method and caveats

- **Prices.** Daily closes, split-adjusted and price only (no dividends), so they compare like for like with the price indices. Korean, Japanese and Taiwanese names are converted to US dollars.
- **Starts.** Dotcom names start at the last close of 1994 and AI names at the last close of 2022, or, if their prices start later, at their first close on record. For the spin-offs SanDisk and GE Vernova the start is the first regular-way close (Feb 24, 2025 and Apr 2, 2024); their price history also holds when-issued trading before that, which is left out.
- **Matching.** On weekly closes, the fit is the root-mean-square gap between the two log-price paths over the matched window. 0.10 is very close, 0.30 is loose but the same shape, and above 0.50 is a different path. The match uses the whole path since the start, so a name that has crashed only matches windows that crash too. A name that starts later begins its weekly path at the end of its first week, so the path can miss its first few days.
- **Valuations.** A one-day snapshot from Yahoo Finance. Left out: its forward P/Es for SK Hynix and Samsung, which mix units in the won earnings estimates, and its price to sales for the TSMC ADR, which divides a US-dollar market value by Taiwan-dollar sales.
- **Not a forecast.** This is a pattern match. The dotcom list is the winners, chosen after the fact. Earnings, rates and valuations differ, and history rarely repeats on the same timetable.
- **Anchors.** Lining up the end of 1994 with the end of 2022 puts today at Dec 4, 1998. Lining up Netscape's IPO (Aug 9, 1995) with ChatGPT's launch (Nov 30, 2022) puts it at Aug 13, 1999.
