"""Snapshot of current valuation multiples from Yahoo Finance (yfinance .info).

Writes data/valuation_snapshot.csv. Yahoo's fields: trailingPE, forwardPE,
priceToSalesTrailing12Months, revenueGrowth (latest quarter, y/y).
Forward P/E for the Korean listings is left blank: Yahoo's KRW forward EPS
mixes units and gives P/Es near 2x, which is not credible.
"""
from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path

import pandas as pd
import yfinance as yf

HERE = Path(__file__).resolve().parent
TICKERS = ["NVDA", "MU", "000660.KS", "005930.KS", "SNDK", "WDC", "STX", "285A.T",
           "AVGO", "TSM", "AMD", "MSFT", "GOOGL", "META", "AMZN", "ORCL", "PLTR", "APP",
           "LITE", "CLS", "VRT", "CSCO", "QCOM"]
UNRELIABLE_FWD = {"000660.KS", "005930.KS"}


def main() -> None:
    rows = []
    for t in TICKERS:
        info = yf.Ticker(t).info
        fwd = info.get("forwardPE")
        rows.append({
            "ticker": t,
            "name": info.get("shortName"),
            "price": info.get("currentPrice") or info.get("regularMarketPrice"),
            "currency": info.get("currency"),
            "market_cap_bn": (info.get("marketCap") or float("nan")) / 1e9,
            "pe_ttm": info.get("trailingPE"),
            "pe_fwd": None if t in UNRELIABLE_FWD else fwd,
            "ps_ttm": info.get("priceToSalesTrailing12Months"),
            "revenue_growth": info.get("revenueGrowth"),
        })
    df = pd.DataFrame(rows)
    df["fetched_at_utc"] = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%MZ")
    out = HERE / "data" / "valuation_snapshot.csv"
    df.to_csv(out, index=False, float_format="%.4f")
    print(df.to_string())


if __name__ == "__main__":
    main()
