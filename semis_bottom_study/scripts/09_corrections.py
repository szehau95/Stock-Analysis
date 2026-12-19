"""
09_corrections.py
Every 10%+ decline on daily closes (10% zigzag) for the semis series (SOX before Jul 2001, SOXX with dividends after)
and for SMH (with dividends, Jun 2000 on): depth buckets and how often a decline that reached one depth went deeper.
Also SMH readings now and at the 20 Nov 2026 low.
"""
import sys; sys.path.insert(0, "scripts")
import numpy as np, pandas as pd
from common import load, rsi_wilder, weekly_close, ASOF
pd.set_option("display.width", 250)
p = pd.read_csv("data/panel.csv", index_col=0, parse_dates=True)

def zigzag(s, th):
    piv = []; mode = "up"; hi_i = lo_i = 0; hi = lo = s.iloc[0]
    for i in range(1, len(s)):
        x = s.iloc[i]
        if mode == "up":
            if x > hi: hi, hi_i = x, i
            if x <= hi*(1-th): piv.append(("P", hi_i)); mode = "down"; lo, lo_i = x, i
        else:
            if x < lo: lo, lo_i = x, i
            if x >= lo*(1+th): piv.append(("T", lo_i)); mode = "up"; hi, hi_i = x, i
    return piv, mode, (lo_i if mode == "down" else hi_i)

def catalogue(s, th=0.10):
    piv, mode, last = zigzag(s, th); out = []
    for k, (kind, i) in enumerate(piv):
        if kind != "P": continue
        j = piv[k+1][1] if k+1 < len(piv) else last
        open_ = k+1 >= len(piv)
        rec = s.iloc[j:][s.iloc[j:] >= s.iloc[i]]
        out.append(dict(peak=s.index[i].date(), low=s.index[j].date(), fall=s.iloc[j]/s.iloc[i]-1, sessions=j-i, open=open_,
                        recovered=(rec.index[0].date() if len(rec) else None)))
    return pd.DataFrame(out)

c = p["close"].loc["1994-05-04":]
smh = load("SMH")["Adj Close"].dropna()
res = {}
for nm, s in (("semis", c), ("SMH", smh)):
    D = catalogue(s); D.to_csv(f"data/declines10_{nm}.csv", index=False); res[nm] = D
    done = D[~D.open]
    b = pd.cut(-done.fall*100, [10, 15, 20, 30, 40, 50, 100], right=False)
    print(f"\n[{nm}] {s.index[0].date()} to {s.index[-1].date()}: {len(done)} completed 10%+ declines, open: "
          + "; ".join(f"{r.peak} -> {r.low} {r.fall*100:.1f}%" for r in D[D.open].itertuples()))
    print(b.value_counts().sort_index().to_string())
    for x in (0.20, 0.30, 0.35, 0.40, 0.45):
        reach = done[done.fall <= -x]
        print(f"  reached -{x*100:.0f}%: {len(reach)}" + "".join(f" | went on to -{y*100:.0f}%: {int((reach.fall <= -y).sum())}" for y in (0.40, 0.45, 0.50, 0.60) if y > x))
    print("  median sessions peak->low by bucket:", done.groupby(b, observed=True).sessions.median().to_dict())

# SMH readings: at the 20 Nov low and now
sm = load("SMH"); ad = sm["Adj Close"]; cl = sm["Close"]
wr = rsi_wilder(weekly_close(ad)); dr = rsi_wilder(ad)
for d in ("2026-11-05", "2026-11-20", "2026-12-15", str(ASOF.date())):
    d = pd.Timestamp(d)
    w = wr[wr.index <= d].iloc[-1]; wmin = wr.loc["2026-06-22":d].min()
    print(f"SMH {d.date()}: close {cl[d]:.2f}  vs 2026 high {cl[d]/cl.loc['2026-01-01':].max()*100-100:.1f}%  daily RSI {dr[d]:.1f}  "
          f"weekly RSI (last reading) {w:.1f}  bear min {wmin:.1f}  vs 200-day {cl[d]/cl.rolling(200).mean()[d]*100-100:.1f}%  "
          f"vol ratio {sm['Volume'][d]/sm['Volume'].loc[:d].iloc[-50:].mean():.2f}x")
