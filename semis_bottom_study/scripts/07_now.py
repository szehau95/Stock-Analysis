"""
07_now.py
Where semis are now (latest close, ASOF in common.py) against past bottoms.
  (1) current readings: SOXX (plain and with dividends) and SMH
  (2) signal timeline of this bear (22 Jun 2026 high; 5 Oct 2026 top)
  (3) readings at the 20 Nov 2026 low against the readings at the 16 past final lows (20%+ sell-offs)
  (4) the path after each past final low: first rally (20 sessions) and the retest that followed
  (5) the pullback after the first checklist marker: past bears where the pre-marker low held vs broke
  (6) higher-low base rate: 15%+ bounce off a bear low, 10%+ pullback, then a 5% rebound off the pullback low
      while still above the bear low. Did the bear low hold for 12 months?
  (6b) after that pattern: how often price then closed above the first rally high before the low broke, and what followed
  (6c) 20% rallies off a bear-leg low while still below the 200-day: how often a lower close followed within 12 months
  (7) price levels (plain SOXX)
"""
import sys; sys.path.insert(0, "scripts")
import json
import numpy as np, pandas as pd
from common import load, rsi_wilder, weekly_close, ASOF

pd.set_option("display.width", 260); pd.set_option("display.max_columns", 40)
p = pd.read_csv("data/panel.csv", index_col=0, parse_dates=True)
S = pd.read_csv("data/signals.csv", index_col=0, parse_dates=True)
L = pd.read_csv("data/lows_table.csv", parse_dates=["peak","low"])
B = pd.read_csv("data/episodes_rule.csv", parse_dates=["peak","low","break200"])
M = pd.read_csv("data/marker_outcomes.csv", parse_dates=["marker","pre_low","final_low"])
c = p["close"]; idx = c.index; n = len(idx)
px = p["px"]
out = {}

# ---------------------------------------------------------------- (1) current readings
soxx = load("SOXX"); smh = load("SMH"); vix = load("^VIX")["Close"]; qqq = load("QQQ"); nvda = load("NVDA")
d = ASOF
def plain_levels(df):
    cl = df["Close"]
    return dict(close=cl[d], sma50=cl.rolling(50).mean()[d], sma200=cl.rolling(200).mean()[d])
cur = {}
for name, df in (("SOXX", soxx), ("SMH", smh)):
    cl = df["Close"]; ad = df["Adj Close"]
    y26 = cl.loc["2026-01-01":]
    hi = y26.idxmax(); lo = cl.loc["2026-10-01":].idxmin()
    lv = plain_levels(df)
    wc = weekly_close(ad); wr = rsi_wilder(wc)
    cur[name] = dict(close=lv["close"], high=y26.max(), high_date=hi.date(), off_high=lv["close"]/y26.max()-1,
                     low=cl[lo], low_date=lo.date(), from_low=lv["close"]/cl[lo]-1, low_off_high=cl[lo]/y26.max()-1,
                     sma50=lv["sma50"], sma200=lv["sma200"], gap50=lv["close"]/lv["sma50"]-1, gap200=lv["close"]/lv["sma200"]-1,
                     rsi=rsi_wilder(ad)[d], wrsi_now=wr.iloc[-1], wrsi_now_date=wr.index[-1].date(),
                     wrsi_prev=wr.iloc[-2], wrsi_prev_date=wr.index[-2].date(),
                     intraday_low=df["Low"].loc["2026-10-01":].min(), intraday_low_date=df["Low"].loc["2026-10-01":].idxmin().date())
    # month-end 9-month SMA bear line for December (month-ends Mar..Nov 2026)
    me = cl.resample("ME").last()
    cur[name]["dec_line"] = me.loc["2026-03-31":"2026-11-30"].mean()
    cur[name]["nov_close"] = me.loc["2026-11-30"]
    cur[name]["gap_dec_line"] = lv["close"]/cur[name]["dec_line"]-1
cur["VIX"] = dict(close=vix[d], peak=vix.loc["2026-10-01":].max(), peak_date=vix.loc["2026-10-01":].idxmax().date(), vix_ts=p.loc[d,"vix_ts"])
cur["NVDA"] = dict(close=nvda["Close"][d], high=nvda["Close"].loc["2026-01-01":].max(), high_date=nvda["Close"].loc["2026-01-01":].idxmax().date())
cur["NVDA"]["off_high"] = cur["NVDA"]["close"]/cur["NVDA"]["high"]-1
qme = qqq["Close"].resample("ME").last()
cur["QQQ"] = dict(close=qqq["Close"][d], dec_line=qme.loc["2026-03-31":"2026-11-30"].mean(), nov_close=qme.loc["2026-11-30"],
                  nov_line=qme.loc["2026-02-28":"2026-10-31"].mean())
cur["QQQ"]["gap_dec_line"] = cur["QQQ"]["close"]/cur["QQQ"]["dec_line"]-1
cur["breadth"] = dict(above50=p.loc[d,"br_above50"], above200=p.loc[d,"br_above200"], newlow=p.loc[d,"br_newlow"], n=int(p.loc[d,"br_n"]),
                      above200_at_low=p.loc["2026-11-20","br_above200"], above50_at_low=p.loc["2026-11-20","br_above50"],
                      newlow_at_low=p.loc["2026-11-20","br_newlow"])
cur["credit"] = dict(baa10y=p.loc[d,"baa10y"])
cur["vol20"] = dict(now=p.loc[d,"vol20"], at_low=p.loc["2026-11-20","vol20"])
for k, v in cur.items():
    print(k, {a: (round(b, 3) if isinstance(b, (float, np.floating)) else b) for a, b in v.items()})
out["current"] = cur

# ---------------------------------------------------------------- (2) signal timeline this bear
names = {"capvol_etf":"Capitulation volume (SOXX 2x, down day)","capvol":"Capitulation volume (stocks 2x)",
         "vix_inv":"VIX above VIX3M","rsi30":"Daily RSI < 30","dd40":"40%+ below the 52-week high","vix35":"VIX 35+",
         "rsidiv":"Bullish RSI divergence","br_u200_10":"Breadth: <=10% above 200-day","thrust8":"SOX up 8%+ in a day",
         "vixfade":"VIX fading from a 30+ peak","ftd":"Follow-through day","marker":"Checklist bottom marker",
         "wrsi35":"Weekly RSI < 35","wrsi30":"Weekly RSI < 30","rsi25":"Daily RSI < 25","gap25":"25% below the 200-day",
         "vix40":"VIX 40+","br_lows50":"Breadth: 50%+ at 52-week lows","above50":"Reclaim the 50-day","above200":"Reclaim the 200-day",
         "br_thrust":"Breadth thrust (<=15% -> 75%+ above 50-day)"}
tl = []
for k, nm in names.items():
    f = S.loc["2026-10-05":, k].astype(bool); dates = list(f[f].index)
    tl.append(dict(key=k, signal=nm, n=len(dates), first=(dates[0].date() if dates else None), last=(dates[-1].date() if dates else None),
                   dates=", ".join(x.strftime("%d/%m") for x in dates)))
TL = pd.DataFrame(tl); TL.to_csv("data/now_signal_timeline.csv", index=False)
print("\n(2) signal timeline since the 5 Oct 2026 top\n", TL.drop(columns=["key"]).to_string())

# ---------------------------------------------------------------- (3) readings at the 20 Nov low vs past final lows
lo_now = pd.Timestamp("2026-11-20")
wc = weekly_close(c); wr = rsi_wilder(wc)
now_low = dict(wrsi_low=wr.loc[lo_now - pd.Timedelta(days=14): lo_now + pd.Timedelta(days=14)].min(),
               rsi_low=p.loc[lo_now,"rsi"], gap200=p.loc[lo_now,"gap200"],
               vix_max=p.loc[idx[idx.get_loc(lo_now)-10]:idx[min(n-1, idx.get_loc(lo_now)+10)],"vix"].max(),
               br200=p.loc[lo_now,"br_above200"], brlows=p.loc[idx[idx.get_loc(lo_now)-10]:idx[min(n-1, idx.get_loc(lo_now)+10)],"br_newlow"].max(),
               bvol=p.loc[idx[idx.get_loc(lo_now)-5]:idx[idx.get_loc(lo_now)+1],"bvol_ratio"].max(),
               etfvol=p.loc[idx[idx.get_loc(lo_now)-5]:idx[idx.get_loc(lo_now)+1],"soxx_vol_ratio"].max(),
               baa=p.loc[lo_now,"baa10y"], dd52=p.loc[lo_now,"dd52"])
past = L[L.fall <= -0.20].copy()
big = past[past.fall <= -0.30]
rows = []
spec = [("wrsi_low","Weekly RSI (lowest within 2 weeks of the low)", "lower"),
        ("rsi_low","Daily RSI on the low close","lower"),
        ("gap200","Close vs 200-day on the low","lower"),
        ("vix_max","Highest VIX within 10 sessions of the low","higher"),
        ("br200","% of 29 chip stocks above their 200-day","lower"),
        ("brlows","% of chip stocks at 52-week lows (peak within 10 sessions)","higher"),
        ("bvol","Chip-stock dollar volume vs 50-day avg (peak, low-5..+1)","higher"),
        ("baa","Moody's Baa spread over 10-yr Treasury","higher"),
        ("dd52","Close vs 52-week high on the low","lower")]
for k, nm, wash in spec:
    a20 = past[k].dropna(); a30 = big[k].dropna(); x = now_low[k]
    more = (a20 < x).sum() if wash == "lower" else (a20 > x).sum()         # past lows more extreme than now
    more30 = (a30 < x).sum() if wash == "lower" else (a30 > x).sum()
    rows.append(dict(key=k, reading=nm, now_20nov=x, med20=a20.median(), min20=a20.min(), max20=a20.max(), n20=len(a20),
                     more_extreme20=int(more), med30=a30.median(), n30=len(a30), more_extreme30=int(more30)))
R = pd.DataFrame(rows); R.to_csv("data/now_vs_past_lows.csv", index=False)
print(f"\n(3) readings at the 20 Nov 2026 low vs past final lows (20%+: n={len(past)}; 30%+: n={len(big)})")
print(R.round(3).to_string())

# ---------------------------------------------------------------- (4) path after each past final low
def after_low(lo, hi_win=20, rt_win=40):
    i = idx.get_loc(lo); seg = c.iloc[i:i+hi_win+1]
    rh = seg.idxmax(); j = idx.get_loc(rh)
    rally = c[rh]/c[lo]-1
    # retest: lowest close after the rally high until the close takes out the rally high (max rt_win sessions)
    after = c.iloc[j+1:j+1+rt_win]
    brk = after[after > c[rh]]
    stop = idx.get_loc(brk.index[0]) if len(brk) else j+rt_win
    rt = c.iloc[j+1:stop+1] if stop > j else c.iloc[j+1:j+2]
    rt_d = rt.idxmin(); rt_v = rt.min()
    return dict(rally_hi=rh.date(), rally=rally, ses_to_rally=j-i, retest=rt_d.date(), retest_vs_low=rt_v/c[lo]-1,
                retrace=(c[rh]-rt_v)/(c[rh]-c[lo]) if c[rh] > c[lo] else np.nan, ses_rh_to_rt=idx.get_loc(rt_d)-j,
                r63=c.iloc[min(n-1, i+63)]/c[lo]-1, r126=c.iloc[min(n-1, i+126)]/c[lo]-1, r252=c.iloc[min(n-1, i+252)]/c[lo]-1)
rows = []
for _, a in past.iterrows():
    r = after_low(a.low); r.update(episode=a.episode, low=a.low.date(), fall=a.fall); rows.append(r)
P = pd.DataFrame(rows)
now_path = after_low(lo_now)
P.to_csv("data/after_final_low.csv", index=False)
fp = P.copy()
for col in ["rally","retest_vs_low","retrace","r63","r126","r252","fall"]: fp[col] = (fp[col]*100).round(1)
print("\n(4) after each past final low: first rally (20 sessions), then the retest before the rally high was taken out (40 sessions)")
print(fp[["episode","low","fall","rally_hi","rally","ses_to_rally","retest","retest_vs_low","retrace","ses_rh_to_rt","r63","r126","r252"]].to_string())
print("now:", {k: (round(v*100, 1) if isinstance(v, float) else v) for k, v in now_path.items() if k not in ("r63","r126","r252")})
print("past median: rally %.1f%%, retest above the low %.1f%%, retrace %.0f%%; retrace >= 75%%: %s" % (
    P.rally.median()*100, P.retest_vs_low.median()*100, P.retrace.median()*100,
    list(P[P.retrace >= 0.75].episode)))
out["after_low_now"] = now_path

# ---------------------------------------------------------------- (5) pullback after the first marker
mk = M[M.marker.notna()].copy()
mk["broke"] = ~mk.low_held.astype(bool)
cm = mk[mk.open == False]
print("\n(5) pullback after the first marker (lowest close from the marker to the bear's end, vs the marker close)")
for nm, g in (("held", cm[~cm.broke]), ("broke", cm[cm.broke])):
    print(f"  pre-marker low {nm}: n={len(g)}  pullback median {g.further_after_marker.median()*100:.1f}%  range "
          f"{g.further_after_marker.max()*100:.1f}% to {g.further_after_marker.min()*100:.1f}%  bears: "
          + ", ".join(f"{b[:4]} ({x*100:.1f}%)" for b, x in zip(g.bear, g.further_after_marker)))
nowm = mk[mk.open == True].iloc[0]
F = pd.Timestamp(nowm.marker)
pb_now = c.loc[F:].min()/c[F]-1
print(f"  now: marker {F.date()} close {px[F]:.2f}; lowest close since {c.loc[F:].idxmin().date()} {px[c.loc[F:].idxmin()]:.2f}; pullback {pb_now*100:.1f}%")
cm = cm.assign(marginal=lambda x: x.broke & (x.new_low_depth > -0.02))
print("  broke by < 2%% (double bottom): %s; material breaks: %s" % (
      list(cm[cm.marginal].bear), [(b, round(v*100, 1)) for b, v in zip(cm[cm.broke & ~cm.marginal].bear, cm[cm.broke & ~cm.marginal].new_low_depth)]))
deeper = cm[cm.further_after_marker <= pb_now]
print(f"  past markers with a pullback at least as deep as now ({pb_now*100:.1f}%): {len(deeper)} -> held {int((~deeper.broke).sum())}, "
      f"marginal {int(deeper.marginal.sum())}, material break {int((deeper.broke & ~deeper.marginal).sum())}: {list(deeper.bear)}")
out["marker_now"] = dict(marker=str(F.date()), marker_px=px[F], pullback=pb_now)

# ---------------------------------------------------------------- (6) higher-low base rate
cv = c.values; dd = p["dd52"].values; g = p["gap200"].values
ev = []; t = 250; state = "seek"; rl = rh = None
while t < n:
    x = cv[t]
    if state == "seek":
        if dd[t] <= -0.20 and g[t] < 0 and (rl is None or x < cv[rl]): rl = t
        if rl is not None and x >= 1.15*cv[rl] and t - rl <= 25: state = "rally"; rh = t
        if rl is not None and t - rl > 120 and state == "seek": rl = None
    elif state == "rally":
        if x > cv[rh]: rh = t
        if x < cv[rl]: state = "seek"; rl = t; rh = None
        elif t - rh > 25: state = "seek"; rl = None; rh = None
        elif x <= 0.90*cv[rh]:
            # follow the pullback: running pullback low m; confirmation = close >= 1.05*m while every close stays above the bear low
            m = t; conf = None; u = t
            while u < min(n, t+60):
                if cv[u] < cv[rl]: break
                if cv[u] < cv[m]: m = u
                if cv[u] >= 1.05*cv[m]: conf = u; break
                u += 1
            rec = dict(low=idx[rl].date(), rally_high=idx[rh].date(), rally=cv[rh]/cv[rl]-1, trigger=idx[t].date(), dd_at_low=dd[rl])
            if conf is not None:
                later = cv[conf+1:min(n, conf+253)]
                rec.update(pullback_low=idx[m].date(), pullback_vs_low=cv[m]/cv[rl]-1, confirm=idx[conf].date(),
                           complete=(conf+252) < n, held=not bool((later < cv[rl]).any()),
                           undercut=(later.min()/cv[rl]-1 if (later < cv[rl]).any() else 0.0),
                           max_gain_12m=(later.max()/cv[conf]-1 if len(later) else np.nan))
            else:
                rec.update(confirm=None, complete=True, held=False)
            ev.append(rec); state = "seek"; rl = rh = None
    t += 1
H = pd.DataFrame(ev); H.to_csv("data/higher_low_events.csv", index=False)
hc = H[H.confirm.notna() & H.complete]
fh = hc.copy()
for col in ["rally","pullback_vs_low","undercut","dd_at_low","max_gain_12m"]: fh[col] = (fh[col]*100).round(1)
print("\n(6) 15%+ bounce off a bear low, 10%+ pullback, then a 5% rebound off the pullback low (bear low intact):")
print(fh.to_string())
bust = (pd.to_datetime(hc.low) >= "2000-03-10") & (pd.to_datetime(hc.low) < "2002-10-09")
print(f"  completed: {len(hc)}; held 12 months: {int(hc.held.sum())} ({hc.held.mean()*100:.0f}%)")
print(f"  excluding the 2000-02 bust before its final low: {int((~bust).sum())}; held {int(hc[~bust].held.sum())}")
print(f"  undercut when it failed: median {hc[~hc.held].undercut.median()*100:.1f}%")
print(f"  pullback 0-8%% above the low: n={int((hc.pullback_vs_low < 0.08).sum())}, held {int(hc[hc.pullback_vs_low < 0.08].held.sum())}")
print("  open (now):", H[H.confirm.notna() & ~H.complete].to_dict("records"))
out["higher_low"] = dict(n=len(hc), held=int(hc.held.sum()), n_ex_bust=int((~bust).sum()), held_ex_bust=int(hc[~bust].held.sum()))

# ---------------------------------------------------------------- (6b) after the pattern: a close above the first rally high?
# For each completed case above: scan from the session after the 5% rebound. Breakout = first close above the rally-high
# close before any close below the bear low (within 252 sessions). Held after breakout = no close below the bear low in
# the 252 sessions after the breakout close.
pos = {dd_: i for i, dd_ in enumerate(idx)}
bo = []
for r in H[H.confirm.notna()].itertuples():
    il, ih, ic = pos[pd.Timestamp(r.low)], pos[pd.Timestamp(r.rally_high)], pos[pd.Timestamp(r.confirm)]
    out_ = dict(low=r.low, rally_high=r.rally_high, confirm=r.confirm, pullback_vs_low=r.pullback_vs_low, held=r.held,
                complete=r.complete, breakout=None, ses_to_breakout=np.nan, broke_first=False, held_after=np.nan, complete_after=False)
    for u in range(ic + 1, min(n, ic + 253)):
        if cv[u] < cv[il]: out_["broke_first"] = True; break
        if cv[u] > cv[ih]:
            later = cv[u+1:min(n, u+253)]
            out_.update(breakout=idx[u].date(), ses_to_breakout=u - ic, gap200_at_breakout=g[u],
                        held_after=not bool((later < cv[il]).any()), complete_after=(u + 252) < n,
                        undercut_after=(later.min()/cv[il]-1 if (later < cv[il]).any() else 0.0))
            break
    bo.append(out_)
BO = pd.DataFrame(bo); BO.to_csv("data/breakout_after_higher_low.csv", index=False)
bc = BO[BO.complete & BO.confirm.notna()]
bk = bc[bc.breakout.notna()]
bkc = BO[BO.breakout.notna() & BO.complete_after.astype(bool)]
bust_b = (pd.to_datetime(bkc.low) >= "2000-03-10") & (pd.to_datetime(bkc.low) < "2002-10-09")
fast = bkc[bkc.ses_to_breakout <= 10]
print("\n(6b) after the 5% rebound: close above the first rally high before the low broke?")
print(BO.assign(pullback_vs_low=(BO.pullback_vs_low*100).round(1)).to_string())
print(f"  completed cases: {len(bc)}; breakout first: {len(bk)} (held 12 months from the rebound: {int(bk.held.sum())}); "
      f"low broke first: {int(bc.broke_first.sum())} (held: {int(bc[bc.broke_first].held.sum())})")
print(f"  after the breakout (252 sessions known): {len(bkc)}; low held {int(bkc.held_after.sum())}; outside 2000-02: "
      f"{int((~bust_b).sum())}, held {int(bkc[~bust_b].held_after.sum())}; breakout within 10 sessions: {len(fast)}, held {int(fast.held_after.sum())}")
print(f"  never broke out nor broke within 252 sessions: {int((bc.breakout.isna() & ~bc.broke_first).sum())}")
out["breakout"] = dict(n=len(bc), n_bo=len(bk), held_bo=int(bk.held.sum()), n_broke_first=int(bc.broke_first.sum()),
                       n_after=len(bkc), held_after=int(bkc.held_after.sum()), n_after_xb=int((~bust_b).sum()),
                       held_after_xb=int(bkc[~bust_b].held_after.sum()), n_fast=len(fast), held_fast=int(fast.held_after.sum()))

# ---------------------------------------------------------------- (6c) 20% rallies off a bear-leg low, still below the 200-day
def zz(s, th=0.20):
    piv = []; mode = "up"; hi_i = lo_i = 0; hi = lo = s[0]
    for i in range(1, len(s)):
        x = s[i]
        if mode == "up":
            if x > hi: hi, hi_i = x, i
            if x <= hi*(1-th): piv.append(("P", hi_i)); mode = "down"; lo, lo_i = x, i
        else:
            if x < lo: lo, lo_i = x, i
            if x >= lo*(1+th): piv.append(("T", lo_i, i)); mode = "up"; hi, hi_i = x, i
    return piv
z20 = []
for pv in zz(cv):
    if pv[0] != "T": continue
    lo_i, cf = pv[1], pv[2]                       # leg low, first close 20% above it
    later = cv[cf+1:min(n, cf+253)]
    z20.append(dict(low=idx[lo_i].date(), confirm=idx[cf].date(), ses=cf-lo_i, gap200_at_confirm=g[cf], dd52_at_low=dd[lo_i],
                    complete=(cf + 252) < n, held=not bool((later < cv[lo_i]).any()),
                    undercut=(later.min()/cv[lo_i]-1 if (later < cv[lo_i]).any() else 0.0)))
Z = pd.DataFrame(z20); Z.to_csv("data/rally20_legs.csv", index=False)
zb = Z[(Z.gap200_at_confirm < 0) & Z.complete]
bust_z = (pd.to_datetime(zb.low) >= "2000-03-10") & (pd.to_datetime(zb.low) < "2002-10-09")
print("\n(6c) 20% rally off a 20%-zigzag low, confirmed while still below the 200-day:")
print(Z.assign(gap200_at_confirm=(Z.gap200_at_confirm*100).round(1), dd52_at_low=(Z.dd52_at_low*100).round(1), undercut=(Z.undercut*100).round(1)).to_string())
print(f"  below the 200-day at the 20% mark, 12 months known: {len(zb)}; low held {int(zb.held.sum())}; outside 2000-02: "
      f"{int((~bust_z).sum())}, held {int(zb[~bust_z].held.sum())}; undercut when it failed, median {zb[~zb.held].undercut.median()*100:.1f}%")
out["rally20"] = dict(n=len(zb), held=int(zb.held.sum()), n_xb=int((~bust_z).sum()), held_xb=int(zb[~bust_z].held.sum()),
                      undercut_med=float(zb[~zb.held].undercut.median()))

# ---------------------------------------------------------------- (7) levels (plain SOXX)
cl = soxx["Close"]
prior10 = cl.iloc[-10:].max()
lv = dict(close=cl[d], closing_low=cl.loc["2026-10-01":].min(), intraday_low=soxx["Low"].loc["2026-10-01":].min(),
          higher_low=cl.loc["2026-12-04":].min(), rally_high=cl.loc["2026-11-20":"2026-12-14"].max(),
          new_high=cl.loc["2026-11-20":].max(), new_high_date=str(cl.loc["2026-11-20":].idxmax().date()), prior10_high=prior10,
          sma50=cl.rolling(50).mean()[d], sma200=cl.rolling(200).mean()[d], dec_line=cur["SOXX"]["dec_line"],
          march_low=cl.loc["2026-03-01":"2026-04-30"].min(), five_nov_low=cl.loc["2026-11-05"], eleven_nov_high=cl.loc["2026-11-11"])
# weekly RSI at the next weekly close: plain close needed for wRSI 35 / 30 / 50 (dividend-adjusted series equals plain
# after the 15/12 ex-date). If ASOF ends its week, the next weekly close is a new point; otherwise it replaces this week's.
wad = weekly_close(soxx["Adj Close"])
NYSE_HOL = ["2026-12-25", "2027-01-01", "2027-01-18", "2027-02-15"]
fwd = pd.bdate_range(d + pd.Timedelta(days=1), d + pd.Timedelta(days=40), freq="C", holidays=NYSE_HOL)
week_done = fwd[0].to_period("W-FRI") != d.to_period("W-FRI")
next_wk = fwd[fwd.to_period("W-FRI") == (fwd[0] if week_done else d).to_period("W-FRI")][-1]
lv["next_weekly_close"] = str(next_wk.date()); lv["week_complete"] = bool(week_done); lv["next_session"] = str(fwd[0].date())
def wrsi_if(x):
    s = wad.copy()
    if week_done: s.loc[next_wk] = x
    else: s.iloc[-1] = x
    return rsi_wilder(s).iloc[-1]
def solve(target, lo=40, hi=400):
    for _ in range(80):
        mid = (lo+hi)/2
        if wrsi_if(mid) < target: lo = mid
        else: hi = mid
    return (lo+hi)/2
lv["wrsi35_next"] = solve(35); lv["wrsi30_next"] = solve(30); lv["wrsi50_next"] = solve(50)
print("\n(7) levels:", {k: (round(v, 2) if isinstance(v, float) else v) for k, v in lv.items()})
out["levels"] = lv
json.dump(out, open("data/now_summary.json", "w"), default=str, indent=1)
