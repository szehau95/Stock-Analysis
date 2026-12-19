"""
01_fetch.py
Daily OHLCV from Yahoo Finance for the semis bottom study.
Saves raw (unadjusted) and adjusted (dividends+splits) bars per ticker to data/raw_<ticker>.csv.
"""
import pathlib, sys
import pandas as pd
import yfinance as yf

ROOT = pathlib.Path(__file__).resolve().parents[1]
DATA = ROOT / "data"
TICKERS = ["^SOX", "SOXX", "SMH", "^VIX", "^GSPC", "QQQ", "^NDX", "SPY"]

for t in TICKERS:
    tk = yf.Ticker(t)
    raw = tk.history(period="max", auto_adjust=False, actions=True)
    if raw.empty:
        print(t, "EMPTY"); continue
    raw.index = raw.index.tz_localize(None).normalize()
    fn = DATA / f"raw_{t.replace('^','idx_')}.csv"
    raw.to_csv(fn)
    print(f"{t:6s} {raw.index[0].date()} -> {raw.index[-1].date()}  rows={len(raw)}  last close={raw['Close'].iloc[-1]:.2f}  adj={raw['Adj Close'].iloc[-1]:.2f}")
