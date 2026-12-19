"""
indicators.py
Builds the daily indicator panel for the semis series (SOX index before 13 Jul 2001, SOXX with dividends after).
Every column is a reading or a boolean condition on that day's close; no look-ahead.
"""
import numpy as np
import pandas as pd
from common import load, rsi_wilder, weekly_close, semis_series, ASOF

BASKET_EXCLUDE = ["QRVO"]          # Yahoo history for QRVO starts 2026-10-02 (data gap) -> excluded

def basket_breadth(index):
    b = pd.read_csv("data/basket_close.csv", index_col=0, parse_dates=True).loc[:ASOF]
    b = b.drop(columns=[c for c in BASKET_EXCLUDE if c in b.columns])
    b = b.reindex(index)
    ok = b.notna() & (b.notna().cumsum() >= 252)             # needs a year of history
    sma50 = b.rolling(50).mean(); sma200 = b.rolling(200).mean()
    hi52 = b.rolling(252, min_periods=252).max(); lo52 = b.rolling(252, min_periods=252).min()
    n = ok.sum(axis=1)
    out = pd.DataFrame(index=index)
    out["br_n"] = n
    out["br_above50"] = ((b > sma50) & ok).sum(axis=1) / n * 100
    out["br_above200"] = ((b > sma200) & ok).sum(axis=1) / n * 100
    out["br_newlow"] = ((b <= lo52) & ok).sum(axis=1) / n * 100      # closing at a 52-week low
    out["br_off40"] = ((b <= 0.6*hi52) & ok).sum(axis=1) / n * 100
    # basket dollar volume vs 50-day average, same names in numerator and denominator (>=252d history)
    dv = pd.read_csv("data/basket_dollar_volume.csv", index_col=0, parse_dates=True).loc[:ASOF]
    dv = dv.drop(columns=[c for c in BASKET_EXCLUDE if c in dv.columns]).reindex(index)
    avg50 = dv.rolling(50, min_periods=50).mean()
    m = ok & dv.notna() & avg50.notna()
    out["bvol_ratio"] = dv.where(m).sum(axis=1) / avg50.where(m).sum(axis=1)
    return out

def panel():
    s = semis_series()
    c = s["close"]; idx = c.index
    p = pd.DataFrame(index=idx)
    p["close"] = c; p["px"] = s["px"]; p["src"] = s["src"]
    p["ret"] = c.pct_change()
    sox = load("^SOX")["Close"].reindex(idx)
    p["sox"] = sox; p["sox_ret"] = sox.pct_change()
    # momentum
    p["rsi"] = rsi_wilder(c)
    wc = weekly_close(c); wr = rsi_wilder(wc)
    p["wrsi"] = wr.reindex(idx).ffill()            # last completed weekly reading (week-end values; mid-week = prior week)
    p["is_weekend"] = idx.isin(wc.index)
    # trend
    p["sma50"] = c.rolling(50).mean(); p["sma200"] = c.rolling(200).mean()
    p["gap50"] = c/p["sma50"] - 1; p["gap200"] = c/p["sma200"] - 1
    p["hi52"] = c.rolling(252, min_periods=1).max(); p["dd52"] = c/p["hi52"] - 1
    p["runmax"] = c.cummax()
    # volatility
    p["vol20"] = p["sox_ret"].rolling(20).std()*np.sqrt(252)*100
    # VIX & term structure
    vix = load("^VIX")["Close"].reindex(idx); p["vix"] = vix
    v3m = load("^VIX3M")["Close"].reindex(idx); p["vix3m"] = v3m; p["vix_ts"] = vix / v3m
    # volume: combined SOXX+SMH dollar volume (2000+), SOXX share volume for the 2026 replication
    soxx = load("SOXX"); smh = load("SMH")
    dv = (soxx["Volume"]*soxx["Close"]).reindex(idx).fillna(0) + (smh["Volume"]*smh["Close"]).reindex(idx).fillna(0)
    dv[dv == 0] = np.nan
    p["dvol"] = dv; p["dvol_ratio"] = dv / dv.rolling(50).mean()
    p["soxx_vol"] = soxx["Volume"].reindex(idx); p["soxx_vol_ratio"] = p["soxx_vol"]/p["soxx_vol"].rolling(50).mean()
    # credit
    baa = pd.read_csv("data/fred_baa10y.csv", index_col=0, parse_dates=True)["BAA10Y"]
    p["baa10y"] = pd.to_numeric(baa, errors="coerce").reindex(idx).ffill()
    # breadth
    p = p.join(basket_breadth(idx))
    return p

def signals(p):
    """Boolean signal columns (fires on the day the condition holds)."""
    c = p["close"]; S = pd.DataFrame(index=p.index)
    S["wrsi35"] = p["is_weekend"] & (p["wrsi"] < 35)
    S["wrsi30"] = p["is_weekend"] & (p["wrsi"] < 30)
    S["rsi30"] = p["rsi"] < 30
    S["rsi25"] = p["rsi"] < 25
    S["gap25"] = p["gap200"] <= -0.25
    S["gap30"] = p["gap200"] <= -0.30
    S["dd40"] = p["dd52"] <= -0.40
    S["vix35"] = p["vix"] >= 35
    S["vix40"] = p["vix"] >= 40
    S["vix_inv"] = p["vix_ts"] >= 1.0                 # VIX above VIX3M (backwardation), 2006+
    # capitulation volume: down day, basket dollar volume >= 2x its 50-day average, 20%+ off the 52-week high
    S["capvol"] = (p["ret"] < 0) & (p["bvol_ratio"] >= 2.0) & (p["dd52"] <= -0.20)
    S["capvol_etf"] = (p["ret"] < 0) & (p["soxx_vol_ratio"] >= 2.0) & (p["dd52"] <= -0.20)   # deck definition (SOXX shares)
    # bullish RSI divergence: new 20-day closing low, prior low (lowest close in t-40..t-5) was oversold (RSI<30),
    # today's close is lower but RSI is higher
    low20 = c <= c.rolling(20).min()
    div = pd.Series(False, index=p.index)
    rs = p["rsi"].values; cv = c.values
    for i in np.where(low20.values)[0]:
        if i < 45: continue
        w = slice(i-40, i-4)
        j = (i-40) + int(np.argmin(cv[w]))
        if cv[i] < cv[j] and rs[j] < 30 and rs[i] > rs[j]:
            div.iloc[i] = True
    S["rsidiv"] = div
    # VIX fading: VIX at least 25% below its highest close of the last 30 sessions, that peak >= 30
    vmax30 = p["vix"].rolling(30).max()
    S["vixfade"] = (vmax30 >= 30) & (p["vix"] <= 0.75*vmax30)
    # breadth washout / thrust
    S["br_lows50"] = p["br_newlow"] >= 50
    S["br_u200_10"] = p["br_above200"] <= 10
    lo50 = p["br_above50"].rolling(15).min()
    S["br_thrust"] = (lo50 <= 15) & (p["br_above50"] >= 75)
    # deck washout set for the checklist marker (6 signs): wRSI<35, dRSI<25, 25% below 200d, VIX>=35, cap vol, divergence
    wash = ["wrsi35","rsi25","gap25","vix35","capvol","rsidiv"]
    recent = pd.DataFrame({k: S[k].rolling(30, min_periods=1).max().astype(bool) for k in wash})
    S["n_wash30"] = recent.sum(axis=1)
    prior10hi = c.shift(1).rolling(10).max()
    S["marker_alt"] = (S["n_wash30"] >= 3) & (c > prior10hi)
    # checklist bottom marker as defined on the 20 Nov deck (reproduces its scoreboard row exactly):
    # 3+ of {weekly RSI<35, 25% below 200-day, VIX>=35, SOXX volume 2x on a down day 20%+ off the high,
    # bullish RSI divergence} within 30 sessions, then a close above the prior 10-day closing high
    w5 = ["wrsi35","gap25","vix35","capvol_etf","rsidiv"]
    rec5 = pd.DataFrame({k: S[k].rolling(30, min_periods=1).max().astype(bool) for k in w5})
    S["n_wash5"] = rec5.sum(axis=1)
    S["marker"] = (S["n_wash5"] >= 3) & (c > prior10hi)
    # follow-through day: +2.5% day on day 4-10 of a rally attempt from the lowest close of the last 25 sessions,
    # attempt low below the 200-day
    lo25_idx = c.rolling(25).apply(lambda x: len(x)-1-np.argmin(x), raw=True)   # sessions since lowest close
    S["ftd"] = (p["ret"] >= 0.025) & (lo25_idx >= 3) & (lo25_idx <= 9) & (c.rolling(25).min() < p["sma200"])
    S["thrust8"] = p["sox_ret"] >= 0.08
    S["above50"] = (c > p["sma50"]) & (c.shift(1) <= p["sma50"].shift(1))
    S["above200"] = (c > p["sma200"]) & (c.shift(1) <= p["sma200"].shift(1))
    return S

if __name__ == "__main__":
    p = panel(); S = signals(p)
    p.to_csv("data/panel.csv"); S.to_csv("data/signals.csv")
    print(p.loc["2026-11-01":, ["close","px","rsi","wrsi","gap200","dd52","vix","vix_ts","dvol_ratio","soxx_vol_ratio","br_above50","br_above200","br_newlow"]].round(3).to_string())
