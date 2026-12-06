"""BTC-v3: the v3 leveraged-ETF rules, ported from QQQ/TQQQ to Bitcoin.

Every decision reads Bitcoin's daily close (00:00 UTC, 08:00 Malaysia time).
Instruments (modelled as daily index levels):
  lev   - 2x daily-reset Bitcoin fund (BITX / BITU), cost calibrated to the real funds
  one   - 1x Bitcoin (IBIT or spot), 0.25%/yr fee
  inv   - -1x daily-reset Bitcoin fund (BITI) for the hedge
  cash  - 3-month T-bills
The state machine mirrors the v3 guide: trend (2nd close above/below the MA),
volatility switch with hysteresis, "stretched" switch, banking two-thirds of a big
leveraged gain into a vault, RSI(2) bounce trades while out, and a hedge after N
days in cash.  Orders fill at the signal close (lag=0, a 24/7 market's "next open")
or one day later (lag=1, e.g. a US-listed ETF bought at the next US session).
"""
from __future__ import annotations

import json
from dataclasses import dataclass, field, asdict
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parent
DATA = ROOT / "data"

HOLD_COLS = ["cash", "lev", "one", "vault", "inv", "bounce", "acc", "trim"]
HALVINGS = [pd.Timestamp(d) for d in ("2012-11-28", "2016-07-09", "2020-05-11", "2024-04-20", "2028-04-15")]


# --------------------------------------------------------------------------------------
# data + indicators
# --------------------------------------------------------------------------------------
def load_data() -> pd.DataFrame:
    df = pd.read_csv(DATA / "btc_daily.csv", parse_dates=["date"], index_col="date")
    df["rf"] = df["tbill_pct"].shift(1).bfill() / 100.0  # rate known at the start of each day
    fr = pd.DataFrame(json.load(open(DATA / "deribit_btc_perp_funding.json")))
    fr["date"] = pd.to_datetime(fr["timestamp"], unit="ms").dt.normalize()
    df["funding"] = (fr.groupby("date")["interest_1h"].sum() * 365).reindex(df.index)
    return df


def rsi(close: pd.Series, n: int) -> pd.Series:
    d = close.diff()
    up = d.clip(lower=0).ewm(alpha=1 / n, adjust=False).mean()
    dn = (-d.clip(upper=0)).ewm(alpha=1 / n, adjust=False).mean()
    rs = up / dn.replace(0, np.nan)
    out = 100 - 100 / (1 + rs)
    return out.fillna(100.0)


def add_indicators(df: pd.DataFrame, ma_len=200, vol_len=20) -> pd.DataFrame:
    df = df.copy()
    c = df["close"]
    df["sma"] = c.rolling(ma_len).mean()
    df["dist"] = c / df["sma"] - 1
    df["sma200"] = c.rolling(200).mean()          # Mayer multiple / "stretched" / carry model always use the 200-day
    df["dist200"] = c / df["sma200"] - 1
    lr = np.log(c).diff()
    df["vol"] = lr.rolling(vol_len).std() * np.sqrt(365)
    df["rsi2"] = rsi(c, 2)
    df["sma5"] = c.rolling(5).mean()
    df["ret"] = c.pct_change().fillna(0.0)
    # cycle / valuation context (not used by the core rules)
    df["sma200w"] = c.rolling(1400).mean()
    df["sma20w"] = c.rolling(140).mean()
    df["ema21w"] = c.ewm(span=147, adjust=False).mean()
    df["sma50w"] = c.rolling(350).mean()
    df["ath"] = c.cummax()
    df["dd_ath"] = c / df["ath"] - 1
    return df


# --------------------------------------------------------------------------------------
# instrument model
# --------------------------------------------------------------------------------------
# Expected perp funding as a function of distance above the 200-day average, measured on
# Deribit BTC-PERPETUAL 2019-2026 (bin means; see calibrate_costs.py).  Used to make the
# leveraged fund's carry cost depend on how hot the market is.
FUNDING_KNOTS_X = np.array([-0.291, -0.098, 0.108, 0.292, 0.522, 1.057])   # bin-mean distance
FUNDING_KNOTS_Y = np.array([-0.052, 0.015, 0.065, 0.106, 0.143, 0.448])    # bin-mean funding; flat beyond


def expected_funding(dist: pd.Series) -> pd.Series:
    x = dist.fillna(0.0).clip(FUNDING_KNOTS_X[0], FUNDING_KNOTS_X[-1]).values
    return pd.Series(np.interp(x, FUNDING_KNOTS_X, FUNDING_KNOTS_Y), index=dist.index)


def _calibration() -> dict:
    """Fund costs fitted by calibrate_costs.py on the funds' total returns (distributions added back)."""
    try:
        cal = json.load(open(DATA / "cost_calibration.json"))["calibrated"]
        return dict(c0=cal["c0"], flat=cal["flat"], inv_drag=cal["inv_drag"])
    except (OSError, KeyError, ValueError):
        return dict(c0=0.0492, flat=0.26, inv_drag=0.047)   # price-only fit, before distributions were added


_CAL = _calibration()


@dataclass
class CostModel:
    kind: str = "state"      # 'state' | 'flat' | 'margin' | 'zero'
    lev: float = 2.0
    fee_lev: float = 0.0140  # average of BITX 1.85% and BITU 0.95%
    c0: float = _CAL["c0"]   # excess carry on top of funding (fitted to BITX+BITU total returns, calibrate_costs.py)
    flat: float = _CAL["flat"]    # flat annual drag for kind='flat' (average of BITX and BITU over their lives)
    margin_spread: float = 0.015  # broker margin rate = T-bill + spread (kind='margin')
    fee_1x: float = 0.0025
    inv_drag: float = _CAL["inv_drag"]  # BITI vs frictionless -1x, calendar-day basis (calibrate_costs.py)
    stress: float = 1.0      # multiply the leveraged drag (stress test)

    def lev_drag(self, df: pd.DataFrame) -> pd.Series:
        rf = df["rf"]
        if self.kind == "zero":
            d = pd.Series(0.0, index=df.index)
        elif self.kind == "flat":
            d = pd.Series(self.flat, index=df.index)
        elif self.kind == "margin":
            d = (self.lev - 1) * (rf + self.margin_spread) + self.lev * self.fee_1x
        else:  # state-dependent carry: fee + T-bill + (lev) x excess carry
            c = self.c0 + expected_funding(df["dist200"].shift(1))
            d = self.fee_lev + (self.lev - 1) * rf + self.lev * c
        return d * self.stress


def instrument_indices(df: pd.DataFrame, cm: CostModel) -> pd.DataFrame:
    r = df["ret"].values
    rf = df["rf"].values
    drag = cm.lev_drag(df).values
    L = cm.lev
    lev_r = np.maximum(L * r - drag / 365.0, -0.999)
    one_r = r - cm.fee_1x / 365.0
    inv_r = np.maximum(-r - cm.inv_drag / 365.0, -0.999)
    cash_r = rf / 365.0
    out = pd.DataFrame({"lev": lev_r, "one": one_r, "inv": inv_r, "cash": cash_r}, index=df.index)
    return out


# --------------------------------------------------------------------------------------
# strategy parameters
# --------------------------------------------------------------------------------------
@dataclass
class Params:
    ma_len: int = 200
    confirm: int = 2
    vol_len: int = 20
    vol_hi: float = 0.60       # step down from 2x above this (BTC 20-day vol, annualised)
    vol_lo: float = 0.55       # step back up below this
    stretch_hi: float = 1.00   # step down when this far above the MA (+100%)
    stretch_lo: float = 0.80   # back up when back to this
    use_lev: bool = True       # False -> 1x only (no leverage tier)
    bank_gain: float = 0.75
    bank_frac: float = 2 / 3
    use_bank: bool = True
    vault: str = "one"         # 'one' (1x BTC) or 'cash'
    use_bounce: bool = True
    bounce_rsi: float = 5.0
    bounce_exit_rsi: float = 70.0
    bounce_max_days: int = 10
    use_hedge: bool = True
    hedge_after: int = 40
    hedge_frac: float = 0.5
    trade_cost: float = 0.001
    lag: int = 0
    # ---- four-year-cycle overlay (all off by default = the literal v3 port) ----------------
    # risk-off window = Q4 of the post-halving year through the end of the midterm year
    cycle_entry_block: bool = False   # no new trend entries inside the risk-off window
    cycle_lev_block: bool = False     # no 2x inside the risk-off window
    cycle_exit_ma: int = 0            # inside the window also exit at the 2nd close below this MA (0 = off)
    pre_q3_lev_block: bool = False    # no 2x in Q3 of the pre-halving year
    lev_years: tuple = (0, 1, 2, 3)   # cycle years in which 2x is allowed (0 halving, 1 post, 2 midterm, 3 pre)
    ro_start_month: int = 10          # risk-off window starts in this month of the post-halving year
    ro_end_month: int = 12            # ...and ends after this month of the midterm year
    accum_days: int = 365             # 'mature' bear: at least this many days since the all-time high
    trim_metric: str = ""             # scale-out while in: '' (off), 'mayer' (price/MA) or 'risk' (risk proxy)
    trim_levels: tuple = ()           # each level reached sells trim_frac of the position into cash, once per trade
    trim_frac: float = 1 / 3
    trim_post_only: bool = True       # only in the post-halving year
    cycle_shift: int = 0              # placebo test: shift the cycle calendar by this many days
    trend_mode: str = "daily"         # 'daily' = closes vs the ma_len-day average; 'bmsb' = weekly closes vs
                                      # Cowen's bull market support band (20-week SMA and 21-week EMA)
    accum: str = ""                   # accumulation trigger while out: '', 'mvrv', '200w', 'mature', 'midterm_h2', 'any'
    accum_weeks: int = 26             # spread the cash over this many weekly buys
    name: str = "BTC-v3"

    def label(self):
        return self.name


def risk_proxy(close: pd.Series, ma=374, power=0.395, warmup=730) -> pd.Series:
    """Public stand-in for a 'risk metric' (NOT Cowen's proprietary one): log distance from a
    374-day average x time^0.395, mapped to 0..1 with an expanding (past-only) min/max."""
    t = np.arange(1, len(close) + 1, dtype=float)
    raw = pd.Series((np.log(close) - np.log(close.rolling(ma).mean())).values * t ** power, index=close.index)
    lo = raw.expanding(min_periods=warmup).min()
    hi = raw.expanding(min_periods=warmup).max()
    return ((raw - lo) / (hi - lo)).clip(0, 1)


def cycle_masks(d: pd.DataFrame, p: "Params") -> dict:
    """Daily boolean masks for the four-year-cycle overlay (calendar years line up with halvings)."""
    idx = d.index - pd.Timedelta(days=p.cycle_shift)
    yt = (idx.year - 2012) % 4              # 0 halving, 1 post-halving, 2 midterm, 3 pre-halving
    q = idx.quarter
    m = idx.month
    riskoff = ((yt == 1) & (m >= p.ro_start_month)) | ((yt == 2) & (m <= p.ro_end_month))
    preq3 = (yt == 3) & (q == 3)
    c = d["close"]
    ath = c.cummax()
    is_ath = c >= ath
    last_ath = pd.Series(np.where(is_ath, np.arange(len(c)), np.nan), index=d.index).ffill().values
    days_since_ath = np.arange(len(c)) - last_ath
    below200 = (c < d["sma"]).values
    z = {
        "mvrv": (d["mvrv"] < 1.0).values,
        "200w": (c < d["sma200w"]).values,
        "mature": (days_since_ath >= p.accum_days) & below200,
        "midterm_h2": (yt == 2) & (idx.month >= 7) & below200,
    }
    z["any"] = z["mvrv"] | z["200w"] | z["mature"] | z["midterm_h2"]
    acc = z.get(p.accum, np.zeros(len(c), dtype=bool)) if p.accum else np.zeros(len(c), dtype=bool)
    fast = c.rolling(p.cycle_exit_ma).mean().values if p.cycle_exit_ma else np.full(len(c), np.nan)
    levyr = np.isin(np.asarray(yt), list(p.lev_years))
    if p.trim_metric == "mayer":
        tm = (c / d["sma200"]).values
    elif p.trim_metric == "risk":
        tm = risk_proxy(c).values
    else:
        tm = np.full(len(c), np.nan)
    trim_ok = (np.asarray(yt) == 1) if p.trim_post_only else np.ones(len(c), dtype=bool)
    return dict(riskoff=np.asarray(riskoff), preq3=np.asarray(preq3), accum=np.asarray(acc), fast=fast, levyr=levyr,
                trim_metric=tm, trim_ok=trim_ok)


# --------------------------------------------------------------------------------------
# engine
# --------------------------------------------------------------------------------------
@dataclass
class Result:
    equity: pd.Series
    holdings: pd.DataFrame
    actions: list
    trades: list
    params: Params
    state: pd.Series = field(default=None)


def _first_entry(df: pd.DataFrame, start: str, confirm: int) -> pd.Timestamp:
    s = df.loc[start:]
    above = (s["close"] > s["sma"]).astype(int)
    run = above.groupby((above != above.shift()).cumsum()).cumsum() * above
    # first day with `confirm` consecutive closes above, preceded by a day below or at start
    hit = run[run == confirm]
    return hit.index[0]


def run(df: pd.DataFrame, p: Params, cm: CostModel, start: str, end: str | None = None,
        initial: float = 100_000.0, start_mode: str = "first_entry") -> Result:
    """Run the BTC-v3 state machine.

    start_mode='first_entry': begin in cash and take the first 2-close re-entry on/after `start`
    (like the guide, which starts each drill at a re-entry).  'now': begin on `start` and act on
    the state of the market that day.
    """
    d = add_indicators(df, p.ma_len, p.vol_len)
    ins = instrument_indices(d, cm)
    if start_mode == "first_entry":
        t0 = _first_entry(d, start, p.confirm) - pd.Timedelta(days=1)
    else:
        t0 = pd.Timestamp(start) - pd.Timedelta(days=1)
    d = d.loc[t0:end]
    ins = ins.loc[t0:end]
    dates = d.index
    n = len(dates)
    close = d["close"].values
    sma = d["sma"].values
    dist = d["dist200"].values      # "stretched" is measured against the 200-day, whatever the trend line
    vol = d["vol"].values
    rsi2 = d["rsi2"].values
    sma5 = d["sma5"].values
    R = {k: ins[k].values for k in ("lev", "one", "inv", "cash")}
    M = cycle_masks(d, p)
    fast = M["fast"]
    if p.trend_mode == "bmsb":
        wk = d["close"].resample("W-SUN").last()
        s20 = wk.rolling(20).mean(); e21 = wk.ewm(span=21, adjust=False).mean()
        wk_above = ((wk > s20) & (wk > e21)).reindex(d.index)
        wk_below = ((wk < s20) & (wk < e21)).reindex(d.index)
        is_wk_close = wk_above.notna().values & (d.index.dayofweek == 6)
        wk_above = wk_above.fillna(False).values.astype(bool); wk_below = wk_below.fillna(False).values.astype(bool)
        band_ready = s20.reindex(d.index).ffill().notna().values
    # cumulative index of the leveraged fund (for the banking trigger)
    lev_idx = np.cumprod(1 + R["lev"])

    H = {"cash": initial, "lev": 0.0, "one": 0.0, "vault": 0.0, "inv": 0.0, "bounce": 0.0, "acc": 0.0, "trim": 0.0}
    trims_done = 0
    cnt_below_fast = 0
    acc_tranche = None   # fixed weekly amount for the current out-period
    acc_last = -10**9
    vault_r = R["one"] if p.vault == "one" else R["cash"]

    pos = "OUT"          # OUT | BOUNCE | IN
    in_lev = False
    vol_ok = True
    stretch_ok = True
    cnt_above = 0
    cnt_below = 0
    days_out = 10**9     # start with no hedge clock
    hedge_on = False
    bounce_day = 0
    lev_basis = None
    pending = []         # (exec_index, action, info)
    actions = []
    trades = []
    cur_trade = None
    eq = np.zeros(n)
    hold_rec = np.zeros((n, len(HOLD_COLS)))
    state_rec = []

    def value():
        return sum(H.values())

    def execute(act, i, info):
        nonlocal H
        c = p.trade_cost
        v_before = value()
        if act == "ENTER_LEV" or act == "ENTER_ONE":
            tgt = "lev" if act == "ENTER_LEV" else "one"
            moved = H["cash"] + H["inv"] + H["bounce"]
            fee = c * (H["inv"] + H["bounce"]) + c * moved  # sell hedge/bounce, buy target
            H[tgt] += moved - fee
            H["cash"] = H["inv"] = H["bounce"] = 0.0
            # accumulated 1x BTC joins the trend position (switching it to 2x costs a round trip)
            H[tgt] += H["acc"] * (1 - 2 * c) if tgt == "lev" else H["acc"]
            H["acc"] = 0.0
        elif act == "ACCUM_BUY":
            amt = min(info.get("amount", 0.0), H["cash"])
            H["cash"] -= amt
            H["acc"] += amt * (1 - c)
        elif act == "EXIT":
            moved = H["lev"] + H["one"] + H["vault"]
            fee = c * moved
            H["cash"] += moved - fee + H["trim"]
            H["lev"] = H["one"] = H["vault"] = H["trim"] = 0.0
        elif act == "TRIM":
            for k in ("lev", "one", "vault"):
                amt = H[k] * p.trim_frac
                H[k] -= amt
                H["trim"] += amt * (1 - c)
        elif act == "DOWN":
            amt = H["lev"]
            H["one"] += amt * (1 - 2 * c)
            H["lev"] = 0.0
        elif act == "UP":
            amt = H["one"]
            H["lev"] += amt * (1 - 2 * c)
            H["one"] = 0.0
        elif act == "BANK":
            amt = H["lev"] * p.bank_frac
            H["lev"] -= amt
            H["vault"] += amt * (1 - (2 * c if p.vault == "one" else c))
        elif act == "BOUNCE_BUY":
            moved = H["cash"] + H["inv"]
            fee = c * H["inv"] + c * moved
            H["bounce"] += moved - fee
            H["cash"] = H["inv"] = 0.0
        elif act == "BOUNCE_SELL":
            amt = H["bounce"]
            H["cash"] += amt * (1 - c)
            H["bounce"] = 0.0
            if info.get("hedge"):
                h = H["cash"] * p.hedge_frac
                H["cash"] -= h
                H["inv"] += h * (1 - c)
        elif act == "HEDGE_ON":
            h = H["cash"] * p.hedge_frac
            H["cash"] -= h
            H["inv"] += h * (1 - c)
        return v_before, value()

    for i in range(n):
        # 1) returns for day i (close i-1 -> close i)
        if i > 0:
            H["lev"] *= 1 + R["lev"][i]
            H["one"] *= 1 + R["one"][i]
            H["bounce"] *= 1 + R["one"][i]
            H["acc"] *= 1 + R["one"][i]
            H["trim"] *= 1 + R["cash"][i]
            H["vault"] *= 1 + vault_r[i]
            H["inv"] *= 1 + R["inv"][i]
            H["cash"] *= 1 + R["cash"][i]
        # 2) execute orders that were due today
        if pending:
            due = [x for x in pending if x[0] == i]
            pending = [x for x in pending if x[0] != i]
            for _, act, info in due:
                execute(act, i, info)
                info["filled"] = dates[i]
                info["value_after"] = value()
        # 3) decisions at today's close
        if np.isnan(sma[i]) or np.isnan(vol[i]):
            eq[i] = value(); hold_rec[i] = [H[k] for k in HOLD_COLS]
            state_rec.append(pos); continue
        if p.trend_mode == "bmsb":
            if not band_ready[i]:
                eq[i] = value(); hold_rec[i] = [H[k] for k in HOLD_COLS]
                state_rec.append(pos); continue
            if is_wk_close[i]:
                cnt_above = cnt_above + 1 if wk_above[i] else 0
                cnt_below = cnt_below + 1 if wk_below[i] else 0
        else:
            above = close[i] > sma[i]
            below = close[i] < sma[i]
            cnt_above = cnt_above + 1 if above else 0
            cnt_below = cnt_below + 1 if below else 0
        cnt_below_fast = cnt_below_fast + 1 if (not np.isnan(fast[i]) and close[i] < fast[i]) else 0
        riskoff = M["riskoff"][i]
        lev_allowed = M["levyr"][i] and not ((p.cycle_lev_block and riskoff) or (p.pre_q3_lev_block and M["preq3"][i]))
        todo = []
        readings = dict(dist=dist[i], vol=vol[i], rsi2=rsi2[i], close=close[i], sma=sma[i])

        if pos == "IN":
            fast_exit = p.cycle_exit_ma and riskoff and cnt_below_fast >= p.confirm
            if cnt_below >= p.confirm or fast_exit:
                why = "2nd close below the %d-day" % p.ma_len if cnt_below >= p.confirm else \
                      "risk-off window: 2nd close below the %d-day" % p.cycle_exit_ma
                todo.append(("EXIT", why))
                pos = "OUT"; in_lev = False; days_out = 0; hedge_on = False
                if p.use_bounce and rsi2[i] < p.bounce_rsi:
                    todo.append(("BOUNCE_BUY", "2-day RSI %.1f < %g" % (rsi2[i], p.bounce_rsi)))
                    pos = "BOUNCE"; bounce_day = 0
            elif p.trim_metric and trims_done < len(p.trim_levels) and M["trim_ok"][i] and \
                    M["trim_metric"][i] >= p.trim_levels[trims_done]:
                todo.append(("TRIM", "%s %.2f >= %.2f: sell %.0f%% into cash" % (
                    p.trim_metric, M["trim_metric"][i], p.trim_levels[trims_done], p.trim_frac * 100)))
                trims_done += 1
            elif p.use_lev:
                vreason = None
                if vol[i] > p.vol_hi:
                    vol_ok = False
                elif vol[i] < p.vol_lo:
                    vol_ok = True
                if dist[i] >= p.stretch_hi:
                    stretch_ok = False
                elif dist[i] <= p.stretch_lo:
                    stretch_ok = True
                want = vol_ok and stretch_ok and lev_allowed
                if in_lev and p.use_bank and lev_basis is not None and lev_idx[i] / lev_basis - 1 >= p.bank_gain:
                    todo.append(("BANK", "2x position up %.0f%%" % ((lev_idx[i] / lev_basis - 1) * 100)))
                    lev_basis = lev_idx[i]
                if in_lev and not want:
                    if not vol_ok:
                        vv, nd = vol[i] * 100, 0   # add decimals until it no longer prints "60% > 60%"
                        while nd < 3 and round(vv, nd) <= p.vol_hi * 100:
                            nd += 1
                        why = "volatility %.*f%% > %.0f%%" % (nd, vv, p.vol_hi * 100)
                    elif not stretch_ok:
                        why = "stretched: %.0f%% above the 200-day" % (dist[i] * 100)
                    elif p.cycle_lev_block and riskoff:
                        why = "risk-off window: no 2x"
                    elif p.pre_q3_lev_block and M["preq3"][i]:
                        why = "Jul-Sep of the pre-halving year: no 2x"
                    else:
                        why = "not a 2x year in the cycle"
                    todo.append(("DOWN", why)); in_lev = False
                elif (not in_lev) and want:
                    todo.append(("UP", "calm (vol %.0f%%) and not stretched (%.0f%% above)" % (vol[i] * 100, dist[i] * 100)))
                    in_lev = True; lev_basis = lev_idx[i]
        else:
            days_out += 1
            if cnt_above >= p.confirm and not (p.cycle_entry_block and riskoff):
                vol_ok = vol[i] <= p.vol_hi
                stretch_ok = dist[i] < p.stretch_hi
                go_lev = p.use_lev and vol_ok and stretch_ok and lev_allowed
                why = "2nd close above the %d-day; vol %.0f%%" % (p.ma_len, vol[i] * 100)
                todo.append(("ENTER_LEV" if go_lev else "ENTER_ONE", why))
                pos = "IN"; in_lev = go_lev; hedge_on = False
                lev_basis = lev_idx[i] if go_lev else None
                acc_tranche = None
                trims_done = 0
            elif pos == "BOUNCE":
                bounce_day += 1
                ex = None
                if close[i] > sma5[i]:
                    ex = "first close above the 5-day average"
                elif rsi2[i] > p.bounce_exit_rsi:
                    ex = "2-day RSI %.0f > %g" % (rsi2[i], p.bounce_exit_rsi)
                elif bounce_day >= p.bounce_max_days:
                    ex = "day %d limit" % p.bounce_max_days
                if ex:
                    hed = p.use_hedge and days_out >= p.hedge_after
                    todo.append(("BOUNCE_SELL", ex, {"hedge": hed}))
                    pos = "OUT"; hedge_on = hed
            elif pos == "OUT" and p.accum and M["accum"][i] and H["cash"] > 1.0 and i - acc_last >= 7:
                if acc_tranche is None:
                    acc_tranche = value() / p.accum_weeks
                todo.append(("ACCUM_BUY", "accumulation zone (%s): weekly buy" % p.accum, {"amount": acc_tranche}))
                acc_last = i
            elif pos == "OUT":
                if p.use_bounce and rsi2[i] < p.bounce_rsi:
                    todo.append(("BOUNCE_BUY", "2-day RSI %.1f < %g" % (rsi2[i], p.bounce_rsi)))
                    pos = "BOUNCE"; bounce_day = 0; hedge_on = False
                elif p.use_hedge and (not hedge_on) and days_out >= p.hedge_after:
                    todo.append(("HEDGE_ON", "%d days in cash" % days_out))
                    hedge_on = True

        for t in todo:
            act, why = t[0], t[1]
            info = dict(t[2]) if len(t) > 2 else {}
            rec = dict(date=dates[i], action=act, reason=why, value_before=value(), **readings)
            info.update(rec)
            if p.lag == 0:
                execute(act, i, info)
                info["filled"] = dates[i]
                info["value_after"] = value()
            else:
                if i + p.lag < n:
                    pending.append((i + p.lag, act, info))
            actions.append(info)

        # trade bookkeeping (entry -> exit of the trend position)
        for t in todo:
            if t[0] in ("ENTER_LEV", "ENTER_ONE"):
                cur_trade = dict(entry=dates[i], entry_value=None, kind=t[0], entry_close=close[i])
            elif t[0] == "EXIT" and cur_trade is not None:
                cur_trade["exit"] = dates[i]; cur_trade["exit_close"] = close[i]
                trades.append(cur_trade); cur_trade = None

        eq[i] = value()
        hold_rec[i] = [H[k] for k in HOLD_COLS]
        lab = pos + ("_LEV" if (pos == "IN" and in_lev) else ("_1X" if pos == "IN" else ""))
        if pos == "OUT" and H["acc"] > 0:
            lab = "ACC"
        state_rec.append(lab)

    equity = pd.Series(eq, index=dates, name=p.name)
    holdings = pd.DataFrame(hold_rec, index=dates, columns=HOLD_COLS)
    # trade values from equity at the signal closes
    for tr in trades + ([cur_trade] if cur_trade else []):
        tr["entry_value"] = equity.loc[tr["entry"]]
        if "exit" in tr:
            tr["exit_value"] = equity.loc[tr["exit"]]
            tr["ret"] = tr["exit_value"] / tr["entry_value"] - 1
    if cur_trade:
        cur_trade["open"] = True
        trades.append(cur_trade)
    return Result(equity=equity, holdings=holdings, actions=actions, trades=trades, params=p,
                  state=pd.Series(state_rec, index=dates))


def run_two_close(df: pd.DataFrame, lev: float, cm: CostModel, start: str, end=None, initial=100_000.0,
                  ma_len=200, confirm=2, lag=0, start_mode="first_entry", name=None) -> Result:
    """Benchmark: buy the fund at the 2nd close above the MA, sell everything at the 2nd close below."""
    p = Params(ma_len=ma_len, confirm=confirm, use_lev=(lev > 1), vol_hi=9e9, vol_lo=9e9, stretch_hi=9e9,
               stretch_lo=9e9, use_bank=False, use_bounce=False, use_hedge=False, lag=lag,
               name=name or f"{lev:g}x 2-close")
    cm2 = CostModel(**{**asdict(cm), "lev": max(lev, 2.0)})
    return run(df, p, cm2, start, end, initial, start_mode)


def buy_hold(df: pd.DataFrame, start, end=None, initial=100_000.0, fee=0.0025) -> pd.Series:
    s = df.loc[start:end, "close"]
    r = s.pct_change().fillna(0) - fee / 365
    r.iloc[0] = 0
    return initial * (1 + r).cumprod()
