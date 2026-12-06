"""Compute every number, table and chart used in the BTC-v3 report.

Writes output/results.json and output/charts/*.png.  Run after data_prep.py and calibrate_costs.py.
All strategies start on 31 Dec 2011 with $100,000 in cash and act on the market from 1 Jan 2012.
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

from cycle import YEAR_TYPES, add_forward, bucket_table, cycle_anatomy, label_days
from engine import ROOT, CostModel, Params, add_indicators, buy_hold, load_data, run, risk_proxy
from metrics import cagr, drawdowns, max_dd, scorecard, sharpe, yearly
from strategies import BTC_V3, BTC_V3_2X, BTC_V3_200, LITERAL, ONE_X_140, ONE_X_200, TWO_X_200

OUT = ROOT / "output"
CH = OUT / "charts"
CH.mkdir(parents=True, exist_ok=True)
START = "2012-01-01"
df = load_data()
CM = CostModel()
LAST = df.index[-1]
R = {"as_of": str(LAST.date())}

# ---------------------------------------------------------------- chart style (dataviz palette)
S1, S2, S3, S4, S5 = "#257de0", "#f47230", "#00b894", "#f2a600", "#ee7fac"
INK, INK2, GRID = "#191919", "#666666", "#e6e6e6"
POS, NEG, MID = "#2370cd", "#dc3c3d", "#bdbdbd"
plt.rcParams.update({
    "font.family": "DejaVu Sans", "font.size": 10, "axes.edgecolor": GRID, "axes.labelcolor": INK2,
    "xtick.color": INK2, "ytick.color": INK2, "axes.grid": True, "grid.color": GRID, "grid.linewidth": 0.6,
    "axes.spines.top": False, "axes.spines.right": False, "axes.titleweight": "bold", "axes.titlesize": 11,
    "axes.titlecolor": INK, "axes.titlelocation": "left", "legend.frameon": False, "figure.dpi": 100,
    "savefig.dpi": 200, "savefig.bbox": "tight", "lines.linewidth": 1.6,
})


def save(fig, name):
    fig.savefig(CH / f"{name}.png", facecolor="white")
    plt.close(fig)


def money_axis(ax):
    if ax.get_yscale() == "log":
        lo, hi = ax.get_ylim()
        subs = (1.0, 2.0, 5.0) if hi / lo < 1e3 else (1.0,)
        ax.yaxis.set_major_locator(matplotlib.ticker.LogLocator(base=10, subs=subs))
        ax.yaxis.set_minor_formatter(matplotlib.ticker.NullFormatter())
    ax.yaxis.set_major_formatter(matplotlib.ticker.FuncFormatter(
        lambda v, _: (f"${v/1e9:.0f}B" if v >= 1e9 else f"${v/1e6:.0f}M" if v >= 1e6 else f"${v/1e3:.0f}k" if v >= 1e3 else f"${v:.0f}")))


def f(x, d=4):
    if x is None:
        return None
    if isinstance(x, (pd.Timestamp,)):
        return str(x.date())
    if isinstance(x, (np.floating, float)):
        return None if np.isnan(x) else round(float(x), d)
    if isinstance(x, (np.integer,)):
        return int(x)
    if isinstance(x, (np.bool_,)):
        return bool(x)
    return x


def runp(p, start=START, cm=CM, end=None):
    return run(df, p, cm, start, end, start_mode="now")


# ================================================================ 1. main strategies
STRATS = [BTC_V3, BTC_V3_2X, BTC_V3_200, LITERAL, ONE_X_200, TWO_X_200]
res = {p.name: runp(p) for p in STRATS}
bh = buy_hold(df, "2011-12-31")
EQ = {k: v.equity for k, v in res.items()}
EQ["Buy & hold"] = bh
ORDER = ["BTC-v3", "BTC-v3 + 2x", "BTC-v3 on the 200-day", "v3 copied literally", "1x 2-close (200-day)",
         "2x 2-close (200-day)", "Buy & hold"]


def trade_stats(r):
    done = [t for t in r.trades if "ret" in t]
    if not done:
        return dict(trades=0)
    rets = np.array([t["ret"] for t in done])
    return dict(trades=len(done), win_rate=float((rets > 0).mean()), avg_win=float(rets[rets > 0].mean()) if (rets > 0).any() else None,
                avg_loss=float(rets[rets <= 0].mean()) if (rets <= 0).any() else None, best=float(rets.max()), worst=float(rets.min()))


score = {}
for k in ORDER:
    eq = EQ[k]
    st = res[k].state if k in res else None
    s = scorecard(eq, df["rf"], st)
    s.update(trade_stats(res[k]) if k in res else {})
    s["start"] = str(s["start"]); s["end"] = str(s["end"]); s["dd_peak"] = str(s["dd_peak"]); s["dd_bottom"] = str(s["dd_bottom"])
    score[k] = {kk: f(vv) for kk, vv in s.items()}
R["scorecard"] = score

# eras and halving cycles
SEGS = [("2012–15", "2011-12-31", "2015-12-31"), ("2016–19", "2015-12-31", "2019-12-31"),
        ("2020–23", "2019-12-31", "2023-12-31"), ("2024–26", "2023-12-31", None),
        ("2012–19", "2011-12-31", "2019-12-31"), ("2020–26", "2019-12-31", None)]
seg = {}
for k in ORDER:
    seg[k] = {}
    for nm, a, b in SEGS:
        e = EQ[k].loc[a:b]
        d_, p_, t_ = max_dd(e)
        seg[k][nm] = dict(total=f(e.iloc[-1] / e.iloc[0] - 1), cagr=f(cagr(e)), maxdd=f(d_),
                          dd_peak=str(p_.date()), dd_bottom=str(t_.date()))
R["segments"] = seg
R["yearly"] = {k: {str(y): f(v) for y, v in yearly(EQ[k]).items()} for k in ORDER}

# every fall of 20% or more (BTC-v3) and of 50% or more (buy & hold)
def dd_rows(eq, th):
    t = drawdowns(eq, th)
    out = []
    for _, r_ in t.iterrows():
        rec = r_["recovered"]
        out.append(dict(peak=str(r_["peak"].date()), bottom=str(r_["bottom"].date()), depth=f(r_["depth"]),
                        recovered=str(rec.date()) if pd.notna(rec) else None,
                        days_down=int((r_["bottom"] - r_["peak"]).days),
                        days_to_recover=int((rec - r_["peak"]).days) if pd.notna(rec) else None))
    return out


R["falls"] = {"BTC-v3": dd_rows(EQ["BTC-v3"], -0.20), "BTC-v3 + 2x": dd_rows(EQ["BTC-v3 + 2x"], -0.20),
              "Buy & hold": dd_rows(EQ["Buy & hold"], -0.50)}

# ================================================================ 2. rolling and worst-timed starts
roll = []
starts = [f"{y}-01-01" for y in range(2012, 2026)] + ["2013-12-04", "2017-12-16", "2021-11-08", "2025-10-06"]
for s0 in starts:
    rowd = {"start": s0}
    for p in [BTC_V3, BTC_V3_2X, ONE_X_200]:
        e = runp(p, s0).equity
        rowd[p.name] = dict(cagr=f(cagr(e)), maxdd=f(max_dd(e)[0]), mult=f(e.iloc[-1] / e.iloc[0]))
    e = buy_hold(df, (pd.Timestamp(s0) - pd.Timedelta(days=1)).strftime("%Y-%m-%d"))
    rowd["Buy & hold"] = dict(cagr=f(cagr(e)), maxdd=f(max_dd(e)[0]), mult=f(e.iloc[-1] / e.iloc[0]))
    roll.append(rowd)
R["rolling_starts"] = roll

# ================================================================ 3. what each piece adds
def pack(name, r, note=""):
    eq = r.equity
    s = scorecard(eq, df["rf"], r.state)
    a = eq.loc[:"2019-12-31"]; b = eq.loc["2019-12-31":]
    return dict(name=name, note=note, end=f(s["end_value"]), cagr=f(s["cagr"]), maxdd=f(s["max_dd"]), worst12=f(s["worst_12m"]),
                sharpe=f(s["sharpe"]), cagr_a=f(cagr(a)), dd_a=f(max_dd(a)[0]), cagr_b=f(cagr(b)), dd_b=f(max_dd(b)[0]),
                in_mkt=f(s.get("time_in_market")), in_2x=f(s.get("time_in_2x")))


L1 = ONE_X_140
L2 = replace(L1, cycle_entry_block=True)
L3 = replace(L2, trim_metric="mayer", trim_levels=(2.4, 3.0), trim_post_only=False)
ladder = [pack("1x 2-close on the 140-day", runp(L1), "trend only"),
          pack("+ cycle window", runp(L2), "no new buys Q4 post-halving year to end of midterm year"),
          pack("+ stretched: sell a third at 2.4x and 3.0x the 200-day", runp(L3), ""),
          pack("+ accumulation in a mature bear = BTC-v3", runp(BTC_V3), ""),
          pack("+ 2x tier: calm, early in the cycle = BTC-v3 + 2x", runp(BTC_V3_2X), "")]
P1 = ONE_X_200
P2 = replace(P1, use_lev=True, stretch_hi=9e9, stretch_lo=9e9)
P3 = replace(P1, use_lev=True)
P4 = replace(P3, use_bank=True)
P5 = replace(P4, use_bounce=True)
P6 = replace(P5, use_hedge=True)
literal_ladder = [pack("1x 2-close on the 200-day", runp(P1)), pack("+ 2x when calm (vol 60%/55%)", runp(P2)),
                  pack("+ stretched step-down (100%/80% above)", runp(P3)), pack("+ bank two-thirds at +75%", runp(P4)),
                  pack("+ bounce trades (RSI-2 < 5)", runp(P5)), pack("+ hedge after 40 days out = v3 copied literally", runp(P6))]
R["ladder"] = ladder
R["literal_ladder"] = literal_ladder

# ================================================================ 4. costs and execution
R["cost_calibration"] = CAL = json.load(open(ROOT / "data" / "cost_calibration.json"))
CM_BITX = CostModel(fee_lev=0.0185, c0=CAL["BITX"]["c0"])          # each fund's own fitted cost
CM_BITU = CostModel(fee_lev=0.0095, c0=CAL["BITU"]["c0"])
CM_PRICE_ONLY = CostModel(c0=CAL["calibrated"]["price_only_c0"])  # the first fit, distributions counted as losses
cost_rows = []
for nm, p, cm in [("BTC-v3, orders at the signal close", BTC_V3, CM), ("BTC-v3, orders one day later", replace(BTC_V3, lag=1), CM),
                  ("BTC-v3, orders two days later", replace(BTC_V3, lag=2), CM),
                  ("BTC-v3, 0.5% a trade", replace(BTC_V3, trade_cost=0.005), CM),
                  ("BTC-v3 + 2x, 2x fund cost by market state (base)", BTC_V3_2X, CM),
                  ("BTC-v3 + 2x, at BITU's own cost", BTC_V3_2X, CM_BITU),
                  ("BTC-v3 + 2x, at BITX's own cost", BTC_V3_2X, CM_BITX),
                  (f"BTC-v3 + 2x, flat {CM.flat:.0%}/yr fund drag", BTC_V3_2X, CostModel(kind="flat")),
                  ("BTC-v3 + 2x, fund drag x1.5", BTC_V3_2X, CostModel(stress=1.5)),
                  ("BTC-v3 + 2x, fund drag x2", BTC_V3_2X, CostModel(stress=2.0)),
                  ("BTC-v3 + 2x, cost fitted to fund prices without distributions", BTC_V3_2X, CM_PRICE_ONLY),
                  ("BTC-v3 + 2x, margin loan at T-bill + 1.5%", BTC_V3_2X, CostModel(kind="margin")),
                  ("BTC-v3 + 2x, orders one day later", replace(BTC_V3_2X, lag=1), CM)]:
    cost_rows.append(pack(nm, runp(p, cm=cm)))
R["costs"] = cost_rows

# ================================================================ 5. parameter robustness
mas = [100, 120, 130, 140, 150, 160, 180, 200, 220, 250, 290]
ma_rows = []
for m in mas:
    a = pack(f"{m}", runp(replace(BTC_V3, ma_len=m)))
    b = pack(f"{m}", runp(replace(ONE_X_200, ma_len=m)))
    ma_rows.append(dict(ma=m, v3=a, plain=b))
R["ma_sweep"] = ma_rows

sens = []
base = BTC_V3
for grp, nm, p in [
    ("Stretched sells", "none", replace(base, trim_metric="")),
    ("Stretched sells", "at 2.0x and 2.4x", replace(base, trim_levels=(2.0, 2.4))),
    ("Stretched sells", "at 3.0x and 4.0x", replace(base, trim_levels=(3.0, 4.0))),
    ("Stretched sells", "sell a quarter each time", replace(base, trim_frac=0.25)),
    ("Stretched sells", "sell half each time", replace(base, trim_frac=0.5)),
    ("Accumulation", "none", replace(base, accum="")),
    ("Accumulation", "over 13 weeks", replace(base, accum_weeks=13)),
    ("Accumulation", "over 52 weeks", replace(base, accum_weeks=52)),
    ("Accumulation", "starts 300 days after the top", replace(base, accum_days=300)),
    ("Accumulation", "starts 420 days after the top", replace(base, accum_days=420)),
    ("Accumulation", "trigger: price below realized price", replace(base, accum="mvrv")),
    ("Accumulation", "trigger: price below 200-week average", replace(base, accum="200w")),
    ("Accumulation", "trigger: second half of midterm year", replace(base, accum="midterm_h2")),
    ("Cycle window", "none", replace(base, cycle_entry_block=False)),
    ("Cycle window", "starts 1 Jul of post-halving year", replace(base, ro_start_month=7)),
    ("Cycle window", "starts 1 Nov of post-halving year", replace(base, ro_start_month=11)),
    ("Cycle window", "ends 30 Sep of midterm year", replace(base, ro_end_month=9)),
    ("Cycle window", "ends 30 Jun of midterm year", replace(base, ro_end_month=6)),
    ("Cycle window", "also exit at 2nd close below the 100-day inside it", replace(base, cycle_exit_ma=100)),
    ("Trend rule", "act on the 1st close", replace(base, confirm=1)),
    ("Trend rule", "act on the 3rd close", replace(base, confirm=3)),
    ("Trend rule", "Cowen's weekly band (20W SMA + 21W EMA, 2 weekly closes)", replace(base, trend_mode="bmsb")),
]:
    sens.append(dict(group=grp, **pack(nm, runp(p))))
R["sensitivity"] = sens

# walk-forward: choose on 2012-19, judge on 2020-26
grid = list(itertools.product([120, 140, 150, 200, 250], [(2.0, 2.4), (2.4, 3.0), (3.0, 4.0)], [13, 26, 52],
                              [300, 365, 420], [(10, 12), (11, 12), (10, 9)]))
wf = []
for ma, tl, aw, ad, (a_, b_) in grid:
    p = replace(BTC_V3, ma_len=ma, trim_levels=tl, accum_weeks=aw, accum_days=ad, ro_start_month=a_, ro_end_month=b_)
    e = runp(p).equity
    A = e.loc[:"2019-12-31"]; B = e.loc["2019-12-31":]
    wf.append(dict(ma=ma, trim=str(tl), aw=aw, ad=ad, win=f"{a_}-{b_}", cagrA=cagr(A), ddA=max_dd(A)[0], cagrB=cagr(B), ddB=max_dd(B)[0]))
W = pd.DataFrame(wf)
W["calA"] = W.cagrA / W.ddA.abs(); W["calB"] = W.cagrB / W.ddB.abs()
pick = W.sort_values("calA", ascending=False).iloc[0]
bhB = bh.loc["2019-12-31":]
dflt = W[(W.ma == 140) & (W.trim == "(2.4, 3.0)") & (W.aw == 26) & (W.ad == 365) & (W.win == "10-12")].iloc[0]
R["walk_forward"] = dict(
    n=len(W), pick={k: f(v) if not isinstance(v, str) else v for k, v in pick.to_dict().items()},
    default={k: f(v) if not isinstance(v, str) else v for k, v in dflt.to_dict().items()},
    median_cagrB=f(W.cagrB.median()), p10_cagrB=f(W.cagrB.quantile(0.1)), p90_cagrB=f(W.cagrB.quantile(0.9)),
    median_ddB=f(W.ddB.median()), worst_ddB=f(W.ddB.min()),
    share_beat_bh_cagr=f((W.cagrB > cagr(bhB)).mean()), share_smaller_dd=f((W.ddB > max_dd(bhB)[0]).mean()),
    bh_cagrB=f(cagr(bhB)), bh_ddB=f(max_dd(bhB)[0]), rank_corr=f(W[["calA", "calB"]].corr(method="spearman").iloc[0, 1]),
    default_pct_calB=f((W.calB < dflt.calB).mean()),
    by_ma={int(m): dict(cagrA=f(g.cagrA.median()), ddA=f(g.ddA.median()), cagrB=f(g.cagrB.median()), ddB=f(g.ddB.median()))
           for m, g in W.groupby("ma")})

# placebo: shift the cycle calendar
plac = []
for sh in [-730, -547, -365, -182, -91, 0, 91, 182, 365, 547, 730]:
    plac.append(dict(shift=sh, **pack(f"{sh:+d}", runp(replace(BTC_V3, cycle_shift=sh)))))
R["placebo"] = plac

# ================================================================ 6. four-year-cycle research
lab = add_forward(label_days(df))
anat = cycle_anatomy(lab)
R["anatomy"] = [{k: f(v) if not isinstance(v, (str,)) else v for k, v in r_.items()} for r_ in
                anat.assign(halving=anat.halving.astype(str), top=anat.top.astype(str), bottom=anat.bottom.astype(str)).to_dict("records")]


def bt(col, bins=None, h="fwd_365", order=None):
    t = bucket_table(lab, col, bins=bins, h=h)
    if order:
        t = t.reindex([o for o in order if o in t.index])
    return [dict(bucket=str(i), **{k: f(v) for k, v in r_.items()}) for i, r_ in t.iterrows()]


phase_order = [f"{y} Q{q}" for y in YEAR_TYPES for q in range(1, 5)]
R["fwd_phase_365"] = bt("phase", order=phase_order)
R["fwd_phase_730"] = bt("phase", h="fwd_730", order=phase_order)
R["fwd_mvrv"] = bt("mvrv", [0, 0.8, 1.0, 1.25, 1.5, 2.0, 2.5, 3.0, 10])
R["fwd_200w"] = bt("p_200w", [0, 0.8, 1.0, 1.25, 1.5, 2.0, 3.0, 5.0, 50])
R["fwd_days_ath"] = bt("days_since_ath", [-1, 30, 90, 180, 270, 365, 450, 540, 720, 3000])
R["fwd_dd_ath"] = bt("dd_ath", [-1, -0.8, -0.7, -0.6, -0.5, -0.4, -0.3, -0.2, -0.1, 0.001])
R["fwd_mayer"] = bt("mayer", [0, 0.6, 0.8, 1.0, 1.2, 1.5, 2.0, 2.4, 3, 20])
R["fwd_halving"] = bt("days_since_halving", [-1, 180, 360, 540, 720, 900, 1080, 1260, 1500])

# Cowen's midterm-year November/December study, replicated
c = df["close"]
mid = []
for y, his in [(2014, 0.24), (2018, 0.86), (2022, 1.51)]:
    nov = c.loc[f"{y}-11"].iloc[-1]; dec = c.loc[f"{y}-12"].iloc[-1]; end = c.loc[f"{y + 1}-12"].iloc[-1]
    mid.append(dict(year=y, nov=f(nov, 2), dec=f(dec, 2), end_next=f(end, 2), gain=f((0.5 / nov + 0.5 / dec) * end - 1),
                    cowen=his, dec_change=f(dec / nov - 1)))
R["cowen_midterm"] = mid
yr = c.groupby(c.index.year).last()
yret = (yr / yr.shift(1) - 1)
R["btc_yearly"] = {str(k): f(v) for k, v in yret.items() if k >= 2011}
R["first_close_100k"] = str(c[c >= 100_000].index[0].date())

# ================================================================ 7. sharpest moves
v3 = res["BTC-v3"]
hold = v3.holdings
expo = (hold[["lev"]].sum(axis=1) * 2 + hold[["one", "vault", "bounce", "acc"]].sum(axis=1)) / hold.sum(axis=1)
v3r = v3.equity.pct_change()
r1 = c.pct_change().loc["2012-01-01":]
worst_days = r1.nsmallest(12)
R["worst_days"] = [dict(date=str(d.date()), btc=f(v), v3=f(v3r.get(d)), exposure=f(expo.shift(1).get(d)),
                        state=str(v3.state.shift(1).get(d))) for d, v in worst_days.items()]
# worst non-overlapping 30-day falls
r30 = (c / c.shift(30) - 1).loc["2012-02-01":]
used = []; w30 = []
for d, v in r30.sort_values().items():
    if any(abs((d - u).days) < 60 for u in used):
        continue
    used.append(d)
    e = v3.equity
    a_ = d - pd.Timedelta(days=30)
    w30.append(dict(start=str(a_.date()), end=str(d.date()), btc=f(v), v3=f(e.loc[d] / e.loc[a_] - 1),
                    v3x=f(EQ["BTC-v3 + 2x"].loc[d] / EQ["BTC-v3 + 2x"].loc[a_] - 1)))
    if len(w30) == 10:
        break
R["worst_30d"] = w30

# ================================================================ 8. drills: every action, cycle by cycle
def drill(r, a, b):
    acts = [x for x in r.actions if pd.Timestamp(a) <= x["date"] <= pd.Timestamp(b)]
    out = []; buf = []
    def flush():
        if buf:
            px = np.array([x["close"] for x in buf]); amt = np.array([x["amount"] for x in buf])
            avg_cost = amt.sum() / (amt / px).sum()   # dollar-weighted: the average price actually paid
            out.append(dict(date=str(buf[0]["date"].date()), date_to=str(buf[-1]["date"].date()), action="ACCUM_BUY",
                            n=len(buf), close=f(avg_cost, 2), lo=f(px.min(), 2), hi=f(px.max(), 2),
                            value_before=f(buf[0]["value_before"], 0), value_after=f(buf[-1].get("value_after", buf[-1]["value_before"]), 0),
                            reason=f"{len(buf)} weekly buys, accumulation zone"))
            buf.clear()
    for x in acts:
        if x["action"] == "ACCUM_BUY":
            buf.append(x); continue
        flush()
        out.append(dict(date=str(x["date"].date()), action=x["action"], close=f(x["close"], 2), value_before=f(x["value_before"], 0),
                        value_after=f(x.get("value_after", x["value_before"]), 0), reason=x["reason"],
                        dist=f(x["dist"]), vol=f(x["vol"])))
    flush()
    e = r.equity.loc[a:b]; bb = c.loc[a:b]
    return dict(actions=out, start_value=f(e.iloc[0], 0), end_value=f(e.iloc[-1], 0), ret=f(e.iloc[-1] / e.iloc[0] - 1),
                btc_ret=f(bb.iloc[-1] / bb.iloc[0] - 1), maxdd=f(max_dd(e)[0]), btc_maxdd=f(max_dd(bb)[0]))


DRILLS = [("2012–15", "2012-01-01", "2015-12-31", "From the 2012 halving year through the Mt. Gox bear to the 2015 low"),
          ("2016–19", "2016-01-01", "2019-12-31", "The 2017 blow-off top, the 2018 midterm bear, the 2019 recovery"),
          ("2020–23", "2020-01-01", "2023-12-31", "Covid crash, the 2021 double top, the 2022 midterm bear, the 2023 recovery"),
          ("2024–26", "2024-01-01", str(LAST.date()), "Halving year, the Oct 2025 top, the 2026 midterm bear (still running)")]
R["drills"] = {nm: dict(title=t, start=a, end=b, v3=drill(res["BTC-v3"], a, b), v3x=drill(res["BTC-v3 + 2x"], a, b))
               for nm, a, b, t in DRILLS}

# ================================================================ 9. where we are now
d = add_indicators(df, 140)
d["sma200"] = c.rolling(200).mean()
now = d.iloc[-1]
ath_dt = c.idxmax()
risk = risk_proxy(c)
st_v3 = res["BTC-v3"]
h = st_v3.holdings.iloc[-1]
acc_buys = [x for x in st_v3.actions if x["action"] == "ACCUM_BUY" and x["date"] >= pd.Timestamp("2026-01-01")]
R["now"] = dict(
    date=str(LAST.date()), close=f(now["close"], 2), sma140=f(now["sma"], 2), sma200=f(now["sma200"], 2),
    sma200w=f(now["sma200w"], 2), sma50w=f(now["sma50w"], 2), realized=f(now["realized_price"], 2), mvrv=f(now["mvrv"]),
    mayer=f(now["close"] / now["sma200"]), vol20=f(now["vol"]), rsi2=f(now["rsi2"]),
    ath=f(c.max(), 2), ath_date=str(ath_dt.date()), dd_ath=f(now["close"] / c.max() - 1), days_since_ath=int((LAST - ath_dt).days),
    days_since_halving=int((LAST - pd.Timestamp("2024-04-20")).days), risk_proxy=f(risk.iloc[-1]),
    v3_state=str(st_v3.state.iloc[-1]), v3_value=f(st_v3.equity.iloc[-1], 0),
    v3_weights={k: f(v / h.sum()) for k, v in h.items() if v > 0},
    v3_peak=f(st_v3.equity.max(), 0), v3_peak_date=str(st_v3.equity.idxmax().date()), v3_dd=f(st_v3.equity.iloc[-1] / st_v3.equity.max() - 1),
    acc_buys=[dict(date=str(x["date"].date()), close=f(x["close"], 2), amount=f(x["amount"], 0)) for x in acc_buys],
    last5=[dict(date=str(i.date()), close=f(v, 2)) for i, v in c.iloc[-8:].items()],
    v3x_state=str(res["BTC-v3 + 2x"].state.iloc[-1]),
)

# ================================================================ 10. charts
def end_label(ax, s, text, color, dy=0):
    ax.annotate(text, xy=(s.index[-1], s.iloc[-1]), xytext=(6, dy), textcoords="offset points", va="center",
                fontsize=9, color=INK)
    ax.plot([s.index[-1]], [s.iloc[-1]], "o", ms=4, color=color)


# growth of $100k
fig, ax = plt.subplots(figsize=(10, 5.2))
for k, col in [("BTC-v3 + 2x", S2), ("BTC-v3", S1), ("Buy & hold", S3), ("v3 copied literally", S4)]:
    ax.plot(EQ[k].index, EQ[k].values, color=col, lw=1.6, label=k)
ax.set_yscale("log"); money_axis(ax)
for k, col, dy in [("BTC-v3 + 2x", S2, 0), ("BTC-v3", S1, 0), ("Buy & hold", S3, 4), ("v3 copied literally", S4, -8)]:
    end_label(ax, EQ[k], f"{k}  ${EQ[k].iloc[-1]/1e6:,.0f}M" if EQ[k].iloc[-1] < 1e9 else f"{k}  ${EQ[k].iloc[-1]/1e9:,.1f}B", col, dy)
ax.set_title("Growth of $100,000 from 1 Jan 2012 (log scale)")
ax.legend(loc="upper left", ncol=2, fontsize=9)
ax.set_xlim(EQ["BTC-v3"].index[0], EQ["BTC-v3"].index[-1] + pd.Timedelta(days=1000))
ax.set_xticks([pd.Timestamp(f"{y}-01-01") for y in range(2012, 2027, 2)])
ax.xaxis.set_major_formatter(mdates.DateFormatter("%Y"))
save(fig, "equity")

# falls from the previous peak
fig, ax = plt.subplots(figsize=(10, 3.4))
for k, col in [("Buy & hold", S3), ("BTC-v3", S1)]:
    e = EQ[k]; dd = e / e.cummax() - 1
    ax.plot(dd.index, dd.values * 100, color=col, lw=1.3, label=k)
ax.set_ylim(-90, 2); ax.set_ylabel("% below previous peak")
ax.set_title("How far below its previous peak each one was")
ax.legend(loc="lower left", ncol=2, fontsize=9)
save(fig, "drawdown")

# cycle map
fig, ax = plt.subplots(figsize=(10, 4.6))
px = c.loc["2011-06-01":]
ax.plot(px.index, px.values, color=INK, lw=1.1, label="Bitcoin")
ax.plot(d.loc["2011-06-01":].index, d.loc["2011-06-01":, "sma"], color=S1, lw=1.0, label="140-day average")
for y in range(2013, 2028, 4):   # post-halving years
    a_ = pd.Timestamp(f"{y}-10-01"); b_ = pd.Timestamp(f"{y + 1}-12-31")
    ax.axvspan(a_, min(b_, LAST), color="#cfcfcf", alpha=0.55, lw=0)
for hdt in ["2012-11-28", "2016-07-09", "2020-05-11", "2024-04-20"]:
    ax.axvline(pd.Timestamp(hdt), color=S2, lw=1.0)
for r_ in R["anatomy"][1:]:
    t_ = pd.Timestamp(r_["top"]); b_ = pd.Timestamp(r_["bottom"])
    ax.annotate(f"top {t_:%b %Y}", xy=(t_, r_["top_price"]), xytext=(0, 8), textcoords="offset points", ha="center", fontsize=8, color=INK)
    lbl = f"low {b_:%b %Y}" if r_["cycle"] != "2025-26" else f"so far {b_.day} {b_:%b %Y}"
    ax.annotate(lbl, xy=(b_, r_["bottom_price"]), xytext=(0, -14), textcoords="offset points", ha="center", fontsize=8, color=INK)
ax.set_yscale("log"); money_axis(ax)
ax.set_title("Bitcoin's four-year cycle: halvings (orange lines) and the risk-off windows (grey)")
ax.legend(loc="upper left", fontsize=9)
save(fig, "cycle_map")

# forward 12-month return by cycle phase
ph = pd.DataFrame(R["fwd_phase_365"])
fig, ax = plt.subplots(figsize=(11, 4.0))
vals = ph["median"].values * 100
cols = [POS if v >= 0 else NEG for v in vals]
xs = np.arange(len(ph))
ax.bar(xs, vals, color=cols, width=0.7)
ax.axhline(0, color=INK2, lw=0.8)
for x_, v, pp in zip(xs, vals, ph["pct_positive"].values):
    ax.annotate(f"{v:+.0f}%\n{pp*100:.0f}% up", xy=(x_, v), xytext=(0, 4 if v >= 0 else -22), textcoords="offset points",
                ha="center", fontsize=7, color=INK)
labels = [b.replace("Halving year", "Halving").replace("Post-halving year", "Post-halv.").replace("Midterm year", "Midterm")
          .replace("Pre-halving year", "Pre-halv.") for b in ph["bucket"]]
ax.set_xticks(xs); ax.set_xticklabels(labels, rotation=50, ha="right", fontsize=8)
ax.set_ylabel("median next-12-month return, %")
ax.set_title("What Bitcoin did over the next 12 months, by where it stood in the cycle (2013–2025 starts)")
ax.set_ylim(min(vals) - 50, max(vals) + 60); ax.grid(axis="x", visible=False)
save(fig, "phase_returns")

# valuation small multiples
fig, axs = plt.subplots(1, 3, figsize=(10.5, 3.4), sharey=True)
for ax, key, title, fmt in [(axs[0], "fwd_mvrv", "Price / realized price (MVRV)", None),
                            (axs[1], "fwd_200w", "Price / 200-week average", None),
                            (axs[2], "fwd_days_ath", "Days since the all-time high", None)]:
    t = pd.DataFrame(R[key])
    v = t["median"].values * 100
    ax.bar(np.arange(len(t)), v, color=[POS if x >= 0 else NEG for x in v], width=0.7)
    ax.axhline(0, color=INK2, lw=0.8)
    def blab(s_):
        lo_, hi_ = s_.strip("(]").split(", ")
        lo_ = "0" if lo_ in ("-1", "-1.0") else lo_
        return f"{lo_}+" if hi_ in ("50.0", "10.0", "20.0", "3000") else f"{lo_}–{hi_}"
    lb = [blab(s_) for s_ in t["bucket"]]
    ax.set_xticks(np.arange(len(t))); ax.set_xticklabels(lb, rotation=55, ha="right", fontsize=7.5)
    ax.set_title(title, fontsize=10); ax.grid(axis="x", visible=False)
axs[0].set_ylabel("median next-12-month return, %")
save(fig, "valuation")

# MA sweep (two panels, no dual axis)
fig, axs = plt.subplots(1, 2, figsize=(10, 3.3))
m_ = [r_["ma"] for r_ in ma_rows]
axs[0].plot(m_, [r_["v3"]["cagr"] * 100 for r_ in ma_rows], "o-", color=S1, label="BTC-v3 rules")
axs[0].plot(m_, [r_["plain"]["cagr"] * 100 for r_ in ma_rows], "o-", color=S3, label="trend line only (1x 2-close)")
axs[0].set_title("Yearly return vs trend-line length"); axs[0].set_xlabel("days in the average"); axs[0].set_ylabel("% a year, 2012–2026")
axs[1].plot(m_, [r_["v3"]["maxdd"] * 100 for r_ in ma_rows], "o-", color=S1, label="BTC-v3 rules")
axs[1].plot(m_, [r_["plain"]["maxdd"] * 100 for r_ in ma_rows], "o-", color=S3, label="trend line only (1x 2-close)")
axs[1].set_title("Worst fall vs trend-line length"); axs[1].set_xlabel("days in the average"); axs[1].set_ylabel("% below previous peak")
for ax in axs:
    ax.axvline(140, color=INK2, lw=0.8); ax.legend(fontsize=8, loc="lower right" if ax is axs[1] else "lower left")
save(fig, "ma_sweep")

# placebo
pl = pd.DataFrame(R["placebo"])
fig, ax = plt.subplots(figsize=(10, 3.0))
ax.bar(np.arange(len(pl)), pl["cagr"] * 100, color=[S1 if s == 0 else "#9dc8f7" for s in pl["shift"]], width=0.7)
for i_, v in enumerate(pl["cagr"] * 100):
    ax.annotate(f"{v:.0f}%", xy=(i_, v), xytext=(0, 3), textcoords="offset points", ha="center", fontsize=8, color=INK)
ax.set_xticks(np.arange(len(pl))); ax.set_xticklabels([f"{s/365:+.1f} yr" if s else "actual\ncalendar" for s in pl["shift"]], fontsize=8)
ax.grid(axis="x", visible=False)
ax.set_ylabel("% a year, 2012–2026"); ax.set_title("Placebo test: the same rules with the cycle calendar shifted")
save(fig, "placebo")

# drill charts
def drill_chart(nm, a, b):
    r = res["BTC-v3"]
    fig, (ax, ax2) = plt.subplots(2, 1, figsize=(10, 5.4), sharex=True, gridspec_kw=dict(height_ratios=[2.2, 1]))
    p_ = c.loc[a:b]
    ax.plot(p_.index, p_.values, color=INK, lw=1.1, label="Bitcoin")
    ax.plot(d.loc[a:b].index, d.loc[a:b, "sma"], color=S1, lw=1.0, label="140-day average")
    st = r.state.loc[a:b]
    inn = st.str.startswith("IN"); acc = st == "ACC"
    for mask, col in [(inn, "#cce3fd"), (acc, "#ffe0b3")]:
        blocks = (mask != mask.shift()).cumsum()[mask]
        for _, g in blocks.groupby(blocks):
            ax.axvspan(g.index[0], g.index[-1], color=col, lw=0, alpha=0.9)
    for y in range(2013, 2028, 4):
        a2 = max(pd.Timestamp(f"{y}-10-01"), pd.Timestamp(a)); b2 = min(pd.Timestamp(f"{y + 1}-12-31"), pd.Timestamp(b))
        if a2 < b2:
            ax.axvspan(a2, b2, ymin=0, ymax=0.04, color="#8c8c8c", lw=0)
    mk = {"ENTER_ONE": ("^", S1), "ENTER_LEV": ("^", S2), "EXIT": ("v", NEG), "TRIM": ("D", S4)}
    for x in r.actions:
        if pd.Timestamp(a) <= x["date"] <= pd.Timestamp(b) and x["action"] in mk:
            m, col = mk[x["action"]]
            ax.plot([x["date"]], [x["close"]], m, color=col, ms=6, mec="white", mew=0.8)
    ax.set_yscale("log"); ax.autoscale_view(); money_axis(ax)
    ax.set_title(f"{nm}: Bitcoin, the 140-day line and every BTC-v3 action")
    e = r.equity.loc[a:b]; bb = bh.loc[a:b]
    ax2.plot(e.index, e / e.iloc[0] * 100, color=S1, label="BTC-v3")
    ax2.plot(bb.index, bb / bb.iloc[0] * 100, color=S3, label="Buy & hold")
    ax2.set_yscale("log"); ax2.set_ylabel("value, start = 100")
    ax2.yaxis.set_major_locator(matplotlib.ticker.LogLocator(base=10, subs=(1.0, 2.0, 5.0)))
    ax2.yaxis.set_major_formatter(matplotlib.ticker.FuncFormatter(lambda v, _: f"{v:,.0f}"))
    ax2.yaxis.set_minor_formatter(matplotlib.ticker.NullFormatter())
    ax2.legend(fontsize=8, loc="upper left", ncol=2)
    ax.legend(fontsize=8, loc="upper left")
    save(fig, f"drill_{nm[:4]}")


for nm, a, b, _ in DRILLS:
    drill_chart(nm, a, b)

# now: 2025-2026 with levels
fig, ax = plt.subplots(figsize=(10, 4.4))
a = "2025-01-01"
p_ = c.loc[a:]
ax.plot(p_.index, p_.values, color=INK, lw=1.2, label="Bitcoin")
ax.plot(d.loc[a:].index, d.loc[a:, "sma"], color=S1, lw=1.1, label="140-day average (BTC-v3 trend line)")
ax.plot(d.loc[a:].index, d.loc[a:, "sma200w"], color=S3, lw=1.1, label="200-week average")
ax.plot(d.loc[a:].index, d.loc[a:, "realized_price"], color=S2, lw=1.1, label="realized price (on-chain cost basis)")
for x in acc_buys:
    ax.plot([x["date"]], [x["close"]], "o", color=S4, ms=6, mec="white", mew=0.8)
ax.axvspan(pd.Timestamp("2025-10-01"), LAST, color="#cfcfcf", alpha=0.45, lw=0)
ax.annotate(f"5 Dec 2026 close ${now['close']:,.0f}", xy=(LAST, now["close"]), xytext=(-260, 4), textcoords="offset points",
            fontsize=9, color=INK, arrowprops=dict(arrowstyle="-", color=INK2, lw=0.6))
money_axis(ax)
ax.set_title("2025–2026: the risk-off window (grey), BTC-v3's accumulation buys (yellow dots)")
ax.legend(fontsize=8, loc="upper center", bbox_to_anchor=(0.5, -0.09), ncol=2)
save(fig, "now")

# ================================================================ 11. extra facts used in the text
def in_window(t):
    yt = (t.year - 2012) % 4
    return (yt == 1 and t.month >= 10) or yt == 2


wt = {}
for p in [ONE_X_140, ONE_X_200]:
    tr = [t for t in runp(p).trades if "ret" in t]
    ins = [t for t in tr if in_window(t["entry"])]
    wt[p.name] = dict(trades=len(tr), in_window=len(ins), losers=sum(t["ret"] < 0 for t in ins),
                      compound=f(np.prod([1 + t["ret"] for t in ins]) - 1),
                      list=[dict(entry=str(t["entry"].date()), exit=str(t["exit"].date()), ret=f(t["ret"])) for t in ins])
R["window_trades"] = wt

eps = []; cur = []
for x in res["BTC-v3"].actions:
    if x["action"] == "ACCUM_BUY":
        cur.append(x)
    elif x["action"].startswith("ENTER") and cur:
        amt = np.array([y["amount"] for y in cur]); px = np.array([y["close"] for y in cur])
        avg = amt.sum() / (amt / px).sum()
        eps.append(dict(first=str(cur[0]["date"].date()), last=str(cur[-1]["date"].date()), n=len(cur), avg=f(avg, 2),
                        entry=str(x["date"].date()), entry_px=f(x["close"], 2), vs_entry=f(x["close"] / avg - 1)))
        cur = []
if cur:
    amt = np.array([y["amount"] for y in cur]); px = np.array([y["close"] for y in cur]); avg = amt.sum() / (amt / px).sum()
    eps.append(dict(first=str(cur[0]["date"].date()), last=str(cur[-1]["date"].date()), n=len(cur), avg=f(avg, 2),
                    entry=None, entry_px=f(c.iloc[-1], 2), vs_entry=f(c.iloc[-1] / avg - 1)))
R["acc_episodes"] = eps

proj = {}
for target in [float(c.iloc[-1]), 50000.0, 60000.0]:
    row_ = {}
    for dt in ["2027-01-01", "2027-02-01", "2027-03-01", "2027-04-01", "2027-05-01"]:
        idx = pd.date_range(c.index[-1] + pd.Timedelta(days=1), dt)
        s_ = pd.concat([c, pd.Series(np.linspace(c.iloc[-1], target, len(idx)), index=idx)])
        row_[dt] = f(s_.rolling(140).mean().iloc[-1], 0)
    proj[str(round(target))] = row_
R["proj140"] = proj

import data_prep  # noqa: E402  (re-run only for its source cross-check report)
R["validation"] = data_prep.build(last_complete_day=str(df.index[-1].date()), verbose=False).attrs["validation"]

json.dump(R, open(OUT / "results.json", "w"), indent=1, default=str)
print("wrote", OUT / "results.json", "and", len(list(CH.glob("*.png"))), "charts")
