# ORCL full equity analysis (as of 15/12/2026 close)

FULL run (M0-M12) of the "Full Equity Analysis v1.0" brief for NYSE:ORCL.

- Deck: `out/ORCL_full_analysis_16122026.pptx` (12 slides, light mode)
- Chat cover: `out/cover.md`
- Audit: `out/audit.json` (sources by tier, NOT FOUND, STALE, reconciliation gaps, recomputed figures)

For discussion purposes only. Not investment advice; returns are not guaranteed.

## Layout

| Path | Contents |
|---|---|
| `data/` | Raw inputs as fetched: SEC XBRL companyfacts and submissions, Fed releases, FINRA short interest, TradingView daily OHLCV, IBKR closes and options. `data/sources_register.json` holds figures read from filings and articles, each with source, tier and date. |
| `*.py`, `deck.js` | Every ratio, multiple, DCF value, chart level and R/R is computed here from `data/`. Nothing is typed in by hand. |
| `out/` | Generated tables, JSON, cover and deck. |

## Re-run (from this folder)

```bash
python3 m3_financials.py   # M3/M4: 5Y financials and earnings quality from XBRL
python3 peers.py           # peer LTM fundamentals
python3 ta_engine.py --px data/tv_nyse_orcl_1d.csv \
  --bench QQQ=data/tv_nasdaq_qqq_1d.csv --bench SPX=data/tv_sp_spx_1d.csv \
  --bench SOX=data/tv_nasdaq_sox_1d.csv --bench IGV=data/tv_cboe_igv_1d.csv \
  --avwap 2026-06-02 --avwap 2026-01-02 --avwap 2026-12-07 --avwap 2026-12-15 --avwap 2025-09-10 \
  --out out/ta_orcl.json   # M10; anchors are ISO dates for the CLI
python3 m6_valuation.py    # M6: multiples vs 5Y history and peers, scenario DCF, reverse DCF
python3 m_modules.py       # M2, M4, M5, M7-M9 modules and M10 trade plans
python3 m11_synthesis.py   # M1/M11: verdict, out/cover.md, deck data
python3 m12_audit.py       # M12: re-run, recompute, hygiene scan; add --deck out/ORCL_full_analysis_16122026.pptx to check slides
NODE_PATH=<node_modules with pptxgenjs and jszip> PPTX_SKILL=<dir containing scripts/apply_theme.js> node deck.js
```

Inputs are frozen at 16/12/2026, so a re-run reproduces `out/` byte for byte. To refresh the analysis, pull new data into `data/` first.
