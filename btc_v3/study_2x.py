"""The 2x question: what does a 2x Bitcoin fund add to BTC-v3, and at what risk?

Runs BTC-v3 with and without its 2x tier, plus wider and narrower ways of using 2x, on the same
data, engine and fund-cost model as report_data.py.  Then:
  - breaks the difference down by era, halving cycle and calendar year, and by 2x holding period;
  - sweeps the tier's settings and its cost, walks the settings forward (pick on 2012-19, score
    2020-26) and compares 1x and 2x from every monthly start date over 1, 2 and 4 years;
  - replays the tier's 2x weeks since mid-2023 with the real funds (BITX, BITU) at total return.
Writes output/study_2x.json and output/charts/lev2x_*.png.
"""
from __future__ import annotations

import itertools
import json
from dataclasses import replace

import matplotlib
matplotlib.use("Agg")
import matplotlib.dates as mdates
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

from engine import ROOT, CostModel, add_indicators, instrument_indices, load_data, run
from metrics import cagr, max_dd, sharpe, worst_window, yearly
from strategies import BTC_V3, BTC_V3_2X

OUT, CH = ROOT / "output", ROOT / "output" / "charts"
CH.mkdir(parents=True, exist_ok=True)
START = "2012-01-01"
LIVE = "2023-06-30"          # first Friday close of BITX, the first 2x Bitcoin ETF (launched 27 Jun 2023)
df = load_data()
CM = CostModel()
CAL = json.load(open(ROOT / "data" / "cost_calibration.json"))
LAST = df.index[-1]


class MixCost:
    """A share of the trend money in the 2x fund and the rest in 1x, rebalanced daily.  That is the same
    as a daily-reset (1 + share)x fund whose drag is share x the 2x fund's drag + (1 - share) x the 1x fee."""

    def __init__(self, base: CostModel, share: float):
        self.base, self.share, self.lev = base, share, 1.0 + share
        self.fee_1x, self.inv_drag = base.fee_1x, base.inv_drag

    def lev_drag(self, d):
        return self.share * self.base.lev_drag(d) + (1 - self.share) * self.base.fee_1x


def runp(p, cm=CM):
    return run(df, p, cm, START, start_mode="now")


ALL_YEARS = dict(lev_years=(0, 1, 2, 3), pre_q3_lev_block=False)
NO_FILTER = dict(vol_hi=9.0, vol_lo=9.0, stretch_hi=99.0, stretch_lo=98.0)
VARIANTS = [
    ("BTC-v3 (1x)", BTC_V3, CM, "No 2x: the rules as published."),
    ("BTC-v3 + 2x", BTC_V3_2X, CM, "2x when calm (20-day volatility 60% or less; back to 1x above 60%, and up again below 55%) and "
                                     "below 2.0× the 200-day (back up at 1.8×), in the pre-halving year (not Jul–Sep) and the halving year only."),
    ("BTC-v3 + 1.5x", BTC_V3_2X, MixCost(CM, 0.5), "The same tier with half the trend money in the 2x fund and half in 1x."),
    ("2x in all four years", replace(BTC_V3_2X, name="2x in all four years", **ALL_YEARS), CM,
     "The same calm and stretch filters, also allowed in Jan–Sep of the post-halving year. Still none in the risk-off window."),
    ("2x on every entry, no filters", replace(BTC_V3_2X, name="2x on every entry", cycle_lev_block=False, **ALL_YEARS, **NO_FILTER), CM,
     "The 2x fund instead of 1x for every trend position, whatever the volatility, stretch or year."),
]
WINDOWS = [("2012–26", "2011-12-31", None), ("2012–19", "2011-12-31", "2019-12-31"), ("2020–26", "2019-12-31", None),
           ("Since 2x ETFs (Jul 2023)", LIVE, None)]
CYCLES = [("2012–15", "2011-12-31", "2015-12-31"), ("2016–19", "2015-12-31", "2019-12-31"),
          ("2020–23", "2019-12-31", "2023-12-31"), ("2024–26", "2023-12-31", None)]


def stats(r, a, b):
    eq = r.equity.loc[a:b]
    st = r.state.reindex(eq.index)
    dd, p, t = max_dd(eq)
    return dict(cagr=cagr(eq), maxdd=dd, dd_peak=str(p.date()), dd_bottom=str(t.date()),
                worst12=worst_window(eq, 365) if len(eq) > 365 else None, sharpe=sharpe(eq, df["rf"]),
                vol=float(eq.pct_change().std() * np.sqrt(365)), in2x=float((st == "IN_LEV").mean()),
                mult=float(eq.iloc[-1] / eq.iloc[0]))


out = {"as_of": str(LAST.date()), "live_start": LIVE}
res = {}
for name, p, cm, desc in VARIANTS:
    r = runp(p, cm)
    res[name] = r
    yr = yearly(r.equity)
    out.setdefault("variants", []).append(dict(
        name=name, desc=desc, windows={w: stats(r, a, b) for w, a, b in WINDOWS},
        cycles={w: stats(r, a, b) for w, a, b in CYCLES},
        yearly={str(k.year if hasattr(k, "year") else k): float(v) for k, v in yr.items()},
        worst_day=float(r.equity.pct_change().min()), worst_day_date=str(r.equity.pct_change().idxmin().date()),
        worst30=float(worst_window(r.equity, 30))))
    print(f"{name:32s} " + "  ".join(f"{w}: {s['cagr']:6.1%} / {s['maxdd']:6.1%}" for w, s in out["variants"][-1]["windows"].items()))

one, two = res["BTC-v3 (1x)"], res["BTC-v3 + 2x"]

# ---------------------------------------------------------------- where the gain came from
y1, y2 = yearly(one.equity), yearly(two.equity)
rel = ((1 + y2) / (1 + y1) - 1)
rel.index = [k.year if hasattr(k, "year") else int(k) for k in rel.index]
rel = rel[rel.index >= 2012]
logg = np.log1p(rel)
out["year_gain"] = {str(k): float(v) for k, v in rel.items()}
out["log_gain_share"] = {"2012–19": float(logg[logg.index <= 2019].sum() / logg.sum()),
                         "2020–26": float(logg[logg.index >= 2020].sum() / logg.sum())}
out["end_ratio"] = float(two.equity.iloc[-1] / one.equity.iloc[-1])

# ---------------------------------------------------------------- every 2x holding period
ins = instrument_indices(add_indicators(df), CM)
lev_i, one_i = (1 + ins["lev"]).cumprod(), (1 + ins["one"]).cumprod()
periods, cur = [], None
for a in two.actions:
    act, d = a["action"], a["date"]
    if act in ("ENTER_LEV", "UP"):
        cur = dict(start=d)
    elif act in ("DOWN", "EXIT") and cur is not None:
        cur.update(end=d, why=a["reason"])
        periods.append(cur); cur = None
if cur is not None:
    cur.update(end=LAST, why="still open"); periods.append(cur)
for p in periods:
    s, e = p["start"], p["end"]
    r2, r1 = float(lev_i[e] / lev_i[s] - 1), float(one_i[e] / one_i[s] - 1)
    p.update(days=int((e - s).days), ret_2x=r2, ret_1x=r1, gain=(1 + r2) / (1 + r1) - 1,
             start=str(s.date()), end=str(e.date()))
out["periods"] = periods
g = pd.Series([p["gain"] for p in periods])
out["periods_summary"] = dict(n=len(periods), days=int(sum(p["days"] for p in periods)), win=float((g > 0).mean()),
                              median=float(g.median()), best=float(g.max()), worst=float(g.min()),
                              n_live=int(sum(p["start"] >= LIVE for p in periods)))
by_y = {}
for p in periods:
    y = p["start"][:4]
    b = by_y.setdefault(y, dict(n=0, days=0, growth=1.0))
    b["n"] += 1; b["days"] += p["days"]; b["growth"] *= 1 + p["gain"]
out["periods_by_year"] = {k: dict(n=v["n"], days=v["days"], gain=v["growth"] - 1) for k, v in by_y.items()}

# 1.5x held the simple way: half in the 2x fund and half in 1x, set at each step-up and not rebalanced
# until the step-down, against the daily-rebalanced 1.5x the backtest uses.
mix = MixCost(CM, 0.5)
mix_i = (1 + instrument_indices(add_indicators(df), mix)["lev"]).cumprod()
g_daily = g_set = 1.0
for p in periods:
    s, e = pd.Timestamp(p["start"]), pd.Timestamp(p["end"])
    g_daily *= float(mix_i[e] / mix_i[s])
    g_set *= float(0.5 * lev_i[e] / lev_i[s] + 0.5 * one_i[e] / one_i[s])
out["mix_rebalance"] = dict(daily=g_daily - 1, set_at_step_up=g_set - 1, gap=g_set / g_daily - 1)
print("1.5x over all 2x periods: daily rebalanced %.1f%%, set at step-up %.1f%%" % ((g_daily - 1) * 100, (g_set - 1) * 100))


# ---------------------------------------------------------------- settings and costs
def row(group, name, p, cm=CM):
    r = runp(p, cm)
    full, recent = stats(r, "2011-12-31", None), stats(r, "2019-12-31", None)
    return dict(group=group, name=name, cagr=full["cagr"], maxdd=full["maxdd"], cagr_b=recent["cagr"],
                dd_b=recent["maxdd"], in2x=full["in2x"], sharpe=full["sharpe"])


B = BTC_V3_2X
sens = [row("Base", "BTC-v3 + 2x as published", B)]
for lo, hi in [(0.45, 0.50), (0.50, 0.55), (0.60, 0.65), (0.65, 0.70), (0.75, 0.80)]:
    sens.append(row("Calm filter (20-day volatility)", f"1x above {hi:.0%}, 2x again below {lo:.0%}", replace(B, vol_lo=lo, vol_hi=hi)))
sens.append(row("Calm filter (20-day volatility)", "none", replace(B, vol_lo=9.0, vol_hi=9.0)))
for hi, lo in [(1.5, 1.4), (1.8, 1.6), (2.4, 2.2), (3.0, 2.7)]:
    sens.append(row("Stretch filter (× the 200-day)", f"1x at {hi:.1f}×, 2x again below {lo:.1f}×", replace(B, stretch_hi=hi - 1, stretch_lo=lo - 1)))
sens.append(row("Stretch filter (× the 200-day)", "none", replace(B, stretch_hi=99.0, stretch_lo=98.0)))
for nm, kw in [("halving year only", dict(lev_years=(0,))), ("pre-halving year only (not Jul–Sep)", dict(lev_years=(3,))),
               ("also Jul–Sep of the pre-halving year", dict(pre_q3_lev_block=False)),
               ("also Jan–Sep of the post-halving year", dict(lev_years=(0, 1, 3)))]:
    sens.append(row("Years allowed", nm, replace(B, **kw)))
out["sensitivity"] = sens

CM_BITU = CostModel(fee_lev=0.0095, c0=CAL["BITU"]["c0"])
CM_BITX = CostModel(fee_lev=0.0185, c0=CAL["BITX"]["c0"])
costs = [row("Cost", "Base: fund cost by market state (average of BITX and BITU)", B),
         row("Cost", "At BITU's own cost (0.95% fee)", B, CM_BITU),
         row("Cost", "At BITX's own cost (1.85% fee)", B, CM_BITX),
         row("Cost", "Fund cost ×1.5", B, CostModel(stress=1.5)),
         row("Cost", "Fund cost ×2", B, CostModel(stress=2.0)),
         row("Cost", "Cost fitted to fund prices without their distributions", B, CostModel(c0=CAL["calibrated"]["price_only_c0"])),
         row("Cost", "Margin loan at T-bill + 1.5% instead of a fund", B, CostModel(kind="margin")),
         row("Cost", "Orders one day later", replace(B, lag=1))]
out["costs"] = costs
print("sensitivity and cost rows done")

# ---------------------------------------------------------------- walk-forward of the 2x settings
vols = [(0.45, 0.50), (0.50, 0.55), (0.55, 0.60), (0.60, 0.65), (0.65, 0.70), (9.0, 9.0)]
strs = [(0.5, 0.4), (0.8, 0.6), (1.0, 0.8), (1.4, 1.2), (2.0, 1.7), (99.0, 98.0)]
yrs = [((0, 3), True), ((0, 3), False), ((0, 1, 3), True), ((0,), True), ((3,), True)]
base_a = stats(one, "2011-12-31", "2019-12-31")
base_b = stats(one, "2019-12-31", None)
grid = []
for (vlo, vhi), (shi, slo), (ly, q3) in itertools.product(vols, strs, yrs):
    p = replace(B, vol_lo=vlo, vol_hi=vhi, stretch_hi=shi, stretch_lo=slo, lev_years=ly, pre_q3_lev_block=q3)
    r = runp(p)
    a, b = stats(r, "2011-12-31", "2019-12-31"), stats(r, "2019-12-31", None)
    grid.append(dict(vol=f"{vlo:.0%}/{vhi:.0%}" if vlo < 5 else "none", stretch=f"{shi + 1:.1f}×" if shi < 50 else "none",
                     years="+".join({0: "halving", 1: "post", 3: "pre"}[k] for k in ly) + ("" if q3 else " incl. Q3"),
                     cagrA=a["cagr"], ddA=a["maxdd"], cagrB=b["cagr"], ddB=b["maxdd"],
                     is_base=(vlo, vhi, shi, slo, ly, q3) == (0.55, 0.60, 1.0, 0.8, (0, 3), True)))
G = pd.DataFrame(grid)
pick = G.loc[G["cagrA"].idxmax()]
base_row = G[G["is_base"]].iloc[0]
out["walk_forward"] = dict(
    n=len(G), pick=pick.to_dict(), base=base_row.to_dict(),
    one_x_A=base_a["cagr"], one_x_B=base_b["cagr"], one_x_ddB=base_b["maxdd"],
    share_beat_1x_B=float((G["cagrB"] > base_b["cagr"]).mean()),
    share_deeper_dd_B=float((G["ddB"] < base_b["maxdd"]).mean()),
    median_cagrB=float(G["cagrB"].median()), p10_cagrB=float(G["cagrB"].quantile(0.1)),
    median_ddB=float(G["ddB"].median()), rank_corr=float(G["cagrA"].rank().corr(G["cagrB"].rank())),
    base_rank_B=int((G["cagrB"] > base_row["cagrB"]).sum() + 1))
print("walk-forward done:", len(G), "settings")

# ---------------------------------------------------------------- every monthly start date
roll = {}
e1, e2 = one.equity, two.equity
starts = pd.date_range("2012-01-01", LAST, freq="MS")
for yrs_h in (1, 2, 4):
    gains = []
    for s in starts:
        e = s + pd.DateOffset(years=yrs_h)
        if e > LAST:
            break
        a1, b1 = e1.asof(s), e1.asof(e)
        a2, b2 = e2.asof(s), e2.asof(e)
        gains.append(dict(start=str(s.date()), r1=b1 / a1 - 1, r2=b2 / a2 - 1))
    gg = pd.DataFrame(gains)
    gg["gain"] = (1 + gg["r2"]) / (1 + gg["r1"]) - 1
    worst = gg.loc[gg["gain"].idxmin()]
    roll[f"{yrs_h}y"] = dict(n=len(gg), ahead=float((gg["gain"] > 0.001).mean()), level=float((gg["gain"].abs() <= 0.001).mean()),
                             behind=float((gg["gain"] < -0.001).mean()), median=float(gg["gain"].median()),
                             p10=float(gg["gain"].quantile(0.1)), worst=float(worst["gain"]), worst_start=worst["start"],
                             best=float(gg["gain"].max()))
out["rolling"] = roll

# ---------------------------------------------------------------- the real funds since mid-2023
etf = json.load(open(ROOT / "data" / "etf_weekly.json"))
dist = json.load(open(ROOT / "data" / "etf_distributions.json"))


def fund_tr(name):
    ws = pd.to_datetime(etf[name]["week_start"])
    s = pd.Series(etf[name]["close"], index=ws - pd.to_timedelta(ws.dayofweek, unit="D") + pd.Timedelta(days=4))
    s = s[s.index <= LAST]
    paid = pd.Series(0.0, index=s.index)
    for ex, amt in dist.get(name, []):
        wk = s.index[s.index >= pd.Timestamp(ex)]
        if len(wk) and wk[0] > s.index[0]:
            paid[wk[0]] += amt
    return ((s + paid) / s.shift(1)).fillna(1.0).cumprod()


replay = {}
for fund in ("BITX", "BITU"):
    tr = fund_tr(fund)
    fr = tr.index
    tot = dict(fund=1.0, model=1.0, one=1.0, weeks=0, used=0, skipped=0)
    rows = []
    for p in periods:
        s, e = pd.Timestamp(p["start"]), pd.Timestamp(p["end"])
        if s < fr[0]:
            continue
        a = fr[fr >= s + pd.Timedelta(days=1)]
        b = fr[fr >= e + pd.Timedelta(days=1)]
        if not len(a) or not len(b) or b[0] <= a[0]:
            tot["skipped"] += 1
            continue
        t0, t1 = a[0], b[0]
        rf_, rm, r1 = tr[t1] / tr[t0] - 1, lev_i.asof(t1) / lev_i.asof(t0) - 1, one_i.asof(t1) / one_i.asof(t0) - 1
        tot["fund"] *= 1 + rf_; tot["model"] *= 1 + rm; tot["one"] *= 1 + r1
        tot["weeks"] += int((t1 - t0).days / 7); tot["used"] += 1
        rows.append(dict(signal=f"{p['start']} → {p['end']}", weeks=f"{t0.date()} → {t1.date()}", fund=float(rf_), model=float(rm), one=float(r1)))
    replay[fund] = dict(rows=rows, fund=tot["fund"] - 1, model=tot["model"] - 1, one=tot["one"] - 1,
                        weeks=tot["weeks"], used=tot["used"], skipped=tot["skipped"], first=str(fr[0].date()))
out["real_fund"] = dict(by_year=CAL["by_year"], replay=replay,
                        drag=dict(BITX=CAL["BITX"]["flat_drag"], BITU=CAL["BITU"]["flat_drag"],
                                  BITX_price_only=CAL["BITX"]["price_only"]["flat_drag"],
                                  BITU_price_only=CAL["BITU"]["price_only"]["flat_drag"],
                                  BITX_paid=CAL["BITX"]["distributions_paid"], BITU_paid=CAL["BITU"]["distributions_paid"],
                                  BITX_return=CAL["BITX"]["fund_return"], BITX_btc=CAL["by_year"]["BITX"]["life"]["btc"]))
print("real-fund replay:", {k: (round(v["fund"], 3), round(v["model"], 3), round(v["one"], 3), v["used"], v["skipped"]) for k, v in replay.items()})

# ---------------------------------------------------------------- charts
S1, S2 = "#257de0", "#f47230"
INK, INK2, GRID = "#191919", "#666666", "#e6e6e6"
POS, NEG = "#2370cd", "#dc3c3d"
plt.rcParams.update({
    "font.family": "DejaVu Sans", "font.size": 10, "axes.edgecolor": GRID, "axes.labelcolor": INK2,
    "xtick.color": INK2, "ytick.color": INK2, "axes.grid": True, "grid.color": GRID, "grid.linewidth": 0.6,
    "axes.spines.top": False, "axes.spines.right": False, "axes.titleweight": "bold", "axes.titlesize": 11,
    "axes.titlecolor": INK, "axes.titlelocation": "left", "legend.frameon": False, "savefig.dpi": 200,
    "savefig.bbox": "tight", "lines.linewidth": 1.6})

fig, ax = plt.subplots(figsize=(11, 3.8))
yrs_ = list(rel.index)
vals = rel.values * 100
ax.bar(yrs_, vals, width=0.72, color=[POS if v >= 0 else NEG for v in vals], zorder=3)
ax.axhline(0, color=INK2, lw=0.8, zorder=4)
for x, v in zip(yrs_, vals):
    if abs(v) >= 5:
        ax.annotate(f"{v:+.0f}%", (x, v), xytext=(0, 4 if v >= 0 else -12), textcoords="offset points",
                    ha="center", fontsize=8.5, color=INK)
ax.set_xticks(yrs_)
ax.set_xticklabels([str(y) for y in yrs_], fontsize=8.5)
ax.yaxis.set_major_formatter(matplotlib.ticker.FuncFormatter(lambda v, _: f"{v:+.0f}%"))
ax.set_ylim(min(vals.min() - 8, -10), vals.max() + 14)
ax.grid(axis="x", visible=False)
ax.set_title("How much more BTC-v3 + 2x ended each year with than BTC-v3 (1x), both starting the year level")
fig.savefig(CH / "lev2x_years.png", facecolor="white"); plt.close(fig)

fig, ax = plt.subplots(figsize=(11, 3.6))
for r, nm, col in ((one, "BTC-v3 (1x)", S1), (two, "BTC-v3 + 2x", S2)):
    eq = r.equity.loc["2019-12-31":]
    ddc = eq / eq.cummax() - 1
    ax.plot(ddc.index, ddc.values * 100, color=col, lw=1.4, label=nm)
    lo = ddc.idxmin()
    ax.annotate(f"{nm}: {ddc.min():.0%} ({lo:%b %Y})".replace(": -", ": −"), (lo, ddc.min() * 100), xytext=(8, -2),
                textcoords="offset points", fontsize=8.5, color=INK, va="top")
ax.yaxis.set_major_formatter(matplotlib.ticker.FuncFormatter(lambda v, _: f"{v:.0f}%".replace("-", "−")))
ax.xaxis.set_major_locator(mdates.YearLocator())
ax.xaxis.set_major_formatter(mdates.DateFormatter("%Y"))
ax.set_ylim(-62, 3)
ax.legend(loc="lower left", ncols=2, fontsize=9)
ax.set_title("Fall from the last peak, 2020–2026 (one line where the two were the same)")
fig.savefig(CH / "lev2x_dd.png", facecolor="white"); plt.close(fig)

json.dump(out, open(OUT / "study_2x.json", "w"), indent=1, default=str)
print("wrote", OUT / "study_2x.json")
