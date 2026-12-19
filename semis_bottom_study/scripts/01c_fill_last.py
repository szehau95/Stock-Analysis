"""
01c_fill_last.py
Yahoo's daily bar for the latest session can arrive with no close (on the 19/12/2026 pull every ETF and stock
had High/Low/Volume for 18/12 but Close and Adj Close empty; the indexes were complete).
This fills that one missing close from Yahoo's own quote (regularMarketPrice, chart metadata), only when the
quote is stamped after that session's 16:00 New York close, and logs every fill to data/fills_last_session.csv.
Adj Close on the latest session equals Close (Yahoo adjusts earlier rows only), so both get the quoted price.
SOXX is cross-checked against the IBKR bar in data/ibkr_soxx_daily.json.
"""
import json, pathlib
import pandas as pd
import yfinance as yf
from common import ASOF, DATA

RAW = ["SOXX", "SMH", "QQQ", "SPY", "NVDA", "^SOX", "^VIX", "^VIX3M", "^VIX9D", "^GSPC", "^NDX"]
close_ny = (ASOF + pd.Timedelta(hours=16)).tz_localize("America/New_York")
log = []

def quote(t):
    tk = yf.Ticker(t)
    tk.history(period="5d", auto_adjust=False)
    m = tk.history_metadata
    rt = m["regularMarketTime"]
    ts = pd.Timestamp(rt, unit="s", tz="UTC") if isinstance(rt, (int, float)) else pd.Timestamp(rt)
    ts = ts.tz_localize("UTC") if ts.tzinfo is None else ts.tz_convert("UTC")
    return float(m["regularMarketPrice"]), ts

def fill(t, frame, col_list, fn):
    if ASOF not in frame.index:
        raise SystemExit(f"{t}: no row for {ASOF.date()}")
    if not pd.isna(frame.loc[ASOF, col_list[0]]):
        return False
    px, ts = quote(t)
    if ts < close_ny:
        raise SystemExit(f"{t}: quote stamped {ts} is before the {ASOF.date()} close")
    for c in col_list:
        frame.loc[ASOF, c] = px
    log.append(dict(ticker=t, date=str(ASOF.date()), close=px, quote_time_utc=str(ts), file=fn))
    return True

for t in RAW:
    fn = f"raw_{t.replace('^', 'idx_')}.csv"
    df = pd.read_csv(DATA / fn, index_col=0, parse_dates=True)
    if fill(t, df, ["Close", "Adj Close"], fn):
        df.to_csv(DATA / fn)

quotes = {}
for fn in ("basket_close.csv", "basket_close_raw.csv"):
    b = pd.read_csv(DATA / fn, index_col=0, parse_dates=True)
    changed = False
    for t in b.columns:
        prev = b[t].loc[:ASOF - pd.Timedelta(days=1)].dropna()
        if prev.empty or prev.index[-1] < ASOF - pd.Timedelta(days=7):
            continue                               # no recent history (e.g. delisted): leave as is
        if t in quotes and pd.isna(b.loc[ASOF, t]):
            b.loc[ASOF, t] = quotes[t]; changed = True
            continue
        if fill(t, b, [t], fn):
            quotes[t] = b.loc[ASOF, t]; changed = True
    if changed:
        b.to_csv(DATA / fn)

# chip-stock dollar volume = unadjusted close x share volume (used for the capitulation-volume gauge)
cr = pd.read_csv(DATA / "basket_close_raw.csv", index_col=0, parse_dates=True)
vo = pd.read_csv(DATA / "basket_volume.csv", index_col=0, parse_dates=True)
(cr * vo).to_csv(DATA / "basket_dollar_volume.csv")

ib = json.load(open(DATA / "ibkr_soxx_daily.json"))
ib_close = dict(zip(ib["time"], ib["close"])).get(str(ASOF.date()))
for r in log:
    if r["ticker"] == "SOXX":
        r["ibkr_close"] = round(ib_close, 4) if ib_close is not None else None
        assert ib_close is not None and abs(ib_close - r["close"]) < 0.005, (ib_close, r["close"])
pd.DataFrame(log).to_csv(DATA / "fills_last_session.csv", index=False)
print(f"filled {len(log)} closes for {ASOF.date()}")
for r in log:
    print(r)
