#!/usr/bin/env python3
"""
Replicate the options P&L behind r/wallstreetbets post 1y5anxn
"I MADE GENERATIONAL MONEY. $1 million in 2 weeks." (u/Outrageous-Voice1459, 25 Nov 2026).

Standard library only (Python 3.9+).

    python3 pnl_replicate.py                 # print the full replication as Markdown
    python3 pnl_replicate.py --out results.md

Inputs (edit these to plug in exact fills if you have the screenshots):
    data/ledger.csv                      every reported cash flow / balance checkpoint, tagged reported / derived / inferred
    data/nvda_daily_ibkr.csv             NVDA daily OHLCV (IBKR)
    data/nvda_30m_key_sessions_ibkr.csv  NVDA 30-minute bars around each trade (IBKR, US/Eastern bar start times)

Conventions:
    * 1 US equity option contract = 100 shares, so  $ amount = contracts x premium per share x 100
    * Black-Scholes with continuous compounding, no dividends (NVDA pays $0.01/qtr), r = 4% (assumption; immaterial over days)
    * Time to expiry = calendar time to the 16:00 ET close of expiry day (13:00 ET on early-close days), / 365 days
"""
from __future__ import annotations

import argparse
import csv
import math
from collections import OrderedDict
from datetime import datetime
from pathlib import Path

HERE = Path(__file__).resolve().parent
DATA = HERE / "data"
MULT = 100      # shares per contract
RATE = 0.04     # risk-free rate assumption
YEAR_SECONDS = 365.0 * 24 * 3600


# --------------------------------------------------------------------------------------------------
# formatting helpers
# --------------------------------------------------------------------------------------------------
def usd(x: float | None, signed: bool = False, cents: bool = False) -> str:
    if x is None:
        return "n/a"
    body = f"{abs(x):,.2f}" if cents else f"{abs(x):,.0f}"
    sign = "-" if x < 0 else ("+" if signed and x > 0 else "")
    return f"{sign}${body}"


def pct(x: float | None, signed: bool = True, dp: int = 1) -> str:
    if x is None:
        return "n/a"
    return f"{x * 100:+,.{dp}f}%" if signed else f"{x * 100:,.{dp}f}%"


def md_table(headers: list[str], rows: list[list[object]]) -> str:
    out = ["| " + " | ".join(headers) + " |", "|" + "|".join("---" for _ in headers) + "|"]
    for r in rows:
        out.append("| " + " | ".join(str(c) for c in r) + " |")
    return "\n".join(out)


# --------------------------------------------------------------------------------------------------
# Black-Scholes toolkit
# --------------------------------------------------------------------------------------------------
def norm_cdf(x: float) -> float:
    return 0.5 * math.erfc(-x / math.sqrt(2.0))


def year_frac(start: datetime, end: datetime) -> float:
    return max((end - start).total_seconds(), 0.0) / YEAR_SECONDS


def _d1_d2(S, K, T, sigma, r=RATE):
    vs = sigma * math.sqrt(T)
    d1 = (math.log(S / K) + (r + 0.5 * sigma * sigma) * T) / vs
    return d1, d1 - vs


def bs_price(S, K, T, sigma, right, r=RATE) -> float:
    """Black-Scholes value per share. right = 'C' or 'P'."""
    if T <= 0 or sigma <= 0:
        return max(S - K, 0.0) if right == "C" else max(K - S, 0.0)
    d1, d2 = _d1_d2(S, K, T, sigma, r)
    if right == "C":
        return S * norm_cdf(d1) - K * math.exp(-r * T) * norm_cdf(d2)
    return K * math.exp(-r * T) * norm_cdf(-d2) - S * norm_cdf(-d1)


def bs_delta(S, K, T, sigma, right, r=RATE) -> float:
    d1, _ = _d1_d2(S, K, T, sigma, r)
    return norm_cdf(d1) if right == "C" else norm_cdf(d1) - 1.0


def prob_itm(S, K, T, sigma, right, r=RATE) -> float:
    """Risk-neutral probability of finishing in the money, N(d2) / N(-d2)."""
    _, d2 = _d1_d2(S, K, T, sigma, r)
    return norm_cdf(d2) if right == "C" else norm_cdf(-d2)


def implied_vol(price, S, K, T, right, r=RATE, lo=1e-4, hi=20.0) -> float | None:
    """Bisection. Returns None if the price is below the zero-volatility value (i.e. impossible)."""
    if T <= 0:
        return None
    if price < bs_price(S, K, T, lo, right, r) - 1e-9 or price > bs_price(S, K, T, hi, right, r):
        return None
    for _ in range(200):
        mid = 0.5 * (lo + hi)
        if bs_price(S, K, T, mid, right, r) < price:
            lo = mid
        else:
            hi = mid
    return 0.5 * (lo + hi)


def spot_for_price(price, K, T, sigma, right, lo=1.0, hi=1000.0) -> float:
    """Underlying level at which the option is worth `price` (bisection on S)."""
    for _ in range(200):
        mid = 0.5 * (lo + hi)
        v = bs_price(mid, K, T, sigma, right)
        too_high = v > price if right == "C" else v < price
        if too_high:
            hi = mid
        else:
            lo = mid
    return 0.5 * (lo + hi)


# --------------------------------------------------------------------------------------------------
# data loading
# --------------------------------------------------------------------------------------------------
def _num(s: str, cast=float):
    s = (s or "").strip()
    return cast(s) if s else None


def load_ledger() -> list[dict]:
    rows = []
    with open(DATA / "ledger.csv", newline="") as f:
        for r in csv.DictReader(f):
            r["seq"] = int(r["seq"])
            r["amount"] = float(r["amount_usd"])
            r["contracts"] = _num(r["contracts"], int)
            r["strike"] = _num(r["strike"])
            r["nvda_ref"] = _num(r["nvda_ref"])
            rows.append(r)
    return sorted(rows, key=lambda r: r["seq"])


def load_daily() -> list[dict]:
    with open(DATA / "nvda_daily_ibkr.csv", newline="") as f:
        return [{k: (v if k == "date" else float(v)) for k, v in r.items()} for r in csv.DictReader(f)]


# --------------------------------------------------------------------------------------------------
# 1. per-leg P&L
# --------------------------------------------------------------------------------------------------
LEG_NAMES = OrderedDict(
    A="Opening NVDA puts ($500 stake)",
    B="Unitemised trading, Nov 12-20",
    C="145 NVDA 25-Nov calls",
    D="Unitemised / unexplained, Nov 23-24",
    E="5,000 NVDA $135 puts",
)


def per_leg(ledger: list[dict]) -> tuple[str, dict]:
    legs: dict[str, dict] = OrderedDict()
    for r in ledger:
        if r["event"] not in ("BUY", "SELL", "MARK"):
            continue
        g = legs.setdefault(r["leg"], {"cost": 0.0, "proceeds": 0.0, "contracts": r["contracts"],
                                       "right": r["right"], "strike": r["strike"], "marks": []})
        if r["event"] == "BUY":
            g["cost"] += r["amount"]
        elif r["event"] == "SELL":
            g["proceeds"] += r["amount"]
        else:
            g["marks"].append((r["date"], r["amount"]))

    rows = []
    for leg, g in legs.items():
        n = g["contracts"]
        entry_ps = g["cost"] / (n * MULT) if n else None
        exit_ps = g["proceeds"] / (n * MULT) if n else None
        pnl = g["proceeds"] - g["cost"]
        g.update(entry_ps=entry_ps, exit_ps=exit_ps, pnl=pnl, ret=pnl / g["cost"], multiple=g["proceeds"] / g["cost"])
        strike = f"${g['strike']:g}" if g["strike"] else "?"
        rows.append([
            leg, LEG_NAMES[leg], f"{g['right']} {strike}", f"{n:,}" if n else "?",
            usd(g["cost"]), usd(entry_ps, cents=True) if entry_ps else "n/a",
            usd(g["proceeds"]), usd(exit_ps, cents=True) if exit_ps else "n/a",
            usd(pnl, signed=True), pct(pnl / g["cost"]), f"{g['proceeds'] / g['cost']:.2f}x",
        ])
    md = md_table(["Leg", "Trade", "Type/strike", "Contracts", "Cost", "Premium paid /sh", "Proceeds",
                   "Premium received /sh", "Realised P&L", "Return", "Multiple"], rows)

    # penny-tick reconciliation for the call leg (options trade in $0.01 increments)
    c = legs["C"]
    n = c["contracts"] * MULT
    e_tick, x_tick = round(c["entry_ps"], 2), round(c["exit_ps"], 2)
    cost_t, proc_t = e_tick * n, x_tick * n
    md += "\n\nCall leg rounded to the $0.01 option tick (shows the headline figures are rounded):\n\n"
    md += md_table(["", "Premium/sh", "x contracts x 100", "= $ total"], [
        ["Entry", usd(e_tick, cents=True), f"x {c['contracts']} x 100", usd(cost_t)],
        ["Exit", usd(x_tick, cents=True), f"x {c['contracts']} x 100", usd(proc_t)],
        ["P&L", "", "", f"{usd(proc_t - cost_t, signed=True)} ({pct((proc_t - cost_t) / cost_t, dp=2)})"],
    ])
    return md, legs


# --------------------------------------------------------------------------------------------------
# 2. account roll-forward and attribution
# --------------------------------------------------------------------------------------------------
def rollforward(ledger: list[dict]) -> tuple[str, list[dict], dict]:
    cash = 0.0
    open_pos: dict[str, dict] = {}
    attrib: dict[str, float] = OrderedDict((k, 0.0) for k in LEG_NAMES)
    steps = []
    for r in ledger:
        ev, amt, leg = r["event"], r["amount"], r["leg"]
        before = cash + sum(p["mark"] for p in open_pos.values())
        if ev == "START":
            cash, before = amt, amt
        elif ev == "BUY":
            cash -= amt
            open_pos[leg] = {"cost": amt, "mark": amt}
        elif ev == "MARK":
            open_pos[leg]["mark"] = amt
        elif ev == "SELL":
            p = open_pos.pop(leg)
            cash += amt
            attrib[leg] += amt - p["cost"]
        elif ev == "CHECKPOINT":
            gap = amt - before          # whatever the itemised trades do not explain
            cash += gap
            attrib[leg] += gap
        positions = sum(p["mark"] for p in open_pos.values())
        equity = cash + positions
        steps.append({**r, "cash": cash, "positions": positions, "equity": equity, "change": equity - before})

    rows = [[s["seq"], s["date"], s["time_et"] or "", s["event"], s["leg"], usd(s["amount"]), usd(s["cash"]),
             usd(s["positions"]), usd(s["equity"]), usd(s["change"], signed=True) if s["event"] != "START" else "",
             f"{s['equity'] / steps[0]['equity']:,.0f}x"] for s in steps]
    md = md_table(["#", "Date", "Time ET", "Event", "Leg", "Amount", "Cash", "Open options (mark)", "Equity",
                   "Change", "vs $500"], rows)
    return md, steps, attrib


def attribution_md(attrib: dict, start: float, end: float) -> str:
    total = end - start
    rows = [[k, LEG_NAMES[k], usd(v, signed=True), pct(v / total, signed=False)] for k, v in attrib.items()]
    rows.append(["", "**Total**", f"**{usd(total, signed=True)}**", "100.0%"])
    return md_table(["Leg", "Source of P&L", "P&L", "Share of total"], rows)


def compounding_md(steps: list[dict]) -> str:
    marks = [s for s in steps if s["event"] in ("START", "SELL", "CHECKPOINT")]
    rows, prod = [], 1.0
    for a, b in zip(marks, marks[1:]):
        m = b["equity"] / a["equity"]
        prod *= m
        rows.append([f"{a['date']} -> {b['date']}", b["leg"], usd(a["equity"]), usd(b["equity"]), f"{m:.4f}x",
                     f"{prod:,.1f}x"])
    return md_table(["Window", "Leg", "Equity before", "Equity after", "Stage multiple", "Cumulative"], rows)


# --------------------------------------------------------------------------------------------------
# 3. market context
# --------------------------------------------------------------------------------------------------
def market_md(daily: list[dict]) -> str:
    by = {d["date"]: d for d in daily}
    rows = []
    prev = None
    for d in daily:
        if prev is not None and d["date"] >= "2026-11-11" and d["date"] <= "2026-11-27":
            gap = d["open"] / prev["close"] - 1
            chg = d["close"] / prev["close"] - 1
            rows.append([d["date"], f"{d['open']:.2f}", f"{d['high']:.2f}", f"{d['low']:.2f}", f"{d['close']:.2f}",
                         pct(gap), pct(chg), f"{d['volume'] / 1e6:,.0f}M"])
        prev = d
    md = md_table(["Date", "Open", "High", "Low", "Close", "Gap at open", "Close/close", "Volume"], rows)

    def realised(end: str, n: int) -> float:
        closes = [d["close"] for d in daily if d["date"] <= end][-(n + 1):]
        rets = [math.log(b / a) for a, b in zip(closes, closes[1:])]
        mu = sum(rets) / len(rets)
        return math.sqrt(sum((x - mu) ** 2 for x in rets) / (len(rets) - 1)) * math.sqrt(252)

    mtd = by["2026-11-20"]["close"] / by["2026-10-30"]["close"] - 1
    md += (f"\n\nNVDA 30 Oct close {by['2026-10-30']['close']:.2f} -> 20 Nov close {by['2026-11-20']['close']:.2f} = "
           f"{pct(mtd)} month-to-date. Realised volatility (close-to-close, annualised) ending 20 Nov: "
           f"10-day {pct(realised('2026-11-20', 10), signed=False)}, "
           f"15-day {pct(realised('2026-11-20', 15), signed=False)}.")
    return md


# --------------------------------------------------------------------------------------------------
# 4. plausibility checks (Black-Scholes)
# --------------------------------------------------------------------------------------------------
CALL_EXPIRY = datetime(2026, 11, 25, 16, 0)
PUT_EXPIRIES = OrderedDict([
    ("25-Nov (Wed)", datetime(2026, 11, 25, 16, 0)),
    ("27-Nov (Fri, 13:00 early close)", datetime(2026, 11, 27, 13, 0)),
    ("4-Dec (Fri)", datetime(2026, 12, 4, 16, 0)),
])


def call_strike_inference(legs: dict) -> str:
    c = legs["C"]
    p = c["exit_ps"]
    t = datetime(2026, 11, 23, 9, 30)
    T = year_frac(t, CALL_EXPIRY)
    s_open, bar_lo, bar_hi = 167.04, 156.93, 168.75
    rows = []
    for K in (130, 135, 137, 138, 139, 140, 141, 142, 145):
        intrinsic = max(s_open - K, 0.0)
        iv = implied_vol(p, s_open, K, T, "C")
        s_need = spot_for_price(p, K, T, 1.0, "C")
        rows.append([
            f"${K}", usd(intrinsic, cents=True), usd(p - intrinsic, cents=True),
            pct(iv, signed=False, dp=0) if iv else "impossible (premium < intrinsic)",
            f"{s_need:.2f}", "yes" if bar_lo <= s_need <= bar_hi else "no",
        ])
    head = (f"Exit premium = {usd(c['proceeds'])} / ({c['contracts']} x 100) = **{usd(p, cents=True)}/share**. "
            f"Sold 'at open' on 23 Nov: official open {s_open}, first 30-min bar range {bar_lo}-{bar_hi}. "
            f"Time to the 25-Nov 16:00 expiry = {T * 365:.2f} days.\n\n")
    return head + md_table(["Strike", "Intrinsic at 167.04", "Implied time value", "Implied vol at 167.04",
                            "NVDA needed (100% vol)", "Inside first-bar range?"], rows)


def call_entry_check(legs: dict) -> tuple[str, dict]:
    c = legs["C"]
    p = c["entry_ps"]
    K = float(c["strike"])  # inferred strike, taken from data/ledger.csv
    points = [
        ("13:30 (bar open)", datetime(2026, 11, 20, 13, 30), 135.79),
        ("14:00 (bar open)", datetime(2026, 11, 20, 14, 0), 135.84),
        ("14:30 (bar open)", datetime(2026, 11, 20, 14, 30), 130.55),
        ("15:00 (bar open)", datetime(2026, 11, 20, 15, 0), 129.02),
        ("15:30 (bar open)", datetime(2026, 11, 20, 15, 30), 128.28),
        ("~15:59 (last trade)", datetime(2026, 11, 20, 15, 59), 126.03),
        ("16:00 (official close)", datetime(2026, 11, 20, 16, 0), 125.53),
    ]
    rows, ref = [], {}
    for label, t, S in points:
        T = year_frac(t, CALL_EXPIRY)
        iv = implied_vol(p, S, K, T, "C")
        rows.append([label, f"{S:.2f}", pct(S / K - 1), pct(iv, signed=False, dp=0) if iv else "n/a",
                     f"{bs_delta(S, K, T, iv, 'C'):.3f}" if iv else "n/a",
                     pct(prob_itm(S, K, T, iv, "C"), signed=False) if iv else "n/a"])
        if label.startswith("~15:59"):
            ref = {"S": S, "T": T, "iv": iv}
    head = (f"Entry premium = {usd(c['cost'])} / ({c['contracts']} x 100) = **{usd(p, cents=True)}/share** "
            f"on the inferred ${K:g} strike, 25-Nov expiry.\n\n")
    return head + md_table(["Time on 20 Nov (ET)", "NVDA", "Moneyness (S/K-1)", "Implied vol",
                            "Delta", "Risk-neutral P(finish ITM)"], rows), ref


def put_expiry_check(legs: dict) -> tuple[str, dict]:
    e = legs["E"]
    K = e["strike"]
    entry_p = e["entry_ps"]
    mark_p = e["marks"][0][1] / (e["contracts"] * MULT)
    exit_p = e["exit_ps"]
    points = [
        ("Entry? 23-Nov 16:00 close", datetime(2026, 11, 23, 16, 0), 165.05, entry_p),
        ("Entry? 24-Nov 09:30 open", datetime(2026, 11, 24, 9, 30), 159.10, entry_p),
        ("Entry? 24-Nov ~11:45 day low", datetime(2026, 11, 24, 11, 45), 150.50, entry_p),
        ("Mark 24-Nov 16:00 close", datetime(2026, 11, 24, 16, 0), 155.38, mark_p),
        ("Exit? 25-Nov 09:30 open", datetime(2026, 11, 25, 9, 30), 144.00, exit_p),
        ("Exit? 25-Nov ~09:45 day low", datetime(2026, 11, 25, 9, 45), 141.17, exit_p),
        ("Exit? 25-Nov ~10:45", datetime(2026, 11, 25, 10, 45), 142.11, exit_p),
        ("Exit? 25-Nov ~11:15", datetime(2026, 11, 25, 11, 15), 141.37, exit_p),
    ]
    rows, ivs = [], {}
    for label, t, S, p in points:
        row = [label, f"{S:.2f}", usd(p, cents=True)]
        for name, exp in PUT_EXPIRIES.items():
            iv = implied_vol(p, S, K, year_frac(t, exp), "P")
            ivs[(label, name)] = iv
            row.append(pct(iv, signed=False, dp=0) if iv else "n/a")
        rows.append(row)
    head = (f"Premiums per share: entry {usd(entry_p, cents=True)} (= {usd(e['cost'])} / 500,000 shares), "
            f"24-Nov close mark {usd(mark_p, cents=True)}, exit {usd(exit_p, cents=True)}. "
            "Implied vol needed under each expiry hypothesis:\n\n")
    md = head + md_table(["Point", "NVDA", "Premium/sh"] + [f"IV if expiry {n}" for n in PUT_EXPIRIES], rows)

    daily = {d["date"]: d for d in load_daily()}
    settle = {"25-Nov (Wed)": daily["2026-11-25"]["close"], "27-Nov (Fri, 13:00 early close)": daily["2026-11-27"]["close"],
              "4-Dec (Fri)": daily["2026-12-04"]["close"]}
    exp_rows = [[n, f"{s:.2f}", usd(max(K - s, 0) * e["contracts"] * MULT),
                 usd(max(K - s, 0) * e["contracts"] * MULT - e["cost"], signed=True)] for n, s in settle.items()]
    md += "\n\nIf held to expiry instead of sold on 25 Nov:\n\n" + md_table(
        ["Expiry hypothesis", "NVDA close on expiry day", "Value at expiry", "P&L vs $360,000 cost"], exp_rows)
    return md, ivs


def exposure_md(legs: dict, call_ref: dict, put_ivs: dict) -> str:
    rows = []
    c = legs["C"]
    K = float(c["strike"])
    S, T, iv = call_ref["S"], call_ref["T"], call_ref["iv"]
    d = bs_delta(S, K, T, iv, "C")
    notional = c["contracts"] * MULT * S
    rows.append([f"{c['contracts']} x ${K:g}C 25-Nov (entry ~15:59 20-Nov)", f"{S:.2f}", usd(notional), f"{d:.3f}",
                 usd(d * notional, signed=True), pct(prob_itm(S, K, T, iv, "C"), signed=False),
                 f"{usd(c['cost'])} of {usd(40000)} = {pct(c['cost'] / 40000, signed=False)}"])
    e = legs["E"]
    S = 150.50
    t = datetime(2026, 11, 24, 11, 45)
    exp = PUT_EXPIRIES["27-Nov (Fri, 13:00 early close)"]
    iv = put_ivs[("Entry? 24-Nov ~11:45 day low", "27-Nov (Fri, 13:00 early close)")]
    T = year_frac(t, exp)
    d = bs_delta(S, e["strike"], T, iv, "P")
    notional = e["contracts"] * MULT * S
    rows.append(["5,000 x $135P 27-Nov (if bought at the 24-Nov low)", f"{S:.2f}", usd(notional), f"{d:.3f}",
                 usd(d * notional, signed=True), pct(prob_itm(S, e["strike"], T, iv, "P"), signed=False),
                 f"{usd(e['cost'])} of {usd(660000)} = {pct(e['cost'] / 660000, signed=False)}"])
    return md_table(["Position", "NVDA at entry", "Notional (contracts x 100 x S)", "Delta /sh",
                     "Delta-dollars", "Risk-neutral P(ITM at expiry)", "Premium at risk / account"], rows)


def what_if_md(legs: dict) -> str:
    c = legs["C"]
    K = float(c["strike"])
    sh = c["contracts"] * MULT
    rows = [
        ["Calls: sold at 23-Nov open (reported)", "167.04", usd(c["proceeds"]), usd(c["proceeds"] - c["cost"], signed=True)],
        ["Calls: at 23-Nov intraday high (intrinsic)", "171.50", usd(max(171.50 - K, 0) * sh), usd(max(171.50 - K, 0) * sh - c["cost"], signed=True)],
        ["Calls: at 23-Nov close (intrinsic)", "165.05", usd(max(165.05 - K, 0) * sh), usd(max(165.05 - K, 0) * sh - c["cost"], signed=True)],
        ["Calls: held to 25-Nov expiry", "149.30", usd(max(149.30 - K, 0) * sh), usd(max(149.30 - K, 0) * sh - c["cost"], signed=True)],
        [f"Calls: if Huang had NOT been reinstated (NVDA <= {K:g} at expiry)", f"<={K:g}", usd(0), usd(-c["cost"], signed=True)],
    ]
    return md_table([f"Scenario (${K:g} strike assumed)", "NVDA", f"Value of {c['contracts']} calls",
                     f"P&L on {usd(c['cost'])}"], rows)


def fees_md(legs: dict, final_equity: float) -> str:
    traded = sum(2 * legs[k]["contracts"] for k in ("C", "E"))
    rows = []
    for label, per in (("$0.00 (zero-commission headline)", 0.0),
                       ("$0.03 (illustrative regulatory/exchange pass-through)", 0.03),
                       ("$0.65 (typical full-service broker commission)", 0.65)):
        fee = per * traded
        rows.append([label, f"{traded:,}", usd(fee), usd(final_equity - fee), pct(-fee / final_equity, dp=2) if fee else "0.00%"])
    return md_table(["Per-contract cost assumption", "Contracts traded (legs C+E, both sides)", "Total fees",
                     "Final equity after fees", "Impact"], rows)


# --------------------------------------------------------------------------------------------------
def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--out", type=Path, help="also write the Markdown report to this file")
    args = ap.parse_args()

    ledger = load_ledger()
    daily = load_daily()
    legs_md, legs = per_leg(ledger)
    roll_md, steps, attrib = rollforward(ledger)
    start, end = steps[0]["equity"], steps[-1]["equity"]
    call_entry, call_ref = call_entry_check(legs)
    put_md, put_ivs = put_expiry_check(legs)

    parts = [
        "# Replication output (generated by pnl_replicate.py)\n",
        f"Start {usd(start)} -> end {usd(end)}: **{end / start:,.0f}x** ({pct(end / start - 1, dp=0)}), "
        "10 trading sessions (11 Nov -> 25 Nov 2026).\n",
        "## 1. Per-leg P&L (itemised trades)\n", legs_md,
        "\n## 2. Account roll-forward\n",
        "Equity = cash + open options at the latest mark. A CHECKPOINT row is a balance the trader reported; the "
        "difference to the modelled equity is booked to that leg as un-itemised P&L.\n", roll_md,
        "\n## 3. Where the $1M came from\n", attribution_md(attrib, start, end),
        "\n\nCompounding chain (equity after / equity before):\n", compounding_md(steps),
        "\n## 4. NVDA tape (IBKR daily bars)\n", market_md(daily),
        "\n## 5. Plausibility checks (Black-Scholes)\n",
        "### 5a. Which call strike fits 'SOLD AT OPEN'?\n", call_strike_inference(legs),
        "\n\n### 5b. When could the calls have been bought at that price?\n", call_entry,
        "\n\n### 5c. Which expiry fits the $135 puts?\n", put_md,
        "\n\n### 5d. Size of the bets\n", exposure_md(legs, call_ref, put_ivs),
        "\n\n## 6. What-if exits for the call leg\n", what_if_md(legs),
        "\n\n## 7. Fee sensitivity\n", fees_md(legs, end), "\n",
    ]
    report = "\n".join(parts)
    print(report)
    if args.out:
        args.out.write_text(report)


if __name__ == "__main__":
    main()
