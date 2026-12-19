"""
04_scoreboard.py
For each completed rule-based bear with a 200-day break (20 since 1995): the first time each signal fired after
the break, measured against the bear's final closing low.
  fired      : signal fired between the 200-day break and the end of the bear window
               (window end = next bear's peak, capped at low + 252 sessions)
  within10   : first fire at a close no more than 10% above the final low
  any10      : any fire (not only the first) at a close no more than 10% above the final low
  ses        : sessions from the final low to the first fire (negative = before the low)
  above      : first-fire close vs the final low
  further    : lowest close from the first fire to the window end, vs the first-fire close
"""
import sys; sys.path.insert(0, "scripts")
import numpy as np, pandas as pd
p = pd.read_csv("data/panel.csv", index_col=0, parse_dates=True)
S = pd.read_csv("data/signals.csv", index_col=0, parse_dates=True).astype({k: bool for k in []})
B = pd.read_csv("data/episodes_rule.csv", parse_dates=["peak","low","break200"])
c = p["close"]; idx = c.index
done = B[(~B.open) & B.break200.notna()].reset_index(drop=True)
nxt_peak = list(B.peak.iloc[1:]) + [idx[-1]]
SIG = {"wrsi35":"Weekly RSI < 35","wrsi30":"Weekly RSI < 30","vixfade":"VIX fading from a 30+ peak",
       "marker":"Checklist bottom marker","capvol":"Capitulation volume (stocks, 2x)","capvol_etf":"Capitulation volume (SOXX ETF, 2x)",
       "vix40":"VIX 40+","vix35":"VIX 35+","rsidiv":"Bullish RSI divergence","rsi25":"Daily RSI < 25","rsi30":"Daily RSI < 30",
       "gap25":"25% below the 200-day","gap30":"30% below the 200-day","dd40":"40% below the 52-week high",
       "ftd":"Follow-through day (+2.5%)","above200":"Reclaim the 200-day","above50":"Reclaim the 50-day",
       "thrust8":"SOX up 8%+ in a day","vix_inv":"VIX above VIX3M","br_u200_10":"Breadth: <=10% above 200-day",
       "br_lows50":"Breadth: 50%+ at 52-week lows","br_thrust":"Breadth thrust (<=15% -> 75%+ above 50-day)"}
rows = []; detail = []
for k, b in done.iterrows():
    pk, lo, br = b.peak, b.low, b.break200
    j = B.index[B.peak == pk][0]
    end = min(nxt_peak[j], idx[min(idx.get_loc(lo)+252, len(idx)-1)])
    for sk in SIG:
        f = S.loc[br:end, sk].astype(bool)
        fires = f[f].index
        rec = dict(bear=f"{pk.date()}->{lo.date()}", sig=sk)
        if len(fires) == 0:
            rec.update(fired=False); detail.append(rec); continue
        F = fires[0]
        rec.update(fired=True, first=F.date(), ses=idx.get_loc(F)-idx.get_loc(lo), above=c[F]/c[lo]-1,
                   further=c.loc[F:end].min()/c[F]-1, within10=bool(c[F] <= 1.10*c[lo]),
                   any10=bool((c[fires] <= 1.10*c[lo]).any()),
                   at_low=bool(((fires >= idx[idx.get_loc(lo)-10]) & (fires <= idx[min(idx.get_loc(lo)+10, len(idx)-1)])).any()),
                   ret63=c.iloc[min(idx.get_loc(F)+63, len(idx)-1)]/c[F]-1, ret126=c.iloc[min(idx.get_loc(F)+126, len(idx)-1)]/c[F]-1,
                   ret252=c.iloc[min(idx.get_loc(F)+252, len(idx)-1)]/c[F]-1)
        detail.append(rec)
D = pd.DataFrame(detail); D.to_csv("data/scoreboard_detail.csv", index=False)
n = len(done)
for sk, nm in SIG.items():
    d = D[(D.sig == sk) & (D.fired == True)]
    rows.append(dict(signal=nm, key=sk, fired=f"{len(d)} of {n}", within10=int(d.within10.astype(bool).sum()) if len(d) else 0,
                     any10=int(d.any10.astype(bool).sum()) if len(d) else 0, at_low=int(d.at_low.astype(bool).sum()) if len(d) else 0,
                     ses_med=d.ses.median(), above_med=d.above.median(), further_med=d.further.median(), worst=d.further.min(),
                     r63=d.ret63.median(), r126=d.ret126.median(), r252=d.ret252.median()))
T = pd.DataFrame(rows); T.to_csv("data/scoreboard.csv", index=False)
pd.set_option("display.width", 250)
fmt = T.copy()
for col in ["above_med","further_med","worst","r63","r126","r252"]: fmt[col] = (fmt[col]*100).round(0)
print(fmt.drop(columns=["key"]).to_string())
print("bears:", list(done.peak.dt.date.astype(str) + "->" + done.low.dt.date.astype(str)))
