"""Calibrate the cost of the 2x fund (and check the 1x / -1x models) against the real ETFs.

Method: build the frictionless calendar-day 2x index from BTC's daily closes, compare it with
the actual fund over the fund's whole life (weekly closes from TradingView), and solve for the
annual drag that closes the gap.  Two versions:
  flat  - one constant annual drag
  state - fee + T-bill + 2 x (c0 + expected perp funding given distance above the 200-day);
          c0 is solved so the model matches the fund's total return over its life.
"""
from __future__ import annotations

import json

import numpy as np
import pandas as pd

from engine import DATA, load_data, add_indicators, expected_funding, CostModel

df = add_indicators(load_data())
etf = json.load(open(DATA / "etf_weekly.json"))


def fund_series(name):
    s = pd.Series(etf[name]["close"], index=pd.to_datetime(etf[name]["week_start"]) + pd.Timedelta(days=4))
    return s[s.index <= df.index.max()]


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

for name, lev, fee in [("BITX", 2, 0.0185), ("BITU", 2, 0.0095), ("IBIT", 1, 0.0025), ("BITI", -1, 0.0095)]:
    s = fund_series(name)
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
        c0 = (gap - base) / (2 * m.sum() / 365)
        res["c0"] = float(c0)
        res["avg_funding_hat"] = float(f.mean())
        res["avg_rf"] = float(rf.mean())
    out[name] = res
    print(name, {k: (round(v, 4) if isinstance(v, float) else v) for k, v in res.items()})

c0 = np.mean([out["BITX"]["c0"], out["BITU"]["c0"]])
flat = np.mean([out["BITX"]["flat_drag"], out["BITU"]["flat_drag"]])
print(f"\nCalibrated: state-model c0 = {c0:.4f}; flat drag = {flat:.4f}")
out["calibrated"] = dict(c0=float(c0), flat=float(flat))

# Implied average drag of the state model in different market regimes and eras
cm = CostModel(kind="state", c0=c0)
drag = cm.lev_drag(df)
for lo, hi in [(-1, -0.2), (-0.2, 0), (0, 0.2), (0.2, 0.5), (0.5, 1.0), (1.0, 10)]:
    mm = (df["dist"].shift(1) > lo) & (df["dist"].shift(1) <= hi)
    print(f"  state-model drag when {lo:+.1f} < dist <= {hi:+.1f}: {drag[mm].mean():.1%}/yr  ({mm.sum()} days)")
for era in [("2012", "2016"), ("2017", "2019"), ("2020", "2022"), ("2023", "2026")]:
    print(f"  average state-model drag {era[0]}-{era[1]}: {drag.loc[era[0]:era[1]].mean():.1%}/yr")
json.dump(out, open(DATA / "cost_calibration.json", "w"), indent=1, default=str)
