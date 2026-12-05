#!/usr/bin/env python3
"""
btc_engine.py — Bitcoin 360° engine (modules M0–M12). First built 05/12/2026 (MYT).

Reads ./btc/data/* (written by fetch_data.py plus operator-saved MCP snapshots: tv_*.json, ibkr_quotes.json,
fx_and_spot_snap.json, research_<date>.json). Every number is computed here, never in chat. Pillar-scoring rules
live in RULES and are printed with --rules. Outputs go to ./btc/out/:
  results_<YYYYMMDD>.json   all computed values
  brief_<YYYYMMDD>.md       cover, pillar table, module reads, all tables, data health, LOG ROW
  logrow_<YYYYMMDD>.csv     one scorecard row (appended to btc/scorecard.csv ONLY with --append, after the user says yes)

Usage: python3 btc/btc_engine.py [--rules] [--append] [--horizon CYCLE]
Rules of the house: missing data → N/A and the pillar/sub-signal weight is re-normalised; percentiles over fixed
bands; popular heuristics (S2F, fixed M2 lags, the "4-year cycle") are tested here and carry weight 0.
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import math
import re
import sys
from pathlib import Path

import numpy as np
import pandas as pd



def _root() -> Path:
    here = Path(__file__).resolve().parent
    for c in (here, here.parent / "btc", Path.cwd() / "btc", Path.cwd()):
        if (c / "data").is_dir():
            return c
    sys.exit("btc/data not found — run fetch_data.py first")


ROOT = _root()
DATA = ROOT / "data"
OUT = ROOT / "out"
OUT.mkdir(exist_ok=True)
UTC = dt.timezone.utc
MYT = dt.timezone(dt.timedelta(hours=8))
NOW = dt.datetime.now(UTC)

HALVINGS = [pd.Timestamp(d) for d in ("2012-11-28", "2016-07-09", "2020-05-11", "2024-04-20")]
GENESIS = pd.Timestamp("2009-01-03")
TWO_CYCLES = pd.Timestamp("2016-07-09")          # "last two cycles" window starts at the 2016 halving
ETF_LAUNCH = pd.Timestamp("2024-01-11")
WEIGHTS = {"Cycle & Valuation": 25, "On-chain Behaviour": 15, "Flows & Demand": 20,
           "Derivatives & Positioning": 10, "Macro & Liquidity": 15, "Technical": 15}
PILLAR_KEYS = list(WEIGHTS)

RULES = """
SCORING RULES (fixed in code; change only via review)
 Scale: every sub-signal and pillar is scored -2..+2 (+ = bullish for the stated horizon). Pillar = mean of its
 available sub-signals; composite = weight-averaged pillars, weights re-normalised over pillars with data.
 Percentile maps: low-is-good  s = clip((50 - pct)/20, -2, +2)  (pct 10 -> +2, 30 -> +1, 50 -> 0, 70 -> -1, 90 -> -2)
                  high-is-good s = clip((pct - 50)/20, -2, +2)
 P1 Cycle & Valuation: MVRV-Z, Mayer, power-law residual, Puell, thermocap multiple, price/200W SMA, STH-MVRV —
    each scored low-is-good on the mean of its two percentiles (full history; since 09/07/2016). Cycle-clock and
    S2F are reported with weight 0 (hypotheses, n = 3 cycles).
 P2 On-chain Behaviour: LTH supply 30D change (high-good), supply in profit (low-good), STH-SOPR 7D (low-good,
    loss realisation = capitulation), exchange net flow 30D (low-good), >=5Y supply 30D change (high-good),
    CDD 30D (low-good), Reserve Risk (low-good), price/production cost (low-good), hash ribbon
    (recovery cross <=30D = +2; capitulation ongoing = -1; else 0). Network activity: weight 0 (custody distortion).
 P3 Flows & Demand: ETF 20D and 5D net flow percentiles (high-good); absorption ratio (ETF + Strategy net buys)
    / issuance over 28D, s = clip(ratio, -2, +2); stablecoin 30D change percentile (high-good); Coinbase premium
    (> +10bp +1, < -10bp -1, else 0); Korea premium (> +3% -1 retail heat, < 0% +0.5, else 0); Strategy basic mNAV
    (< 1.0 -1, > 1.5 +1, else 0).
 P4 Derivatives & Positioning (contrarian for CYCLE horizon): OI-weighted funding, trailing-24h average,
    annualised (< -5% +2, -5..0 +1, 0..10 0, 10..30 -1, > 30 -2); CME basis ann. from time-matched quotes
    (< 0 +2, 0..5 +1, 5..15 0, > 15 -2); OI/mcap percentile (> 90 with funding >= 0 -2 crowded long; > 90 with
    funding < 0 +1 crowded short; < 20 +1 deleveraged; else 0); 25d skew ~30D (puts over calls > +10 vol +2, > +5 +1, < -5 -1, else 0);
    DVOL percentile (> 90 +1, < 10 -1, else 0); term structure (backwardation +1, ann. basis > 15% -1, else 0).
 P5 Macro & Liquidity: Fed net liquidity 13W % change percentile (high-good); global-M2 proxy YoY percentile
    (high-good; proxy = US + EZ only, flagged); DXY 60D change percentile (low-good); 10Y real yield 60D change
    percentile (low-good); rate path 2Y - EFFR (> +25bp -1, < -25bp +1, else 0).
 P6 Technical: phase (STAGE 2 +2, REPAIR +1, BASE 0, STAGE 3 -1, STAGE 4 -2); weekly close vs 20W SMA/21W EMA band
    (above both +1, below both -1, else 0); OBV vs its 13-EMA (above +1, below -1); weekly RSI (< 30 +1, > 70 -1).
 Verdict: >= +0.8 ACCUMULATE | +0.3..+0.8 HOLD / BUY DIPS | -0.3..+0.3 NEUTRAL | -0.8..-0.3 REDUCE | <= -0.8 AVOID.
 Sign dead-band: a pillar or composite with |score| < 0.10 has no sign (flat).
 Confidence: H if >= 4 of 6 pillars share the composite's sign AND the TA verdict agrees; M if >= 3 share it
    (including >= 4 without TA agreement); else L. A flat composite has no sign → L.
 TA verdict: BUY = phase STAGE 2/REPAIR, OBV >= 13-EMA and a LONG plan with R/R >= 1.5 within 1 ATR of price;
    AVOID = STAGE 4 with OBV < 13-EMA and close < EMA21; else WAIT. A TA WAIT/AVOID is never overridden into BUY.
 Scenarios (365D forward, centre of the CYCLE horizon): buckets BEAR r <= -25% | BASE -25%..+50% | BULL >= +50%.
    Historical 365D returns are first de-trended for power-law growth decay: r_adj = (1 + r) x g_now / g_then - 1,
    g(d) = ((d + 365) / d) ^ slope (slope fitted in M2). Amplitude compression beyond that is not modelled.
    p = w * P(bucket | MVRV within +/-0.10 of today) + (1 - w) * P(bucket | all days since 09/07/2016),
    w = min(0.5, n_episodes / 10); then tilt 5pp per composite point from BEAR to BULL (or reverse), floor 5%.
    Target = today x (1 + median return of the bucket), conditional sample if the bucket holds >= 30 days from
    >= 2 separate episodes, else unconditional. Expected return = sum(p x bucket median).
 Conflicts: any two non-flat pillars of opposite sign with |difference| >= 1.0 are named. Direction: the pillar with the
    larger weight x |score| wins. Timing: Technical wins (the chart sets timing).
"""


# ----------------------------------------------------------------------------------------------- formatting
def fd(d) -> str:
    if d is None or (isinstance(d, float) and not np.isfinite(d)):
        return "N/A"
    return pd.Timestamp(d).strftime("%d/%m/%Y")


def fds(d) -> str:
    return "N/A" if d is None else pd.Timestamp(d).strftime("%d/%m")


def ok(x) -> bool:
    try:
        return x is not None and np.isfinite(float(x))
    except (TypeError, ValueError):
        return False


def fu(x, nd=0, sign=False) -> str:
    if not ok(x):
        return "N/A"
    s = f"{abs(float(x)):,.{nd}f}"
    neg = float(x) < 0
    return ("-" if neg else ("+" if sign and float(x) > 0 else "")) + "$" + s


def fn(x, nd=0, sign=False) -> str:
    if not ok(x):
        return "N/A"
    return f"{float(x):+,.{nd}f}" if sign else f"{float(x):,.{nd}f}"


def fp(x, nd=1, sign=True) -> str:
    if not ok(x):
        return "N/A"
    return f"{float(x):+.{nd}f}%" if sign else f"{float(x):.{nd}f}%"


def fbn(x, nd=2) -> str:
    if not ok(x):
        return "N/A"
    v = float(x)
    if abs(v) >= 1e12:
        return f"${v / 1e12:,.{nd}f}tn"
    if abs(v) >= 1e9:
        return f"${v / 1e9:,.{nd}f}bn"
    return f"${v / 1e6:,.{nd}f}m"


def r2(x, nd=2):
    return None if not ok(x) else round(float(x), nd)


def ts_myt(ts_utc) -> str:
    t = pd.Timestamp(ts_utc)
    t = t.tz_localize("UTC") if t.tzinfo is None else t
    return t.tz_convert(MYT).strftime("%d/%m/%Y %H:%M MYT")


# ----------------------------------------------------------------------------------------------- loaders
def jload(name):
    return json.loads((DATA / name).read_text())


def exists(name) -> bool:
    return (DATA / name).exists()


def tv_df(sym: str):
    raw = jload(f"tv_{sym}_1D.json")
    b = raw["bars"]
    n = len(b["t"])
    df = pd.DataFrame({"o": b["o"], "h": b["h"], "l": b["l"], "c": b["c"],
                       "v": b.get("v") or [np.nan] * n}).astype(float)
    ts = pd.to_datetime(pd.Series(b["t"]), unit="s", utc=True)
    df.index = pd.DatetimeIndex((ts + pd.Timedelta(hours=6)).dt.tz_convert(None).dt.normalize())
    df = df[~df.index.duplicated(keep="last")]
    return df, raw


def cm_df() -> pd.DataFrame:
    df = pd.DataFrame(jload("cm_btc_daily.json"))
    df.index = pd.to_datetime(df["time"].str[:10])
    for c in df.columns:
        if c not in ("asset", "time") and not c.endswith("-status") and not c.endswith("-status-time"):
            df[c] = pd.to_numeric(df[c], errors="coerce")
    return df


def bg(ep: str, field: str) -> pd.Series:
    if not exists(f"bgeo_{ep}.json"):
        return pd.Series(dtype=float)
    rows = jload(f"bgeo_{ep}.json")
    s = pd.Series({r["d"]: r.get(field) for r in rows if isinstance(r, dict) and "d" in r})
    s.index = pd.to_datetime(s.index)
    return pd.to_numeric(s, errors="coerce").sort_index().dropna()


def fred(sid: str) -> pd.Series:
    p = DATA / f"fred_{sid}.csv"
    if not p.exists():
        return pd.Series(dtype=float)
    df = pd.read_csv(p)
    df.columns = ["date", "v"]
    df["date"] = pd.to_datetime(df["date"])
    df["v"] = pd.to_numeric(df["v"], errors="coerce")
    return df.set_index("date")["v"].dropna()


# ----------------------------------------------------------------------------------------------- maths
def pctile(s: pd.Series, v, start=None) -> float:
    s = pd.Series(s).dropna()
    if start is not None:
        s = s[s.index >= pd.Timestamp(start)]
    if len(s) == 0 or not ok(v):
        return np.nan
    return float(((s < v).sum() + 0.5 * (s == v).sum()) / len(s) * 100)


def clip2(x) -> float:
    return float(np.clip(x, -2, 2)) if ok(x) else np.nan


def s_low(p) -> float:
    return clip2((50 - p) / 20) if ok(p) else np.nan


def s_high(p) -> float:
    return clip2((p - 50) / 20) if ok(p) else np.nan


def mean_ok(xs) -> float:
    v = [float(x) for x in xs if ok(x)]
    return float(np.mean(v)) if v else np.nan


def sma(x: pd.Series, n: int) -> pd.Series:
    return x.rolling(n, min_periods=n).mean()


def _recursive(x: pd.Series, n: int, alpha: float) -> pd.Series:
    """TradingView-style EMA/RMA: seeded with the SMA of the first n valid values."""
    vals = x.astype(float).values
    res = np.full(len(vals), np.nan)
    valid = np.where(~np.isnan(vals))[0]
    if len(valid) < n:
        return pd.Series(res, index=x.index)
    i0 = valid[0] + n - 1
    e = np.nanmean(vals[valid[0]:i0 + 1])
    res[i0] = e
    for i in range(i0 + 1, len(vals)):
        v = vals[i]
        if not np.isnan(v):
            e = alpha * v + (1 - alpha) * e
        res[i] = e
    return pd.Series(res, index=x.index)


def ema(x, n):
    return _recursive(x, n, 2 / (n + 1))


def rma(x, n):
    return _recursive(x, n, 1 / n)


def rsi(x: pd.Series, n=14) -> pd.Series:
    d = x.diff()
    up = d.clip(lower=0).iloc[1:]
    dn = (-d).clip(lower=0).iloc[1:]
    ru, rd = rma(up, n), rma(dn, n)
    out = 100 - 100 / (1 + ru / rd)
    out[rd == 0] = 100
    return out.reindex(x.index)


def atr(df: pd.DataFrame, n=14) -> pd.Series:
    pc = df.c.shift(1)
    tr = pd.concat([df.h - df.l, (df.h - pc).abs(), (df.l - pc).abs()], axis=1).max(axis=1)
    tr.iloc[0] = df.h.iloc[0] - df.l.iloc[0]
    return rma(tr, n)


def obv(df: pd.DataFrame) -> pd.Series:
    return (np.sign(df.c.diff()).fillna(0) * df.v.fillna(0)).cumsum()


def weekly(df: pd.DataFrame) -> pd.DataFrame:
    """Weeks Mon..Sun labelled by the Sunday (BTC weekly close = Sunday's daily close, 08:00 MYT Monday)."""
    return df.resample("W-SUN").agg({"o": "first", "h": "max", "l": "min", "c": "last", "v": "sum"}).dropna(subset=["c"])


def month_end(s: pd.Series) -> pd.Series:
    try:
        return s.resample("ME").last()
    except ValueError:
        return s.resample("M").last()


def at_or_before(s: pd.Series, d):
    s = s.dropna()
    s = s[s.index <= pd.Timestamp(d)]
    return (s.index[-1], float(s.iloc[-1])) if len(s) else (None, np.nan)


def norm_cdf(x):
    return 0.5 * (1 + math.erf(x / math.sqrt(2)))


# ----------------------------------------------------------------------------------------------- context
class Ctx(dict):
    """Shared state: loaded data, results per module, data-health rows, N/A notes."""


def health(ctx, metric, source, tier, asof, status, note=""):
    ctx["health"].append(dict(metric=metric, source=source, tier=tier,
                              asof=fd(asof) if asof is not None and not isinstance(asof, str) else (asof or "N/A"),
                              status=status, note=note))


def freshness(asof, max_days, ref=None) -> str:
    if asof is None:
        return "N/A"
    ref = pd.Timestamp(ref or NOW.date())
    age = (ref - pd.Timestamp(asof).normalize()).days
    return "OK" if age <= max_days else f"STALE ({age}d)"


# =============================================================================================== M0 — DATA
def m0(ctx):
    res = {"tv_checks": {}}
    for sym in ["COINBASE_BTCUSD", "NASDAQ_QQQ", "SP_SPX", "NASDAQ_SOX", "TVC_GOLD", "TVC_DXY",
                "COINBASE_ETHUSD", "CME_BTC11"]:
        try:
            df, raw = tv_df(sym)
            s = raw.get("summary", {})
            checks = {"count": raw.get("count") == len(raw["bars"]["t"]),
                      "high": abs(df.h.max() - float(s.get("high", np.nan))) < 1e-6,
                      "low": abs(df.l.min() - float(s.get("low", np.nan))) < 1e-6,
                      "last_close": abs(df.c.iloc[-1] - float(s.get("last_close", np.nan))) < 1e-6}
            passed = all(checks.values())
            res["tv_checks"][sym] = {"passed": passed, **checks, "bars": len(df),
                                     "first": fd(df.index[0]), "last": fd(df.index[-1])}
            ctx["tv"][sym] = df
            health(ctx, f"TV {sym.replace('_', ':', 1)} 1D ({len(df)} bars, checksum {'PASS' if passed else 'FAIL'})",
                   "TradingView get-ohlcv", "P", df.index[-1],
                   ("OK" if passed else "FAIL") if sym not in ("TVC_GOLD",) else
                   (freshness(df.index[-1], 2) if passed else "FAIL"))
        except Exception as e:  # noqa: BLE001
            res["tv_checks"][sym] = {"passed": False, "error": str(e)[:120]}
            health(ctx, f"TV {sym}", "TradingView", "P", None, "N/A", str(e)[:80])

    # completed BTC daily bar: a bar dated d closes at 00:00 UTC on d+1 (08:00 MYT)
    btc = ctx["tv"]["COINBASE_BTCUSD"]
    complete = btc[btc.index + pd.Timedelta(days=1) <= pd.Timestamp(NOW.replace(tzinfo=None))]
    ctx["btc_d"] = complete
    ctx["close_date"] = complete.index[-1]
    ctx["close"] = float(complete.c.iloc[-1])
    res["close_date"] = fd(ctx["close_date"])
    res["close"] = ctx["close"]
    res["forming_bar"] = {"date": fd(btc.index[-1]), "last": float(btc.c.iloc[-1])} if len(btc) > len(complete) else None

    # live spot: Coinbase ticker (exchange API, P)
    sp = jload("spot_premia.json")
    cb = sp["coinbase"]
    ctx["live"] = float(cb["price"])
    ctx["live_ts"] = pd.Timestamp(cb["time"])
    res["live"] = {"price": ctx["live"], "ts_myt": ts_myt(ctx["live_ts"]), "source": "Coinbase Exchange ticker", "tier": "P"}

    # FX for the MYR line
    fx = jload("fx_and_spot_snap.json")
    myr_y = fx.get("MYR=X", {})
    d_myr, myr_fred = at_or_before(fred("DEXMAUS"), ctx["close_date"])
    res["myr"] = {"yahoo": myr_y.get("regularMarketPrice"),
                  "yahoo_ts_myt": ts_myt(pd.Timestamp(myr_y["regularMarketTime"], unit="s", tz="UTC")) if myr_y.get("regularMarketTime") else None,
                  "fred": myr_fred, "fred_date": fd(d_myr)}
    ctx["usdmyr"] = myr_y.get("regularMarketPrice") or myr_fred

    # data-health rows for code-fetched sources (from manifest) are added per module as they are used
    ctx["cm"] = cm_df()
    cm_last = ctx["cm"]["PriceUSD"].dropna().index[-1]
    health(ctx, "Coin Metrics core (price, mcap, MVRV, supply, hashrate, issuance, fees, exchange flows)",
           "community-api.coinmetrics.io v4", "P", cm_last, freshness(cm_last, 2),
           "realized cap derived = CapMrktCurUSD / CapMVRVCur (CapRealUSD not in community catalog)")
    flash = ctx["cm"].get("FlowInExNtv-status")
    if flash is not None and str(flash.iloc[-1]) == "flash":
        health(ctx, "Exchange flows (FlowIn/Out, SplyEx) latest day", "Coin Metrics", "P", cm_last, "OK (flash)",
               "latest value is a flash estimate; revised later")
    ctx["res"]["M0"] = res


# =============================================================================================== M1 — CYCLE CLOCK
def m1(ctx):
    P = ctx["cm"]["PriceUSD"].dropna()
    asof = ctx["close_date"]
    P = P[P.index <= asof]
    rows = []
    prev_peak_d = P[P.index < HALVINGS[0]].idxmax()
    for i, h in enumerate(HALVINGS):
        # cycle peak = max close from the halving to 12 months before the next halving (keeps a pre-halving
        # rally, e.g. March 2024, inside the next cycle)
        end = HALVINGS[i + 1] - pd.Timedelta(days=365) if i + 1 < len(HALVINGS) else asof + pd.Timedelta(days=1)
        ep = P[(P.index >= h) & (P.index < end)]
        pk_d, pk = ep.idxmax(), float(ep.max())
        seg = P[(P.index >= prev_peak_d) & (P.index <= pk_d)]
        low_d, low = seg.idxmin(), float(seg.min())
        if i + 1 < len(HALVINGS):
            # trough = min between this peak and the next cycle's peak
            nh = HALVINGS[i + 1]
            nend = HALVINGS[i + 2] - pd.Timedelta(days=365) if i + 2 < len(HALVINGS) else asof + pd.Timedelta(days=1)
            npk_d = P[(P.index >= nh) & (P.index < nend)].idxmax()
            tr = P[(P.index >= pk_d) & (P.index <= npk_d)]
            done = True
        else:
            tr = P[P.index >= pk_d]
            done = False
        tr_d, trough = tr.idxmin(), float(tr.min())
        rows.append(dict(halving=h, h_price=float(P[P.index >= h].iloc[0]), low_d=low_d, low=low, pk_d=pk_d, pk=pk,
                         h2p=(pk_d - h).days, l2p=(pk_d - low_d).days, mult=pk / low,
                         tr_d=tr_d, trough=trough, p2t=(tr_d - pk_d).days, dd=trough / pk - 1, complete=done))
        prev_peak_d = pk_d
    cur = rows[-1]
    tvh = ctx["btc_d"]
    ath_i = tvh.h.idxmax()
    res = {
        "cycle_day": (asof - HALVINGS[-1]).days,
        "days_since_cycle_low": (asof - cur["low_d"]).days,
        "days_since_ath_close": (asof - cur["pk_d"]).days,
        "ath_close": cur["pk"], "ath_close_date": fd(cur["pk_d"]),
        "ath_intraday": float(tvh.h.max()), "ath_intraday_date": fd(ath_i),
        "cycle_low_close": cur["low"], "cycle_low_date": fd(cur["low_d"]),
        "dd_close_basis": ctx["close"] / cur["pk"] - 1,
        "dd_intraday_ath": ctx["close"] / float(tvh.h.max()) - 1,
        "cycles": [{k: (fd(v) if isinstance(v, pd.Timestamp) else (r2(v, 4) if isinstance(v, float) else v))
                    for k, v in r.items()} for r in rows],
    }
    # analog overlay aligned to halving and to cycle low (2016 and 2020 cycles)
    N = res["cycle_day"]
    M = res["days_since_cycle_low"]
    cur_vs_h = ctx["close"] / cur["h_price"]
    cur_vs_low = ctx["close"] / cur["low"]
    an = []
    for r in rows[1:3]:
        dh = r["halving"] + pd.Timedelta(days=N)
        dl = r["low_d"] + pd.Timedelta(days=M)
        _, ph = at_or_before(P, dh)
        _, pl = at_or_before(P, dl)
        an.append({"cycle": r["halving"].year, "date_aligned_halving": fd(dh), "x_vs_halving": ph / r["h_price"],
                   "dd_from_peak_same_day": ph / r["pk"] - 1 if dh >= r["pk_d"] else None,
                   "date_aligned_low": fd(dl), "x_vs_low": pl / r["low"]})
    res["analogs"] = an
    res["current_x_vs_halving"] = cur_vs_h
    res["current_x_vs_low"] = cur_vs_low
    xs_h = [a["x_vs_halving"] for a in an]
    xs_l = [a["x_vs_low"] for a in an]
    res["analog_spread_halving"] = max(xs_h) / min(xs_h)
    res["analog_spread_low"] = max(xs_l) / min(xs_l)
    # next halving (block 1,050,000) from tip height and trailing 2,016-block average
    mp = jload("mempool.json")
    tip, t2 = mp["block_tip"], mp["block_tip_minus_2016"]
    avg_s = (tip["timestamp"] - t2["timestamp"]) / (tip["height"] - t2["height"])
    rem = 1_050_000 - tip["height"]
    eta = dt.datetime.fromtimestamp(tip["timestamp"], UTC) + dt.timedelta(seconds=rem * avg_s)
    eta600 = dt.datetime.fromtimestamp(tip["timestamp"], UTC) + dt.timedelta(seconds=rem * 600)
    res["next_halving"] = {"tip": tip["height"], "blocks_left": rem, "avg_block_s_2016": avg_s,
                           "eta": fd(eta), "eta_at_600s": fd(eta600)}
    health(ctx, "Block height / 2,016-block timing", "mempool.space API", "P",
           pd.Timestamp(dt.datetime.fromtimestamp(tip["timestamp"], UTC).date()), "OK")
    # 4-year-cycle hypothesis test (weight 0)
    done = [r for r in rows if r["complete"]]
    h2p = [r["h2p"] for r in done]
    p2t = [r["p2t"] for r in done]
    dds = [abs(r["dd"]) for r in done]
    mults = [r["mult"] for r in rows]
    timing_ok = min(h2p) - 45 <= cur["h2p"] <= max(h2p) + 45
    amp_comp = all(np.diff(np.log(mults)) < 0)
    dd_comp = all(np.diff(dds[1:]) < 0) if len(dds) >= 3 else None   # 2013-15 onwards
    # drawdown-compression extrapolation (hypothesis only): linear fit of |DD| on cycle index, 2016+2020 cycles incl. 2012
    idx = np.arange(len(dds))
    bdd, add = np.polyfit(idx, dds, 1)
    dd_next = add + bdd * len(dds)
    res["four_year_test"] = {
        "halving_to_peak_days_prior": h2p, "halving_to_peak_days_now": cur["h2p"], "timing_holding": bool(timing_ok),
        "peak_multiples": [round(m, 1) for m in mults], "amplitude_compressing": bool(amp_comp),
        "peak_to_trough_days_prior": p2t, "bear_days_so_far": res["days_since_ath_close"],
        "bear_longer_than_all_prior": res["days_since_ath_close"] > max(p2t),
        "drawdowns_prior": [round(-d * 100, 1) for d in dds], "drawdown_compressing": dd_comp,
        "dd_trend_next": -dd_next, "dd_trend_implied_trough": cur["pk"] * (1 - dd_next),
        "label": (("HOLDING in peak timing" if timing_ok else "BROKEN peak timing")
                  + (", STRETCHED in bear duration" if res["days_since_ath_close"] > max(p2t) else "")
                  + (", COMPRESSING in amplitude" if amp_comp else "")),
        "n_cycles": len(done), "weight": 0,
    }
    ctx["res"]["M1"] = res
    ctx["cycle_rows"] = rows


# =============================================================================================== M2 — VALUATION
def m2(ctx):
    cm = ctx["cm"]
    asof = ctx["close_date"]
    cm = cm[cm.index <= asof]
    P, M, MV, S = cm.PriceUSD, cm.CapMrktCurUSD, cm.CapMVRVCur, cm.SplyCur
    RC = M / MV
    RP = RC / S
    Zexp = (M - RC) / M.expanding(min_periods=365).std()
    Zfull = float((M.iloc[-1] - RC.iloc[-1]) / M.std())
    NUPL = 1 - 1 / MV
    Puell = cm.IssTotUSD / cm.IssTotUSD.rolling(365, min_periods=365).mean()
    Mayer = P / sma(P, 200)
    wk = P.resample("W-SUN").last()
    w200 = sma(wk, 200).reindex(P.index, method="ffill")
    two_y = sma(P, 730)
    fees_usd = cm.FeeTotNtv * P
    thermo = (cm.IssTotUSD.fillna(0) + fees_usd.fillna(0)).cumsum()
    TM = M / thermo
    # power law: log10(price) on log10(days since genesis), full history
    m = P > 0
    d = np.asarray((P.index[m] - GENESIS).days, dtype=float)
    x, y = np.log10(d), np.log10(P[m].values)
    b, a = np.polyfit(x, y, 1)
    resid = pd.Series(y - (a + b * x), index=P.index[m])
    sig = float(resid.std(ddof=2))
    d_now = (asof - GENESIS).days
    pl_fair = 10 ** (a + b * math.log10(d_now))
    pl_lo, pl_hi = pl_fair / 10 ** sig, pl_fair * 10 ** sig
    # STH/LTH cost basis (secondary)
    sth = bg("sth-realized-price", "sthRealizedPrice")
    lth = bg("lth-realized-price", "lthRealizedPrice")
    sth_mvrv_hist = (P.reindex(sth.index) / sth).dropna()
    close = ctx["close"]
    cur = {
        "price_cm": float(P.iloc[-1]), "realized_price": float(RP.iloc[-1]), "mvrv": float(MV.iloc[-1]),
        "mvrv_z_fullstd": Zfull, "mvrv_z_expanding": float(Zexp.iloc[-1]), "nupl": float(NUPL.iloc[-1]),
        "puell": float(Puell.iloc[-1]), "mayer": close / float(sma(P, 200).iloc[-1]),
        "sma200d": float(sma(P, 200).iloc[-1]), "sma200w": float(w200.iloc[-1]),
        "price_vs_200w": close / float(w200.iloc[-1]), "ma2y": float(two_y.iloc[-1]), "ma2y_x5": 5 * float(two_y.iloc[-1]),
        "thermocap_multiple": float(TM.iloc[-1]), "pl_fair": pl_fair, "pl_lo_1s": pl_lo, "pl_hi_1s": pl_hi,
        "pl_resid_log10": float(resid.iloc[-1]), "pl_slope": b, "pl_sigma_log10": sig,
        "sth_rp": float(sth.iloc[-1]) if len(sth) else np.nan, "sth_rp_date": fd(sth.index[-1]) if len(sth) else None,
        "lth_rp": float(lth.iloc[-1]) if len(lth) else np.nan, "lth_rp_date": fd(lth.index[-1]) if len(lth) else None,
    }
    cur["sth_mvrv"] = close / cur["sth_rp"] if ok(cur["sth_rp"]) else np.nan
    cur["price_vs_lth_rp"] = close / cur["lth_rp"] if ok(cur["lth_rp"]) else np.nan
    cur["price_vs_rp"] = close / cur["realized_price"]
    # percentiles (full history and since 09/07/2016); the value is the CM end-of-day reading except where stated
    metrics = {
        "MVRV-Z": (Zexp, cur["mvrv_z_expanding"]),
        "Mayer Multiple": (Mayer, float(Mayer.iloc[-1])),
        "Power-law residual": (resid, cur["pl_resid_log10"]),
        "Puell Multiple": (Puell, cur["puell"]),
        "Thermocap multiple": (TM, cur["thermocap_multiple"]),
        "Price / 200W SMA": (P / w200, float((P / w200).iloc[-1])),
        "STH-MVRV": (sth_mvrv_hist, float(sth_mvrv_hist.iloc[-1]) if len(sth_mvrv_hist) else np.nan),
    }
    pct = {}
    subs = {}
    for k, (s, v) in metrics.items():
        pf, p2 = pctile(s, v), pctile(s, v, TWO_CYCLES)
        if k == "STH-MVRV":       # BGeometrics free tier: ~4y history only → one percentile, labelled
            pf = p2 = pctile(s, v)
        pct[k] = {"value": v, "pct_full": pf, "pct_2cycles": p2,
                  "history_from": fd(pd.Series(s).dropna().index[0]) if len(pd.Series(s).dropna()) else None}
        subs[k] = s_low(mean_ok([pf, p2]))
    # Mayer/price-based percentiles use the CM close; report today's close-based values alongside
    cur["mvrv_close"] = close / cur["realized_price"]
    # fair-value band
    mv2 = MV[MV.index >= TWO_CYCLES].dropna()
    q10, q50, q90 = (float(mv2.quantile(q)) for q in (0.10, 0.50, 0.90))
    mc = bg("mining-cost", "miningCost")
    prod = float(mc.iloc[-1]) if len(mc) else np.nan
    rp = cur["realized_price"]
    floor_c = {"RP x MVRV p10 (since 2016)": rp * q10, "Power law -1 sigma": pl_lo, "Production cost (BGeometrics, S)": prod}
    fair_c = {"RP x MVRV p50 (since 2016)": rp * q50, "Power-law fair": pl_fair}
    str_c = {"RP x MVRV p90 (since 2016)": rp * q90, "Power law +1 sigma": pl_hi}
    band = {"floor": float(np.nanmedian(list(floor_c.values()))), "fair": float(np.nanmedian(list(fair_c.values()))),
            "stretched": float(np.nanmedian(list(str_c.values()))),
            "components": {"floor": floor_c, "fair": fair_c, "stretched": str_c},
            "mvrv_q": {"p10": q10, "p50": q50, "p90": q90}, "prod_cost_date": fd(mc.index[-1]) if len(mc) else None}
    band["close_vs_fair"] = close / band["fair"] - 1
    # gold parity
    gold = ctx["tv"]["TVC_GOLD"]
    g_d, g_px = gold.index[-1], float(gold.c.iloc[-1])
    rs = jload([f.name for f in DATA.glob("research_*.json")][-1]) if list(DATA.glob("research_*.json")) else {}
    ctx["research"] = rs
    tonnes = rs.get("valuation_inputs", {}).get("gold_above_ground_tonnes", {}).get("value")
    ozt = rs.get("valuation_inputs", {}).get("troy_oz_per_tonne")
    gold_cap = tonnes * ozt * g_px if tonnes and ozt else np.nan
    btc_cap = close * float(S.iloc[-1])
    gp = {"gold_price": g_px, "gold_date": fd(g_d), "gold_tonnes": tonnes, "gold_cap": gold_cap, "btc_cap": btc_cap,
          "parity_pct": btc_cap / gold_cap * 100 if ok(gold_cap) else np.nan,
          "implied": {f"{k}%": gold_cap * k / 100 / float(S.iloc[-1]) for k in (10, 25, 50)} if ok(gold_cap) else {}}
    # Stock-to-Flow — FAILED MODEL, weight 0: fit on data to 22/03/2019 (original publication), test out of sample
    iss365 = cm.IssTotNtv.rolling(365, min_periods=365).sum()
    SF = (S / iss365).replace([np.inf, -np.inf], np.nan)
    fit = pd.DataFrame({"sf": SF, "m": M}).dropna()
    fit = fit[(fit.m > 0) & (fit.index <= "2019-03-22")]
    bs, as_ = np.polyfit(np.log(fit.sf), np.log(fit.m), 1)
    s2f_px = lambda dte: math.exp(as_ + bs * math.log(float(SF.loc[dte]))) / float(S.loc[dte])  # noqa: E731
    pk21 = P["2021-01-01":"2021-12-31"].idxmax()
    pk25 = ctx["cycle_rows"][-1]["pk_d"]
    s2f = {"fit_to": "22/03/2019", "exponent": bs,
           "model_today": s2f_px(P.index[-1]), "actual_today": close,
           "model_at_2021_peak": s2f_px(pk21), "actual_2021_peak": float(P[pk21]),
           "model_at_2025_peak": s2f_px(pk25), "actual_2025_peak": float(P[pk25]),
           "label": "FAILED MODEL — weight 0"}
    s2f["miss_today_pct"] = (close / s2f["model_today"] - 1) * 100
    score = mean_ok(subs.values())
    health(ctx, "STH / LTH realized price", "bitcoin-data.com (BGeometrics)", "S",
           sth.index[-1] if len(sth) else None, freshness(sth.index[-1], 2) if len(sth) else "N/A",
           "free tier: ~4y history, 7-day publication delay")
    health(ctx, "Production cost (miningCost)", "bitcoin-data.com (BGeometrics)", "S",
           mc.index[-1] if len(mc) else None, freshness(mc.index[-1], 2) if len(mc) else "N/A", "7-day delay")
    health(ctx, "Gold price (TVC:GOLD) / above-ground stock 219,891 t", "TradingView / World Gold Council", "P",
           g_d, freshness(g_d, 3), "stock as of 31/12/2025")
    ctx["res"]["M2"] = {"current": cur, "percentiles": pct, "subscores": subs, "band": band,
                        "gold_parity": gp, "s2f": s2f, "score": score}
    ctx["series"]["RP"] = RP
    ctx["series"]["MV"] = MV
    ctx["series"]["P"] = P
    ctx["series"]["w200"] = w200
    ctx["series"]["sma200d"] = sma(P, 200)
    ctx["series"]["two_y"] = two_y


def daily(s: pd.Series) -> pd.Series:
    return s.asfreq("D").ffill() if len(s) else s


def sub(name, value, pct=None, score=np.nan, unit="", note="", tier="P", asof=None):
    return dict(name=name, value=value, pct=pct, score=score, unit=unit, note=note, tier=tier,
                asof=fd(asof) if asof is not None else None)


# =============================================================================================== M4 — MINERS
def m4(ctx):
    cm = ctx["cm"][ctx["cm"].index <= ctx["close_date"]]
    asof = ctx["close_date"]
    P = cm.PriceUSD
    hr = cm.HashRate                                  # TH/s
    hr30, hr60 = sma(hr, 30), sma(hr, 60)
    up = (hr30 > hr60) & (hr30.shift(1) <= hr60.shift(1))
    dn = (hr30 < hr60) & (hr30.shift(1) >= hr60.shift(1))
    last_up = up[up].index[-1] if up.any() else None
    last_dn = dn[dn].index[-1] if dn.any() else None
    if hr30.iloc[-1] < hr60.iloc[-1]:
        state, rscore = f"CAPITULATION (30D < 60D since {fd(last_dn)})", -1.0
    elif last_up is not None and (asof - last_up).days <= 30:
        state, rscore = f"RECOVERY CROSS on {fd(last_up)} (buy signal window)", 2.0
    else:
        state, rscore = f"NORMAL (30D > 60D since {fd(last_up)})", 0.0
    hashprice = (cm.IssTotNtv + cm.FeeTotNtv) * P / (hr / 1000)          # $/PH/s/day
    hp_now = float(hashprice.iloc[-1])
    hp7 = float(hashprice.iloc[-7:].mean())
    mp = jload("mempool.json")
    da = mp["difficulty_adjustment"]
    pools = mp["pools_1w"]["pools"]
    tot = sum(p["blockCount"] for p in pools)
    shares = sorted(((p["name"], p["blockCount"] / tot * 100) for p in pools), key=lambda z: -z[1])
    mc = bg("mining-cost", "miningCost")
    pcr = bg("mining-cost", "priceCostRatio")
    rs = ctx["research"].get("miners", {})
    res = {
        "hashrate_ehs": float(hr.iloc[-1]) / 1e6, "hr30_ehs": float(hr30.iloc[-1]) / 1e6, "hr60_ehs": float(hr60.iloc[-1]) / 1e6,
        "hr_30d_chg_pct": float(hr30.iloc[-1] / hr30.iloc[-31] - 1) * 100,
        "ribbon_state": state, "ribbon_score": rscore,
        "hashprice_usd_ph_day": hp_now, "hashprice_7d": hp7,
        "hashprice_pct_full": pctile(hashprice, hp7), "hashprice_pct_2c": pctile(hashprice, hp7, TWO_CYCLES),
        "hashprice_min_since_2016": float(hashprice[hashprice.index >= TWO_CYCLES].min()),
        "difficulty_next_est_pct": da.get("difficultyChange"), "difficulty_prev_pct": da.get("previousRetarget"),
        "retarget_progress_pct": da.get("progressPercent"),
        "retarget_eta": fd(pd.Timestamp(da["estimatedRetargetDate"], unit="ms")) if da.get("estimatedRetargetDate") else None,
        "pool_top2_share_1w": shares[0][1] + shares[1][1], "pool_top2": [shares[0][0], shares[1][0]],
        "prod_cost_bgeo": float(mc.iloc[-1]) if len(mc) else np.nan, "prod_cost_date": fd(mc.index[-1]) if len(mc) else None,
        "price_cost_ratio": float(pcr.iloc[-1]) if len(pcr) else np.nan,
        "price_cost_ratio_close": ctx["close"] / float(mc.iloc[-1]) if len(mc) else np.nan,
        "price_cost_pct": pctile(pcr, float(pcr.iloc[-1])) if len(pcr) else np.nan,
        "coinshares_cash_cost": rs.get("coinshares_q2_2026_cash_cost_usd", {}).get("value"),
        "cryptoquant_cost": rs.get("cryptoquant_q3_2026_filings_cost_usd", {}).get("value"),
        "hashprice_low_lead": rs.get("hashprice_low_usd_ph_day", {}),
        "ai_hpc": rs.get("ai_hpc", {}).get("item"),
        "miner_reserves": "N/A (no free primary source this run)",
    }
    fee_share = (cm.FeeTotNtv.rolling(30).sum() / (cm.IssTotNtv + cm.FeeTotNtv).rolling(30).sum() * 100)
    res["fee_share_30d_pct"] = float(fee_share.iloc[-1])
    ctx["res"]["M4"] = res
    health(ctx, "Difficulty / pools (1W)", "mempool.space API", "P", asof, "OK")
    health(ctx, "Miner reserves / outflows", "-", "-", None, "N/A", "no free primary source; weight dropped")


# =============================================================================================== M3 — ON-CHAIN
AGE_BANDS = ["age0d1d", "age1d1w", "age1w1m", "age1m3m", "age3m6m", "age6m1y", "age1y2y", "age2y3y", "age3y4y",
             "age4y5y", "age5y7y", "age7y10y", "age10y"]
AGE_GE = {">=1Y": "age1y2y", ">=2Y": "age2y3y", ">=3Y": "age3y4y", ">=5Y": "age5y7y", ">=7Y": "age7y10y", ">=10Y": "age10y"}


def _chg(s, n):
    """Calendar-day change: last value minus the last value on or before (last date - n days)."""
    s = s.dropna()
    if not len(s):
        return np.nan
    prev = s[s.index <= s.index[-1] - pd.Timedelta(days=n)]
    return float(s.iloc[-1] - prev.iloc[-1]) if len(prev) else np.nan


def _crow(name, s, tier="S", note="", level=True):
    s = s.dropna()
    d = daily(s)
    c30 = (d - d.shift(30)).dropna()
    out = {"name": name, "level": float(s.iloc[-1]) if level else None, "asof": fd(s.index[-1]), "tier": tier, "note": note,
           "hist_from": fd(s.index[0])}
    for n in (7, 30, 90):
        out[f"d{n}"] = _chg(s, n)
    out["pct30"] = pctile(c30, out["d30"])
    return out


def whale_block(ctx, cm, lths):
    """Whale cohorts (address-based), the residual after stripping exchange + ETF custody, coin-age bands, LTH, CDD tape."""
    w10k = bg("coins-addr-10K-BTC", "coinsAddr10Kbtc")
    w1k = bg("coins-addr-10K-1K-BTC", "coinsAddr10Kto1Kbtc")
    w100 = bg("coins-addr-1K-100-BTC", "coinsAddr1Kto100btc")
    if not (len(w10k) and len(w1k)):
        return {}
    exs = cm.SplyExNtv.dropna()
    etfc = bg("etf-btc-total", "etfBtcTotal")
    sup = cm.SplyCur.dropna()
    idx = w10k.index.intersection(w1k.index)
    ge1k = w10k.reindex(idx) + w1k.reindex(idx)
    common = idx.intersection(exs.index).intersection(etfc.index)
    resid = ge1k.reindex(common) - exs.reindex(common) - etfc.reindex(common)
    cohorts = [_crow(">=10K BTC addresses", w10k), _crow("1K-10K BTC addresses", w1k), _crow(">=1K BTC addresses (sum)", ge1k),
               _crow("100-1K BTC addresses", w100),
               _crow("Exchange balance (Coin Metrics)", exs, "P", "excludes ETF custody"),
               _crow("US spot ETF cumulative net flow", etfc, "S", "change = ETF holdings change"),
               _crow(">=1K ex-exchange ex-ETF (residual, approx.)", resid, "S/P (code)",
                     f"to the last ETF date; history from {fd(common[0])}", level=False)]
    # coin-age bands: fraction of supply (4 decimals) x Coin Metrics supply
    age = {}
    tape_age = {}
    res_btc = np.nan
    if exists("bgeo_address-cohorts.json"):
        ac = pd.DataFrame(jload("bgeo_address-cohorts.json"))
        ac.index = pd.to_datetime(ac["d"])
        ac = ac.sort_index()
        fr = ac[AGE_BANDS].apply(pd.to_numeric, errors="coerce")
        s_al = sup.reindex(fr.index, method="ffill")
        res_btc = 0.0001 * float(sup.iloc[-1])
        for lab, first in AGE_GE.items():
            cols = AGE_BANDS[AGE_BANDS.index(first):]
            btc = (fr[cols].sum(axis=1) * s_al).dropna()
            row = _crow(f"{lab} coin age", btc, "S", f"{len(cols)} bands")
            row["d365"] = _chg(btc, 365)
            row["pct_supply"] = float(fr[cols].sum(axis=1).iloc[-1] * 100)
            age[lab] = row
            tape_age[lab] = btc.diff()
    # LTH (155D+) and LTH-SOPR
    lth = lths.dropna()
    lrow = _crow("LTH supply (155D+)", lth)
    lrow["d365"] = _chg(lth, 365)
    lsr = bg("lth-sopr", "lthSopr")
    lsopr = {}
    if len(lsr):
        l30 = lsr[lsr.index > lsr.index[-1] - pd.Timedelta(days=30)]
        m30 = lsr.rolling(30, min_periods=20).mean()
        lsopr = {"last": float(lsr.iloc[-1]), "asof": fd(lsr.index[-1]), "mean30": float(l30.mean()), "min30": float(l30.min()),
                 "pct_last": pctile(lsr, float(lsr.iloc[-1])), "pct_mean30": pctile(m30, float(m30.iloc[-1])), "hist_from": fd(lsr.index[0])}
    # CDD and exchange net-flow tapes (raw daily, not forward-filled)
    cd = bg("cdd", "cdd")
    med365 = float(cd[cd.index > cd.index[-1] - pd.Timedelta(days=365)].median())
    cd30 = cd[cd.index > cd.index[-1] - pd.Timedelta(days=30)]
    cdd_top = [{"date": fd(d), "cdd": float(v), "x_med": float(v) / med365, "pct": pctile(cd, float(v))}
               for d, v in cd30.sort_values(ascending=False).iloc[:5].items()]
    exn = (cm.FlowInExNtv - cm.FlowOutExNtv).dropna()
    ex30 = exn[exn.index > exn.index[-1] - pd.Timedelta(days=30)]
    exh = exn[exn.index >= TWO_CYCLES]
    ex_top = [{"date": fd(d), "btc": float(v), "pct": pctile(exh, float(v))} for d, v in ex30.sort_values(ascending=False).iloc[:5].items()]
    # last-7-day tape
    P = cm.PriceUSD.dropna()
    d_ge1k = ge1k.diff()
    d_lth = lth.diff()
    tape = []
    for d in sorted(set(ge1k.index[-7:]) | set(cd.index[-7:]))[-7:]:
        tape.append({"date": fd(d), "price": float(P.get(d, np.nan)), "ge1k": float(d_ge1k.get(d, np.nan)),
                     "exch": float(exn.get(d, np.nan)), "ge1k_ex": float(d_ge1k.get(d, np.nan)) - float(exn.get(d, np.nan)), "ge1y": float(tape_age.get(">=1Y", pd.Series(dtype=float)).get(d, np.nan)),
                     "ge5y": float(tape_age.get(">=5Y", pd.Series(dtype=float)).get(d, np.nan)),
                     "ge10y": float(tape_age.get(">=10Y", pd.Series(dtype=float)).get(d, np.nan)),
                     "lth": float(d_lth.get(d, np.nan)), "cdd_x": float(cd.get(d, np.nan)) / med365})
    last2 = {k: float(np.nansum([x[k] for x in tape[-2:]])) for k in ("ge1k", "exch", "ge1k_ex", "ge1y", "ge5y", "ge10y", "lth")}
    last2["dates"] = f"{tape[-2]['date'][:5]}–{tape[-1]['date']}" if len(tape) >= 2 else ""
    rz = cohorts[-1]
    out = {"cohorts": cohorts, "last2": last2, "age": age, "lth": lrow, "lth_sopr": lsopr, "cdd_top": cdd_top, "cdd_med365": med365,
           "ex_top": ex_top, "tape": tape, "age_resolution_btc": res_btc,
           "news": ctx["research"].get("whales_news", []),
           "sub": sub(">=1K whales ex-exch ex-ETF 30D (approx.)", rz["d30"], rz["pct30"], s_high(rz["pct30"]), " BTC",
                      "address-based; exchange (CM) and ETF (BGeo) stripped in code", "S", pd.Timestamp(common[-1])),
           "asof": fd(w10k.index[-1]), "asof_ts": w10k.index[-1], "resid_asof": fd(common[-1])}
    return out


def m3(ctx):
    cm = ctx["cm"][ctx["cm"].index <= ctx["close_date"]]
    lths = daily(bg("long-term-hodler-supply-btc", "longTermHodlerSupplyBtc"))
    sip = bg("supply-in-profit-pct", "supplyInProfitPct")
    sths = daily(bg("sth-sopr", "sthSopr"))
    asopr = bg("asopr", "asopr")
    rr = bg("reserve-risk", "reserveRisk")
    h5 = daily(bg("hodl-five-year", "hodlFiveYear"))
    cdd = daily(bg("cdd", "cdd"))
    pcr = bg("mining-cost", "priceCostRatio")
    lth30 = (lths / lths.shift(30) - 1) * 100
    sth7 = sths.rolling(7).mean()
    exn30 = (cm.FlowInExNtv - cm.FlowOutExNtv).rolling(30).sum()
    exs = cm.SplyExNtv
    h530 = (h5 - h5.shift(30)) * 100
    cdd30 = cdd.rolling(30).mean()
    subs = []

    def add(name, s, low_good, unit="", tier="S", note="", start=None, fmt=None):
        s = s.dropna()
        if not len(s):
            subs.append(sub(name, None, None, np.nan, unit, "N/A", tier))
            return
        v = float(s.iloc[-1])
        p = pctile(s, v, start)
        subs.append(sub(name, v, p, s_low(p) if low_good else s_high(p), unit, note, tier, s.index[-1]))

    add("LTH supply 30D change", lth30, False, "%", note="rising = accumulation")
    add("Supply in profit", sip, True, "%", note="low = capitulation zone")
    add("STH-SOPR (7D avg)", sth7, True, "", note="< 1 = short-term holders selling at a loss")
    add("Exchange net flow 30D", exn30, True, " BTC", tier="P", note="+ = net inflow to exchanges", start=TWO_CYCLES)
    add(">=5Y supply 30D change", h530, False, " pp", note="falling = dormant coins moving")
    add("Coin-days destroyed 30D avg", cdd30, True, "", note="high = old coins spent")
    add("Reserve Risk", rr, True, "", note="low = strong LTH conviction vs price")
    add("Price / production cost", pcr, True, "x", note="< 1 = below estimated all-in cost")
    m4r = ctx["res"]["M4"]
    subs.append(sub("Hash ribbon", m4r["ribbon_state"], None, m4r["ribbon_score"], "", "rule-based", "P", ctx["close_date"]))
    # network activity (weight 0) and fee share
    act = cm.AdrActCnt
    tx = cm.TxCnt
    net = {"active_addr_30d_vs_365d_pct": float(act.rolling(30).mean().iloc[-1] / act.rolling(365).mean().iloc[-1] - 1) * 100,
           "tx_30d_vs_365d_pct": float(tx.rolling(30).mean().iloc[-1] / tx.rolling(365).mean().iloc[-1] - 1) * 100,
           "fee_share_30d_pct": m4r["fee_share_30d_pct"],
           "exchange_supply_btc": float(exs.dropna().iloc[-1]) if exs.notna().any() else np.nan,
           "exchange_supply_30d_chg_btc": float(exs.dropna().iloc[-1] - exs.dropna().iloc[-31]) if exs.notna().sum() > 31 else np.nan,
           "note": "weight 0: ETF/custodial consolidation distorts address and tx counts"}
    rs = ctx["research"].get("tails", {})
    overhang = {"mtgox_btc": rs.get("mtgox_remaining_btc", {}).get("value"),
                "mtgox_asof": rs.get("mtgox_remaining_btc", {}).get("asof"),
                "us_gov_btc_lead": rs.get("us_gov_btc_tracker", {}).get("value"),
                "movement_30d": "N/A (no wallet-level primary source this run)"}
    asopr_v = float(asopr.iloc[-1]) if len(asopr) else np.nan
    wh = whale_block(ctx, cm, lths)
    if wh.get("sub"):
        subs.insert(5, wh["sub"])
    score = mean_ok([s["score"] for s in subs])
    ctx["res"]["M3"] = {"subs": subs, "network": net, "overhang": overhang, "asopr": asopr_v,
                        "asopr_date": fd(asopr.index[-1]) if len(asopr) else None, "score": score, "whales": wh}
    for nm, s, lag in (("LTH supply / supply in profit / Reserve Risk / >=5Y HODL", lths, 2),
                       ("STH-SOPR / aSOPR", sths, 2), ("Coin-days destroyed", cdd, 2)):
        d = s.dropna().index[-1] if len(s.dropna()) else None
        health(ctx, nm, "bitcoin-data.com (BGeometrics)", "S", d, freshness(d, lag) if d is not None else "N/A",
               "free tier ~4y history; percentiles are vs 4y, not full history")
    if wh:
        d = wh["asof_ts"]
        health(ctx, "Whale cohorts (>= 1k BTC) / coin-age bands / LTH-SOPR", "bitcoin-data.com (BGeometrics)", "S", d,
               freshness(d, 2), "address-based, not entity-adjusted; residual strips exchange (CM, P) + ETF (BGeo, S) in code")
    else:
        health(ctx, "Whale cohort balances (>= 1k BTC)", "-", "-", None, "N/A", "BGeometrics cohort files missing; weight dropped")
    health(ctx, "Named-wallet moves (dormant / Mt Gox / gov / treasuries)", "news citing Arkham, Whale Alert, Glassnode, Santiment",
           "S/L", pd.Timestamp("2026-12-04"), "PARTIAL", "no free wallet-level primary feed; each item tiered in research file")


# =============================================================================================== M5 — FLOWS
def _cb_hour_close(ts: int):
    fx = jload("fx_and_spot_snap.json")
    rows = sorted(fx.get("coinbase_1h_0412_0512", []), key=lambda r: r[0])
    for r in rows:
        if r[0] <= ts < r[0] + 3600:
            return float(r[4]), r[0]
    if rows:
        r = min(rows, key=lambda r: abs(r[0] - ts))
        return float(r[4]), r[0]
    return np.nan, None


def _cb_minute_close(ts: int):
    fx = jload("fx_and_spot_snap.json")
    rows = sorted(fx.get("coinbase_1m_0730_0745", []), key=lambda r: r[0])
    best = None
    for r in rows:
        if r[0] <= ts < r[0] + 60:
            return float(r[4]), r[0]
        if best is None or abs(r[0] - ts) < abs(best[0] - ts):
            best = r
    return (float(best[4]), best[0]) if best else (np.nan, None)


def m5(ctx):
    cm = ctx["cm"]
    P = cm.PriceUSD.dropna()
    supply = float(cm.SplyCur.dropna().iloc[-1])
    rs = ctx["research"]
    fl = rs.get("flows", {})
    subs = []
    ef = bg("etf-flow-btc", "etfFlow")
    res = {}
    if len(ef):
        r5, r20, r60 = ef.rolling(5).sum(), ef.rolling(20).sum(), ef.rolling(60).sum()
        efu = ef * P.reindex(ef.index, method="ffill")
        res["etf"] = {"asof": fd(ef.index[-1]), "d1_btc": float(ef.iloc[-1]),
                      "f5_btc": float(r5.iloc[-1]), "f20_btc": float(r20.iloc[-1]), "f60_btc": float(r60.iloc[-1]),
                      "f5_usd": float(efu.iloc[-5:].sum()), "f20_usd": float(efu.iloc[-20:].sum()),
                      "f60_usd": float(efu.iloc[-60:].sum()),
                      "pct20": pctile(r20, float(r20.iloc[-1])), "pct5": pctile(r5, float(r5.iloc[-1])),
                      "med_20d_btc": float(r20.median()),
                      "p05_20d_btc": float(r20.quantile(0.05)), "p95_20d_btc": float(r20.quantile(0.95))}
        cum = bg("etf-btc-total", "etfBtcTotal")
        res["etf"]["cum_net_since_launch_btc"] = float(cum.iloc[-1]) if len(cum) else np.nan
        w0, w1 = ef.index[-20], ef.index[-1]
        iss = float(cm.IssTotNtv[(cm.index >= w0) & (cm.index <= w1)].sum())
        pchg = float(P[P.index <= w1].iloc[-1] / P[P.index <= w0].iloc[-1] - 1) * 100
        res["etf"]["issuance_same_window_btc"] = iss
        res["etf"]["price_chg_same_window_pct"] = pchg
        res["etf"]["divergence"] = ("CONFIRMING (flows and price same sign)" if np.sign(pchg) == np.sign(r20.iloc[-1])
                                    else "DIVERGING (flows vs price opposite sign)")
        subs.append(sub("ETF net flow 20D", float(r20.iloc[-1]), res["etf"]["pct20"], s_high(res["etf"]["pct20"]), " BTC", tier="S", asof=ef.index[-1]))
        subs.append(sub("ETF net flow 5D", float(r5.iloc[-1]), res["etf"]["pct5"], s_high(res["etf"]["pct5"]), " BTC", tier="S", asof=ef.index[-1]))
        health(ctx, "US spot ETF daily net flow (BTC)", "bitcoin-data.com (BGeometrics)", "S", ef.index[-1],
               freshness(ef.index[-1], 3), "issuer pages = answer; lead (Farside via news) used for 03-04/12 only")
    lead = fl.get("etf_daily_usd_m_lead", [])
    res["etf_lead_days"] = [{"date": fd(x["date"]), "usd_m": x["net_usd_m"], "ibit_usd_m": x.get("ibit_usd_m")} for x in lead]
    nov = fl.get("etf_nov2026_total_usd_b_lead", {})
    res["etf_nov_lead"] = {"usd_b": nov.get("value"), "ibit_share_pct": nov.get("ibit_share_pct")}
    ib = fl.get("ibit_issuer", {})
    if ib:
        ibit_btc = ib["shares_outstanding"] * ib["basket_btc"] / ib["basket_shares"]
        res["ibit"] = {"btc": ibit_btc, "pct_supply": ibit_btc / supply * 100, "asof": fd(ib["asof"]),
                       "nav": ib["nav_usd"], "fee_pct": ib["sponsor_fee_pct"], "prem_0312_pct": ib.get("premium_discount_0312_pct"),
                       "btc_per_share": ib["basket_btc"] / ib["basket_shares"], "net_assets": ib["net_assets_usd"]}
        res["ibit"]["nav_implied_btc_px"] = ib["nav_usd"] / res["ibit"]["btc_per_share"]
        q = jload("ibkr_quotes.json")["IBIT"]
        px, cts = _cb_hour_close(q["ts"])
        res["ibit"]["ibkr_last"] = q["last"]
        res["ibit"]["ibkr_ts_myt"] = ts_myt(pd.Timestamp(q["ts"], unit="s", tz="UTC"))
        res["ibit"]["btc_at_ibkr_ts"] = px
        res["ibit"]["prem_vs_spot_at_ts_pct"] = (q["last"] / (px * res["ibit"]["btc_per_share"]) - 1) * 100
        health(ctx, "IBIT shares / basket / NAV / fee", "iShares product page", "P", pd.Timestamp(ib["asof"]), "OK")
    tot = fl.get("etf_total_btc_lead", {})
    res["etf_total_lead"] = {"btc": tot.get("value"), "asof": fd(tot.get("asof")) if tot.get("asof") else None,
                             "pct_supply": tot["value"] / supply * 100 if tot.get("value") else np.nan}
    res["ibit_10q"] = fl.get("ibit_10q_btc_0930", {}).get("value")
    # ---- Strategy (SEC 10-Q + 8-Ks, P) mNAV in code
    st = fl.get("strategy", {})
    if st:
        q = jload("ibkr_quotes.json")["MSTR"]
        px, cts = _cb_hour_close(q["ts"])
        wk = st["weekly"]
        shares = st["class_a_shares_2510"] + st["class_b_shares_2510"] + sum(w["mstr_shares_sold"] for w in wk)
        mcap = shares * q["last"]
        nav = st["holdings_btc"] * px
        debt = (st["convert_principal_0930_usd_b"] + st["other_secured_debt_carry_0930_usd_b"]) * 1e9
        strc_cut = sum(st.get("strc_shares_repurchased_nov", [])) * 100.0
        pref = st["pref_liq_pref_0930_usd_b"] * 1e9 - strc_cut
        cash = wk[-1]["usd_reserve_b"] * 1e9 + wk[-1]["usd_cash_m"] * 1e6
        ev = mcap + debt + pref - cash
        divs = [w["pref_div_from_reserve_usd_m"] for w in wk]
        bought = sum(w["btc_bought"] for w in wk)
        res["strategy"] = {
            "holdings": st["holdings_btc"], "asof": fd(st["holdings_asof"]), "avg_cost": st["avg_cost_usd"],
            "shares_floor": shares, "mstr_px": q["last"], "mstr_ts_myt": ts_myt(pd.Timestamp(q["ts"], unit="s", tz="UTC")),
            "btc_px_same_time": px, "mcap": mcap, "btc_nav": nav, "debt": debt, "pref": pref, "cash_reserve": cash,
            "ev": ev, "mnav_basic": mcap / nav, "mnav_ev": ev / nav, "leverage_claims_to_nav": (debt + pref) / nav,
            "btc_vs_avg_cost_pct": (ctx["close"] / st["avg_cost_usd"] - 1) * 100,
            "pref_div_weekly_avg_m": float(np.mean(divs)), "reserve_years": cash / (float(np.mean(divs)) * 1e6 * 52),
            "btc_bought_4w": bought, "btc_bought_4w_avgpx": sum(w["btc_bought"] * w["avg_px"] for w in wk) / bought,
            "mstr_shares_sold_4w": sum(w["mstr_shares_sold"] for w in wk),
            "strc_repurchased_4w_usd_m": sum(w["strc_repurchased_usd_m"] for w in wk),
            "btc_sold_q3": st.get("btc_sold_q3_2026"), "notes": st.get("notes"),
        }
        mb = res["strategy"]["mnav_basic"]
        subs.append(sub("Strategy basic mNAV", mb, None, -1.0 if mb < 1 else (1.0 if mb > 1.5 else 0.0), "x",
                        "structural buyer impaired below 1.0x", "P", pd.Timestamp(st["holdings_asof"])))
        health(ctx, "Strategy holdings / capital stack / weekly 8-Ks", "SEC EDGAR 10-Q + 8-K", "P",
               pd.Timestamp(st["holdings_asof"]), "OK", "share count is a floor (late-Oct ATM not captured)")
        health(ctx, "MSTR / IBIT / FBTC quotes", "IBKR get_price_snapshot", "P",
               pd.Timestamp(q["ts"], unit="s").normalize(), "OK", "after-hours prints (FROZEN); market data only")
    # ---- absorption ratio over the 4 Strategy weeks (02/11..29/11)
    if st and len(ef):
        w_end = pd.Timestamp(st["weekly"][-1]["week_end"])
        w_start = w_end - pd.Timedelta(days=27)
        etf_w = float(ef[(ef.index >= w_start) & (ef.index <= w_end)].sum())
        iss_w = float(cm.IssTotNtv[(cm.index >= w_start) & (cm.index <= w_end)].sum())
        strat_w = float(sum(w["btc_bought"] for w in st["weekly"]))
        ratio = (etf_w + strat_w) / iss_w
        res["absorption"] = {"window": f"{fd(w_start)}-{fd(w_end)}", "etf_btc": etf_w, "strategy_btc": strat_w,
                             "issuance_btc": iss_w, "ratio": ratio}
        subs.append(sub("Absorption ratio 28D (ETF+Strategy)/issuance", ratio, None, clip2(ratio), "x", "", "P/S", w_end))
    # ---- stablecoins
    sc = jload("stablecoins.json")
    ser = {}
    for k in ("USDT", "USDC"):
        s = pd.Series({pd.Timestamp(t, unit="s").normalize(): v for t, v in sc.get(k, [])}).sort_index()
        ser[k] = s[~s.index.duplicated(keep="last")]
    tot_sc = (daily(ser["USDT"]) + daily(ser["USDC"]).reindex(daily(ser["USDT"]).index).ffill()).dropna()
    chg30 = (tot_sc / tot_sc.shift(30) - 1) * 100
    v = float(chg30.iloc[-1])
    p = pctile(chg30, v, "2020-01-01")
    res["stablecoins"] = {"total_usd": float(tot_sc.iloc[-1]), "asof": fd(tot_sc.index[-1]), "chg30_pct": v,
                          "chg30_usd": float(tot_sc.iloc[-1] - tot_sc.iloc[-31]), "pct": p,
                          "usdt": float(ser["USDT"].iloc[-1]), "usdc": float(ser["USDC"].iloc[-1])}
    subs.append(sub("Stablecoin supply 30D change (USDT+USDC)", v, p, s_high(p), "%", "", "S", tot_sc.index[-1]))
    health(ctx, "Stablecoin supply USDT + USDC", "DefiLlama (on-chain circulating)", "S", tot_sc.index[-1],
           freshness(tot_sc.index[-1], 2), "issuer attestation pages are the answer; on-chain supply used")
    # ---- premia (exchange APIs, P)
    sp = jload("spot_premia.json")
    okx = jload("okx.json")
    cbp = float(sp["coinbase"]["price"])
    okx_last = float(okx["spot_BTC-USDT"]["data"][0]["last"])
    usdt = float(sp["kraken_usdt"]["result"]["USDTZUSD"]["c"][0])
    cb_prem = (cbp / (okx_last * usdt) - 1) * 1e4
    up = {u["market"]: float(u["trade_price"]) for u in sp.get("upbit", [])}
    fx = jload("fx_and_spot_snap.json")
    krw = fx.get("KRW=X", {}).get("regularMarketPrice")
    kimchi_usdt = (up["KRW-BTC"] / (up["KRW-USDT"] * okx_last) - 1) * 100 if "KRW-USDT" in up else np.nan
    kimchi_fx = (up["KRW-BTC"] / (krw * cbp) - 1) * 100 if krw else np.nan
    res["premia"] = {"coinbase_bps": cb_prem, "usdt_usd": usdt, "kimchi_vs_usdt_pct": kimchi_usdt,
                     "kimchi_vs_fx_pct": kimchi_fx, "usdkrw_yahoo": krw, "asof_myt": ts_myt(ctx["live_ts"])}
    subs.append(sub("Coinbase premium", cb_prem, None, 1.0 if cb_prem > 10 else (-1.0 if cb_prem < -10 else 0.0), " bp", "vs OKX USDT x USDT/USD", "P", ctx["live_ts"].tz_convert(None)))
    k = kimchi_usdt
    subs.append(sub("Korea premium (vs USDT)", k, None, (-1.0 if k > 3 else (0.5 if k < 0 else 0.0)) if ok(k) else np.nan, "%", "Upbit", "P", ctx["live_ts"].tz_convert(None)))
    health(ctx, "Coinbase / Kraken / Upbit / OKX spot (premia)", "exchange public APIs", "P",
           ctx["live_ts"].tz_convert(None).normalize(), "OK")
    health(ctx, "HK spot ETF flows / holdings", "-", "-", None, "N/A", "not pulled this run; weight dropped")
    reg = {r["item"]: r for r in rs.get("regulation", [])}
    res["sbr"] = reg.get("US Strategic Bitcoin Reserve", {}).get("status")
    res["other_treasuries"] = [dict(fl[k], who=n) for k, n in (("metaplanet", "Metaplanet"), ("trump_media", "Trump Media"),
                                                             ("msci_strategy", "MSCI / Strategy")) if fl.get(k)]
    res["subs"] = subs
    res["score"] = mean_ok([s["score"] for s in subs])
    ctx["res"]["M5"] = res


# =============================================================================================== M6 — DERIVATIVES
def _parse_opt(name):
    _, exp, k, cp = name.split("-")
    e = dt.datetime.strptime(exp, "%d%b%y").replace(hour=8, tzinfo=UTC)
    return e, float(k), cp


def _bs_delta(F, K, T, iv, cp):
    if T <= 0 or iv <= 0:
        return np.nan
    d1 = (math.log(F / K) + 0.5 * iv * iv * T) / (iv * math.sqrt(T))
    return norm_cdf(d1) if cp == "C" else norm_cdf(d1) - 1


def m6(ctx):
    close = ctx["close"]
    supply = float(ctx["cm"].SplyCur.dropna().iloc[-1])
    mcap = close * supply
    okx = jload("okx.json")
    der = jload("deribit.json")
    kr = jload("kraken_futures.json")
    hl = jload("hyperliquid.json")["btc_ctx"]
    venues = []

    def okx_f(inst):
        return float(okx[f"funding_now_{inst}"]["data"][0]["fundingRate"])

    def okx_24h(inst):
        h_ = sorted(okx[f"funding_hist_{inst}"], key=lambda r: int(r["fundingTime"]))
        return float(np.mean([float(r["fundingRate"]) for r in h_[-3:]]))
    dh = sorted(der["perp_funding_hist"], key=lambda r: r["timestamp"])
    khs = sorted(kr["funding_hist"], key=lambda r: r["timestamp"])
    perp = next(f for f in der["futures"] if f["instrument_name"] == "BTC-PERPETUAL")
    kt = kr["tickers"][0]
    venues.append(dict(venue="OKX BTC-USDT-SWAP", margin="stable", rate=okx_f("BTC-USDT-SWAP"), r24=okx_24h("BTC-USDT-SWAP"),
                       per_h=8, oi=float(okx["oi_swap_usdt"]["data"][0]["oiUsd"])))
    venues.append(dict(venue="OKX BTC-USD-SWAP", margin="coin", rate=okx_f("BTC-USD-SWAP"), r24=okx_24h("BTC-USD-SWAP"),
                       per_h=8, oi=float(okx["oi_swap_usd"]["data"][0]["oiUsd"])))
    venues.append(dict(venue="Deribit BTC-PERPETUAL", margin="coin", rate=float(dh[-1]["interest_8h"]) / 8,
                       r24=float(np.mean([r["interest_1h"] for r in dh[-24:]])), per_h=1, oi=float(perp["open_interest"])))
    venues.append(dict(venue="Kraken PF_XBTUSD", margin="stable", rate=float(kt["relativeFundingRate"]),
                       r24=float(np.mean([r["relativeFundingRate"] for r in khs[-24:]])), per_h=1,
                       oi=float(kt["openInterest"]) * float(kt["markPrice"])))
    venues.append(dict(venue="Hyperliquid BTC", margin="stable", rate=float(hl["funding"]), r24=float(hl["funding"]), per_h=1,
                       oi=float(hl["openInterest"]) * float(hl["markPx"]), note="current only"))
    for v in venues:
        v["ann_pct"] = v["rate"] * (24 / v["per_h"]) * 365 * 100
        v["ann24_pct"] = v["r24"] * (24 / v["per_h"]) * 365 * 100
    oi_sum = sum(v["oi"] for v in venues)
    f_ow = sum(v["ann24_pct"] * v["oi"] for v in venues) / oi_sum
    f_ow_now = sum(v["ann_pct"] * v["oi"] for v in venues) / oi_sum
    # funding history (OKX USDT swap, 8h prints; Kraken hourly; Deribit hourly)
    oh = pd.Series({pd.Timestamp(int(r["fundingTime"]), unit="ms"): float(r["fundingRate"]) for r in okx["funding_hist_BTC-USDT-SWAP"]}).sort_index()
    okx_ann = oh * 3 * 365 * 100
    kh = pd.Series({pd.Timestamp(r["timestamp"]): r["relativeFundingRate"] for r in kr["funding_hist"]}).sort_index() * 24 * 365 * 100
    dhs = pd.Series({pd.Timestamp(r["timestamp"], unit="ms"): r["interest_1h"] for r in dh}).sort_index() * 24 * 365 * 100
    fh = {"okx_7d": float(okx_ann.iloc[-21:].mean()), "okx_30d": float(okx_ann.iloc[-90:].mean()),
          "okx_min_hist": float(okx_ann.min()), "okx_hist_from": fd(okx_ann.index[0]),
          "okx_pct_now": pctile(okx_ann, float(okx_ann.iloc[-1])),
          "kraken_7d": float(kh.iloc[-168:].mean()), "deribit_7d": float(dhs.iloc[-168:].mean())}
    # CoinGecko all-venue cross-check (lead)
    cg = jload("coingecko_btc_perps.json")
    cg_oi = sum(float(t.get("open_interest") or 0) for t in cg)
    cg_f = sum(float(t.get("funding_rate") or 0) * 1095 * float(t.get("open_interest") or 0) for t in cg) / cg_oi if cg_oi else np.nan
    # other OI (OKX dated futures, Deribit dated futures, CME via CFTC)
    okx_fut = sum(float(x["oiUsd"]) for k in ("oi_fut_usd", "oi_fut_usdt") for x in okx[k]["data"])
    der_fut = sum(float(f["open_interest"]) for f in der["futures"] if f["instrument_name"] != "BTC-PERPETUAL")
    cot = pd.DataFrame(jload("cftc_tff_btc.json"))
    cot["date"] = pd.to_datetime(cot["report_date_as_yyyy_mm_dd"])
    cot["units"] = cot["contract_units"].str.extract(r"([\d.]+)").astype(float)
    for c in ("open_interest_all", "lev_money_positions_long", "lev_money_positions_short", "asset_mgr_positions_long",
              "asset_mgr_positions_short", "dealer_positions_long_all", "dealer_positions_short_all"):
        cot[c] = pd.to_numeric(cot[c], errors="coerce")
    cot["oi_btc"] = cot.open_interest_all * cot.units
    cot["lev_net"] = (cot.lev_money_positions_long - cot.lev_money_positions_short) * cot.units
    cot["am_net"] = (cot.asset_mgr_positions_long - cot.asset_mgr_positions_short) * cot.units
    cot["dealer_net"] = (cot.dealer_positions_long_all - cot.dealer_positions_short_all) * cot.units
    g = cot.groupby("date")[["oi_btc", "lev_net", "am_net", "dealer_net"]].sum().sort_index()
    lastc = g.iloc[-1]
    cme_oi_usd = float(lastc.oi_btc) * close
    lev3y = g.lev_net[g.index >= g.index[-1] - pd.Timedelta(days=3 * 365)]
    cotr = {"date": fd(g.index[-1]), "oi_btc": float(lastc.oi_btc), "lev_net_btc": float(lastc.lev_net),
            "lev_net_chg_1w": float(lastc.lev_net - g.lev_net.iloc[-2]), "am_net_btc": float(lastc.am_net),
            "dealer_net_btc": float(lastc.dealer_net), "lev_net_pct_3y": pctile(lev3y, float(lastc.lev_net)),
            "basis_trade_signature": bool(lastc.lev_net < 0 and lastc.am_net > 0)}
    known_oi = oi_sum + okx_fut + der_fut + cme_oi_usd
    coin_m = sum(v["oi"] for v in venues if v["margin"] == "coin") + der_fut + sum(float(x["oiUsd"]) for x in okx["oi_fut_usd"]["data"])
    stable_m = sum(v["oi"] for v in venues if v["margin"] == "stable") + sum(float(x["oiUsd"]) for x in okx["oi_fut_usdt"]["data"])
    # OKX OI history (rubik, 180D) as the OI/mcap percentile proxy
    rb = pd.Series({pd.Timestamp(int(r[0]), unit="ms").normalize(): float(r[1]) for r in okx["rubik_oi_vol_1d"]["data"]}).sort_index()
    mc_hist = ctx["cm"].CapMrktCurUSD.reindex(rb.index, method="ffill")
    okx_oi_mc = rb / mc_hist * 100
    oi_pct = pctile(okx_oi_mc, float(okx_oi_mc.iloc[-1]))
    # CME basis: IBKR MBT quotes vs Coinbase 1m at the same timestamp; TV CME:BTC1! settle vs Coinbase hourly
    basis = []
    for f in jload("ibkr_quotes.json").get("MBT_FUT", []):
        if not f.get("last") or not f.get("ts"):
            continue
        s, _ = _cb_minute_close(f["ts"])
        if not ok(s) or abs(s / f["last"] - 1) > 0.2:
            continue
        ltd = dt.datetime.strptime(str(f["last_trading_date"]), "%Y%m%d").replace(hour=16, tzinfo=UTC)
        days = (ltd - dt.datetime.fromtimestamp(f["ts"], UTC)).total_seconds() / 86400
        b = f["last"] / s - 1
        stale = "stale" in str(f.get("status", "")).lower() or abs(f["ts"] - ctx["live_ts"].timestamp()) > 6 * 3600
        basis.append({"contract": f["symbol"], "fut": f["last"], "spot": s, "days": days, "basis_pct": b * 100,
                      "ann_pct": b * 365 / days * 100, "oi": f.get("oi"), "stale": stale,
                      "ts_myt": ts_myt(pd.Timestamp(f["ts"], unit="s", tz="UTC"))})
    # (CME:BTC1! daily closes are not used for basis: CME crypto futures now trade through the weekend and the
    #  bar-close time cannot be matched to spot reliably; IBKR quotes are matched to the Coinbase minute instead)
    prim = [b for b in basis if b["contract"].startswith("MBTF") and not b["stale"]] or \
           [b for b in basis if not b["stale"] and b["days"] > 14] or basis
    cme_ann = prim[0]["ann_pct"] if prim else np.nan
    # Deribit options: skew, ATM IV, put/call OI, max pain
    rows = []
    for o in der["options"]:
        try:
            e, k, cp = _parse_opt(o["instrument_name"])
        except Exception:  # noqa: BLE001
            continue
        now = dt.datetime.fromtimestamp(o["creation_timestamp"] / 1000, UTC)
        T = (e - now).total_seconds() / (365 * 86400)
        iv = (o.get("mark_iv") or 0) / 100
        F = o.get("underlying_price")
        rows.append(dict(exp=e, k=k, cp=cp, T=T, iv=iv, F=F, oi=o.get("open_interest") or 0.0,
                         mark=o.get("mark_price"), delta=_bs_delta(F, k, T, iv, cp) if F and iv > 0 else np.nan))
    od = pd.DataFrame(rows)
    exps = sorted(od.exp.unique())
    by_exp = []
    for e in exps:
        x = od[od.exp == e]
        T = float(x["T"].iloc[0])
        if T * 365 < 2:
            continue
        F = float(x["F"].median())
        c = x[(x.cp == "C") & x.delta.notna()].sort_values("delta")
        p_ = x[(x.cp == "P") & x.delta.notna()].sort_values("delta")
        c25 = float(np.interp(0.25, c.delta, c.iv)) if len(c) > 3 and c.delta.min() < 0.25 < c.delta.max() else np.nan
        p25 = float(np.interp(-0.25, p_.delta, p_.iv)) if len(p_) > 3 and p_.delta.min() < -0.25 < p_.delta.max() else np.nan
        otm = pd.concat([x[(x.cp == "C") & (x.k >= F)], x[(x.cp == "P") & (x.k <= F)]]).sort_values("k")
        otm = otm[otm.iv > 0]
        atm = float(np.interp(F, otm.k, otm.iv)) if len(otm) > 3 else np.nan
        oic, oip = float(x[x.cp == "C"].oi.sum()), float(x[x.cp == "P"].oi.sum())
        ks = sorted(x.k.unique())
        pay = [float((x[x.cp == "C"].oi * np.maximum(0, K - x[x.cp == "C"].k)).sum()
                     + (x[x.cp == "P"].oi * np.maximum(0, x[x.cp == "P"].k - K)).sum()) for K in ks]
        mp = ks[int(np.argmin(pay))] if ks else np.nan
        by_exp.append(dict(exp=pd.Timestamp(e).tz_convert(None), days=T * 365, F=F, atm_iv=atm * 100 if ok(atm) else np.nan,
                           c25=c25 * 100 if ok(c25) else np.nan, p25=p25 * 100 if ok(p25) else np.nan,
                           skew=(p25 - c25) * 100 if ok(p25) and ok(c25) else np.nan,
                           oi_c=oic, oi_p=oip, pc=oip / oic if oic else np.nan, max_pain=mp))
    be = pd.DataFrame(by_exp)

    def pick(days):
        if not len(be):
            return None
        i = (be.days - days).abs().idxmin()
        return be.loc[i].to_dict()
    tenors = {f"{d}D": pick(d) for d in (7, 30, 90, 180)}
    # next monthly/quarterly = last-Friday expiries
    lf = be[be.exp.apply(lambda d: (d + pd.Timedelta(days=7)).month != d.month and d.weekday() == 4)] if len(be) else be
    nxt = lf.iloc[0].to_dict() if len(lf) else None
    pc_all = float(od[od.cp == "P"].oi.sum() / od[od.cp == "C"].oi.sum())
    # open-interest walls: strikes with the most OI (BTC) across expiries <= 35 days
    near = od[(od["T"] * 365 >= 0) & (od["T"] * 365 <= 35)]
    walls = {}
    for cp_, nm in (("P", "puts"), ("C", "calls")):
        gw = near[near.cp == cp_].groupby("k").oi.sum().sort_values(ascending=False)   # not "g": that name holds the COT frame
        walls[nm] = [{"strike": float(k), "oi_btc": float(v), "share_pct": float(v / gw.sum() * 100)} for k, v in gw.iloc[:4].items()]
    walls["window"] = "Deribit expiries <= 35 days"
    # futures term structure (Deribit dated futures)
    idx_px = float(der["index"]["index_price"])
    ts_rows = []
    for f in der["futures"]:
        if f["instrument_name"] == "BTC-PERPETUAL":
            continue
        e = dt.datetime.strptime(f["instrument_name"].split("-")[1], "%d%b%y").replace(hour=8, tzinfo=UTC)
        now = dt.datetime.fromtimestamp(f["creation_timestamp"] / 1000, UTC)
        days = (e - now).total_seconds() / 86400
        if days < 1:
            continue
        b = f["mark_price"] / idx_px - 1
        ts_rows.append({"inst": f["instrument_name"], "days": days, "mark": f["mark_price"], "basis_pct": b * 100,
                        "ann_pct": b * 365 / days * 100, "oi_usd": f["open_interest"]})
    ts_rows.sort(key=lambda r: r["days"])
    front = next((r for r in ts_rows if r["days"] >= 7), ts_rows[0] if ts_rows else None)
    structure = ("BACKWARDATION" if front and front["ann_pct"] < 0 else "CONTANGO") if front else "N/A"
    # DVOL
    dv = pd.DataFrame(der["dvol_1d"], columns=["t", "o", "h", "l", "c"])
    dv["d"] = pd.to_datetime(dv.t, unit="ms")
    done = dv[dv.d + pd.Timedelta(days=1) <= pd.Timestamp(NOW.replace(tzinfo=None))]
    dvl = float(done.c.iloc[-1])
    dvol = {"close": dvl, "date": fd(done.d.iloc[-1]), "high_completed_bar": float(done.h.iloc[-1]),
            "forming": float(dv.c.iloc[-1]), "pct": pctile(done.set_index("d").c, dvl),
            "chg30": dvl - float(done.c.iloc[-31]), "hist_from": fd(done.d.iloc[0])}
    sk30 = tenors["30D"]["skew"] if tenors.get("30D") else np.nan
    # sub-signal scores (contrarian for CYCLE horizon)
    subs = [
        sub("Funding OI-weighted 24h (5 venues)", f_ow, None,
            2.0 if f_ow < -5 else 1.0 if f_ow < 0 else 0.0 if f_ow <= 10 else -1.0 if f_ow <= 30 else -2.0, "% ann", tier="P"),
        sub("CME basis (annualised)", cme_ann, None,
            (2.0 if cme_ann < 0 else 1.0 if cme_ann < 5 else 0.0 if cme_ann <= 15 else -2.0) if ok(cme_ann) else np.nan, "%", tier="P"),
        sub("OI / mcap (OKX, 180D pct)", float(okx_oi_mc.iloc[-1]), oi_pct,
            (-2.0 if f_ow >= 0 else 1.0) if oi_pct > 90 else (1.0 if oi_pct < 20 else 0.0), "%",
            "OKX-only history; high OI with negative funding = crowded short", "P"),
        sub("25d skew ~30D (put - call)", sk30, None,
            (2.0 if sk30 > 10 else 1.0 if sk30 > 5 else -1.0 if sk30 < -5 else 0.0) if ok(sk30) else np.nan, " vol", tier="P"),
        sub("DVOL percentile", dvl, dvol["pct"], 1.0 if dvol["pct"] > 90 else (-1.0 if dvol["pct"] < 10 else 0.0), "", tier="P"),
        sub("Term structure (Deribit front)", front["ann_pct"] if front else np.nan, None,
            (1.0 if front["ann_pct"] < 0 else -1.0 if front["ann_pct"] > 15 else 0.0) if front else np.nan, "% ann", structure, "P"),
    ]
    res = {"venues": venues, "funding_ow_ann_pct": f_ow, "funding_ow_now_pct": f_ow_now, "funding_hist": fh, "cg_lead": {"oi_usd": cg_oi, "funding_ow_ann_pct_assumed_8h": cg_f, "tickers": len(cg)},
           "oi_perp_5v": oi_sum, "oi_known_total": known_oi, "oi_known_pct_mcap": known_oi / mcap * 100,
           "okx_fut_oi": okx_fut, "deribit_fut_oi": der_fut, "cme_oi_usd": cme_oi_usd, "coin_margined": coin_m, "stable_margined": stable_m,
           "okx_oi_mcap_pct": float(okx_oi_mc.iloc[-1]), "okx_oi_mcap_pctile_180d": oi_pct,
           "cme_basis": basis, "cme_ann_used": cme_ann, "cot": cotr, "tenors": tenors, "next_expiry": nxt, "pc_all": pc_all, "oi_walls": walls,
           "term": ts_rows, "structure": structure, "dvol": dvol, "subs": subs,
           "liq_clusters": "N/A (CoinGlass is lead-only and was not pulled)",
           "okx_ls_ratio": float(okx["rubik_ls_ratio_1d"]["data"][0][1]),
           "okx_taker_buy_sell": float(okx["rubik_taker_1d"]["data"][0][2]) / float(okx["rubik_taker_1d"]["data"][0][1])}
    res["score"] = mean_ok([s["score"] for s in subs])
    ctx["res"]["M6"] = res
    ctx["options"] = od
    for nm, src in (("Perp funding / OI (OKX, Deribit, Kraken, Hyperliquid)", "exchange public APIs"),
                    ("Deribit options (skew, ATM IV, P/C, max pain), futures term, DVOL", "Deribit public API")):
        health(ctx, nm, src, "P", pd.Timestamp(NOW.date()), "OK")
    health(ctx, "CME micro futures (MBTZ6/MBTF7)", "IBKR snapshot (delayed)", "P", pd.Timestamp(NOW.date()), "OK", "delayed quotes")
    health(ctx, "CFTC COT (TFF, CME BTC + Micro)", "publicreporting.cftc.gov", "P", g.index[-1], freshness(g.index[-1], 10))
    health(ctx, "Binance / Bybit funding & OI", "CoinGecko derivatives (aggregator)", "L", pd.Timestamp(NOW.date()), "LEAD",
           "direct APIs not used; cross-check only")
    health(ctx, "Liquidation clusters +/-10%", "-", "-", None, "N/A", "CoinGlass lead-only; weight dropped")
    health(ctx, "BitMEX funding", "bitmex.com API", "P", None, "FAIL", "JSON decode error; venue dropped")


# =============================================================================================== M7 — MACRO
def _fomc_dates():
    out = []
    months = {m: i for i, m in enumerate(["January", "February", "March", "April", "May", "June", "July", "August",
                                           "September", "October", "November", "December"], 1)}
    short = {k[:3]: v for k, v in months.items()}
    for r in jload("fomc_calendar.json"):
        mo = str(r["month"]).split("/")[-1].strip()
        mi = months.get(mo) or short.get(mo[:3])
        nums = [int(x) for x in re.findall(r"\d+", str(r["days"]))]
        if mi and nums:
            try:
                out.append(pd.Timestamp(int(r["year"]), mi, nums[-1]))
            except ValueError:
                pass
    return sorted(set(out))


def m7(ctx):
    asof = ctx["close_date"]
    walcl, tga, rrp = fred("WALCL"), fred("WTREGEN"), fred("RRPONTSYD")
    tga_k = 1000 if tga.median() < 10_000 else 1
    nl = (walcl - tga.reindex(walcl.index, method="ffill") * tga_k - rrp.reindex(walcl.index, method="ffill") * 1000).dropna()
    nl13 = (nl / nl.shift(13) - 1) * 100
    nlv, nl13v = float(nl.iloc[-1]), float(nl13.iloc[-1])
    p_nl = pctile(nl13, nl13v, asof - pd.Timedelta(days=5 * 365))
    # global M2 proxy (US + EZ in USD) — partial
    us = fred("M2SL")
    ez = pd.Series({pd.Timestamp(p + "-01"): v for p, v in jload("ecb_ez_m2.json")}).sort_index()
    eur = fred("DEXUSEU").resample("MS").mean()
    proxy = (us + ez.reindex(us.index) / 1000 * eur.reindex(us.index)).dropna()
    yoy = (proxy / proxy.shift(12) - 1) * 100
    p_m2 = pctile(yoy, float(yoy.iloc[-1]), "2016-01-01")
    # lead-lag test 0..12 weeks: corr(M2 YoY lagged, BTC YoY) on weekly data since 2016
    Pw = ctx["series"]["P"].resample("W-SUN").last()
    btc_yoy = (np.log(Pw) - np.log(Pw.shift(52))).dropna()
    m2_me = yoy.copy()
    m2_me.index = m2_me.index + pd.offsets.MonthEnd(0)
    m2w = m2_me.reindex(m2_me.index.union(btc_yoy.index)).ffill().reindex(btc_yoy.index)
    lags = {}
    for L in range(0, 13):
        x = pd.concat([m2w.shift(L), btc_yoy], axis=1).dropna()
        x = x[(x.index >= "2016-07-01") & (x.index <= m2_me.index[-1] + pd.Timedelta(weeks=L))]
        lags[L] = float(x.iloc[:, 0].corr(x.iloc[:, 1])) if len(x) > 30 else np.nan
    best = max(lags, key=lambda k: lags[k] if ok(lags[k]) else -9)
    # DXY, real yield, rate path
    dxy = ctx["tv"]["TVC_DXY"].c
    dxy = dxy[dxy.index <= asof]
    dxy60 = (dxy / dxy.shift(60) - 1) * 100
    p_dxy = pctile(dxy60, float(dxy60.iloc[-1]), asof - pd.Timedelta(days=5 * 365))
    ry = fred("DFII10")
    ry60 = (ry - ry.shift(60)) * 100
    p_ry = pctile(ry60, float(ry60.iloc[-1]), asof - pd.Timedelta(days=5 * 365))
    d2, dff, d10, be = fred("DGS2"), fred("DFF"), fred("DGS10"), fred("T10YIE")
    rp_bp = (float(d2.iloc[-1]) - float(dff.iloc[-1])) * 100
    subs = [sub("Fed net liquidity 13W change", nl13v, p_nl, s_high(p_nl), "%", "WALCL - TGA - RRP", "P", nl.index[-1]),
            sub("Global M2 proxy YoY (US+EZ, partial)", float(yoy.iloc[-1]), p_m2, s_high(p_m2), "%", "CN/JP/UK missing", "P", yoy.index[-1]),
            sub("DXY 60D change", float(dxy60.iloc[-1]), p_dxy, s_low(p_dxy), "%", "", "P", dxy.index[-1]),
            sub("10Y real yield 60D change", float(ry60.iloc[-1]), p_ry, s_low(p_ry), " bp", "", "P", ry.index[-1]),
            sub("Rate path (2Y - EFFR)", rp_bp, None, -1.0 if rp_bp > 25 else (1.0 if rp_bp < -25 else 0.0), " bp", "", "P", d2.index[-1])]
    # correlations and beta (daily log returns on common dates)
    btc = ctx["btc_d"].c
    corr = {}
    for nm, sym in (("QQQ", "NASDAQ_QQQ"), ("SPX", "SP_SPX"), ("SOX", "NASDAQ_SOX"), ("GOLD", "TVC_GOLD"),
                    ("DXY", "TVC_DXY"), ("ETH", "COINBASE_ETHUSD")):
        b = ctx["tv"][sym].c
        b = b[b.index <= asof]
        if sym == "COINBASE_ETHUSD":
            b = ctx["tv"][sym][ctx["tv"][sym].index <= asof].c
        idx = b.index.intersection(btc.index)
        rb_, rx = np.log(b.loc[idx]).diff().dropna(), np.log(btc.loc[idx]).diff().dropna()
        out = {}
        for n in (60, 120):
            a1, a2 = rx.iloc[-n:], rb_.iloc[-n:]
            out[f"c{n}"] = float(a1.corr(a2))
        a1, a2 = rx.iloc[-120:], rb_.iloc[-120:]
        out["beta120"] = float(np.cov(a1, a2)[0, 1] / np.var(a2, ddof=1))
        corr[nm] = out
    cq, cg_ = corr["QQQ"]["c120"], corr["GOLD"]["c120"]
    regime = ("RISK-ASSET" if cq >= 0.35 and cq > cg_ + 0.15 else
              "DIGITAL-GOLD" if cg_ >= 0.35 and cg_ > cq + 0.15 else "IDIOSYNCRATIC")
    # calendar + EVENT flag (US sessions)
    rs = ctx["research"]
    cal = [{"date": pd.Timestamp(c["date"]), "event": c["event"], "tier": c.get("tier"), "time_et": c.get("time_et", "")}
           for c in rs.get("calendar", [])]
    fomc = [d for d in _fomc_dates() if pd.Timestamp(NOW.date()) <= d <= pd.Timestamp(NOW.date()) + pd.Timedelta(days=548)]
    have = {c["date"] for c in cal if "FOMC" in c["event"]}
    for d in fomc:
        if d not in have:
            cal.append({"date": d, "event": "FOMC decision (federalreserve.gov calendar)", "tier": "P", "time_et": "14:00"})
    cal.sort(key=lambda c: c["date"])
    run_d = pd.Timestamp(NOW.astimezone(MYT).date())
    ev = []
    for c in cal:
        if any(k in c["event"] for k in ("FOMC", "CPI", "NFP", "Employment")):
            n = int(np.busday_count((run_d + pd.Timedelta(days=1)).date(), (c["date"] + pd.Timedelta(days=1)).date()))
            if 0 <= n <= 3:
                ev.append(f"{c['event'].split(' (')[0]} {fd(c['date'])} ({n} US session{'s' if n != 1 else ''})")
    res = {"net_liq_usd": nlv * 1e6, "net_liq_date": fd(nl.index[-1]), "net_liq_13w_pct": nl13v,
           "net_liq_13w_usd": (nlv - float(nl.iloc[-14])) * 1e6,
           "m2_proxy_usd_bn": float(proxy.iloc[-1]), "m2_proxy_date": proxy.index[-1].strftime("%m/%Y"), "m2_yoy": float(yoy.iloc[-1]),
           "m2_leadlag": {f"{k}W": r2(v, 3) for k, v in lags.items()}, "m2_best_lag_w": best, "m2_best_corr": lags[best],
           "dxy": float(dxy.iloc[-1]), "dxy_date": fd(dxy.index[-1]), "dxy_60d_pct": float(dxy60.iloc[-1]),
           "real10y": float(ry.iloc[-1]), "real10y_date": fd(ry.index[-1]), "real10y_60d_bp": float(ry60.iloc[-1]),
           "ust2y": float(d2.iloc[-1]), "effr": float(dff.iloc[-1]), "ust10y": float(d10.iloc[-1]), "be10y": float(be.iloc[-1]),
           "rate_path_bp": rp_bp, "fedwatch_lead": rs.get("macro", {}).get("fedwatch_dec_hike_prob_pct", {}),
           "fed_target": rs.get("macro", {}).get("fed_target_range", {}).get("value"),
           "nfp": rs.get("macro", {}).get("nfp_nov2026", {}),
           "corr": corr, "regime": regime,
           "calendar": [{"date": fd(c["date"]), "event": c["event"], "tier": c["tier"]} for c in cal],
           "event_flag": ev, "subs": subs}
    res["score"] = mean_ok([s["score"] for s in subs])
    ctx["res"]["M7"] = res
    health(ctx, "Fed balance sheet / TGA / RRP", "FRED", "P", nl.index[-1], freshness(nl.index[-1], 9))
    health(ctx, "US M2 (M2SL)", "FRED", "P", us.index[-1], "LAGGED (normal monthly release)")
    health(ctx, "Euro-area M2", "ECB Data Portal (BSI)", "P", ez.index[-1], "LAGGED (normal monthly release)")
    health(ctx, "China / Japan / UK M2", "-", "-", None, "N/A",
           "FRED OECD series stale, TV quota exhausted; global M2 proxy = US + EZ only")
    health(ctx, "UST 2Y/10Y, 10Y real, breakeven, EFFR", "FRED", "P", d2.index[-1], freshness(d2.index[-1], 4))
    health(ctx, "DXY", "TradingView TVC:DXY", "P", dxy.index[-1], freshness(dxy.index[-1], 3))
    health(ctx, "FedWatch hike probability", "news citing CME FedWatch", "L",
           pd.Timestamp(rs.get("macro", {}).get("fedwatch_dec_hike_prob_pct", {}).get("asof", NOW.date())), "LEAD",
           "context only; not scored")
    health(ctx, "FOMC calendar", "federalreserve.gov", "P", pd.Timestamp(NOW.date()), "OK")


# =============================================================================================== M8 — REGULATION & TAILS
def m8(ctx):
    rs = ctx["research"]
    m5, m6, m4 = ctx["res"]["M5"], ctx["res"]["M6"], ctx["res"]["M4"]
    st = m5.get("strategy", {})
    usdt = m5["premia"]["usdt_usd"]
    q = rs.get("tails", {}).get("quantum_exposed_btc", [])
    mnav = st.get("mnav_basic", np.nan)
    f5 = m5.get("etf", {}).get("f5_btc", np.nan)
    p20 = m5.get("etf", {}).get("pct20", np.nan)
    tails = [
        dict(tail="Quantum risk to exposed public keys", prob="L (event) / M (narrative)", impact="H",
             trigger="Credible large-scale CRQC demo or agency timeline pulled forward",
             warning="Movement of P2PK / reused-address coins; BIP-360 progress",
             now=f"{fn(q[0]['value'] / 1e6, 2)}M BTC exposed (S, {_dd(q[0]['asof'])}); NSA PQC advisory 02/12; AI-break claims unverified (fact check below)" if q else "N/A"),
        dict(tail="Treasury-company forced selling", prob="H" if ok(mnav) and mnav < 0.8 else ("M" if ok(mnav) and mnav < 1 else "L"),
             impact="H", trigger="mNAV < 1 with debt/pref obligations, margin calls, index exclusion",
             warning="Strategy mNAV, 8-K BTC sales, peers' sale policies",
             now=f"Strategy basic mNAV {fn(mnav, 2)}x; Metaplanet 15% sale policy (S); Trump Media margin call (L)"),
        dict(tail="ETF outflow cascade", prob="H" if ok(p20) and p20 < 10 and ok(f5) and f5 < 0 else ("M" if ok(f5) and f5 < 0 else "L"),
             impact="M", trigger="20D outflows below the 5th percentile while price breaks support",
             warning="ETF 5D/20D flows, IBIT discount to NAV",
             now=f"20D {fn(m5.get('etf', {}).get('f20_btc'), 0)} BTC (pct {fn(p20, 0)}), 5D {fn(f5, 0)} BTC"),
        dict(tail="Stablecoin depeg", prob="M" if usdt < 0.995 else "L", impact="H",
             trigger="USDT/USDC trades < 0.99 for > 24h or redemption halt", warning="Kraken USDT/USD, supply 30D change",
             now=f"USDT/USD {fn(usdt, 4)}; supply 30D {fp(m5['stablecoins']['chg30_pct'], 2)}"),
        dict(tail="Exchange / custodian failure", prob="L", impact="H", trigger="Withdrawal halts, proof-of-reserve gaps",
             warning="Exchange net flows, Coinbase premium, stablecoin flight", now="No primary-source event in window"),
        dict(tail="Hashrate concentration / mining shock", prob="L", impact="M",
             trigger="Top-2 pools > 51%, regional ban or grid event", warning="Pool shares, hash ribbon",
             now=f"Top-2 pools {fp(m4['pool_top2_share_1w'], 1, False)} of 1W blocks ({', '.join(m4['pool_top2'])}); ribbon {m4['ribbon_state'].split(' (')[0]}"),
        dict(tail="Government / estate coin sales", prob="L", impact="M",
             trigger="Transfers from seized-coin wallets or Mt Gox estate to exchanges",
             warning="Known-wallet movements (news tier this run)",
             now=f"Mt Gox {fn(rs.get('tails', {}).get('mtgox_remaining_btc', {}).get('value'), 0)} BTC left (L); US EO no-sale clause (S)"),
    ]
    # quantum & AI-cryptanalysis fact check (research file; ratios in code)
    qa = rs.get("quantum_ai", {})
    quantum = {}
    if qa:
        supply = float(ctx["cm"].SplyCur.dropna().iloc[-1])
        C = ctx["close"]
        hw = max([h["qubits"] for h in qa.get("hardware", []) if h.get("qubits")] or [np.nan])
        est = [dict(e_, gap_x=e_["phys_n"] / hw if ok(e_.get("phys_n")) and ok(hw) else np.nan) for e_ in qa.get("estimates", [])]
        exp = []
        for x in qa.get("exposed", []):
            lo, hi = x.get("btc", x.get("btc_lo")), x.get("btc", x.get("btc_hi"))
            exp.append(dict(x, pct_lo=lo / supply * 100 if lo else np.nan, pct_hi=hi / supply * 100 if hi else np.nan,
                            usd_lo=lo * C if lo else np.nan, usd_hi=hi * C if hi else np.nan,
                            large_pct=x["btc_large"] / supply * 100 if x.get("btc_large") else np.nan))
        p2pk = next((z for z in q if "P2PK" in z.get("detail", "")), {})
        threat = [
            dict(what="P2PK outputs (early-era coins; public key sits on-chain)", window="At rest: any time once a large enough machine exists",
                 exposure=f"{p2pk.get('detail', 'N/A')} ({p2pk.get('source', '')}, {p2pk.get('tier', '')}, {_dd(p2pk.get('asof', ''))})"),
            dict(what="Reused addresses / Taproot key-path (public key already revealed)", window="At rest",
                 exposure="inside the exposed-supply estimates below"),
            dict(what="Never-reused hashed addresses (P2PKH, P2WPKH, P2SH)", window="Only while a spend waits in the mempool (minutes)",
                 exposure="needs a break inside one block interval; published estimates run from minutes (theory) to 25.7 days"),
            dict(what="Mining / SHA-256 proof of work", window="n/a", exposure="Grover gives at most a square-root speed-up; not a practical attack (S)"),
            dict(what="'Encryption'", window="n/a", exposure="Bitcoin does not encrypt coins: it uses signatures (ECDSA/Schnorr on secp256k1) and hashes (SHA-256)")]
        quantum = {"verdict": qa.get("verdict"), "claims": qa.get("claims", []), "estimates": est, "hardware": qa.get("hardware", []),
                   "hw_max_qubits": hw, "exposed": exp, "sha256": qa.get("sha256", {}), "mitigation": qa.get("mitigation", []),
                   "threat": threat, "supply": supply}
        health(ctx, "Quantum / AI-cryptanalysis claims", "web (papers, regulators, company releases via press) — research file",
               "S/L", pd.Timestamp("2026-12-04"), "OK", "no primary-source demonstration of a break exists; company qubit claims are unverified")
    ctx["res"]["M8"] = {"regulation": rs.get("regulation", []), "tails": tails, "quantum": quantum,
                        "drivers": rs.get("drawdown_drivers_0312_0512", []), "prob_note": "PM judgment, anchored to the live readings shown"}
    health(ctx, "Regulation / policy statuses", "web (primary where available) — see research file", "P/S",
           pd.Timestamp(NOW.date()), "OK", "each item carries its own tier and URL")


# =============================================================================================== M9 — TECHNICAL
def zigzag(h, l, a, k=3.0):
    """Swing pivots confirmed by a reversal of >= k x ATR. Returns (pivots, last unconfirmed extreme, trend)."""
    piv, trend, hi_i, lo_i = [], 0, 0, 0
    for i in range(1, len(h)):
        th = k * a[i] if np.isfinite(a[i]) else np.inf
        if trend == 0:
            if h[i] > h[hi_i]:
                hi_i = i
            if l[i] < l[lo_i]:
                lo_i = i
            if h[hi_i] - l[lo_i] >= th:
                if hi_i > lo_i:
                    piv.append((lo_i, l[lo_i], "L"))
                    trend = 1
                else:
                    piv.append((hi_i, h[hi_i], "H"))
                    trend = -1
        elif trend == 1:
            if h[i] >= h[hi_i]:
                hi_i = i
            if h[hi_i] - l[i] >= th and i > hi_i:
                piv.append((hi_i, h[hi_i], "H"))
                trend, lo_i = -1, i
        else:
            if l[i] <= l[lo_i]:
                lo_i = i
            if h[i] - l[lo_i] >= th and i > lo_i:
                piv.append((lo_i, l[lo_i], "L"))
                trend, hi_i = 1, i
    last = (hi_i, h[hi_i], "H*") if trend == 1 else (lo_i, l[lo_i], "L*")
    return piv, last, trend


def cluster(levels, width):
    lv = sorted([x for x in levels if ok(x["price"])], key=lambda x: x["price"])
    groups, cur = [], []
    for x in lv:
        if cur and x["price"] - cur[0]["price"] > width:
            groups.append(cur)
            cur = []
        cur.append(x)
    if cur:
        groups.append(cur)
    out = []
    for g in groups:
        labels = sorted({m["label"] for m in g})
        out.append(dict(lo=min(m["price"] for m in g), hi=max(m["price"] for m in g),
                        mid=float(np.mean([m["price"] for m in g])), members=labels, strength=len(labels),
                        kinds=len({m["kind"] for m in g})))
    return out


def _last_friday(y, m):
    d = pd.Timestamp(y, m, 1) + pd.offsets.MonthEnd(0)
    while d.weekday() != 4:
        d -= pd.Timedelta(days=1)
    return d


def m9(ctx):
    df = ctx["btc_d"].copy()
    C = ctx["close"]
    c = df.c
    A = atr(df)
    a_now = float(A.iloc[-1])
    r14 = rsi(c)
    r_sig = sma(r14, 9)
    ob = obv(df)
    ob13 = ema(ob, 13)
    vma = sma(df.v, 20)
    e = {n: ema(c, n) for n in (9, 20, 21, 50, 200)}
    s200 = sma(c, 200)
    mid, sd = sma(c, 20), c.rolling(20).std(ddof=0)
    bb_u, bb_l = mid + 2 * sd, mid - 2 * sd
    e50, e200 = float(e[50].iloc[-1]), float(e[200].iloc[-1])
    slope200 = float(e[200].iloc[-1] - e[200].iloc[-21])
    if C > e50 > e200 and slope200 > 0:
        phase, ps = "STAGE 2 ADVANCE", 2.0
    elif C < e50 < e200 and slope200 < 0:
        phase, ps = "STAGE 4 DECLINE", -2.0
    elif C > e200 and e50 < e200:
        phase, ps = "REPAIR (above EMA200, EMA50 below)", 1.0
    elif C < e200 and e50 > e200:
        phase, ps = "STAGE 3 TOP / TRANSITION", -1.0
    else:
        phase, ps = "BASE / TRANSITION", 0.0
    h, l = df.h.values, df.l.values
    piv, last, trend = zigzag(h, l, A.values, 3.0)
    dates = df.index
    pivots = [{"date": fd(dates[i]), "price": float(p), "type": t, "i": i} for i, p, t in piv]
    lastx = {"date": fd(dates[last[0]]), "price": float(last[1]), "type": last[2], "i": last[0]}
    lows = [p for p in pivots if p["type"] == "L"]
    highs = [p for p in pivots if p["type"] == "H"]
    # tactical Fib: last swing >= 3 ATR (last confirmed pivot -> current extreme)
    lp = pivots[-1] if pivots else None
    tfib = {}
    if lp:
        hi_, lo_ = (lp["price"], lastx["price"]) if lp["type"] == "H" else (lastx["price"], lp["price"])
        tfib = {"from": f"{lp['type']} {lp['date']} {fu(lp['price'])}", "to": f"{lastx['type']} {lastx['date']} {fu(lastx['price'])}",
                "levels": {f"{r:.3f}": (lo_ + r * (hi_ - lo_) if lp["type"] == "H" else hi_ - r * (hi_ - lo_))
                           for r in (0.236, 0.382, 0.5, 0.618, 0.786)}}
    # macro Fib: cycle low -> ATH (intraday)
    ath_d = df.h.idxmax()
    cl = df[df.index <= ath_d]
    low_d = cl.l.idxmin()
    ATH, LOW = float(df.h.max()), float(cl.l.min())
    mfib = {"from": f"{fd(low_d)} {fu(LOW)}", "to": f"{fd(ath_d)} {fu(ATH)}",
            "levels": {f"{r:.3f}": ATH - r * (ATH - LOW) for r in (0.236, 0.382, 0.5, 0.618, 0.786)}}

    def avwap(start):
        d = df[df.index >= pd.Timestamp(start)]
        tp = (d.h + d.l + d.c) / 3
        return float((tp * d.v).sum() / d.v.sum()) if len(d) else np.nan
    last_low = lows[-1] if lows else None
    anchors = {"Cycle ATH " + fd(ath_d): avwap(ath_d), "Cycle low " + fd(low_d): avwap(low_d),
               "Halving 20/04/2024": avwap("2024-04-20"), "ETF launch 11/01/2024": avwap("2024-01-11")}
    if last_low:
        anchors["Swing low " + last_low["date"]] = avwap(dates[last_low["i"]])
    # weekly / monthly layer
    wk = weekly(df)
    w20, w21, w50 = sma(wk.c, 20), ema(wk.c, 21), sma(wk.c, 50)
    wr = rsi(wk.c)
    wdone = wk[wk.index <= ctx["close_date"]]
    lw = wdone.index[-1]
    m2r = ctx["res"]["M2"]["current"]
    P = ctx["series"]["P"]
    mclose = month_end(P)          # last value = forming month (P already ends at the close date)
    mr = rsi(mclose)
    pi111, pi350 = sma(P, 111), 2 * sma(P, 350)
    band_lo, band_hi = min(float(w20[lw]), float(w21[lw])), max(float(w20[lw]), float(w21[lw]))
    wclose = float(wdone.c.iloc[-1])
    band_pos = "ABOVE band" if wclose > band_hi else ("BELOW band" if wclose < band_lo else "INSIDE band")
    band_score = 1.0 if wclose > band_hi else (-1.0 if wclose < band_lo else 0.0)
    wrsi_v = float(wr[lw])
    wl = {"last_week_end": fd(lw), "weekly_close": wclose, "w20": float(w20[lw]), "w21e": float(w21[lw]), "w50": float(w50[lw]),
          "w200": m2r["sma200w"], "band_pos": band_pos, "weekly_rsi": wrsi_v,
          "monthly_rsi": float(mr.iloc[-2]) if len(mr) > 1 else np.nan, "monthly_rsi_month": mclose.index[-2].strftime("%m/%Y") if len(mclose) > 1 else None,
          "monthly_rsi_forming": float(mr.iloc[-1]),
          "pi_ratio": float(pi111.iloc[-1] / pi350.iloc[-1]), "pi_signal": bool(pi111.iloc[-1] > pi350.iloc[-1]),
          "ma2y": m2r["ma2y"], "ma2y_x5": m2r["ma2y_x5"], "close_vs_2y": C / m2r["ma2y"],
          "dist_ath_pct": (C / ATH - 1) * 100, "dist_cyclelow_avwap_pct": (C / anchors["Cycle low " + fd(low_d)] - 1) * 100}
    # CME gap register (CME:BTC1!, continuous front month)
    cme = ctx["tv"]["CME_BTC11"]
    cme = cme[cme.index <= ctx["close_date"]]
    gaps = []
    for i in range(1, len(cme)):
        ph, pl, hh, ll = cme.h.iloc[i - 1], cme.l.iloc[i - 1], cme.h.iloc[i], cme.l.iloc[i]
        later = cme.iloc[i + 1:]
        d = cme.index[i]
        if ll > ph:
            if len(later) and (later.l <= ph).any():
                continue
            top = min(ll, later.l.min()) if len(later) else ll
            gaps.append({"date": d, "dir": "UP", "lo": float(ph), "hi": float(top)})
        elif hh < pl:
            if len(later) and (later.h >= pl).any():
                continue
            bot = max(hh, later.h.max()) if len(later) else hh
            gaps.append({"date": d, "dir": "DOWN", "lo": float(bot), "hi": float(pl)})
    for g in gaps:
        d = g["date"]
        prev = d - pd.offsets.MonthBegin(1)
        ltds = [_last_friday(d.year, d.month), _last_friday(prev.year, prev.month)]
        g["roll_suspect"] = any(0 < (d - x).days <= 4 for x in ltds)
        g["dist_pct"] = ((g["lo"] if g["lo"] > C else g["hi"]) / C - 1) * 100
        g["side"] = "above" if g["lo"] > C else ("below" if g["hi"] < C else "at price")
        g["date"] = fd(d)
    gaps.sort(key=lambda g: abs(g["dist_pct"]))
    # relative strength
    rsx = {}
    for nm, sym in (("QQQ", "NASDAQ_QQQ"), ("SPX", "SP_SPX"), ("SOX", "NASDAQ_SOX"), ("GOLD", "TVC_GOLD")):
        b = ctx["tv"][sym].c
        b = b[b.index <= ctx["close_date"]]
        idx = b.index.intersection(c.index)
        out = {}
        for n in (20, 60):
            rb_ = b[idx].iloc[-1] / b[idx].iloc[-1 - n] - 1
            rx = c[idx].iloc[-1] / c[idx].iloc[-1 - n] - 1
            out[f"rs{n}"] = ((1 + rx) / (1 + rb_) - 1) * 100
        rsx[nm] = out
    # confluence map
    m2c = ctx["res"]["M2"]["current"]
    st = ctx["res"]["M5"].get("strategy", {})
    etf_cb = ctx["research"].get("flows", {}).get("etf_cost_basis_usd_secondary", {}).get("value")
    L = []

    def lv(p, label, kind):
        L.append({"price": float(p) if ok(p) else np.nan, "label": label, "kind": kind})
    for n in (21, 50, 200):
        lv(e[n].iloc[-1], f"EMA{n}", "MA")
    lv(s200.iloc[-1], "SMA200", "MA")
    lv(bb_u.iloc[-1], "BB upper", "BB")
    lv(bb_l.iloc[-1], "BB lower", "BB")
    for k_, v in anchors.items():
        lv(v, "AVWAP " + k_, "AVWAP")
    for k_, v in mfib["levels"].items():
        lv(v, f"Macro Fib {k_}", "FIB")
    for k_, v in tfib.get("levels", {}).items():
        lv(v, f"Tactical Fib {k_}", "FIB")
    for p in pivots:
        if 0.55 * C <= p["price"] <= 1.8 * C:
            lv(p["price"], f"Swing {p['type']} {p['date']}", "SWING")
    pk21 = ctx["cycle_rows"][2]
    lv(pk21["pk"], f"2021 cycle peak close {fd(pk21['pk_d'])}", "SWING")
    lv(lastx["price"], f"Current extreme {lastx['type'].strip('*')} {lastx['date']}", "SWING")
    lv(m2c["realized_price"], "Realized price", "ONCHAIN")
    lv(m2c["sth_rp"], f"STH cost basis ({m2c['sth_rp_date']})", "ONCHAIN")
    lv(m2c["lth_rp"], f"LTH cost basis ({m2c['lth_rp_date']})", "ONCHAIN")
    lv(ctx["res"]["M4"]["prod_cost_bgeo"], "Production cost (S)", "ONCHAIN")
    if etf_cb:
        lv(etf_cb, "ETF cost basis (S)", "ONCHAIN")
    if st:
        lv(st["avg_cost"], "Strategy avg cost", "ONCHAIN")
    lv(wl["w20"], "20W SMA", "WEEKLY")
    lv(wl["w21e"], "21W EMA", "WEEKLY")
    lv(wl["w50"], "50W SMA", "WEEKLY")
    lv(wl["w200"], "200W SMA", "WEEKLY")
    for g in gaps[:6]:
        if not g["roll_suspect"]:
            lv((g["lo"] + g["hi"]) / 2, f"CME gap {g['date']}", "CME")
    zones = cluster([x for x in L if ok(x["price"]) and 0.4 * C < x["price"] < 2.2 * C], 0.5 * a_now)
    for z in zones:
        z["dist_atr"] = (z["mid"] - C) / a_now
        z["side"] = "support" if z["hi"] < C else ("resistance" if z["lo"] > C else "at price")
    strong = [z for z in zones if z["strength"] >= 2]
    sup = sorted([z for z in strong if z["hi"] < C], key=lambda z: -z["hi"])
    resz = sorted([z for z in strong if z["lo"] > C], key=lambda z: z["lo"])
    vol_req = 1.5 * float(vma.iloc[-1])

    def above(x, n=2, gap=1.0):
        q = sorted([z for z in strong if z["lo"] > x + gap * a_now], key=lambda z: z["lo"])
        return [z["lo"] for z in q[:n]] + [np.nan] * (n - len(q[:n]))

    def below(x, n=2, gap=1.0):
        q = sorted([z for z in strong if z["hi"] < x - gap * a_now], key=lambda z: -z["hi"])
        return [z["hi"] for z in q[:n]] + [np.nan] * (n - len(q[:n]))
    plans = {}
    near = [z for z in sup if C - z["mid"] <= 3 * a_now] or sup[:1]
    single = False
    if not near:     # no confluence below: fall back to the nearest single-level support (flagged)
        weak = sorted([z for z in zones if z["hi"] < C], key=lambda z: -z["hi"])
        near, single = weak[:1], True
    if near:
        z = max(near, key=lambda q: (q["strength"], -abs(C - q["mid"])))
        entry = z["mid"]
        risk = float(np.clip(entry - (z["lo"] - a_now), a_now, 2.5 * a_now))
        t1, t2 = above(entry)
        rr = (t1 - entry) / risk if ok(t1) else np.nan
        plans["LONG ON SUPPORT"] = dict(
            trigger=f"Test of {fu(z['lo'])}-{fu(z['hi'])} then daily close back above {fu(z['hi'])} with OBV >= 13-EMA",
            zone=(z["lo"], z["hi"]), members=z["members"], entry=entry, stop=entry - risk, hard=entry - 1.5 * risk,
            t1=t1, t2=t2, rr=rr, risk_usd=risk, risk_pct=risk / entry * 100,
            status=("VALID" if ok(rr) and rr >= 1.5 else "WAIT (R/R < 1.5)") + (" · counter-trend" if ps < 0 else "")
            + (" · single-level support" if single else ""))
    ladder = []
    for z in resz[:3]:
        lvl = z["hi"]
        trig, chase, stop = lvl + 0.25 * a_now, lvl + a_now, lvl - a_now
        t1, t2 = above(trig, gap=0.5)
        risk = trig - stop
        ladder.append(dict(level=lvl, zone=(z["lo"], z["hi"]), members=z["members"], trigger=trig, vol_req=vol_req,
                           chase=chase, stop=stop, hard=trig - 1.5 * risk, t1=t1, t2=t2,
                           rr=(t1 - trig) / risk if ok(t1) else np.nan, risk_usd=risk, risk_pct=risk / trig * 100))
    if ladder:
        b0 = ladder[0]
        plans["BREAKOUT LADDER (rung 1)"] = dict(
            trigger=f"Daily close >= {fu(b0['trigger'])} on volume >= {fn(b0['vol_req'], 0)} BTC (1.5x 20D); chase <= {fu(b0['chase'])}",
            entry=b0["trigger"], stop=b0["stop"], hard=b0["hard"], t1=b0["t1"], t2=b0["t2"], rr=b0["rr"],
            risk_usd=b0["risk_usd"], risk_pct=b0["risk_pct"], status="VALID" if ok(b0["rr"]) and b0["rr"] >= 1.5 else "WAIT (R/R < 1.5)")
    nr = [z for z in resz if z["lo"] - C <= 3 * a_now] or resz[:1]
    if nr:
        z = nr[0]
        entry = z["mid"]
        risk = float(np.clip((z["hi"] + a_now) - entry, a_now, 2.5 * a_now))
        t1, t2 = below(entry)
        rr = (entry - t1) / risk if ok(t1) else np.nan
        plans["FADE SHORT"] = dict(
            trigger=f"Rally into {fu(z['lo'])}-{fu(z['hi'])} that fails: daily close back below {fu(z['lo'])} with OBV < 13-EMA",
            zone=(z["lo"], z["hi"]), members=z["members"], entry=entry, stop=entry + risk, hard=entry + 1.5 * risk,
            t1=t1, t2=t2, rr=rr, risk_usd=risk, risk_pct=risk / entry * 100,
            status=("VALID" if ok(rr) and rr >= 1.5 else "WAIT (R/R < 1.5)") + (" · with-trend" if ps < 0 else " · counter-trend"))
    lp_ = plans.get("LONG ON SUPPORT")
    line = lp_["stop"] if lp_ else (sup[0]["lo"] - a_now if sup else np.nan)
    plans["EXIT LEVELS"] = dict(
        trigger=f"Close below {fu(line)} = exit longs (closing basis); trims into {', '.join(fu(z['lo']) for z in resz[:2])}",
        entry=np.nan, stop=line, hard=np.nan, t1=resz[0]["lo"] if resz else np.nan, t2=resz[1]["lo"] if len(resz) > 1 else np.nan,
        rr=np.nan, risk_usd=np.nan, risk_pct=np.nan, status="ACTIVE")
    rep2 = max(e50, m2c["realized_price"])
    plans["TREND REPAIR"] = dict(
        trigger=(f"(1) daily close > EMA21 {fu(e[21].iloc[-1])} with OBV > 13-EMA; (2) close > {fu(rep2)} (max of EMA50, realized price); "
                 f"(3) weekly close > {fu(band_hi)} (20W/21W band)"),
        entry=np.nan, stop=np.nan, hard=np.nan, t1=np.nan, t2=np.nan, rr=np.nan, risk_usd=np.nan, risk_pct=np.nan,
        status="NOT STARTED" if C < float(e[21].iloc[-1]) else "IN PROGRESS")
    obv_up = bool(ob.iloc[-1] >= ob13.iloc[-1])
    # RSI divergence: last confirmed swing low vs current extreme low
    div = None
    if lows and lastx["type"].startswith("L"):
        a_i, b_i = lows[-1]["i"], lastx["i"]
        if l[b_i] < l[a_i] and r14.iloc[b_i] > r14.iloc[a_i]:
            div = f"BULLISH RSI divergence (low {fu(l[b_i])} < {fu(l[a_i])}, RSI {fn(r14.iloc[b_i], 1)} > {fn(r14.iloc[a_i], 1)})"
        else:
            div = f"none (RSI {fn(r14.iloc[b_i], 1)} at the new low vs {fn(r14.iloc[a_i], 1)} at {lows[-1]['date']})"
    long_ok = lp_ is not None and lp_["status"].startswith("VALID") and abs(C - lp_["entry"]) <= a_now
    if ps >= 1 and obv_up and long_ok:
        ta = "BUY"
    elif ps <= -2 and not obv_up and C < float(e[21].iloc[-1]):
        ta = "AVOID"
    else:
        ta = "WAIT"
    wr_s = 1.0 if wrsi_v < 30 else (-1.0 if wrsi_v > 70 else 0.0)
    subs = [sub("Phase", phase, None, ps), sub("Weekly close vs 20W/21W band", band_pos, None, band_score),
            sub("OBV vs 13-EMA", "above" if obv_up else "below", None, 1.0 if obv_up else -1.0),
            sub("Weekly RSI", wrsi_v, None, wr_s)]
    ind = {"ema9": float(e[9].iloc[-1]), "ema20": float(e[20].iloc[-1]), "ema21": float(e[21].iloc[-1]), "ema50": e50,
           "ema200": e200, "sma200": float(s200.iloc[-1]), "bb_u": float(bb_u.iloc[-1]), "bb_l": float(bb_l.iloc[-1]),
           "bb_mid": float(mid.iloc[-1]), "rsi": float(r14.iloc[-1]), "rsi_sig": float(r_sig.iloc[-1]), "atr": a_now,
           "atr_pct": a_now / C * 100, "obv_vs_13": "above" if obv_up else "below", "vol": float(df.v.iloc[-1]),
           "vma20": float(vma.iloc[-1]), "vol_x": float(df.v.iloc[-1] / vma.iloc[-1]), "slope200_20d": slope200}
    # ---- full S/R ladder (display only: the plans above keep the 0.4C-2.2C confluence set)
    live = ctx["res"]["M0"]["live"]["price"]
    Lf = [dict(x) for x in L]
    have = {x["label"] for x in Lf}

    def lvf(p, label, kind):
        if ok(p) and label not in have:
            Lf.append({"price": float(p), "label": label, "kind": kind})
            have.add(label)
    for p in pivots:
        lvf(p["price"], f"Swing {p['type']} {p['date']}", "SWING")
    piv_minor, _, _ = zigzag(h, l, A.values, 1.5)
    for i, p, t_ in piv_minor:
        if (dates[-1] - dates[i]).days <= 120:
            lvf(p, f"Minor swing {t_} {fd(dates[i])} (1.5xATR)", "SWING")
    lvf(float(e[9].iloc[-1]), "EMA9", "MA")
    lvf(float(e[20].iloc[-1]), "EMA20", "MA")
    lvf(float(mid.iloc[-1]), "BB mid (20D SMA)", "BB")
    lvf(float(df.c.max()), f"ATH close {fd(df.c.idxmax())}", "SWING")
    lvf(ATH, f"ATH intraday {fd(ath_d)}", "SWING")
    lvf(LOW, f"Cycle low intraday {fd(low_d)}", "SWING")
    band = ctx["res"]["M2"].get("band", {})
    for k_ in ("floor", "fair", "stretched"):
        lvf(band.get(k_), f"Valuation {k_} (median of lenses)", "VALUATION")
    lvf(m2c.get("pl_lo_1s"), "Power-law -1 sigma", "VALUATION")
    lvf(m2c.get("pl_fair"), "Power-law fair", "VALUATION")
    lvf(m2c.get("pl_hi_1s"), "Power-law +1 sigma", "VALUATION")
    lvf(m2c.get("ma2y"), "2Y MA", "VALUATION")
    lvf(m2c.get("ma2y_x5"), "2Y MA x5", "VALUATION")
    m4r = ctx["res"]["M4"]
    lvf(m4r.get("coinshares_cash_cost"), "Listed-miner cash cost (CoinShares, S)", "ONCHAIN")
    lvf(m4r.get("cryptoquant_cost"), "Listed-miner cost (CryptoQuant, S)", "ONCHAIN")
    m6r = ctx["res"].get("M6", {})
    nx = m6r.get("next_expiry") or {}
    lvf(nx.get("max_pain"), f"Max pain {fd(nx.get('exp'))}", "OPTIONS")
    for nm, w_ in (("Put", "puts"), ("Call", "calls")):
        for x in (m6r.get("oi_walls") or {}).get(w_, [])[:3]:
            lvf(x["strike"], f"{nm} OI wall {fu(x['strike'])} ({fn(x['oi_btc'], 0)} BTC, <=35D)", "OPTIONS")
    t4 = ctx["res"]["M1"].get("four_year_test", {})
    lvf(t4.get("dd_trend_implied_trough"), "4Y-cycle drawdown trend (hypothesis, weight 0)", "HYPOTHESIS")
    for g in gaps:
        if not g["roll_suspect"]:
            lvf((g["lo"] + g["hi"]) / 2, f"CME gap {g['date']}", "CME")
    pw = wdone.iloc[-1]
    lvf(float(pw.h), f"Prior week high (w/e {fd(wdone.index[-1])})", "HL")
    lvf(float(pw.l), f"Prior week low (w/e {fd(wdone.index[-1])})", "HL")
    m_start = ctx["close_date"].replace(day=1)
    pm_ = df[(df.index < m_start) & (df.index >= (m_start - pd.Timedelta(days=1)).replace(day=1))]
    if len(pm_):
        lvf(float(pm_.h.max()), f"Prior month high ({pm_.index[0]:%m/%Y})", "HL")
        lvf(float(pm_.l.min()), f"Prior month low ({pm_.index[0]:%m/%Y})", "HL")
    lo_b, hi_b = 0.3 * C, 3.0 * C
    full = cluster([x for x in Lf if lo_b < x["price"] < hi_b], 0.5 * a_now)
    for z in full:
        z["side"] = "support" if z["hi"] < live else ("resistance" if z["lo"] > live else "at price")
        z["dist_live_pct"] = (z["mid"] / live - 1) * 100
        z["dist_close_pct"] = (z["mid"] / C - 1) * 100
        z["dist_atr"] = (z["mid"] - live) / a_now
        inz = [m for m in Lf if lo_b < m["price"] < hi_b and z["lo"] <= m["price"] <= z["hi"]]
        z["kinds_list"] = sorted({m["kind"] for m in inz})
        z["strength"] = len({m["label"] for m in inz if m["kind"] != "HYPOTHESIS"})   # weight-0 hypothesis adds no confluence
    full.sort(key=lambda z: -z["mid"])
    full_meta = {"live": live, "range": (lo_b, hi_b), "width": 0.5 * a_now, "n_levels": len([x for x in Lf if lo_b < x["price"] < hi_b]),
                 "n_zones": len(full)}
    ctx["res"]["M9"] = {"phase": phase, "ind": ind, "pivots": pivots[-8:], "last_extreme": lastx, "tfib": tfib, "mfib": mfib,
                        "full_ladder": full, "full_meta": full_meta,
                        "avwap": anchors, "weekly": wl, "gaps": gaps[:8], "rs": rsx, "zones": zones, "plans": plans,
                        "ladder": ladder, "ta_verdict": ta, "divergence": div, "subs": subs,
                        "score": mean_ok([s["score"] for s in subs]), "line": line}


# =============================================================================================== M10 — SYNTHESIS
PILLAR_MOD = {"Cycle & Valuation": "M2", "On-chain Behaviour": "M3", "Flows & Demand": "M5",
              "Derivatives & Positioning": "M6", "Macro & Liquidity": "M7", "Technical": "M9"}
PILLAR_TIER = {"Cycle & Valuation": "P (CM) + S (STH)", "On-chain Behaviour": "S (BGeo) + P (CM, mempool)",
               "Flows & Demand": "S (ETF flows) + P (SEC, issuer, APIs)", "Derivatives & Positioning": "P (venue APIs, CFTC)",
               "Macro & Liquidity": "P (FRED, ECB, TV)", "Technical": "P (TV Coinbase)"}


def _subs_of(ctx, pillar):
    r = ctx["res"].get(PILLAR_MOD[pillar], {})
    if pillar == "Cycle & Valuation":
        return [sub(k, r["percentiles"][k]["value"], mean_ok([r["percentiles"][k]["pct_full"], r["percentiles"][k]["pct_2cycles"]]), v)
                for k, v in r.get("subscores", {}).items()]
    return r.get("subs", [])


def evidence(ctx, pillar, n=2):
    ss = [s for s in _subs_of(ctx, pillar) if ok(s["score"])]
    ss.sort(key=lambda s: -abs(s["score"]))
    out = []
    for s in ss[:n]:
        v = s["value"]
        vs = fn(v, 2) if isinstance(v, (int, float, np.floating)) and abs(float(v)) < 100 else (fn(v, 0) if isinstance(v, (int, float, np.floating)) else str(v))
        pc = f" p{fn(s['pct'], 0)}" if ok(s.get("pct")) else ""
        out.append(f"{s['name']} {vs}{s.get('unit', '')}{pc} ({fn(s['score'], 1, True)})")
    return "; ".join(out)


def m10(ctx):
    pill = {k: ctx["res"].get(PILLAR_MOD[k], {}).get("score", np.nan) for k in WEIGHTS}
    avail = {k: float(v) for k, v in pill.items() if ok(v)}
    wsum = sum(WEIGHTS[k] for k in avail)
    comp = sum(WEIGHTS[k] * v for k, v in avail.items()) / wsum
    contrib = {k: WEIGHTS[k] * v / wsum for k, v in avail.items()}
    verdict = ("ACCUMULATE" if comp >= 0.8 else "HOLD / BUY DIPS" if comp >= 0.3 else "NEUTRAL" if comp > -0.3
               else "REDUCE" if comp > -0.8 else "AVOID")
    sgn = lambda x: 0 if abs(x) < 0.10 else (1 if x > 0 else -1)  # noqa: E731  (dead-band, see RULES)
    sign = sgn(comp)
    n_same = sum(1 for v in avail.values() if sign != 0 and sgn(v) == sign)
    ta = ctx["res"]["M9"]["ta_verdict"]
    ta_sign = {"BUY": 1, "WAIT": 0, "AVOID": -1}[ta]
    conf = "H" if n_same >= 4 and ta_sign == sign else ("M" if n_same >= 3 else "L")
    # conflicts
    items = list(avail.items())
    conflicts = []
    for i in range(len(items)):
        for j in range(i + 1, len(items)):
            (ka, va), (kb, vb) = items[i], items[j]
            if sgn(va) * sgn(vb) < 0 and abs(va - vb) >= 1.0:
                if "Technical" in (ka, kb):
                    w = "Technical"
                    why = "the chart sets timing (direction from fundamentals, entries wait for the chart)"
                else:
                    w = ka if WEIGHTS[ka] * abs(va) >= WEIGHTS[kb] * abs(vb) else kb
                    why = f"larger weight x conviction ({WEIGHTS[w]} x {fn(abs(avail[w]), 2)})"
                conflicts.append({"a": ka, "sa": va, "b": kb, "sb": vb, "winner": w, "why": why,
                                  "mag": abs(va - vb) * (WEIGHTS[ka] + WEIGHTS[kb]),
                                  "text": f"{ka} says {fn(va, 2, True)} ({evidence(ctx, ka, 1)}), {kb} says {fn(vb, 2, True)} "
                                          f"({evidence(ctx, kb, 1)}), {w} wins because {why}."})
    conflicts.sort(key=lambda c: -c["mag"])
    # timing overlay
    m9 = ctx["res"]["M9"]
    lp = m9["plans"].get("LONG ON SUPPORT")
    br = m9["ladder"][0] if m9["ladder"] else None
    if comp >= 0.3 and ta != "BUY" and lp:
        timing = (f"Direction {verdict}, but TA {ta}: no new risk until a trigger fires — LONG ON SUPPORT "
                  f"({fu(lp['zone'][0])}-{fu(lp['zone'][1])}, close back above {fu(lp['zone'][1])}) or breakout close >= {fu(br['trigger']) if br else 'N/A'}.")
    elif comp <= -0.3:
        timing = f"Direction {verdict}; TA {ta}. Rallies into resistance are for reducing, not adding."
    else:
        timing = f"Direction {verdict}; TA {ta}. Act only on the listed triggers."
    # scenarios
    P, MV = ctx["series"]["P"], ctx["series"]["MV"]
    slope = ctx["res"]["M2"]["current"]["pl_slope"]
    dd_ = pd.Series(np.asarray((P.index - GENESIS).days, dtype=float), index=P.index)
    g_then = ((dd_ + 365) / dd_) ** slope
    d_now = float((P.index[-1] - GENESIS).days)
    g_now = ((d_now + 365) / d_now) ** slope
    fwd_raw = (P.shift(-365) / P - 1).dropna()
    fwd = ((1 + fwd_raw) * g_now / g_then.reindex(fwd_raw.index) - 1).dropna()
    mv_now = float(MV.iloc[-1])
    mask = (MV - mv_now).abs() <= 0.10
    cond = fwd[mask.reindex(fwd.index).fillna(False).astype(bool)]
    unc = fwd[fwd.index >= TWO_CYCLES]
    if len(cond):
        gaps_ = np.diff(cond.index.values).astype("timedelta64[D]").astype(int)
        n_eps = 1 + int((gaps_ > 30).sum())
        ep_starts = [cond.index[0]] + [cond.index[i + 1] for i, g in enumerate(gaps_) if g > 30]
    else:
        n_eps, ep_starts = 0, []
    w = min(0.5, n_eps / 10)
    bk = lambda r: "BEAR" if r <= -0.25 else ("BULL" if r >= 0.5 else "BASE")  # noqa: E731
    share = lambda s: {b: float((s.apply(bk) == b).mean()) if len(s) else 0.0 for b in ("BULL", "BASE", "BEAR")}  # noqa: E731
    pc_, pu_ = share(cond), share(unc)
    p = {b: w * pc_[b] + (1 - w) * pu_[b] for b in pc_}
    tilt = 0.05 * comp
    if tilt > 0:
        mv_ = min(tilt, max(p["BEAR"] - 0.05, 0))
        p["BEAR"] -= mv_
        p["BULL"] += mv_
    elif tilt < 0:
        mv_ = min(-tilt, max(p["BULL"] - 0.05, 0))
        p["BULL"] -= mv_
        p["BEAR"] += mv_
    for b in p:
        p[b] = max(p[b], 0.05)
    tot = sum(p.values())
    p = {b: v / tot for b, v in p.items()}
    C = ctx["close"]
    scen = {}
    def n_episodes(ix):
        if len(ix) == 0:
            return 0
        g_ = np.diff(ix.values).astype("timedelta64[D]").astype(int)
        return 1 + int((g_ > 30).sum())
    for b in ("BULL", "BASE", "BEAR"):
        cb_ = cond[cond.apply(bk) == b]
        use_c = len(cb_) >= 30 and n_episodes(cb_.index) >= 2
        src = cb_ if use_c else unc[unc.apply(bk) == b]
        med = float(src.median())
        scen[b] = {"prob": p[b], "ret": med, "target": C * (1 + med), "sample": "conditional" if use_c else "unconditional",
                   "n_days": len(src), "n_episodes": n_episodes(src.index)}
    er = sum(scen[b]["prob"] * scen[b]["ret"] for b in scen)
    m2c = ctx["res"]["M2"]["current"]
    band = ctx["res"]["M2"]["band"]
    m5 = ctx["res"]["M5"]
    etf = m5.get("etf", {})
    scen["BULL"]["needs"] = [f"Weekly closes back above realized price {fu(m2c['realized_price'])} then STH cost basis {fu(m2c['sth_rp'])}",
                             "ETF 20D net flow back above 0 BTC with Strategy buying resumed", "Fed hike priced out or liquidity turning up"]
    scen["BULL"]["early"] = "STH-SOPR > 1 on retests, LTH supply rising, hash-ribbon recovery cross, funding back to 0-10%"
    scen["BASE"]["needs"] = [f"Range holds above the floor {fu(band['floor'])} / LTH cost basis {fu(m2c['lth_rp'])} on weekly closes",
                             "ETF flows mixed (20D within the 25-75th percentile)", "No forced treasury-company selling"]
    scen["BASE"]["early"] = "Supply in profit stabilises, exchange net outflows, DVOL mean-reverts below its median"
    scen["BEAR"]["needs"] = [f"Weekly close below {fu(ctx['res']['M9']['mfib']['levels']['0.786'])} (macro Fib 0.786)",
                             f"ETF 20D outflows beyond the 5th percentile ({fn(etf.get('p05_20d_btc'), 0)} BTC)",
                             "Treasury-company BTC sales confirmed in filings / Fed hiking into weak payrolls"]
    scen["BEAR"]["early"] = "Strategy mNAV < 0.8x, USDT < 0.995, LTH supply falling, funding positive into the decline"
    # flip arithmetic: score each pillar would need, alone, to move the composite across +/-0.3
    flip = {}
    for k, v in avail.items():
        up_to = v + (0.3 - comp) * wsum / WEIGHTS[k]
        dn_to = v + (-0.3 - comp) * wsum / WEIGHTS[k]
        flip[k] = {"now": v, "up_to": up_to, "up_ok": up_to <= 2.0, "dn_to": dn_to, "dn_ok": dn_to >= -2.0}
    # kill switch and line in the sand
    m9p = ctx["res"]["M9"]
    line = m9p["line"]
    rep = m9p["plans"]["TREND REPAIR"]
    band_hi = max(m9p["weekly"]["w20"], m9p["weekly"]["w21e"])
    if comp >= 0.3:
        kill = [f"Weekly close below {fu(line)} (support zone lost)",
                f"ETF 20D net flow below {fn(etf.get('p05_20d_btc'), 0)} BTC (5th percentile)",
                "Strategy 8-K reports BTC sales or basic mNAV < 0.8x with funding stress"]
        line_txt = f"{fu(line)} closing basis (LONG-ON-SUPPORT stop)"
    elif comp <= -0.3:
        kill = [f"Weekly close above {fu(band_hi)} (20W/21W band reclaimed)",
                f"ETF 20D net flow above {fn(etf.get('p95_20d_btc'), 0)} BTC (95th percentile)",
                "Funding positive with LTH supply rising and a hash-ribbon recovery cross"]
        line_txt = f"{fu(band_hi)} weekly close (bull band)"
    else:
        ups = sorted([(k, v["up_to"]) for k, v in flip.items() if v["up_ok"]], key=lambda z: z[1] - avail[z[0]])
        up_txt = ", ".join(f"{k} >= {fn(t_, 2, True)}" for k, t_ in ups[:3]) or "no single pillar"
        dn_any = [k for k, v in flip.items() if v["dn_ok"]]
        mn = ctx["res"].get("M5", {}).get("strategy", {}).get("mnav_basic", np.nan)
        part3 = (f"Either way: a Strategy 8-K showing BTC sales → DOWN (basic mNAV is already {fn(mn, 2)}x, under 0.8x, so a sale is "
                 "the live trigger); buying resumed at mNAV > 1.0x → UP") if ok(mn) and mn < 0.8 else \
            "Either way: a Strategy 8-K showing BTC sales or basic mNAV < 0.8x → DOWN; buying resumed at mNAV > 1.0x → UP"
        kill = [f"UP → HOLD/BUY DIPS if one pillar alone reaches: {up_txt}. Most reachable = Flows: ETF 20D net flow back above its "
                f"median ({fn(etf.get('med_20d_btc'), 0, True)} BTC) with stablecoin supply growing and Strategy buying",
                ("DOWN → REDUCE: " + (", ".join(f"{k} alone <= {fn(flip[k]['dn_to'], 2, True)}" for k in dn_any) if dn_any else "no single pillar can do it; needs funding froth (> +10% ann.) "
                 "+ LTH supply still falling") + f", or a weekly close below {fu(line)} (structure lost, TA bear target opens)"),
                part3]
        line_txt = f"{fu(line)} closing basis"
    # cover: tailwind / risk = strongest positive / negative sub-signal across pillars (weighted)
    allsubs = [(k, s) for k in avail for s in _subs_of(ctx, k) if ok(s["score"])]
    tw = max(allsubs, key=lambda z: WEIGHTS[z[0]] * z[1]["score"])
    rk = min(allsubs, key=lambda z: WEIGHTS[z[0]] * z[1]["score"])
    ctx["res"]["M10"] = {"pillars": pill, "weights_used": {k: WEIGHTS[k] / wsum * 100 for k in avail},
                         "composite": comp, "verdict": verdict, "confidence": conf, "n_same_sign": n_same, "ta": ta,
                         "conflicts": conflicts[:5], "timing": timing, "scenarios": scen, "exp_return": er,
                         "scen_method": {"mvrv_now": mv_now, "cond_days": len(cond), "episodes": n_eps, "g_now": g_now,
                                         "g_then_med_cond": float(g_then.reindex(cond.index).median()) if len(cond) else np.nan,
                                         "g_then_med_unc": float(g_then.reindex(unc.index).median()),
                                         "episode_starts": [fd(d) for d in ep_starts], "w_cond": w,
                                         "p_cond": pc_, "p_uncond": pu_, "tilt_pp": tilt * 100,
                                         "cond_med_180d": float((P.shift(-180) / P - 1).reindex(cond.index).median()),
                                         "cond_med_540d": float((P.shift(-540) / P - 1).dropna().reindex(cond.index).dropna().median())
                                         if len(cond) else np.nan},
                         "kill": kill, "line": line_txt, "line_px": line, "tailwind": tw, "risk": rk, "flip": flip, "contrib": contrib,
                         "repair": rep}


# =============================================================================================== M11 — VEHICLES
def m11(ctx):
    m5, m4, m6 = ctx["res"]["M5"], ctx["res"]["M4"], ctx["res"]["M6"]
    ib, st = m5.get("ibit", {}), m5.get("strategy", {})
    sp = jload("spot_premia.json")["coinbase"]
    spread_bp = (float(sp["ask"]) - float(sp["bid"])) / float(sp["price"]) * 1e4
    od = ctx.get("options")
    ov = {}
    t90 = m6["tenors"].get("90D")
    if od is not None and t90:
        ex = od[od.exp.dt.tz_convert(None) == t90["exp"]] if hasattr(od.exp.dt, "tz_convert") else od[od.exp == t90["exp"]]
        F = t90["F"]
        idx = jload("deribit.json")["index"]["index_price"]

        def mark(cp, mny):
            x = ex[(ex.cp == cp)]
            if not len(x):
                return np.nan, np.nan
            r = x.iloc[(x.k - mny * F).abs().argsort().iloc[0]]
            return float(r["mark"]) * idx / F * 100, float(r["k"])
        p90, k90 = mark("P", 0.90)
        p75, k75 = mark("P", 0.75)
        c125, k125 = mark("C", 1.25)
        c110, k110 = mark("C", 1.10)
        ov = {"expiry": fd(t90["exp"]), "put_spread_90_75_pct": p90 - p75, "strikes_ps": (k90, k75),
              "call_110_pct": c110, "k110": k110, "call_125_pct": c125, "k125": k125,
              "collar_net_pct": (p90 - p75) - c125, "atm_iv": t90["atm_iv"], "skew": t90["skew"]}
    rows = [
        dict(v="Spot BTC (self / qualified custody)", purity="100%",
             cost=f"Coinbase top-of-book spread {'<0.01' if spread_bp < 0.01 else fn(spread_bp, 2)} bp + venue fees; custody fee if third-party",
             liq="24/7, deepest", track="Exact", risk="Key management / exchange counterparty if left on venue"),
        dict(v="IBIT (US spot ETF)", purity=f"~100% ({fn(ib.get('btc'), 0)} BTC held, {fp(ib.get('pct_supply'), 2, False)} of supply)",
             cost=f"{fp(ib.get('fee_pct'), 2, False)} sponsor fee (P)", liq="Largest US BTC ETF; US hours only",
             track=f"Premium {fp(ib.get('prem_0312_pct'), 2)} on 03/12 (P); after-hours {fp(ib.get('prem_vs_spot_at_ts_pct'), 2)} vs spot at the same time",
             risk="US-situs estate tax for non-US persons; gap risk vs 24/7 BTC"),
        dict(v="FBTC (US spot ETF)", purity="~100%", cost="0.25% (S; Fidelity fact sheet is the answer)", liq="US hours only",
             track="Not checked this run", risk="Same US-situs issue as IBIT"),
        dict(v="HK spot ETFs", purity="~100%", cost="N/A (not pulled)", liq="HK hours", track="N/A", risk="Data not pulled this run"),
        dict(v="MSTR (Strategy)", purity="Levered BTC + equity/credit risk",
             cost=f"Basic mNAV {fn(st.get('mnav_basic'), 2)}x · EV mNAV {fn(st.get('mnav_ev'), 2)}x",
             liq="Deep US equity + options", track=f"Claims/BTC NAV {fp((st.get('leverage_claims_to_nav') or np.nan) * 100, 0, False)}",
             risk="Forced-selling optics, dilution, MSCI exclusion, preferred-dividend load"),
        dict(v="Listed miners", purity="Low (hashprice beta + AI/HPC)", cost=f"Hashprice {fu(m4['hashprice_usd_ph_day'], 2)}/PH/day",
             liq="US equities", track="Poor", risk="Treasury sales (MARA+Riot ~60.8k BTC in 2026, L); AI/HPC execution"),
        dict(v=f"Options overlay (Deribit {ov.get('expiry', 'N/A')})", purity="Hedge / income on spot",
             cost=(f"90/75 put spread {fp(ov.get('put_spread_90_75_pct'), 2, False)} of spot; 125% call {fp(ov.get('call_125_pct'), 2, False)}; "
                   f"collar net {fp(ov.get('collar_net_pct'), 2)}") if ov else "N/A",
             liq="Deribit; IBIT chain via IBKR (not pulled)", track="Basis vs ETF NAV", risk=f"ATM IV {fn(ov.get('atm_iv'), 1)} · 25d skew {fn(ov.get('skew'), 1, True)} vol"),
    ]
    rs = ctx["research"].get("vehicles", {})
    thr = rs.get("non_resident_estate_tax_threshold_usd", {}).get("value")
    alts = rs.get("non_us_alternatives_seen_in_ibkr", [])
    ctx["res"]["M11"] = {"rows": rows, "overlay": ov, "estate_threshold": thr, "alts": alts,
                         "sizing": "PORTFOLIO MODE OFF — no positions read, no sizing"}


# =============================================================================================== M12 — LOG ROW
LOG_HEAD = ["Date", "Close", "Cycle day", "Composite", "P1 Cycle&Val", "P2 On-chain", "P3 Flows", "P4 Derivs", "P5 Macro",
            "P6 Technical", "Verdict", "Conf", "TA verdict", "Line in the sand", "Trigger", "Stop", "T1",
            "Bull/Base/Bear", "Kill switch"]


def m12(ctx):
    s = ctx["res"]["M10"]
    m9 = ctx["res"]["M9"]
    lp = m9["plans"].get("LONG ON SUPPORT", {})
    br = m9["ladder"][0] if m9["ladder"] else {}
    sc = s["scenarios"]
    f0 = lambda x: f"{float(x):.0f}" if ok(x) else "N/A"  # noqa: E731
    row = [fd(ctx["close_date"]), f"{ctx['close']:.2f}", str(ctx["res"]["M1"]["cycle_day"]), f"{s['composite']:+.2f}"] + \
          [f"{s['pillars'][k]:+.2f}" if ok(s["pillars"][k]) else "N/A" for k in WEIGHTS] + \
          [s["verdict"], s["confidence"], s["ta"], s["line"],
           f"LONG close>{f0(lp.get('zone', (np.nan, np.nan))[1])} / BO close>={f0(br.get('trigger'))}",
           f0(lp.get("stop")), f0(lp.get("t1")),
           "/".join(f"{sc[b]['prob'] * 100:.0f}%" for b in ("BULL", "BASE", "BEAR")),
           " · ".join(f"({i}) {k}" for i, k in enumerate(s["kill"], 1))]  # no "|" inside a field: the row is pipe-delimited
    ctx["res"]["M12"] = {"head": LOG_HEAD, "row": row}
    p = OUT / f"logrow_{ctx['close_date'] + pd.Timedelta(days=1):%Y%m%d}.csv"
    import csv
    with p.open("w", newline="") as f:
        w = csv.writer(f)
        w.writerow(LOG_HEAD)
        w.writerow(row)
    ctx["logrow_path"] = p


# =============================================================================================== RENDER
def clean(o):
    if isinstance(o, dict):
        return {str(k): clean(v) for k, v in o.items()}
    if isinstance(o, (list, tuple)):
        return [clean(v) for v in o]
    if isinstance(o, (pd.Timestamp, dt.datetime, dt.date)):
        return fd(o)
    if isinstance(o, np.bool_):
        return bool(o)
    if isinstance(o, np.integer):
        return int(o)
    if isinstance(o, (np.floating, float)):
        return float(o) if np.isfinite(o) else None
    return o


def md_table(head, rows):
    out = ["| " + " | ".join(head) + " |", "|" + "|".join("---" for _ in head) + "|"]
    for r in rows:
        out.append("| " + " | ".join(str(x).replace("|", "/") for x in r) + " |")
    return "\n".join(out)


def _short(t, n):
    t = str(t)
    return t if len(t) <= n else t[:n].rsplit(" ", 1)[0].rstrip(",;:(") + "…"


def _dd(s):
    """Research dates are stored ISO-style; print them DD/MM/YYYY (ranges as DD-DD/MM/YYYY, months as MM/YYYY)."""
    s = str(s or "")
    m = re.match(r"^(\d{4})-(\d{2})-(\d{2})(?:/(\d{2}))?(.*)$", s)
    if m:
        y, mo, d, d2, rest = m.groups()
        return (f"{d}–{d2}/{mo}/{y}" if d2 else f"{d}/{mo}/{y}") + rest
    m = re.match(r"^(\d{4})-(\d{2})(.*)$", s)
    if m:
        y, mo, rest = m.groups()
        return f"{mo}/{y}{rest}"
    return s


def _urls(o, acc, label=""):
    if isinstance(o, dict):
        lab = o.get("item") or o.get("source") or o.get("event") or label.replace("_", " ")
        if isinstance(o.get("url"), str) and o["url"].startswith("http") and o["url"] not in {u for _, u in acc}:
            acc.append((_short(lab, 90), o["url"]))
        for k, v in o.items():
            if isinstance(v, (dict, list)):
                _urls(v, acc, k)
    elif isinstance(o, list):
        for v in o:
            _urls(v, acc, label)


def auto_reads(ctx):
    R = ctx["res"]
    m1, m2, m3, m4, m5, m6, m7, m9 = (R.get(k, {}) for k in ("M1", "M2", "M3", "M4", "M5", "M6", "M7", "M9"))
    c2, b2 = m2.get("current", {}), m2.get("band", {})
    t = m1.get("four_year_test", {})
    pc = m2.get("percentiles", {})
    e5 = m5.get("etf", {})
    st = m5.get("strategy", {})
    w = m9.get("weekly", {})
    an = m1.get("analogs", [{}, {}])
    s3 = {s["name"]: s for s in m3.get("subs", [])}
    reads = {
        "M1": [f"Cycle day {m1.get('cycle_day')} since the 20/04/2024 halving; {fp(m1.get('dd_intraday_ath', np.nan) * 100)} from the {fu(m1.get('ath_intraday'))} ATH "
               f"({m1.get('ath_intraday_date')}); {m1.get('days_since_ath_close')} days since the closing ATH.",
               f"Analogs at the same halving day: 2016 cycle {fn(an[0].get('x_vs_halving'), 2)}x, 2020 cycle {fn(an[1].get('x_vs_halving'), 2)}x "
               f"the halving price vs {fn(m1.get('current_x_vs_halving'), 2)}x now — weakest of the three.",
               f"4-year test: {t.get('label')}; this bear is {t.get('bear_days_so_far')} days old vs prior peak-to-trough {t.get('peak_to_trough_days_prior')} days; "
               f"drawdowns {t.get('drawdowns_prior')}% (n={t.get('n_cycles')}, weight 0)."],
        "M2": [f"Price {fu(ctx['close'])} vs realized {fu(c2.get('realized_price'))} (MVRV {fn(c2.get('mvrv_close'), 2)} on the close), "
               f"STH cost {fu(c2.get('sth_rp'))}, LTH cost {fu(c2.get('lth_rp'))}, 200W SMA {fu(c2.get('sma200w'))}.",
               "Percentiles full / since 2016: " + "; ".join(f"{k} {fn(v['pct_full'], 0)}/{fn(v['pct_2cycles'], 0)}" for k, v in list(pc.items())[:5]) + ".",
               f"Band floor {fu(b2.get('floor'))} | fair {fu(b2.get('fair'))} | stretched {fu(b2.get('stretched'))}; "
               f"S2F fitted to 03/2019 says {fu(m2.get('s2f', {}).get('model_today'))} — failed model, weight 0."],
        "M3": [f"Supply in profit {fn(s3.get('Supply in profit', {}).get('value'), 1)}% (p{fn(s3.get('Supply in profit', {}).get('pct'), 0)}); "
               f"STH-SOPR 7D {fn(s3.get('STH-SOPR (7D avg)', {}).get('value'), 3)}; aSOPR {fn(m3.get('asopr'), 3)} ({m3.get('asopr_date')}).",
               f"LTH supply 30D {fp(s3.get('LTH supply 30D change', {}).get('value'), 2)}; >=5Y supply 30D {fn(s3.get('>=5Y supply 30D change', {}).get('value'), 2, True)} pp; "
               f"exchange net flow 30D {fn(s3.get('Exchange net flow 30D', {}).get('value'), 0, True)} BTC.",
               f"Network (weight 0): active addresses 30D vs 1Y {fp(m3.get('network', {}).get('active_addr_30d_vs_365d_pct'))}; "
               f"fee share of miner revenue {fp(m3.get('network', {}).get('fee_share_30d_pct'), 2, False)}."],
        "M4": [f"Hashrate {fn(m4.get('hashrate_ehs'), 0)} EH/s; ribbon {m4.get('ribbon_state')}; next difficulty est {fp(m4.get('difficulty_next_est_pct'), 2)}.",
               f"Hashprice {fu(m4.get('hashprice_usd_ph_day'), 2)}/PH/day (7D pct full {fn(m4.get('hashprice_pct_full'), 0)}); price/production cost "
               f"{fn(m4.get('price_cost_ratio_close'), 2)}x on the close (BGeo cost {fu(m4.get('prod_cost_bgeo'))}, S).",
               f"Listed-miner costs (S): CoinShares Q2 {fu(m4.get('coinshares_cash_cost'))}, CryptoQuant Q3 {fu(m4.get('cryptoquant_cost'))}; AI/HPC pivot continues (L)."],
        "M5": [f"ETF net flow 5D {fn(e5.get('f5_btc'), 0, True)} / 20D {fn(e5.get('f20_btc'), 0, True)} / 60D {fn(e5.get('f60_btc'), 0, True)} BTC "
               f"to {e5.get('asof')} (20D pct {fn(e5.get('pct20'), 0)}); {e5.get('divergence', '')}.",
               f"Strategy: {fn(st.get('holdings'), 0)} BTC at {fu(st.get('avg_cost'))} avg; basic mNAV {fn(st.get('mnav_basic'), 2)}x, EV mNAV {fn(st.get('mnav_ev'), 2)}x; "
               f"reserve covers {fn(st.get('reserve_years'), 1)} years of preferred dividends.",
               f"Absorption (ETF+Strategy)/issuance {fn(m5.get('absorption', {}).get('ratio'), 2)}x; stablecoins 30D {fp(m5.get('stablecoins', {}).get('chg30_pct'), 2)}; "
               f"Coinbase premium {fn(m5.get('premia', {}).get('coinbase_bps'), 1, True)} bp; Korea {fp(m5.get('premia', {}).get('kimchi_vs_usdt_pct'), 2)}."],
        "M6": [f"OI-weighted funding {fp(m6.get('funding_ow_ann_pct'), 1)} ann. (OKX 7D {fp(m6.get('funding_hist', {}).get('okx_7d'), 1)}); "
               f"CME basis {fp(m6.get('cme_ann_used'), 1)} ann.; Deribit term structure {m6.get('structure')}.",
               f"DVOL {fn(m6.get('dvol', {}).get('close'), 1)} (pct {fn(m6.get('dvol', {}).get('pct'), 0)}); 25d skew 30D "
               f"{fn((m6.get('tenors', {}).get('30D') or {}).get('skew'), 1, True)} vol (puts over calls); put/call OI {fn(m6.get('pc_all'), 2)}.",
               f"COT {m6.get('cot', {}).get('date')}: leveraged funds net {fn(m6.get('cot', {}).get('lev_net_btc'), 0, True)} BTC, "
               f"asset managers {fn(m6.get('cot', {}).get('am_net_btc'), 0, True)} BTC; OI known {fp(m6.get('oi_known_pct_mcap'), 2, False)} of mcap."],
        "M7": [f"Fed net liquidity {fbn(m7.get('net_liq_usd'))} ({fp(m7.get('net_liq_13w_pct'), 2)} 13W); 2Y {fn(m7.get('ust2y'), 2)}% vs EFFR "
               f"{fn(m7.get('effr'), 2)}% = {fn(m7.get('rate_path_bp'), 0, True)} bp; 10Y real {fn(m7.get('real10y'), 2)}%.",
               f"Global M2 proxy (US+EZ) YoY {fp(m7.get('m2_yoy'), 2)}; best lead {m7.get('m2_best_lag_w')}W, corr {fn(m7.get('m2_best_corr'), 2)} (tested 0-12W).",
               f"Regime {m7.get('regime')}: 120D corr QQQ {fn(m7.get('corr', {}).get('QQQ', {}).get('c120'), 2)}, GOLD "
               f"{fn(m7.get('corr', {}).get('GOLD', {}).get('c120'), 2)}, beta to QQQ {fn(m7.get('corr', {}).get('QQQ', {}).get('beta120'), 2)}."],
        "M8": ["See regulation table: CLARITY stalled (lapses 03/01/2027), GENIUS rules effective 18/01/2027, SBR = forfeited coins only, Basel SCO60 under review.",
               "PQC: NSA advisory 02/12 to accelerate post-quantum migration; agencies say no immediate threat — narrative tail, not a protocol event.",
               "Highest tails now: treasury-company forced selling and ETF outflow cascade (see tail register)."],
        "M9": [f"{m9.get('phase')}: close {fu(ctx['close'])} vs EMA21 {fu(m9.get('ind', {}).get('ema21'))}, EMA50 {fu(m9.get('ind', {}).get('ema50'))}, "
               f"EMA200 {fu(m9.get('ind', {}).get('ema200'))}; RSI {fn(m9.get('ind', {}).get('rsi'), 1)}; OBV {m9.get('ind', {}).get('obv_vs_13')} 13-EMA.",
               f"ATR {fu(m9.get('ind', {}).get('atr'))} ({fp(m9.get('ind', {}).get('atr_pct'), 1, False)}); weekly close {fu(w.get('weekly_close'))} {w.get('band_pos')} "
               f"(20W {fu(w.get('w20'))}, 21W EMA {fu(w.get('w21e'))}); weekly RSI {fn(w.get('weekly_rsi'), 1)}.",
               f"TA verdict {m9.get('ta_verdict')}; divergence: {m9.get('divergence')}."],
    }
    return reads


def render(ctx, narrative):
    R = ctx["res"]
    m0, m1, m2, m3, m4, m5, m6, m7, m8, m9, s, m11, m12 = (R.get(k, {}) for k in
                                                           ("M0", "M1", "M2", "M3", "M4", "M5", "M6", "M7", "M8", "M9", "M10", "M11", "M12"))
    C = ctx["close"]
    run = NOW.astimezone(MYT)
    L = [f"# BTC 360° — BRIEF · run {run:%d/%m/%Y %H:%M} MYT · HORIZON CYCLE (6–18M)",
         "_Run defaults (no variables supplied): HORIZON CYCLE · PORTFOLIO MODE OFF · OUTPUT BRIEF · MYR line ON · "
         "CLIENT TALKING POINTS OFF · scorecard = local CSV, appended only after \"yes\". Internal framing._", ""]
    live = m0["live"]["price"]
    lp = m9["plans"].get("LONG ON SUPPORT", {})
    br = m9["ladder"][0] if m9.get("ladder") else {}
    sc = s["scenarios"]
    myr = m0["myr"]
    tw, rk = s["tailwind"], s["risk"]
    L += ["## Cover", ""]
    if narrative.get("pm_call"):
        L += [f"**PM call:** {narrative['pm_call']}", ""]
    cover = [
        ("Close", f"**{fu(C, 2)}** · 04/12 daily close = {fd(ctx['close_date'] + pd.Timedelta(days=1))} 08:00 MYT · P (Coinbase via TradingView)"),
        ("Live", f"{fu(live, 2)} ({fp((live / C - 1) * 100, 2)}) · {m0['live']['ts_myt']} · P (Coinbase API)"),
        ("MYR", f"RM {fn(C * ctx['usdmyr'], 0)} at USDMYR {fn(myr['yahoo'], 3)} (L, Yahoo {myr['yahoo_ts_myt']}); FRED (P) {fn(myr['fred'], 4)} on {myr['fred_date']}"),
        ("Cycle", f"Day {m1['cycle_day']} since 20/04/2024 halving · {fp(m1['dd_intraday_ath'] * 100)} from ATH {fu(m1['ath_intraday'])} ({m1['ath_intraday_date']}) · P"),
        ("Composite", f"**{fn(s['composite'], 2, True)} → {s['verdict']} · Conf {s['confidence']}** · TA {s['ta']} ({m9['phase']})"),
        ("Horizon", "CYCLE 6–18M"),
        ("Line in the sand", s["line"]),
        ("Long trigger", f"{lp.get('trigger', 'N/A')} · R/R {fn(lp.get('rr'), 2)} → {lp.get('status', 'N/A')}"),
        ("Breakout trigger", f"Close >= {fu(br.get('trigger'))} on vol >= {fn(br.get('vol_req'), 0)} BTC · chase <= {fu(br.get('chase'))}"),
        ("Stop", f"{fu(lp.get('stop'))} closing · {fu(lp.get('hard'))} intraday hard (1.5x planned risk) · risk {fu(lp.get('risk_usd'))}/BTC ({fp(lp.get('risk_pct'), 1, False)})"),
        ("T1 / T2", f"{fu(lp.get('t1'))} / {fu(lp.get('t2'))}"),
        ("Bull / Base / Bear", " · ".join(f"{b} {sc[b]['prob'] * 100:.0f}% → {fu(sc[b]['target'])}" for b in ("BULL", "BASE", "BEAR"))
         + f" · E[r] 365D {fp(s['exp_return'] * 100, 1)} (code)"),
        ("#1 tailwind", narrative.get("tailwind") or f"{tw[1]['name']} ({tw[0]}): {evidence(ctx, tw[0], 1)}"),
        ("#1 risk", narrative.get("risk") or f"{rk[1]['name']} ({rk[0]}): {evidence(ctx, rk[0], 1)}"),
        ("Kill switch", " · ".join(f"({i + 1}) {k}" for i, k in enumerate(s["kill"]))),
        ("EVENT", ", ".join(m7.get("event_flag", [])) or "none <= 3 sessions"),
    ]
    L += [f"- **{k}:** {v}" for k, v in cover] + [""]
    L += ["## Pillar scorecard", ""]
    rows = []
    for k in WEIGHTS:
        v = s["pillars"][k]
        rows.append([k, fn(v, 2, True) if ok(v) else "N/A", f"{WEIGHTS[k]} ({fn(s['weights_used'].get(k), 1)}%)" if ok(v) else f"{WEIGHTS[k]} (dropped)",
                     evidence(ctx, k, 2), PILLAR_TIER[k]])
    rows.append(["**Composite**", f"**{fn(s['composite'], 2, True)}**", "100", f"{s['verdict']} · Conf {s['confidence']} ({s['n_same_sign']}/6 pillars share sign; TA {s['ta']})", "code"])
    L += [md_table(["Pillar", "Score", "Weight", "Key evidence", "Source tier"], rows), ""]
    if s["conflicts"]:
        pos = sum(v for v in s["contrib"].values() if v > 0); neg = sum(v for v in s["contrib"].values() if v < 0)
        L += ["**Conflicts (named, not averaged):**"] + [f"- {c['text']}" for c in s["conflicts"]] + [
              f"- *Pairwise only: each line names who wins that pair. The composite still nets all six weighted scores — "
              f"bull contributions {fn(pos, 2, True)} ({', '.join(f'{k} {fn(v, 2, True)}' for k, v in s['contrib'].items() if v >= 0.005)}) vs "
              f"bear {fn(neg, 2, True)} ({', '.join(f'{k} {fn(v, 2, True)}' for k, v in s['contrib'].items() if v <= -0.005)}) "
              f"= {fn(s['composite'], 2, True)}.*", ""]
    L += [f"**Timing overlay:** {s['timing']}", "",
          "**Flip arithmetic (score a pillar needs, alone, to move the composite to +0.3 / -0.3):** "
          + " · ".join(f"{k} {fn(v['now'], 2, True)} → {fn(v['up_to'], 2, True) if v['up_ok'] else 'n/a'} / {fn(v['dn_to'], 2, True) if v['dn_ok'] else 'n/a'}"
                       for k, v in s["flip"].items()) + " (n/a = outside -2..+2).", ""]
    L += ["## Module reads (M1–M9)", ""]
    reads = auto_reads(ctx)
    reads.update(narrative.get("reads", {}))
    names = {"M1": "Cycle clock", "M2": "Valuation", "M3": "On-chain behaviour", "M4": "Miners & security", "M5": "Flows & demand",
             "M6": "Derivatives & positioning", "M7": "Macro & liquidity", "M8": "Regulation & tails", "M9": "Technical"}
    for k in ("M1", "M2", "M3", "M4", "M5", "M6", "M7", "M8", "M9"):
        L += [f"**{k} {names[k]}**"] + [f"- {x}" for x in reads[k]] + [""]
    # ---- tables
    L += ["## Cycle comparison", ""]
    rows = []
    for i, r in enumerate(ctx["cycle_rows"]):
        an = next((a for a in m1["analogs"] if a["cycle"] == r["halving"].year), None)
        rows.append([fd(r["halving"]), f"{fu(r['low'], 2 if r['low'] < 10 else 0)} ({fd(r['low_d'])})", r["h2p"], f"{fu(r['pk'])} ({fd(r['pk_d'])})",
                     f"{r['mult']:,.1f}x", f"{r['p2t']}{'' if r['complete'] else ' (so far)'}", fp(r["dd"] * 100, 1),
                     f"{an['x_vs_halving']:.2f}x / {an['x_vs_low']:.2f}x" if an else ("now " + f"{m1['current_x_vs_halving']:.2f}x / {m1['current_x_vs_low']:.2f}x" if i == len(ctx['cycle_rows']) - 1 else "")])
    L += [md_table(["Halving", "Prior cycle low", "Halving→peak (d)", "Peak close", "Peak × low", "Peak→trough (d)", "Peak DD",
                    f"Price × halving / × low @ day {m1['cycle_day']} / {m1['days_since_cycle_low']}"], rows)]
    t = m1["four_year_test"]
    L += ["", f"4-year-cycle test (weight 0): **{t['label']}**. Bear so far {t['bear_days_so_far']} days "
          f"({'longer than' if t['bear_longer_than_all_prior'] else 'within'} all prior peak→trough spans). Linear drawdown-compression trend "
          f"implies {fp(t['dd_trend_next'] * 100, 1)} → {fu(t['dd_trend_implied_trough'])} (hypothesis, n={t['n_cycles']}). "
          f"Next halving (block 1,050,000): {m1['next_halving']['eta']} at the trailing 2,016-block pace "
          f"({fn(m1['next_halving']['avg_block_s_2016'], 1)} s/block; {m1['next_halving']['eta_at_600s']} at 600 s).", ""]
    L += ["## Valuation band (Floor / Fair / Stretched)", ""]
    b = m2["band"]
    rows = [[lvl.capitalize(), f"**{fu(b[lvl])}**", fp((b[lvl] / C - 1) * 100, 1),
             "; ".join(f"{k} {fu(v)}" for k, v in b["components"][lvl].items())] for lvl in ("floor", "fair", "stretched")]
    L += [md_table(["Band", "Level (median)", "vs close", "Components"], rows), ""]
    rows = [[k, fn(v["value"], 3), fn(v["pct_full"], 0), fn(v["pct_2cycles"], 0), v["history_from"], fn(m2["subscores"][k], 2, True)]
            for k, v in m2["percentiles"].items()]
    L += [md_table(["Metric (score = low-is-good)", "Value", "Pct full", "Pct since 09/07/2016", "History from", "Score"], rows)]
    c2, gp, s2 = m2["current"], m2["gold_parity"], m2["s2f"]
    L += ["", f"NUPL {fn(c2['nupl'], 3)} · MVRV-Z (full-std) {fn(c2['mvrv_z_fullstd'], 2)} · Mayer on close {fn(c2['mayer'], 2)} · "
          f"Power-law fair {fu(c2['pl_fair'])} (−1σ {fu(c2['pl_lo_1s'])}, +1σ {fu(c2['pl_hi_1s'])}; slope {fn(c2['pl_slope'], 2)}) · "
          f"2Y MA {fu(c2['ma2y'])} / ×5 {fu(c2['ma2y_x5'])}.",
          f"Gold parity: BTC {fbn(gp['btc_cap'])} vs gold {fbn(gp['gold_cap'])} ({gp['gold_tonnes']:,} t × {fu(gp['gold_price'])}/oz on {gp['gold_date']}) = "
          f"{fp(gp['parity_pct'], 2, False)}; implied price at 10/25/50% parity: " + " / ".join(fu(v) for v in gp["implied"].values()) + ".",
          f"S2F (**FAILED MODEL, weight 0**): fitted to {s2['fit_to']}, model {fu(s2['model_today'])} today vs {fu(C)} actual; "
          f"at the 2021 peak model {fu(s2['model_at_2021_peak'])} vs {fu(s2['actual_2021_peak'])}; at the 2025 peak {fu(s2['model_at_2025_peak'])} vs {fu(s2['actual_2025_peak'])}.",
          "Model caveats: MVRV/realized price assume lost coins still count; power law is fit-window sensitive and its residual is not stationary; "
          "production cost depends on an assumed fleet efficiency and power price; percentiles since 2016 show peak compression.", ""]
    wh = m3.get("whales") or {}
    if wh:
        L += ["## Whale & LTH monitor (are big holders cashing out?)", ""]
        rows = [[c["name"], fn(c["level"], 0) if c["level"] is not None else "n/m", fn(c["d7"], 0, True), fn(c["d30"], 0, True),
                 fn(c["d90"], 0, True), fn(c["pct30"], 0), c["asof"], c["tier"], c["note"]] for c in wh["cohorts"]]
        L += [md_table(["Cohort (BTC)", "Level", "Δ7D", "Δ30D", "Δ90D", "Δ30D pct", "As-of", "Tier", "Note"], rows), ""]
        rows = [[k, fn(v["level"], 0), fp(v["pct_supply"], 2, False), fn(v["d7"], 0, True), fn(v["d30"], 0, True), fn(v["d90"], 0, True),
                 fn(v["d365"], 0, True), fn(v["pct30"], 0)] for k, v in wh["age"].items()]
        lr = wh["lth"]
        rows.append(["LTH (155D+)", fn(lr["level"], 0), "", fn(lr["d7"], 0, True), fn(lr["d30"], 0, True), fn(lr["d90"], 0, True),
                     fn(lr["d365"], 0, True), fn(lr["pct30"], 0)])
        L += [md_table(["Coin age (BTC, as-of " + wh["asof"] + ")", "Level", "% supply", "Δ7D", "Δ30D", "Δ90D", "Δ365D", "Δ30D pct"], rows), ""]
        rows = [[x["date"], fu(x["price"]), fn(x["ge1k"], 0, True), fn(x["exch"], 0, True), fn(x["ge1k_ex"], 0, True), fn(x["ge1y"], 0, True),
                 fn(x["ge5y"], 0, True), fn(x["ge10y"], 0, True), fn(x["lth"], 0, True), fn(x["cdd_x"], 1) + "×"] for x in wh["tape"]]
        l2 = wh["last2"]
        rows.append([f"**{l2['dates']} total**", "", f"**{fn(l2['ge1k'], 0, True)}**", f"**{fn(l2['exch'], 0, True)}**", f"**{fn(l2['ge1k_ex'], 0, True)}**",
                     f"**{fn(l2['ge1y'], 0, True)}**", f"**{fn(l2['ge5y'], 0, True)}**", f"**{fn(l2['ge10y'], 0, True)}**", f"**{fn(l2['lth'], 0, True)}**", ""])
        L += ["**Last 7 days (daily change, BTC)**", "",
              md_table(["Date", "Price (CM)", "≥1K addr", "Exch net flow (P)", "≥1K minus exch flow", "≥1Y age", "≥5Y age", "≥10Y age", "LTH",
                        "CDD × 365D median"], rows), "",
              "*≥1K minus exchange flow nets out deposits landing in exchange wallets (themselves ≥1K addresses); ETF outflows on 03–04/12 are lead-tier USD prints and are not netted.*", ""]
        ls = wh["lth_sopr"]
        L += [f"LTH-SOPR {fn(ls.get('last'), 3)} ({ls.get('asof')}; 30D mean {fn(ls.get('mean30'), 3)}, 30D min {fn(ls.get('min30'), 3)}; "
              f"last print p{fn(ls.get('pct_last'), 0)} since {ls.get('hist_from')}): above 1 = long-term holders who sell are still selling at a profit. "
              "Top CDD days (30D): " + "; ".join(f"{x['date']} {fn(x['cdd'] / 1e6, 1)}M ({fn(x['x_med'], 1)}× median, p{fn(x['pct'], 0)})" for x in wh["cdd_top"])
              + ". Top exchange net-inflow days (30D, P): " + "; ".join(f"{x['date']} {fn(x['btc'], 0, True)} BTC (p{fn(x['pct'], 0)})" for x in wh["ex_top"]) + ".",
              f"Method: cohort balances are address-based, not entity-adjusted (exchange cold wallets and ETF custody sit inside the ≥1K buckets), so the residual "
              f"strips Coin Metrics exchange balances (P) and the ETF cumulative net flow (S) in code, as-of {wh['resid_asof']} (no ETF forward-fill). Age bands are "
              f"BGeometrics supply fractions (4 decimals ⇒ ±{fn(wh['age_resolution_btc'] / 2, 0)} BTC rounding per band) × Coin Metrics supply; a falling ≥X band "
              f"means coins older than X were spent faster than younger coins aged in. History from {wh['cohorts'][0]['hist_from']} (free tier ≈ 4 years).", ""]
        rows = [[_dd(n.get("date")), n["item"], n.get("tier", "")] for n in wh.get("news", [])]
        L += ["**Named wallets & third-party reads (news; a transfer is not proof of a sale)**", "", md_table(["Date", "Item", "Tier"], rows), ""]
    L += ["## Flow dashboard", ""]
    e5 = m5.get("etf", {})
    st = m5.get("strategy", {})
    ab = m5.get("absorption", {})
    scn = m5.get("stablecoins", {})
    pr = m5.get("premia", {})
    ib = m5.get("ibit", {})
    rows = [["US spot ETF net flow 5D / 20D / 60D", f"{fn(e5.get('f5_btc'), 0, True)} / {fn(e5.get('f20_btc'), 0, True)} / {fn(e5.get('f60_btc'), 0, True)} BTC "
             f"({fbn(e5.get('f5_usd'), 2)} / {fbn(e5.get('f20_usd'), 2)} / {fbn(e5.get('f60_usd'), 2)})", e5.get("asof"), "S"],
            ["ETF 20D percentile (since launch) / 5th pct", f"p{fn(e5.get('pct20'), 0)} / {fn(e5.get('p05_20d_btc'), 0)} BTC", e5.get("asof"), "S"],
            ["ETF daily after BGeo as-of (lead)", "; ".join(f"{x['date']} {fn(x['usd_m'], 1, True)}m" for x in m5.get("etf_lead_days", [])), "03-04/12", "L"],
            ["ETF cumulative net flow since 11/01/2024", f"{fn(e5.get('cum_net_since_launch_btc'), 0)} BTC", e5.get("asof"), "S"],
            ["IBIT holdings (shares × basket)", f"{fn(ib.get('btc'), 0)} BTC = {fp(ib.get('pct_supply'), 2, False)} of supply", ib.get("asof"), "P"],
            ["All US spot ETFs holdings (tracker)", f"{fn(m5.get('etf_total_lead', {}).get('btc'), 0)} BTC = {fp(m5.get('etf_total_lead', {}).get('pct_supply'), 2, False)} of supply",
             m5.get("etf_total_lead", {}).get("asof"), "L"],
            ["Flow vs price (20D)", f"{e5.get('divergence', 'N/A')}; price {fp(e5.get('price_chg_same_window_pct'), 1)}", e5.get("asof"), "S/P"],
            ["Nov-2026 ETF net flow / IBIT share", f"{fn(m5.get('etf_nov_lead', {}).get('usd_b'), 2)}bn / {fn(m5.get('etf_nov_lead', {}).get('ibit_share_pct'), 0)}%", "30/11/2026", "L"],
            ["Strategy holdings / avg cost", f"{fn(st.get('holdings'), 0)} BTC / {fu(st.get('avg_cost'))} (BTC {fp(st.get('btc_vs_avg_cost_pct'), 1)} vs cost)", st.get("asof"), "P"],
            ["Strategy mNAV basic / EV", f"{fn(st.get('mnav_basic'), 2)}x / {fn(st.get('mnav_ev'), 2)}x (MSTR {fu(st.get('mstr_px'), 2)}, BTC {fu(st.get('btc_px_same_time'))} same hour)",
             st.get("mstr_ts_myt"), "P (code)"],
            ["Strategy funding stack", f"converts+secured {fbn(st.get('debt'))}; preferred liq. pref ≤ {fbn(st.get('pref'))}; USD reserve+cash {fbn(st.get('cash_reserve'))}; "
             f"claims/NAV {fp((st.get('leverage_claims_to_nav') or np.nan) * 100, 0, False)}", "30/09 + 8-Ks", "P"],
            ["Strategy 4-week activity (Nov 8-Ks)", f"bought {fn(st.get('btc_bought_4w'), 0)} BTC @ {fu(st.get('btc_bought_4w_avgpx'))}; sold {fn(st.get('mstr_shares_sold_4w'), 0)} MSTR; "
             f"STRC buybacks {fn(st.get('strc_repurchased_4w_usd_m'), 1)}m; pref divs {fn(st.get('pref_div_weekly_avg_m'), 1)}m/wk → reserve {fn(st.get('reserve_years'), 1)}y", "29/11/2026", "P"],
            ["Absorption (ETF + Strategy) / issuance", f"{fn(ab.get('ratio'), 2)}x = ({fn(ab.get('etf_btc'), 0, True)} + {fn(ab.get('strategy_btc'), 0)}) / {fn(ab.get('issuance_btc'), 0)} BTC", ab.get("window"), "S/P (code)"],
            ["Stablecoins USDT+USDC", f"{fbn(scn.get('total_usd'))}; 30D {fp(scn.get('chg30_pct'), 2)} ({fbn(scn.get('chg30_usd'))}), pct {fn(scn.get('pct'), 0)}", scn.get("asof"), "S"],
            ["Coinbase premium / Korea premium", f"{fn(pr.get('coinbase_bps'), 1, True)} bp / {fp(pr.get('kimchi_vs_usdt_pct'), 2)} vs USDT ({fp(pr.get('kimchi_vs_fx_pct'), 2)} vs FX, L)", pr.get("asof_myt"), "P"],
            ["US Strategic Bitcoin Reserve", m5.get("sbr") or "N/A", "2026", "S"],
            ["Other treasuries", "; ".join(f"{x.get('who', '')}: {_short(x.get('item', ''), 110)} ({x.get('tier', '')}, {fd(x['date']) if x.get('date') else ''})" for x in m5.get("other_treasuries", []) if x), "", "S/L"]]
    L += [md_table(["Metric", "Value", "As-of", "Tier"], rows), ""]
    L += ["## Derivatives heat", ""]
    fh = m6["funding_hist"]
    rows = [[v["venue"], v["margin"], f"{v['rate'] * 100:+.4f}% / {v['per_h']}h", fp(v["ann_pct"], 1), fp(v["ann24_pct"], 1) + (" (current)" if v.get("note") else ""),
             fbn(v["oi"])] for v in m6["venues"]]
    rows.append(["**OI-weighted**", "", "", fp(m6["funding_ow_now_pct"], 1), f"**{fp(m6['funding_ow_ann_pct'], 1)}** (scored)", fbn(m6["oi_perp_5v"])])
    L += [md_table(["Venue", "Margin", "Latest print", "Ann. (latest)", "Ann. (24h avg)", "OI"], rows), ""]
    rows = [[x["name"], (fn(x["value"], 2) if isinstance(x["value"], (int, float, np.floating)) else str(x["value"])) + x["unit"],
             fn(x["pct"], 0) if ok(x.get("pct")) else "rule", x.get("note") or "", fn(x["score"], 1, True)] for x in m6["subs"]]
    L += [md_table(["Signal", "Value", "Pct", "Note", "Score"], rows), ""]
    rows = [[b_["contract"], fu(b_["fut"]), fu(b_["spot"]), fn(b_["days"], 1), fp(b_["basis_pct"], 2), fp(b_["ann_pct"], 1),
             b_["ts_myt"] + (" (stale)" if b_["stale"] else "")] for b_ in m6["cme_basis"]]
    L += [md_table(["CME contract", "Futures", "Spot same time", "Days", "Basis", "Annualised", "Time"], rows), ""]
    rows = [[k, fd(v["exp"]), fn(v["days"], 0), fn(v["atm_iv"], 1), fn(v["skew"], 1, True), fn(v["pc"], 2), fu(v["max_pain"])]
            for k, v in m6["tenors"].items() if v]
    L += [md_table(["Tenor", "Deribit expiry", "Days", "ATM IV", "25d skew (P−C)", "P/C OI", "Max pain"], rows)]
    nx = m6.get("next_expiry") or {}
    cot = m6["cot"]
    L += ["", f"Next monthly/quarterly expiry {fd(nx.get('exp'))}: max pain {fu(nx.get('max_pain'))}, P/C OI {fn(nx.get('pc'), 2)}; all-expiry P/C OI {fn(m6['pc_all'], 2)}. "
          f"Funding history: OKX 7D {fp(fh['okx_7d'], 1)} / 30D {fp(fh['okx_30d'], 1)} ann. (current pct {fn(fh['okx_pct_now'], 0)} since {fh['okx_hist_from']}); "
          f"Kraken 7D {fp(fh['kraken_7d'], 1)}; Deribit 7D {fp(fh['deribit_7d'], 1)}. All-venue cross-check (CoinGecko, L): OI {fbn(m6['cg_lead']['oi_usd'])}, "
          f"funding {fp(m6['cg_lead']['funding_ow_ann_pct_assumed_8h'], 1)} ann. (8h assumed).",
          f"OI: 5 perp venues {fbn(m6['oi_perp_5v'])} + OKX dated {fbn(m6['okx_fut_oi'])} + Deribit dated {fbn(m6['deribit_fut_oi'])} + CME {fbn(m6['cme_oi_usd'])} "
          f"= {fbn(m6['oi_known_total'])} ({fp(m6['oi_known_pct_mcap'], 2, False)} of mcap); coin-margined {fbn(m6['coin_margined'])} vs stable/USD {fbn(m6['stable_margined'])}. "
          f"COT {cot['date']}: lev funds {fn(cot['lev_net_btc'], 0, True)} BTC (1W {fn(cot['lev_net_chg_1w'], 0, True)}, 3Y pct {fn(cot['lev_net_pct_3y'], 0)}), "
          f"asset mgrs {fn(cot['am_net_btc'], 0, True)}, dealers {fn(cot['dealer_net_btc'], 0, True)}; basis-trade signature {'YES' if cot['basis_trade_signature'] else 'no'}. "
          f"DVOL completed {fn(m6['dvol']['close'], 1)} ({m6['dvol']['date']}, high {fn(m6['dvol']['high_completed_bar'], 1)}), forming {fn(m6['dvol']['forming'], 1)}. "
          f"OKX L/S ratio {fn(m6['okx_ls_ratio'], 2)}; taker buy/sell {fn(m6['okx_taker_buy_sell'], 2)}. Liquidation clusters: {m6['liq_clusters']}.", ""]
    L += ["## Macro & correlation", ""]
    rows = [[x["name"], (fn(x["value"], 2) if isinstance(x["value"], (int, float, np.floating)) else str(x["value"])) + x["unit"],
             fn(x["pct"], 0) if ok(x.get("pct")) else "rule", x.get("asof") or "", fn(x["score"], 1, True)] for x in m7["subs"]]
    L += [md_table(["Signal", "Value", "Pct (5Y)", "As-of", "Score"], rows), ""]
    rows = [[k, fn(v["c60"], 2), fn(v["c120"], 2), fn(v["beta120"], 2)] for k, v in m7["corr"].items()]
    L += [md_table(["BTC vs", "Corr 60D", "Corr 120D", "Beta 120D"], rows)]
    fw = m7.get("fedwatch_lead") or {}
    L += ["", f"Regime: **{m7['regime']}**. Fed target {m7.get('fed_target')} (S); market pricing +25bp at the 09/12 FOMC ≈ {fw.get('value')}% (L, FedWatch via news, {fd(fw.get('asof')) if fw.get('asof') else ''}); "
          f"2Y − EFFR {fn(m7['rate_path_bp'], 0, True)} bp (P) is the scored proxy. Nov NFP {fn((m7.get('nfp') or {}).get('value_k'), 0, True)}k vs {fn((m7.get('nfp') or {}).get('consensus_k'), 0)}k consensus, "
          f"UR {fn((m7.get('nfp') or {}).get('ur_pct'), 1)}% (P). M2 lead-lag corr by lag: " + ", ".join(f"{k} {v}" for k, v in m7["m2_leadlag"].items()) + ".", ""]
    rows = [[c["date"], c["event"], c["tier"]] for c in m7["calendar"][:14]]
    L += ["**Event calendar (inside horizon)**", "", md_table(["Date", "Event", "Tier"], rows), ""]
    L += ["## Level map (confluence, zone width ≤ 0.5×ATR)", ""]
    zs = sorted([z for z in m9["zones"] if z["strength"] >= 2 and -6 <= z["dist_atr"] <= 6], key=lambda z: -z["mid"])
    rows = [[z["side"], f"{fu(z['lo'])}–{fu(z['hi'])}", z["strength"], fn(z["dist_atr"], 1, True), "; ".join(z["members"])[:160]] for z in zs]
    L += [md_table(["Side", "Zone", "Strength", "Dist (ATR)", "Members"], rows), ""]
    w = m9["weekly"]
    ind = m9["ind"]
    L += [f"Daily: EMA9 {fu(ind['ema9'])} · EMA20 {fu(ind['ema20'])} · EMA21 {fu(ind['ema21'])} · EMA50 {fu(ind['ema50'])} · EMA200 {fu(ind['ema200'])} · SMA200 {fu(ind['sma200'])} · "
          f"BB {fu(ind['bb_l'])}–{fu(ind['bb_u'])} · RSI {fn(ind['rsi'], 1)} (signal {fn(ind['rsi_sig'], 1)}) · ATR {fu(ind['atr'])} · vol {fn(ind['vol_x'], 2)}× 20D avg.",
          f"Weekly/monthly: last weekly close {fu(w['weekly_close'])} ({w['last_week_end']}) {w['band_pos']} · 20W {fu(w['w20'])} · 21W EMA {fu(w['w21e'])} · 50W {fu(w['w50'])} · "
          f"200W {fu(w['w200'])} · weekly RSI {fn(w['weekly_rsi'], 1)} · monthly RSI {fn(w['monthly_rsi'], 1)} ({w['monthly_rsi_month']}; forming {fn(w['monthly_rsi_forming'], 1)}) · "
          f"Pi Cycle 111D/2×350D {fn(w['pi_ratio'], 2)} ({'TOP SIGNAL' if w['pi_signal'] else 'no signal'}) · close/2Y MA {fn(w['close_vs_2y'], 2)}× (×5 = {fu(w['ma2y_x5'])}) · "
          f"to ATH {fp(w['dist_ath_pct'], 1)} · to cycle-low AVWAP {fp(w['dist_cyclelow_avwap_pct'], 1)}.",
          "AVWAP (Coinbase volume): " + " · ".join(f"{k} {fu(v)}" for k, v in m9["avwap"].items()) + ".",
          f"Macro Fib ({m9['mfib']['from']} → {m9['mfib']['to']}): " + " · ".join(f"{k} {fu(v)}" for k, v in m9["mfib"]["levels"].items()) + ".",
          (f"Tactical Fib ({m9['tfib']['from']} → {m9['tfib']['to']}): " + " · ".join(f"{k} {fu(v)}" for k, v in m9["tfib"]["levels"].items()) + ".") if m9["tfib"] else "",
          "Swings (≥3×ATR): " + " · ".join(f"{p['type']} {p['date']} {fu(p['price'])}" for p in m9["pivots"][-6:]) + f" · now {m9['last_extreme']['type']} {m9['last_extreme']['date']} {fu(m9['last_extreme']['price'])}.",
          "CME gaps open (CME:BTC1!): " + ("; ".join(f"{g['dir']} {g['date']} {fu(g['lo'])}–{fu(g['hi'])} ({g['side']}, {fp(g['dist_pct'], 1)}){' roll?' if g['roll_suspect'] else ''}" for g in m9["gaps"][:6]) or "none") + ".",
          "RS 20D / 60D: " + " · ".join(f"vs {k} {fp(v['rs20'], 1)} / {fp(v['rs60'], 1)}" for k, v in m9["rs"].items()) + ".", ""]
    fm = m9.get("full_meta")
    if fm:
        L += [f"## Full S/R ladder ({fu(fm['range'][0])}–{fu(fm['range'][1])}, clustered at 0.5×ATR = {fu(fm['width'])}; side and distance vs live {fu(fm['live'], 2)})", ""]
        rows = []
        for z in m9["full_ladder"]:
            key = z["strength"] >= 3
            zone = f"{fu(z['lo'])}–{fu(z['hi'])}" if z["hi"] - z["lo"] >= 1 else fu(z["mid"])
            rows.append([f"**{z['side']}**" if key else z["side"], f"**{zone}**" if key else zone, z["strength"], fp(z["dist_live_pct"], 1),
                         fn(z["dist_atr"], 1, True), _short("; ".join(z["members"]), 230)])
        L += [md_table(["Side", "Zone", "Strength", "Dist % (live)", "Dist (ATR)", "Members"], rows), "",
              f"{fm['n_levels']} levels → {fm['n_zones']} zones. **Bold** = strength ≥ 3 (three or more independent references). Kinds: moving averages, Bollinger, "
              "AVWAPs, Fibonacci, swing pivots (3×ATR) and minor pivots (1.5×ATR, last 120 days), on-chain cost bases, weekly MAs, valuation lenses, Deribit OI walls (≤35D) "
              "and max pain, CME gaps, prior week/month high-low; the 4-year trough is a weight-0 hypothesis. Plans use only the 0.4×–2.2× confluence set.", ""]
    L += ["## Plans", ""]
    rows = []
    for k, p in m9["plans"].items():
        rows.append([k, p["trigger"], fu(p.get("entry")), fu(p.get("stop")), fu(p.get("hard")), fu(p.get("t1")), fu(p.get("t2")),
                     fn(p.get("rr"), 2), f"{fu(p.get('risk_usd'))} / {fp(p.get('risk_pct'), 1, False)}", p["status"]])
    L += [md_table(["Plan", "Trigger", "Entry", "Stop (close)", "Hard stop", "T1", "T2", "R/R", "Risk per BTC", "Status"], rows), ""]
    L += ["## Breakout ladder", ""]
    rows = [[i + 1, f"{fu(r_['zone'][0])}–{fu(r_['zone'][1])}", fu(r_["trigger"]), f"{fn(r_['vol_req'], 0)} BTC", fu(r_["chase"]), fu(r_["stop"]),
             fu(r_["t1"]), fu(r_["t2"]), fn(r_["rr"], 2), "; ".join(r_["members"])[:90]] for i, r_ in enumerate(m9["ladder"])]
    L += [md_table(["Rung", "Zone", "Trigger close ≥", "Vol ≥", "Chase ≤", "Stop (close)", "T1", "T2", "R/R", "Members"], rows), ""]
    L += ["## Tail register (probability × impact = PM judgment on live readings)", ""]
    rows = [[t_["tail"], t_["prob"], t_["impact"], t_["trigger"], t_["warning"], t_["now"]] for t_ in m8["tails"]]
    L += [md_table(["Tail", "Prob", "Impact", "Trigger", "Early warning", "Now"], rows), ""]
    rows = [[r_["item"], r_["status"], _dd(r_.get("date", "")), r_.get("tier", "")] for r_ in m8["regulation"]]
    L += ["**Regulation & policy**", "", md_table(["Item", "Status", "Date", "Tier"], rows), ""]
    qz = m8.get("quantum") or {}
    if qz:
        L += ["## Quantum & AI-cryptanalysis fact check", "", f"**Verdict:** {qz['verdict']}", ""]
        rows = [[_dd(c["date"]), c["item"], c["status"], c["tier"]] for c in qz["claims"]]
        L += [md_table(["Date", "Claim / event", "Status", "Tier"], rows), ""]
        rows = [[e_["source"], e_["date"], e_["physical"], e_["logical"], e_["runtime"], f"{fn(e_['gap_x'], 0)}×", e_["note"], e_["tier"]] for e_ in qz["estimates"]]
        L += [md_table(["Estimate to break secp256k1", "Date", "Physical qubits", "Logical qubits", "Runtime",
                        f"Physical ÷ largest named chip ({fn(qz['hw_max_qubits'], 0)})", "Note", "Tier"], rows), ""]
        L += ["Hardware today: " + "; ".join(f"{h['item']} ({h['tier']})" for h in qz["hardware"]) + ".", ""]
        rows = [[x["what"], x["window"], x["exposure"]] for x in qz["threat"]]
        L += ["**Threat model**", "", md_table(["Target", "Attack window", "Exposure / status"], rows), ""]
        rows = []
        for x in qz["exposed"]:
            pc = fp(x["pct_lo"], 1, False) + (f"–{fp(x['pct_hi'], 1, False)}" if ok(x["pct_hi"]) and x["pct_hi"] != x["pct_lo"] else "")
            if ok(x.get("large_pct")):
                pc += f" (≥100 BTC addresses: {fp(x['large_pct'], 2, False)})"
            usd = fbn(x["usd_lo"]) + (f"–{fbn(x['usd_hi'])}" if ok(x["usd_hi"]) and x["usd_hi"] != x["usd_lo"] else "")
            rows.append([x["item"], _dd(x.get("asof")), pc, usd, x["tier"]])
        L += [md_table(["Exposed-supply estimate", "As-of", "% of supply (code)", "Value at close (code)", "Tier"], rows), ""]
        rows = [[m_["item"], m_["status"], m_["tier"]] for m_ in qz["mitigation"]]
        L += ["**Mitigation status**", "", md_table(["Item", "Status", "Tier"], rows), "",
              f"SHA-256 / mining: {qz['sha256'].get('item')} ({qz['sha256'].get('tier')}).", ""]
    L += ["## Vehicle table", ""]
    rows = [[r_["v"], r_["purity"], r_["cost"], r_["liq"], r_["track"], r_["risk"]] for r_ in m11["rows"]]
    L += [md_table(["Vehicle", "Exposure purity", "Cost", "Liquidity", "Tracking", "Key risk"], rows), ""]
    alts = "; ".join(f"{a['name']} ({a['venue']})" for a in m11.get("alts", []))
    L += [f"Non-US-person note: US-listed ETFs (IBIT, FBTC) and MSTR are US-situs assets — US estate tax can apply above a {fu(m11.get('estate_threshold'))} "
          f"US-situs threshold for non-resident aliens (IRS, P). Non-US-domiciled alternatives seen on IBKR: {alts}. Treaty position and domicile rules to be confirmed with tax counsel. "
          f"{m11['sizing']}.", ""]
    L += ["## Scenarios (365D, code)", ""]
    sm = s["scen_method"]
    rows = [[b_, f"{sc[b_]['prob'] * 100:.0f}%", fu(sc[b_]["target"]), fp(sc[b_]["ret"] * 100, 1), f"{sc[b_]['sample']} (n={sc[b_]['n_days']}d, {sc[b_]['n_episodes']} ep.)",
             "; ".join(sc[b_]["needs"]), sc[b_]["early"]] for b_ in ("BULL", "BASE", "BEAR")]
    L += [md_table(["Scenario", "Prob", "Target", "Return", "Sample", "Needs", "Early confirmation"], rows)]
    L += ["", f"Method: 365D returns de-trended for power-law growth decay (trend growth now {fn(sm['g_now'], 2)}x/yr vs median "
          f"{fn(sm['g_then_med_cond'], 2)}x in the conditional sample and {fn(sm['g_then_med_unc'], 2)}x since 2016). "
          f"MVRV today {fn(sm['mvrv_now'], 3)}; {sm['cond_days']} historical days within ±0.10 across {sm['episodes']} episodes "
          f"(starts {', '.join(sm['episode_starts'][:8])}); weight on conditional {fn(sm['w_cond'], 2)}; conditional shares "
          + "/".join(f"{b_} {sm['p_cond'][b_] * 100:.0f}%" for b_ in ('BULL', 'BASE', 'BEAR'))
          + "; unconditional since 2016 " + "/".join(f"{b_} {sm['p_uncond'][b_] * 100:.0f}%" for b_ in ('BULL', 'BASE', 'BEAR'))
          + f"; composite tilt {fn(sm['tilt_pp'], 1, True)}pp. Conditional median 180D {fp(sm['cond_med_180d'] * 100, 1)}, 540D {fp(sm['cond_med_540d'] * 100, 1)} (raw, not de-trended). "
          f"**E[r] 365D = {fp(s['exp_return'] * 100, 1)}.** Overlapping windows: effective sample ≈ number of episodes.", ""]
    L += ["## Data health", ""]
    rows = [[h["metric"], h["source"], h["tier"], h["asof"], h["status"], h["note"]] for h in ctx["health"]]
    L += [md_table(["Metric", "Source", "Tier", "As-of", "Status", "Note"], rows), ""]
    L += ["## LOG ROW", "", "```", " | ".join(m12["head"]), " | ".join(m12["row"]), "```", ""]
    acc = []
    _urls(ctx["research"], acc)
    seen, src = set(), []
    for lab, u in acc:
        if u not in seen:
            seen.add(u)
            src.append(f"- [{lab}]({u})")
    L += ["## Sources (web / filings used for dated facts)", ""] + src + [""]
    return "\n".join(L)


# =============================================================================================== MAIN
def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[1])
    ap.add_argument("--rules", action="store_true", help="print the scoring rules and exit")
    ap.add_argument("--append", action="store_true", help="append the LOG ROW to btc/scorecard.csv (only after the user's yes)")
    a = ap.parse_args()
    if a.rules:
        print(RULES)
        return
    ctx = Ctx(tv={}, res={}, health=[], series={}, research={})
    rf = sorted(DATA.glob("research_*.json"))
    if rf:
        ctx["research"] = json.loads(rf[-1].read_text())
    import traceback
    for name, fn_ in (("M0", m0), ("M1", m1), ("M2", m2), ("M4", m4), ("M3", m3), ("M5", m5), ("M6", m6), ("M7", m7),
                      ("M8", m8), ("M9", m9), ("M10", m10), ("M11", m11), ("M12", m12)):
        try:
            fn_(ctx)
        except Exception as e:  # noqa: BLE001
            traceback.print_exc()
            ctx["res"][name] = {"error": f"{type(e).__name__}: {e}"}
            health(ctx, f"Engine module {name}", "btc_engine.py", "-", None, "FAIL", str(e)[:100])
            if name in ("M0", "M10"):
                sys.exit(f"{name} failed — cannot produce a verdict")
    stamp = f"{ctx['close_date'] + pd.Timedelta(days=1):%Y%m%d}"
    nf = OUT / f"narrative_{stamp}.json"
    narrative = json.loads(nf.read_text()) if nf.exists() else {}
    md = render(ctx, narrative)
    (OUT / f"brief_{stamp}.md").write_text(md)
    res = clean({"run_utc": NOW.isoformat(), "close_date": fd(ctx["close_date"]), "close": ctx["close"], "results": ctx["res"],
                 "health": ctx["health"], "rules": RULES})
    (OUT / f"results_{stamp}.json").write_text(json.dumps(res, indent=1, default=str))
    if a.append:
        import csv
        sc = ROOT / "scorecard.csv"
        new = not sc.exists()
        with sc.open("a", newline="") as f:
            w = csv.writer(f)
            if new:
                w.writerow(LOG_HEAD)
            w.writerow(ctx["res"]["M12"]["row"])
        print(f"appended LOG ROW → {sc}")
    s = ctx["res"]["M10"]
    print(f"close {fd(ctx['close_date'])} {ctx['close']:,.2f} | composite {s['composite']:+.2f} {s['verdict']} conf {s['confidence']} | TA {s['ta']}")
    print("pillars: " + ", ".join(f"{k} {v:+.2f}" if ok(v) else f"{k} N/A" for k, v in s["pillars"].items()))
    print(f"→ {OUT / f'brief_{stamp}.md'}")


if __name__ == "__main__":
    main()
