# Semis bottom study (SOXX / SMH)

Audit of the 20/11/2026 deck "Semis: where we are now, and is this the bottom?", a study of every semis drawdown
since 1995 and the signals that marked past lows, and where SOXX and SMH stand now. Data to the 18/12/2026 close.

Deliverable: `deck/Semis_bottom_study_18Dec2026.pptx` (19 slides). Every figure on it comes from
`deck/deck_data.json`; the audit of the 20/11 deck is `data/audit.csv` (430 checks).

## Run

From this folder (scripts use relative `data/` paths):

```bash
python3 scripts/01_fetch.py          # Yahoo Finance daily bars: SOX, SOXX, SMH, VIX, S&P 500, Nasdaq-100, QQQ, SPY
python3 scripts/01b_fetch_extra.py   # VIX3M, VIX9D, NVDA and the 29-stock chip basket
python3 scripts/01c_fill_last.py     # fills empty last-session closes from post-close quotes (logged)
python3 scripts/02_audit.py          # recomputes the 20/11 deck -> data/audit.csv
python3 scripts/03_episodes.py       # sell-off catalogues (house list, rule-based bears)
python3 scripts/04_scoreboard.py     # first fire of each signal after the 200-day break
python3 scripts/05_lows.py           # readings at each past low
python3 scripts/06_marker_retest.py  # bottom-marker outcomes; bounce-and-pullback base rates
python3 scripts/07_now.py            # current readings, higher-low and breakout base rates, levels
python3 scripts/08_first_pullback.py # first 10% pullback after each past low
python3 scripts/09_corrections.py    # every 10%+ decline (semis and SMH)
python3 scripts/10_smh.py            # the same study on SMH
python3 scripts/11_deck_data.py      # collects the slide figures -> deck/deck_data.json
NODE_PATH=<folder with pptxgenjs, jszip, react, react-dom, react-icons, sharp> node deck/build_deck.js
```

The as-of session is `ASOF` in `scripts/common.py`.

## Data notes

- Semis series: PHLX Semiconductor index before 13/07/2001, SOXX with dividends after. Price levels use plain
  SOXX closes; history uses the dividend-adjusted series.
- `data/ibkr_soxx_daily.json`: SOXX daily bars pulled from IBKR as an independent cross-check (65 of 65 closes
  equal Yahoo's to the cent). Pulled through a connector, not by a script.
- The 18/12/2026 Yahoo bars had no close for ETFs and stocks; `01c_fill_last.py` filled 34 closes from Yahoo's
  post-close quotes and logs them in `data/fills_last_session.csv` (SOXX checked against IBKR).
- `data/fred_baa10y.csv`: FRED series BAA10Y (Baa yield less the 10-year Treasury), downloaded as CSV on
  17/12/2026, last value 15/12/2026. FRED refused a refresh on 19/12/2026; no script fetches it.
- The chip basket is today's survivors (survivorship-biased) and serves only as a breadth proxy.

For discussion only; not investment advice.
