"""Four-year-cycle research: phase labels, cycle anatomy and forward-return tables.

Everything here is computed from the daily dataset with no look-ahead in the labels:
  * cycle year   - halving year / post-halving year / midterm year / pre-halving year
                   (2012-15, 2016-19, 2020-23, 2024-27 line up with the calendar years)
  * valuation    - price vs realized price (MVRV), price vs 200-week average, Mayer multiple
                   (price / 200-day average), fall from the all-time high
  * risk proxy   - a public approximation of a "risk metric": log distance from a 374-day
                   average, scaled by time^0.395 to allow for diminishing returns, then mapped
                   to 0..1 with an expanding (past-only) min/max.  It is NOT Benjamin Cowen's
                   proprietary metric; it is a transparent stand-in for the idea.
Forward returns use the close-to-close change over the next N calendar days.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from engine import HALVINGS, add_indicators, load_data

YEAR_TYPES = ["Halving year", "Post-halving year", "Midterm year", "Pre-halving year"]


def cycle_year(ts: pd.Timestamp) -> str:
    # 2012, 2016, 2020, 2024, 2028 are halving years
    return YEAR_TYPES[(ts.year - 2012) % 4]


def last_halving(ts: pd.Timestamp):
    past = [h for h in HALVINGS if h <= ts]
    return past[-1] if past else None


def risk_proxy(close: pd.Series, ma=374, power=0.395, warmup=730) -> pd.Series:
    """Expanding-normalised risk proxy (0 = historically cheapest, 1 = hottest so far)."""
    t = np.arange(1, len(close) + 1, dtype=float)
    raw = (np.log(close) - np.log(close.rolling(ma).mean())) * t ** power
    raw = pd.Series(raw, index=close.index)
    lo = raw.expanding(min_periods=warmup).min()
    hi = raw.expanding(min_periods=warmup).max()
    return ((raw - lo) / (hi - lo)).clip(0, 1)


def label_days(df: pd.DataFrame) -> pd.DataFrame:
    d = add_indicators(df)
    out = pd.DataFrame(index=d.index)
    out["close"] = d["close"]
    out["year_type"] = [cycle_year(t) for t in d.index]
    out["quarter"] = d.index.quarter
    out["phase"] = out["year_type"] + " Q" + out["quarter"].astype(str)
    lh = [last_halving(t) for t in d.index]
    out["days_since_halving"] = [(t - h).days if h is not None else np.nan for t, h in zip(d.index, lh)]
    out["dd_ath"] = d["dd_ath"]
    is_ath = d["close"] >= d["close"].cummax()
    last_ath = pd.Series(np.where(is_ath, d.index.values, np.datetime64("NaT", "ns")), index=d.index).ffill()
    out["days_since_ath"] = (pd.Series(d.index, index=d.index) - last_ath).dt.days
    out["mvrv"] = d["mvrv"]
    out["realized_price"] = d["realized_price"]
    out["p_200w"] = d["close"] / d["sma200w"]
    out["mayer"] = d["close"] / d["sma"]
    out["above_200d"] = d["close"] > d["sma"]
    out["risk"] = risk_proxy(d["close"])
    out["vol"] = d["vol"]
    return out


def add_forward(lab: pd.DataFrame, horizons=(90, 180, 365, 730)) -> pd.DataFrame:
    c = lab["close"]
    for h in horizons:
        lab[f"fwd_{h}"] = c.shift(-h) / c - 1
    # worst fall from today's price over the next 365 days, and best rise
    arr = c.values
    n = len(arr)
    mn = np.full(n, np.nan); mx = np.full(n, np.nan)
    for i in range(n - 365):
        w = arr[i + 1:i + 366]
        mn[i] = w.min() / arr[i] - 1
        mx[i] = w.max() / arr[i] - 1
    lab["fwd_min_365"] = mn
    lab["fwd_max_365"] = mx
    return lab


def bucket_table(lab: pd.DataFrame, col: str, bins=None, labels=None, start="2013-01-01", end=None,
                 h="fwd_365") -> pd.DataFrame:
    x = lab.loc[start:end].dropna(subset=[h])
    key = pd.cut(x[col], bins=bins, labels=labels) if bins is not None else x[col]
    g = x.groupby(key, observed=True)
    t = pd.DataFrame({
        "days": g.size(),
        "share_of_days": g.size() / len(x),
        "median": g[h].median(),
        "mean": g[h].mean(),
        "pct_positive": g[h].apply(lambda s: (s > 0).mean()),
        "worst": g[h].min(),
        "best": g[h].max(),
        "median_worst_fall_next_yr": g["fwd_min_365"].median(),
        "cycles": g.apply(lambda s: len({last_halving(t) for t in s.index})),
    })
    return t


def cycle_anatomy(lab: pd.DataFrame) -> pd.DataFrame:
    """Top and bottom of each halving cycle (daily closes)."""
    c = lab["close"]
    rows = []
    windows = [  # (cycle name, window to look for the top, window to look for the bottom)
        ("2011", ("2011-01-01", "2011-12-31"), ("2011-06-09", "2012-06-30")),
        ("2013-15", ("2013-06-01", "2014-03-31"), ("2014-01-01", "2015-12-31")),
        ("2017-18", ("2017-06-01", "2018-03-31"), ("2018-01-01", "2019-06-30")),
        ("2021-22", ("2021-06-01", "2022-03-31"), ("2022-01-01", "2023-06-30")),
        ("2025-26", ("2025-06-01", "2026-03-31"), ("2025-10-07", str(c.index[-1].date()))),
    ]
    for name, tw, bw in windows:
        top_dt = c.loc[tw[0]:tw[1]].idxmax()
        b = c.loc[max(pd.Timestamp(bw[0]), top_dt):bw[1]]
        bot_dt = b.idxmin()
        h = last_halving(top_dt)
        rows.append(dict(
            cycle=name, halving=h.date() if h is not None else None,
            top=top_dt.date(), top_price=c[top_dt], top_year_type=cycle_year(top_dt), top_q=f"Q{top_dt.quarter}",
            halving_to_top_days=(top_dt - h).days if h is not None else np.nan,
            top_mvrv=lab.loc[top_dt, "mvrv"], top_mayer=lab.loc[top_dt, "mayer"],
            bottom=bot_dt.date(), bottom_price=c[bot_dt], bottom_year_type=cycle_year(bot_dt), bottom_q=f"Q{bot_dt.quarter}",
            top_to_bottom_days=(bot_dt - top_dt).days, fall=c[bot_dt] / c[top_dt] - 1,
            bottom_mvrv=lab.loc[bot_dt, "mvrv"], bottom_vs_200w=lab.loc[bot_dt, "p_200w"],
            min_mvrv_in_bear=lab.loc[top_dt:bot_dt + pd.Timedelta(days=60), "mvrv"].min(),
            days_below_realized=int((lab.loc[top_dt:bot_dt + pd.Timedelta(days=400), "mvrv"] < 1).sum()),
        ))
    return pd.DataFrame(rows)


if __name__ == "__main__":
    pd.set_option("display.width", 250)
    lab = add_forward(label_days(load_data()))
    print(cycle_anatomy(lab).round(3).to_string(index=False))
