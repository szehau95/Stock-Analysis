"""Fetch price history for the dotcom-vs-AI comparison.

Sources
-------
* Yahoo Finance (via yfinance): still-listed dotcom names, all AI-era names,
  Nasdaq Composite (^IXIC), S&P 500 (^GSPC) and FX.  "Close" with
  auto_adjust=False is the split-adjusted price without dividends, which
  matches the price-only benchmark indices.
* Carnegie Mellon stock archive (Andy Pavlo; raw, unadjusted daily prices
  collected in 2007): delisted dotcom names Yahoo no longer serves (Yahoo!,
  Sun Microsystems, EMC, Lucent, Nortel, Broadcom-old, Juniper).  These are
  split-adjusted with the verified split table SPLITS_CMU below.  The same
  procedure, run with Yahoo's own split history on 21 names present in both
  sources, reproduces Yahoo's adjusted closes (data/cmu_validation.csv).

Outputs (data/): index_daily.csv, dotcom_daily.csv, ai_daily_local.csv,
ai_daily_usd.csv, fx_daily.csv, cmu_validation.csv, ai_splits.csv
"""
from __future__ import annotations

import io
import os
import sys
import tarfile
import urllib.request
from pathlib import Path

import numpy as np
import pandas as pd
import yfinance as yf

HERE = Path(__file__).resolve().parent
DATA = HERE / "data"
CACHE = Path(os.environ.get("CMU_CACHE", "/tmp/cmu_stock_history"))
CMU_URL = "https://db.cs.cmu.edu/files/data/stocks/history.tar.gz"

INDICES = {"^IXIC": "Nasdaq Composite", "^GSPC": "S&P 500", "^NDX": "Nasdaq-100", "^SOX": "PHLX Semiconductor"}

# Dotcom-era names still served by Yahoo (already split-adjusted).
DOTCOM_YF = {
    "CSCO": "Cisco", "ORCL": "Oracle", "QCOM": "Qualcomm", "MSFT": "Microsoft", "INTC": "Intel",
    "AMZN": "Amazon", "EBAY": "eBay", "NTAP": "Network Appliance", "CIEN": "Ciena",
    "GLW": "Corning", "MU": "Micron", "NVDA": "Nvidia", "AAPL": "Apple", "AMD": "AMD",
    "TXN": "Texas Instruments", "AMAT": "Applied Materials", "KLAC": "KLA-Tencor", "ADBE": "Adobe",
    "CHKP": "Check Point", "VRSN": "VeriSign", "IBM": "IBM", "NOK": "Nokia", "ERIC": "Ericsson",
    "HPQ": "Hewlett-Packard", "BKNG": "Priceline", "BB": "Research In Motion", "LRCX": "Lam Research",
    "VIAV": "JDS Uniphase",  # JDSU renamed Viavi in 2015; Yahoo keeps the full history
}

# Delisted dotcom names from the CMU archive, with their split history.
# (date, new shares per old share, source)
SPLITS_CMU = {
    "YHOO": [("1997-09-02", 1.5, "stocksplithistory.com; price gap in raw data"),
             ("1998-08-03", 2, "SEC 8-K/A 1999"), ("1999-02-08", 2, "SEC 8-K/A 1999"),
             ("2000-02-14", 2, "SEC 8-K/A 2000"), ("2004-05-12", 2, "SEC 10-K FY2006")],
    "SUNW": [("1995-12-12", 2, "SEC 10-C 1995"), ("1996-12-11", 2, "SEC 10-Q 1996"),
             ("1999-04-09", 2, "SEC 10-K405 FY2001"), ("1999-12-08", 2, "SEC DEF 14A 1999"),
             ("2000-12-06", 2, "SEC 10-K405 FY2001")],
    "EMC": [("1993-06-08", 2, "SEC 10-K FY1994"), ("1993-12-13", 2, "SEC 10-K FY1994"),
            ("1997-11-18", 2, "SEC 10-K405 FY1998"), ("1999-06-01", 2, "SEC S-4 1999"),
            ("2000-06-05", 2, "SEC 8-K 2000")],
    "NT": [("1998-01-12", 2, "SEC 10-K405 FY2000"), ("1999-08-20", 2, "SEC 10-K405 FY2000 (stock dividend)"),
           ("2000-05-09", 2, "SEC 10-Q 2000")],
    "LU": [("1998-04-02", 2, "price gap in raw data"), ("1999-04-05", 2, "price gap in raw data")],
    "BRCM": [("1999-02-18", 2, "price gap in raw data"), ("2000-02-14", 2, "price gap in raw data")],
    "JNPR": [("2000-01-18", 3, "price gap in raw data"), ("2000-06-16", 2, "price gap in raw data")],
}
DOTCOM_CMU = {"YHOO": "Yahoo!", "SUNW": "Sun Microsystems", "EMC": "EMC", "NT": "Nortel Networks",
              "LU": "Lucent", "BRCM": "Broadcom", "JNPR": "Juniper Networks"}

# Present in both sources: used only to validate the CMU procedure.
CMU_VALIDATE = ["CSCO", "ORCL", "QCOM", "MSFT", "INTC", "AMZN", "EBAY", "NTAP", "GLW", "MU", "NVDA",
                "AAPL", "AMD", "TXN", "AMAT", "KLAC", "ADBE", "VRSN", "IBM", "LRCX", "CIEN"]

# AI-era universe: ticker -> (name, bucket, currency)
AI = {
    "NVDA": ("Nvidia", "Compute", "USD"), "AVGO": ("Broadcom", "Compute", "USD"),
    "AMD": ("AMD", "Compute", "USD"), "TSM": ("TSMC (ADR)", "Compute", "USD"),
    "MRVL": ("Marvell", "Compute", "USD"), "ARM": ("Arm", "Compute", "USD"),
    "MU": ("Micron", "Memory/Storage", "USD"), "SNDK": ("SanDisk", "Memory/Storage", "USD"),
    "WDC": ("Western Digital", "Memory/Storage", "USD"), "STX": ("Seagate", "Memory/Storage", "USD"),
    "000660.KS": ("SK Hynix", "Memory/Storage", "KRW"), "005930.KS": ("Samsung Electronics", "Memory/Storage", "KRW"),
    "285A.T": ("Kioxia", "Memory/Storage", "JPY"),
    "ANET": ("Arista", "Networking/Optical", "USD"), "CRDO": ("Credo", "Networking/Optical", "USD"),
    "ALAB": ("Astera Labs", "Networking/Optical", "USD"), "COHR": ("Coherent", "Networking/Optical", "USD"),
    "LITE": ("Lumentum", "Networking/Optical", "USD"), "CIEN": ("Ciena", "Networking/Optical", "USD"),
    "GLW": ("Corning", "Networking/Optical", "USD"), "FN": ("Fabrinet", "Networking/Optical", "USD"),
    "5803.T": ("Fujikura", "Networking/Optical", "JPY"),
    "SMCI": ("Super Micro", "Servers/EMS", "USD"), "DELL": ("Dell", "Servers/EMS", "USD"),
    "HPE": ("HPE", "Servers/EMS", "USD"), "CLS": ("Celestica", "Servers/EMS", "USD"),
    "2382.TW": ("Quanta Computer", "Servers/EMS", "TWD"), "6669.TW": ("Wiwynn", "Servers/EMS", "TWD"),
    "2317.TW": ("Hon Hai (Foxconn)", "Servers/EMS", "TWD"),
    "ASML": ("ASML", "Semicap", "USD"), "AMAT": ("Applied Materials", "Semicap", "USD"),
    "LRCX": ("Lam Research", "Semicap", "USD"), "KLAC": ("KLA", "Semicap", "USD"),
    "TER": ("Teradyne", "Semicap", "USD"), "6857.T": ("Advantest", "Semicap", "JPY"),
    "8035.T": ("Tokyo Electron", "Semicap", "JPY"),
    "VRT": ("Vertiv", "Power/DC infra", "USD"), "ETN": ("Eaton", "Power/DC infra", "USD"),
    "GEV": ("GE Vernova", "Power/DC infra", "USD"), "CEG": ("Constellation Energy", "Power/DC infra", "USD"),
    "VST": ("Vistra", "Power/DC infra", "USD"), "PWR": ("Quanta Services", "Power/DC infra", "USD"),
    "MSFT": ("Microsoft", "Hyperscale/Cloud", "USD"), "GOOGL": ("Alphabet", "Hyperscale/Cloud", "USD"),
    "AMZN": ("Amazon", "Hyperscale/Cloud", "USD"), "META": ("Meta", "Hyperscale/Cloud", "USD"),
    "ORCL": ("Oracle", "Hyperscale/Cloud", "USD"), "CRWV": ("CoreWeave", "Hyperscale/Cloud", "USD"),
    "NBIS": ("Nebius", "Hyperscale/Cloud", "USD"), "IREN": ("IREN", "Hyperscale/Cloud", "USD"),
    "9984.T": ("SoftBank Group", "Hyperscale/Cloud", "JPY"),
    "PLTR": ("Palantir", "Software/Apps", "USD"), "APP": ("AppLovin", "Software/Apps", "USD"),
}
FX = {"KRW": "KRW=X", "JPY": "JPY=X", "TWD": "TWD=X"}  # local currency per USD


def yf_close(tickers: list[str], start: str, end: str) -> pd.DataFrame:
    """Split-adjusted daily closes (no dividend adjustment), one column per ticker."""
    raw = yf.download(tickers, start=start, end=end, interval="1d", auto_adjust=False,
                      progress=False, group_by="ticker", threads=True)
    out = {}
    for t in tickers:
        try:
            s = raw[t]["Close"].dropna()
        except KeyError:
            continue
        if len(s):
            out[t] = s
    df = pd.DataFrame(out)
    df.index = pd.to_datetime(df.index).tz_localize(None)
    return df.sort_index()


def cmu_raw(symbols: list[str]) -> dict[str, pd.DataFrame]:
    """Raw daily rows (date, close, volume, open, low, high) from the CMU archive."""
    CACHE.mkdir(parents=True, exist_ok=True)
    tar_path = CACHE / "history.tar.gz"
    if not tar_path.exists():
        print(f"downloading {CMU_URL} -> {tar_path}", file=sys.stderr)
        urllib.request.urlretrieve(CMU_URL, tar_path)
    wanted = {f"history/{s}.csv": s for s in symbols}
    frames = {}
    with tarfile.open(tar_path, "r:gz") as tf:
        for member in tf:
            sym = wanted.get(member.name)
            if sym is None or not member.isfile():
                continue
            text = tf.extractfile(member).read().decode("utf-8", errors="replace")
            df = pd.read_csv(io.StringIO(text), comment="#", header=None,
                             names=["date", "close", "volume", "open", "low", "high"])
            df["date"] = pd.to_datetime(df["date"], errors="coerce")
            df = df.dropna(subset=["date", "close"]).drop_duplicates("date").sort_values("date")
            frames[sym] = df[df["close"] > 0].set_index("date")
    return frames


def split_adjust(close: pd.Series, splits: list[tuple[pd.Timestamp, float]]) -> pd.Series:
    """Express raw closes in the latest share basis.

    Each split date is snapped to the trading day within +/-3 sessions whose
    close/prior-close ratio is nearest 1/ratio, because sources disagree by a
    day on effective vs. payable dates.
    """
    close = close.astype(float)
    adj = close.copy()
    gap = close / close.shift(1)
    for when, ratio in splits:
        pos = close.index.searchsorted(when)
        window = close.index[max(pos - 3, 1): pos + 4]
        if len(window) == 0:
            continue
        best = min(window, key=lambda d: abs(np.log(gap.loc[d] * ratio)))
        adj.loc[adj.index < best] /= ratio
    return adj


def main() -> None:
    DATA.mkdir(exist_ok=True)
    end = (pd.Timestamp.today() + pd.Timedelta(days=1)).strftime("%Y-%m-%d")

    idx = yf_close(list(INDICES), "1994-01-01", end)
    idx.to_csv(DATA / "index_daily.csv", float_format="%.4f")
    print("indices", idx.shape, idx.index.min().date(), idx.index.max().date())

    dc_yf = yf_close(list(DOTCOM_YF), "1994-06-01", "2004-01-31")
    print("dotcom (yahoo)", dc_yf.shape, "missing:", sorted(set(DOTCOM_YF) - set(dc_yf.columns)))

    raw = cmu_raw(sorted(set(DOTCOM_CMU) | set(CMU_VALIDATE)))

    # Validation: CMU raw + Yahoo split history vs Yahoo adjusted close.
    val = []
    for sym in CMU_VALIDATE:
        sp = yf.Ticker(sym).splits
        sp.index = pd.to_datetime(sp.index).tz_localize(None)
        adj = split_adjust(raw[sym]["close"], [(d, r) for d, r in sp.items() if d.year <= 2006])
        both = pd.concat([adj, dc_yf[sym]], axis=1, keys=["cmu", "yf"], sort=True).loc["1995":"2003"].dropna()
        ratio = both["cmu"] / both["yf"]
        dev = (ratio / ratio.median() - 1).abs()
        val.append({"ticker": sym, "days": len(both), "median_abs_dev_pct": dev.median() * 100,
                    "p99_abs_dev_pct": dev.quantile(0.99) * 100, "max_abs_dev_pct": dev.max() * 100,
                    "days_off_by_more_than_2pct": int((dev > 0.02).sum())})
    pd.DataFrame(val).to_csv(DATA / "cmu_validation.csv", index=False, float_format="%.3f")

    cmu_adj = {}
    for sym, splits in SPLITS_CMU.items():
        cmu_adj[sym] = split_adjust(raw[sym]["close"], [(pd.Timestamp(d), r) for d, r, _ in splits])
    cmu_part = pd.DataFrame(cmu_adj).loc["1994-06-01":"2004-01-31"]
    dotcom = pd.concat([dc_yf, cmu_part], axis=1, sort=True).sort_index()
    dotcom.to_csv(DATA / "dotcom_daily.csv", float_format="%.5f")
    pd.DataFrame([{"ticker": t, "date": d, "ratio": r, "source": s}
                  for t, rows in SPLITS_CMU.items() for d, r, s in rows]).to_csv(
        DATA / "cmu_split_table.csv", index=False)
    print("dotcom combined", dotcom.shape)

    ai_local = yf_close(list(AI), "2021-12-01", end)
    fx = yf_close(list(FX.values()), "2021-12-01", end)
    fx.columns = [c.replace("=X", "") for c in fx.columns]
    ai_usd = ai_local.copy()
    for t, (_, _, ccy) in AI.items():
        if t in ai_usd and ccy != "USD":
            ai_usd[t] = ai_usd[t] / fx[ccy].reindex(ai_usd.index).ffill()
    ai_local.to_csv(DATA / "ai_daily_local.csv", float_format="%.4f")
    ai_usd.to_csv(DATA / "ai_daily_usd.csv", float_format="%.5f")
    fx.to_csv(DATA / "fx_daily.csv", float_format="%.4f")
    print("ai", ai_local.shape, "missing:", sorted(set(AI) - set(ai_local.columns)))

    rows = []
    for t in AI:
        try:
            s = yf.Ticker(t).splits
        except Exception:
            continue
        for dt, ratio in s.items():
            dt = pd.Timestamp(dt).tz_localize(None)
            if dt >= pd.Timestamp("2022-01-01"):
                rows.append({"ticker": t, "date": dt.date(), "ratio": ratio})
    pd.DataFrame(rows).to_csv(DATA / "ai_splits.csv", index=False)


if __name__ == "__main__":
    main()
