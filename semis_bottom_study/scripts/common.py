"""Shared loaders and indicator definitions for the semis bottom study."""
import pathlib
import numpy as np
import pandas as pd

ROOT = pathlib.Path(__file__).resolve().parents[1]
DATA = ROOT / "data"
ASOF = pd.Timestamp("2026-12-18")          # last complete US session

def load(t):
    df = pd.read_csv(DATA / f"raw_{t.replace('^','idx_')}.csv", index_col=0, parse_dates=True)
    return df.loc[:ASOF]

def rsi_wilder(s: pd.Series, n: int = 14) -> pd.Series:
    """Wilder RSI (TradingView ta.rsi): RMA of gains/losses, seeded with the SMA of the first n changes."""
    s = s.dropna()
    d = s.diff()
    up = d.clip(lower=0.0); dn = (-d).clip(lower=0.0)
    au = np.full(len(s), np.nan); ad = np.full(len(s), np.nan)
    if len(s) <= n:
        return pd.Series(au, index=s.index)
    au[n] = up.iloc[1:n+1].mean(); ad[n] = dn.iloc[1:n+1].mean()
    for i in range(n+1, len(s)):
        au[i] = (au[i-1]*(n-1) + up.iloc[i]) / n
        ad[i] = (ad[i-1]*(n-1) + dn.iloc[i]) / n
    with np.errstate(divide="ignore", invalid="ignore"):
        rs = au / ad
        r = 100 - 100/(1+rs)
    r = np.where(ad == 0, 100.0, r)
    out = pd.Series(r, index=s.index); out.iloc[:n] = np.nan
    return out

def weekly_close(s: pd.Series) -> pd.Series:
    """Last close of each week (week ending Friday; holiday weeks end on the last session)."""
    w = s.resample("W-FRI").last().dropna()
    # index by the actual last session date of the week
    last_dates = s.groupby(pd.Grouper(freq="W-FRI")).apply(lambda x: x.index[-1] if len(x) else pd.NaT).dropna()
    w.index = pd.DatetimeIndex(last_dates.loc[w.index].values)
    return w

def semis_series():
    """SOX index before SOXX's first session (13 Jul 2001), SOXX adjusted close (dividends) after.
    Returns DataFrame with close (spliced, SOXX-scaled), raw SOXX close, volume (SOXX), source."""
    sox = load("^SOX"); soxx = load("SOXX")
    first = soxx.index[0]
    k = soxx.loc[first, "Adj Close"] / sox.loc[first, "Close"]
    pre = sox.loc[:first - pd.Timedelta(days=1), "Close"] * k
    post = soxx["Adj Close"]
    close = pd.concat([pre, post])
    out = pd.DataFrame({"close": close})
    out["src"] = np.where(out.index < first, "SOX", "SOXX")
    out["px"] = soxx["Close"].reindex(out.index)          # plain SOXX price (split-adjusted, no dividends)
    out["vol"] = soxx["Volume"].reindex(out.index)
    out["high"] = (soxx["High"] * soxx["Adj Close"]/soxx["Close"]).reindex(out.index)
    out["low"] = (soxx["Low"] * soxx["Adj Close"]/soxx["Close"]).reindex(out.index)
    return out
