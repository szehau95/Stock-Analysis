# Stock-Analysis
Analyze stocks from an institutional PM lens

## btc/ — Bitcoin 360° engine

Technical + fundamental BTC analysis (modules M0–M12, six scored pillars, composite verdict, kill switch).

| Step | Command | Output |
|---|---|---|
| Fetch public data | `python3 btc/fetch_data.py [source ...]` | `btc/data/*` + `btc/data/manifest.json` (data health) |
| Run the engine | `python3 btc/btc_engine.py` | `btc/out/brief_<YYYYMMDD>.md`, `results_<YYYYMMDD>.json`, `logrow_<YYYYMMDD>.csv` |
| Print scoring rules | `python3 btc/btc_engine.py --rules` | stdout |
| Append LOG ROW to scorecard | `python3 btc/btc_engine.py --append` | `btc/scorecard.csv` (only after sign-off) |

- TradingView bars and IBKR quotes come from MCP tools and are saved by the operator as `btc/data/tv_*.json` and `btc/data/ibkr_quotes.json`; the engine checks the TradingView checksums.
- Dated facts from filings and the web (with tier and URL) live in `btc/data/research_<date>.json`; optional PM wording overrides live in `btc/out/narrative_<YYYYMMDD>.json` and may only restate engine numbers.
- Raw vendor data is git-ignored (redistribution terms); rerun the fetcher to rebuild it.
- `claude/btc-engine.py` is the saved copy of the engine.
- Requires Python 3 with `pandas`, `numpy` and `requests`.
