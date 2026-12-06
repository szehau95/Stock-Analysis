"""Calibrate the cost of the 2x fund (and check the 1x / -1x models) against the real ETFs.

Method: build the frictionless calendar-day 2x index from BTC's daily closes, compare it with
the actual fund over the fund's whole life, and solve for the annual drag that closes the gap.
The funds' prices (weekly closes from TradingView) are split-adjusted only, and BITX, BITU and
BITI pay distributions (BITX and BITU about 1% of their value a month through 2024-25, BITU 20%
in December 2025), so each price series is first turned into a total return by adding back the
distributions in data/etf_distributions.json.  Two versions of the 2x cost:
  flat  - one constant annual drag
  state - fee + T-bill + 2 x (c0 + expected perp funding given distance above the 200-day);
          c0 is solved so the model matches the fund's total return over its life.
The fit on price-only closes (which counts every distribution as a loss) is kept for comparison.
"""
from __future__ import annotations

import json

import numpy as np
import pandas as pd

from engine import DATA, load_data, add_indicators, expected_funding, CostModel, instrument_indices

df = add_indicators(load_data())
etf = json.load(open(DATA / "etf_weekly.json"))
dist = json.load(open(DATA / "etf_distributions.json"))


def fund_series(name):
    """Weekly closes dated on the Friday of each bar's week (the BITI bars are labelled Tuesday)."""
    ws = pd.to_datetime(etf[name]["week_start"])
    monday = ws - pd.to_timedelta(ws.dayofweek, unit="D")
    s = pd.Series(etf[name]["close"], index=monday + pd.Timedelta(days=4))
    return s[s.index <= df.index.max()]


def total_return(name, s):
    """Price closes -> total-return index, adding back each distribution in its ex-date's week."""
    d = pd.Series({pd.Timestamp(x): a for x, a in dist.get(name, [])}, dtype=float)
    if d.empty:                       # IBIT is a grantor trust and pays nothing
        return s.copy(), 0.0
    paid = pd.Series(0.0, index=s.index)
    for ex, amt in d.items():
        wk = s.index[s.index >= ex]
        if len(wk) and wk[0] > s.index[0]:
            paid[wk[0]] += amt
    tr = (s + paid) / s.shift(1)
    return tr.fillna(1.0).cumprod() * s.iloc[0], float(d[(d.index > s.index[0]) & (d.index <= s.index[-1])].sum())


out = {}
# --- funding vs distance (knots used by engine.expected_funding) ---------------------------
d = df.dropna(subset=["funding", "dist"])
bins = [-1, -0.2, 0, 0.2, 0.4, 0.7, 10]
tab = d.groupby(pd.cut(d["dist"], bins))[["dist", "funding"]].mean()
tab["days"] = d.groupby(pd.cut(d["dist"], bins)).size()
print("Perp funding by distance above the 200-day (Deribit 2019-2026):")
print(tab.round(3))
out["funding_by_dist"] = {str(k): dict(dist=float(v["dist"]), funding=float(v["funding"]), days=int(v["days"]))
                          for k, v in tab.iterrows()}


def solve(name, lev, fee, s):
    a, b = s.index[0], s.index[-1]
    m = (df.index > a) & (df.index <= b)
    r = df.loc[m, "ret"]
    sim = float(np.prod(1 + lev * r.values))
    yrs = (b - a).days / 365.25
    gap = np.log(sim) - np.log(s.iloc[-1] / s.iloc[0])      # >0 = fund lagged the frictionless index
    res = dict(start=str(a.date()), end=str(b.date()), years=round(yrs, 2), fund_return=float(s.iloc[-1] / s.iloc[0] - 1),
               frictionless_return=sim - 1, flat_drag=float(gap / yrs))
    if lev == 2:
        # solve c0 for the state model: sum(drag_t)/365 == gap
        rf = df.loc[m, "rf"].values
        f = expected_funding(df["dist200"].shift(1)).loc[m].values
        base = (fee + rf + 2 * f).sum() / 365
        res["c0"] = float((gap - base) / (2 * m.sum() / 365))
        res["avg_funding_hat"] = float(f.mean())
        res["avg_rf"] = float(rf.mean())
    return res


series = {}
for name, lev, fee in [("BITX", 2, 0.0185), ("BITU", 2, 0.0095), ("IBIT", 1, 0.0025), ("BITI", -1, 0.0095)]:
    px = fund_series(name)
    tr, paid = total_return(name, px)
    series[name] = tr
    res = solve(name, lev, fee, tr)
    po = solve(name, lev, fee, px)
    res["distributions_paid"] = paid
    res["price_only"] = {k: po[k] for k in ("fund_return", "flat_drag", "c0") if k in po}
    out[name] = res
    print(name, {k: (round(v, 4) if isinstance(v, float) else v) for k, v in res.items()})

c0 = np.mean([out["BITX"]["c0"], out["BITU"]["c0"]])
flat = np.mean([out["BITX"]["flat_drag"], out["BITU"]["flat_drag"]])
c0_po = np.mean([out["BITX"]["price_only"]["c0"], out["BITU"]["price_only"]["c0"]])
flat_po = np.mean([out["BITX"]["price_only"]["flat_drag"], out["BITU"]["price_only"]["flat_drag"]])
print(f"\nCalibrated on total returns: state-model c0 = {c0:.4f}; flat drag = {flat:.4f}")
print(f"(price-only fit, for comparison: c0 = {c0_po:.4f}; flat drag = {flat_po:.4f})")
out["calibrated"] = dict(c0=float(c0), flat=float(flat), inv_drag=float(out["BITI"]["flat_drag"]),
                         price_only_c0=float(c0_po), price_only_flat=float(flat_po))

# Implied average drag of the state model in different market regimes and eras
cm = CostModel(kind="state", c0=c0)
drag = cm.lev_drag(df)
for lo, hi in [(-1, -0.2), (-0.2, 0), (0, 0.2), (0.2, 0.5), (0.5, 1.0), (1.0, 10)]:
    mm = (df["dist"].shift(1) > lo) & (df["dist"].shift(1) <= hi)
    print(f"  state-model drag when {lo:+.1f} < dist <= {hi:+.1f}: {drag[mm].mean():.1%}/yr  ({mm.sum()} days)")
eras = {}
for era in [("2012", "2016"), ("2017", "2019"), ("2020", "2022"), ("2023", "2026")]:
    eras[f"{era[0]}-{era[1]}"] = float(drag.loc[era[0]:era[1]].mean())
    print(f"  average state-model drag {era[0]}-{era[1]}: {eras[f'{era[0]}-{era[1]}']:.1%}/yr")
out["state_drag_by_era"] = eras

# Year-by-year check: the calibrated model's 2x index against each real fund's total return,
# sampled on the same Friday closes (the model uses BTC's 00:00 UTC close, three hours later).
lev_idx = (1 + instrument_indices(df, cm)["lev"]).cumprod()
one_idx = (1 + df["ret"]).cumprod()
by_year = {}
for name in ("BITX", "BITU"):
    tr = series[name]
    mod = lev_idx.reindex(tr.index)
    btc = one_idx.reindex(tr.index)
    rows = {}
    for yr in sorted(set(tr.index.year)):
        w = tr.index[tr.index.year == yr]
        prev = tr.index[tr.index < w[0]]
        t0 = prev[-1] if len(prev) else w[0]
        t1 = w[-1]
        if t1 <= t0:
            continue
        rows[str(yr)] = dict(start=str(t0.date()), end=str(t1.date()),
                             fund=float(tr[t1] / tr[t0] - 1), model=float(mod[t1] / mod[t0] - 1),
                             btc=float(btc[t1] / btc[t0] - 1))
    rows["life"] = dict(start=str(tr.index[0].date()), end=str(tr.index[-1].date()),
                        fund=float(tr.iloc[-1] / tr.iloc[0] - 1), model=float(mod.iloc[-1] / mod.iloc[0] - 1),
                        btc=float(btc.iloc[-1] / btc.iloc[0] - 1))
    by_year[name] = rows
    print(name, "fund vs model 2x by year:",
          {k: (round(v["fund"], 3), round(v["model"], 3)) for k, v in rows.items()})
out["by_year"] = by_year
json.dump(out, open(DATA / "cost_calibration.json", "w"), indent=1, default=str)
