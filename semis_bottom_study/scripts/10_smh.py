"""
10_smh.py
The same study on SMH (VanEck/HOLDRS semiconductor ETF, with dividends, Jun 2000 on): rule-based bears, first fire of
the main bottom signals after the 200-day break, and the checklist marker in the 2026 bear.
Definitions identical to indicators.py / 04_scoreboard.py, with SMH's own price and share volume.
"""
import sys; sys.path.insert(0, "scripts")
import numpy as np, pandas as pd
from common import load, rsi_wilder, weekly_close, ASOF
pd.set_option("display.width", 250)
sm = load("SMH"); c = sm["Adj Close"].dropna(); idx = c.index; n = len(idx)
vix = load("^VIX")["Close"].reindex(idx)
P = pd.DataFrame(index=idx); P["close"] = c; P["ret"] = c.pct_change(); P["rsi"] = rsi_wilder(c)
wc = weekly_close(c); P["wrsi"] = rsi_wilder(wc).reindex(idx).ffill(); P["is_weekend"] = idx.isin(wc.index)
P["sma200"] = c.rolling(200).mean(); P["gap200"] = c/P["sma200"]-1; P["dd52"] = c/c.rolling(252, min_periods=1).max()-1
P["vol_ratio"] = sm["Volume"]/sm["Volume"].rolling(50).mean(); P["vix"] = vix
S = pd.DataFrame(index=idx)
S["wrsi35"] = P.is_weekend & (P.wrsi < 35); S["wrsi30"] = P.is_weekend & (P.wrsi < 30)
S["gap25"] = P.gap200 <= -0.25; S["vix35"] = P.vix >= 35; S["vix40"] = P.vix >= 40; S["rsi25"] = P.rsi < 25
S["capvol"] = (P.ret < 0) & (P.vol_ratio >= 2) & (P.dd52 <= -0.20)
low20 = c <= c.rolling(20).min(); div = pd.Series(False, index=idx); rs = P.rsi.values; cv = c.values
for i in np.where(low20.values)[0]:
    if i < 45: continue
    j = (i-40) + int(np.argmin(cv[i-40:i-4]))
    if cv[i] < cv[j] and rs[j] < 30 and rs[i] > rs[j]: div.iloc[i] = True
S["rsidiv"] = div
vmax30 = P.vix.rolling(30).max(); S["vixfade"] = (vmax30 >= 30) & (P.vix <= 0.75*vmax30)
w5 = ["wrsi35","gap25","vix35","capvol","rsidiv"]
rec5 = pd.DataFrame({k: S[k].rolling(30, min_periods=1).max().astype(bool) for k in w5})
S["n_wash5"] = rec5.sum(axis=1); S["marker"] = (S.n_wash5 >= 3) & (c > c.shift(1).rolling(10).max())
S["above200"] = (c > P.sma200) & (c.shift(1) <= P.sma200.shift(1))
# remaining signals of the semis scoreboard, on SMH's own prices (VIX term structure and breadth are market-wide)
pan = pd.read_csv("data/panel.csv", index_col=0, parse_dates=True).reindex(idx)
P["sma50"] = c.rolling(50).mean()
S["vix35"] = P.vix >= 35; S["rsi30"] = P.rsi < 30; S["gap30"] = P.gap200 <= -0.30; S["dd40"] = P.dd52 <= -0.40
S["vix_inv"] = pan["vix_ts"] >= 1.0
S["capvol_stocks"] = (P.ret < 0) & (pan["bvol_ratio"] >= 2.0) & (P.dd52 <= -0.20)
S["br_u200_10"] = pan["br_above200"] <= 10; S["br_lows50"] = pan["br_newlow"] >= 50
S["br_thrust"] = (pan["br_above50"].rolling(15).min() <= 15) & (pan["br_above50"] >= 75)
lo25 = c.rolling(25).apply(lambda x: len(x)-1-np.argmin(x), raw=True)
S["ftd"] = (P.ret >= 0.025) & (lo25 >= 3) & (lo25 <= 9) & (c.rolling(25).min() < P.sma200)
S["thrust8"] = P.ret >= 0.08
S["above50"] = (c > P.sma50) & (c.shift(1) <= P.sma50.shift(1))

def zigzag(s, th=0.20):
    piv = []; mode = "up"; hi_i = lo_i = 0; hi = lo = s.iloc[0]
    for i in range(1, len(s)):
        x = s.iloc[i]
        if mode == "up":
            if x > hi: hi, hi_i = x, i
            if x <= hi*(1-th): piv.append(("P", hi_i)); mode = "down"; lo, lo_i = x, i
        else:
            if x < lo: lo, lo_i = x, i
            if x >= lo*(1+th): piv.append(("T", lo_i)); mode = "up"; hi, hi_i = x, i
    return piv, mode, lo_i if mode == "down" else hi_i
piv, mode, last = zigzag(c)
legs = [dict(pi=piv[k][1], ti=(piv[k+1][1] if k+1 < len(piv) else last), open=(k+1 >= len(piv))) for k in range(len(piv)) if piv[k][0] == "P"]
gap = P.gap200.values; bears = []
for Lg in legs:
    if bears and gap[Lg["pi"]] < 0:
        b = bears[-1]
        if cv[Lg["ti"]] < cv[b["ti"]]: b["ti"] = Lg["ti"]
        b["open"] = Lg["open"]; b["legs"] += 1
    else: bears.append(dict(pi=Lg["pi"], ti=Lg["ti"], open=Lg["open"], legs=1))
rows = []
for b in bears:
    seg = P.gap200.iloc[b["pi"]:b["ti"]+1]; brk = seg[seg < 0].index[0] if (seg < 0).any() else None
    # same rule as the semis catalogue (03_episodes.py): provisional until the low has stood 252 sessions or the peak is regained
    prov = (b is bears[-1]) and (b["ti"] > len(cv) - 1 - 252) and not bool((cv[b["ti"]:] >= cv[b["pi"]]).any())
    rows.append(dict(peak=idx[b["pi"]], low=idx[b["ti"]], fall=cv[b["ti"]]/cv[b["pi"]]-1, sessions=b["ti"]-b["pi"], legs=b["legs"], break200=brk,
                     open=bool(b["open"] or prov)))
B = pd.DataFrame(rows); B.to_csv("data/smh_bears.csv", index=False)
print(B.assign(fall=(B.fall*100).round(1)).to_string())
done = B[(~B.open) & B.break200.notna()].reset_index(drop=True)
nxt = list(B.peak.iloc[1:]) + [idx[-1]]
SIG = {"wrsi35":"Weekly RSI < 35","wrsi30":"Weekly RSI < 30","vixfade":"VIX fading","marker":"Checklist marker","capvol":"Capitulation volume (SMH 2x)",
       "capvol_stocks":"Capitulation volume (stocks 2x)","vix40":"VIX 40+","vix35":"VIX 35+","rsidiv":"Bullish RSI divergence",
       "rsi25":"Daily RSI < 25","rsi30":"Daily RSI < 30","gap25":"25% below the 200-day","gap30":"30% below the 200-day",
       "dd40":"40% below the 52-week high","ftd":"Follow-through day","above200":"Reclaim the 200-day","above50":"Reclaim the 50-day",
       "thrust8":"SMH up 8%+ in a day","vix_inv":"VIX above VIX3M","br_u200_10":"Breadth: <=10% above 200-day",
       "br_lows50":"Breadth: 50%+ at 52-week lows","br_thrust":"Breadth thrust"}
out = []
for sk, nm in SIG.items():
    recs = []
    for _, b in done.iterrows():
        j = B.index[B.peak == b.peak][0]; end = min(nxt[j], idx[min(idx.get_loc(b.low)+252, n-1)])
        f = S.loc[b.break200:end, sk].astype(bool); fires = f[f].index
        if len(fires) == 0: continue
        F = fires[0]
        recs.append(dict(ses=idx.get_loc(F)-idx.get_loc(b.low), above=c[F]/c[b.low]-1, further=c.loc[F:end].min()/c[F]-1,
                         within10=bool(c[F] <= 1.10*c[b.low]), r252=c.iloc[min(idx.get_loc(F)+252, n-1)]/c[F]-1))
    R = pd.DataFrame(recs)
    out.append(dict(key=sk, signal=nm, fired=f"{len(R)} of {len(done)}", within10=int(R.within10.sum()) if len(R) else 0,
                    ses_med=R.ses.median() if len(R) else np.nan, above_med=R.above.median()*100 if len(R) else np.nan,
                    further_med=R.further.median()*100 if len(R) else np.nan, worst=R.further.min()*100 if len(R) else np.nan,
                    r252=R.r252.median()*100 if len(R) else np.nan))
O = pd.DataFrame(out); O.to_csv("data/smh_scoreboard.csv", index=False)
print(f"\nSMH scoreboard ({len(done)} completed bears with a 200-day break, {done.peak.iloc[0].date()} on)")
print(O.round(1).to_string())
w = S.loc["2026-10-05":]
for k in ["wrsi35","gap25","vix35","capvol","rsidiv","marker","vixfade","above200"]:
    f = w[k].astype(bool); print(f"  2026 bear  {k:9s}", ", ".join(d.strftime("%d/%m") for d in f[f].index))
print("  SMH marker fires:", [d.date() for d in S.index[S.marker.astype(bool)] if d >= pd.Timestamp("2026-10-05")])
