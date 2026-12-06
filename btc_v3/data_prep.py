"""Assemble and validate the daily BTC dataset used by every backtest.

Sources (all saved raw under btc_v3/data/):
  * CoinMetrics community API  - PriceUSD reference rate, 2010-07-18 onward (primary close)
  * Bitstamp OHLC (daily, UTC)  - 2011-08-18 onward (open/high/low/close, cross-check)
  * Kraken OHLC (last 720 days) - cross-check of the most recent stretch
  * FRED DTB3                   - 3-month T-bill rate, used as the cash yield

A "day" is the UTC calendar day; its close is the price at 00:00 UTC the next
morning (08:00 Malaysia time).  CoinMetrics stamps a day's value with the day
itself, which matches Bitstamp's and Kraken's daily close for that date.
"""
from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pandas as pd

DATA = Path(__file__).resolve().parent / "data"


def load_coinmetrics() -> pd.DataFrame:
    rows = json.load(open(DATA / "coinmetrics_btc.json"))
    df = pd.DataFrame(rows)
    df["date"] = pd.to_datetime(df["time"].str[:10])
    for c in ("PriceUSD", "CapMrktCurUSD", "SplyCur"):
        df[c] = pd.to_numeric(df[c], errors="coerce")
    return df.set_index("date")[["PriceUSD", "CapMrktCurUSD", "SplyCur"]].sort_index()


def load_bitstamp() -> pd.DataFrame:
    rows = json.load(open(DATA / "bitstamp_btcusd.json"))
    df = pd.DataFrame(rows)
    df["date"] = pd.to_datetime(df["timestamp"].astype(int), unit="s").dt.normalize()
    for c in ("open", "high", "low", "close", "volume"):
        df[c] = pd.to_numeric(df[c], errors="coerce")
    return df.set_index("date")[["open", "high", "low", "close", "volume"]].sort_index()


def load_kraken() -> pd.DataFrame:
    d = json.load(open(DATA / "kraken_xbtusd.json"))
    key = [k for k in d["result"] if k != "last"][0]
    df = pd.DataFrame(d["result"][key], columns=["t", "open", "high", "low", "close", "vwap", "volume", "count"])
    df["date"] = pd.to_datetime(df["t"], unit="s").dt.normalize()
    for c in ("open", "high", "low", "close"):
        df[c] = pd.to_numeric(df[c])
    return df.set_index("date")[["open", "high", "low", "close"]]


def load_tbill() -> pd.Series:
    df = pd.read_csv(DATA / "fred_dtb3.csv")
    df["date"] = pd.to_datetime(df["observation_date"])
    s = pd.to_numeric(df["DTB3"], errors="coerce")
    return pd.Series(s.values, index=df["date"]).dropna()


def build(last_complete_day: str | None = None, verbose: bool = True) -> pd.DataFrame:
    cm = load_coinmetrics()
    bs = load_bitstamp()
    kr = load_kraken()
    tb = load_tbill()

    if last_complete_day is None:
        # CoinMetrics only publishes completed days, so its last date is the last full day.
        last_complete_day = cm.index.max()
    last = pd.Timestamp(last_complete_day)

    idx = pd.date_range(cm.index.min(), last, freq="D")
    df = pd.DataFrame(index=idx)
    df.index.name = "date"
    df["close"] = cm["PriceUSD"].reindex(idx)
    df["mcap"] = cm["CapMrktCurUSD"].reindex(idx)
    df["supply"] = cm["SplyCur"].reindex(idx)
    df[["bs_open", "bs_high", "bs_low", "bs_close"]] = bs[["open", "high", "low", "close"]].reindex(idx)
    # On-chain: MVRV (market cap / realized cap) -> realized price = price / MVRV.
    mv = pd.DataFrame(json.load(open(DATA / "coinmetrics_mvrv.json")))
    mv = pd.Series(pd.to_numeric(mv["CapMVRVCur"], errors="coerce").values,
                   index=pd.to_datetime(mv["time"].str[:10]))
    df["mvrv"] = mv.reindex(idx)
    df["realized_price"] = df["close"] / df["mvrv"]
    # Cash yield: 3-month T-bill (annual %, business days) carried forward over weekends/holidays.
    df["tbill_pct"] = tb.reindex(idx).ffill().bfill()

    # ---- validation ---------------------------------------------------------
    report = {}
    report["days"] = len(df)
    report["missing_primary_close"] = int(df["close"].isna().sum())
    both = df[["close", "bs_close"]].dropna()
    dev = (both["bs_close"] / both["close"] - 1.0)
    report["bitstamp_overlap_days"] = len(both)
    report["bitstamp_dev_median_abs_pct"] = float(dev.abs().median() * 100)
    report["bitstamp_dev_p99_abs_pct"] = float(dev.abs().quantile(0.99) * 100)
    big = dev[dev.abs() > 0.05]
    report["bitstamp_days_dev_gt5pct"] = len(big)
    report["bitstamp_days_dev_gt5pct_by_year"] = big.groupby(big.index.year).size().to_dict()
    krb = pd.concat([df["close"], kr["close"].rename("kr")], axis=1).dropna()
    kdev = krb["kr"] / krb["close"] - 1
    report["kraken_overlap_days"] = len(krb)
    report["kraken_dev_median_abs_pct"] = float(kdev.abs().median() * 100)
    report["kraken_dev_max_abs_pct"] = float(kdev.abs().max() * 100)
    # Return-level agreement since 2014 (Mt.Gox era excluded): correlation of daily log returns
    r1 = np.log(both["close"]).diff()
    r2 = np.log(both["bs_close"]).diff()
    m = both.index >= "2014-03-01"
    report["daily_return_corr_since_2014_03"] = float(pd.concat([r1[m], r2[m]], axis=1).dropna().corr().iloc[0, 1])

    if verbose:
        for k, v in report.items():
            print(f"{k:40s} {v}")
    df.attrs["validation"] = report
    return df


if __name__ == "__main__":
    df = build()
    out = DATA / "btc_daily.csv"
    df.to_csv(out, float_format="%.6f")
    print("saved", out, df.index.min().date(), "->", df.index.max().date())
    print(df.tail(8)[["close", "bs_open", "bs_high", "bs_low", "bs_close", "tbill_pct"]])
