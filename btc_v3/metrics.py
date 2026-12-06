"""Scorecard metrics, in the same terms as the v3 guide."""
from __future__ import annotations

import numpy as np
import pandas as pd


def cagr(eq: pd.Series) -> float:
    yrs = (eq.index[-1] - eq.index[0]).days / 365.25
    return (eq.iloc[-1] / eq.iloc[0]) ** (1 / yrs) - 1 if yrs > 0 else np.nan


def max_dd(eq: pd.Series):
    peak = eq.cummax()
    dd = eq / peak - 1
    t = dd.idxmin()
    p = eq.loc[:t].idxmax()
    return float(dd.min()), p, t


def drawdowns(eq: pd.Series, thresh=-0.10) -> pd.DataFrame:
    """Every fall of `thresh` or more: peak, bottom, depth, recovery date."""
    peak_val = eq.iloc[0]; peak_dt = eq.index[0]
    out = []
    in_dd = False
    trough_val = None; trough_dt = None
    for dt, v in eq.items():
        if v >= peak_val:
            if in_dd and trough_val / peak_val - 1 <= thresh:
                out.append(dict(peak=peak_dt, bottom=trough_dt, depth=trough_val / peak_val - 1, recovered=dt))
            in_dd = False
            peak_val, peak_dt = v, dt
            trough_val, trough_dt = v, dt
        else:
            if not in_dd:
                in_dd = True; trough_val, trough_dt = v, dt
            if v < trough_val:
                trough_val, trough_dt = v, dt
    if in_dd and trough_val / peak_val - 1 <= thresh:
        out.append(dict(peak=peak_dt, bottom=trough_dt, depth=trough_val / peak_val - 1, recovered=pd.NaT))
    return pd.DataFrame(out)


def worst_window(eq: pd.Series, days: int) -> float:
    s = eq.asfreq("D").ffill()
    r = s / s.shift(days) - 1
    return float(r.min()) if r.notna().any() else np.nan


def yearly(eq: pd.Series) -> pd.Series:
    s = eq.groupby(eq.index.year).last()
    first = eq.iloc[0]
    prev = s.shift(1)
    prev.iloc[0] = first
    return s / prev - 1


def sharpe(eq: pd.Series, rf: pd.Series | None = None) -> float:
    r = eq.pct_change().dropna()
    if rf is not None:
        r = r - rf.reindex(r.index).fillna(0) / 365
    return float(r.mean() / r.std() * np.sqrt(365)) if r.std() > 0 else np.nan


def scorecard(eq: pd.Series, rf: pd.Series | None = None, state: pd.Series | None = None) -> dict:
    dd, p, t = max_dd(eq)
    yr = yearly(eq)
    out = dict(
        start=eq.index[0].date(), end=eq.index[-1].date(),
        end_value=float(eq.iloc[-1]), multiple=float(eq.iloc[-1] / eq.iloc[0]),
        cagr=cagr(eq), max_dd=dd, dd_peak=p.date(), dd_bottom=t.date(),
        worst_12m=worst_window(eq, 365), worst_3y=worst_window(eq, 3 * 365),
        losing_years=int((yr < 0).sum()), years=int(len(yr)),
        sharpe=sharpe(eq, rf), calmar=(cagr(eq) / abs(dd)) if dd < 0 else np.nan,
        vol=float(eq.pct_change().std() * np.sqrt(365)),
    )
    if state is not None:
        st = state.reindex(eq.index)
        out["time_in_market"] = float(st.str.startswith("IN").mean())
        out["time_in_2x"] = float((st == "IN_LEV").mean())
        out["time_bounce"] = float((st == "BOUNCE").mean())
    return out


def fmt_pct(x, d=1):
    return "—" if x is None or (isinstance(x, float) and np.isnan(x)) else f"{x * 100:+.{d}f}%"


def fmt_money(x):
    if x >= 1e9: return f"${x / 1e9:.2f}B"
    if x >= 1e6: return f"${x / 1e6:.2f}M"
    if x >= 1e3: return f"${x / 1e3:.1f}k"
    return f"${x:.0f}"
