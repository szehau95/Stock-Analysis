"""
05_lows.py
What each final low looked like (house catalogue, 16 sell-offs of 20%+), measured consistently:
  wrsi_low   : weekly RSI(14) in the week of the final low (Friday close)
  wrsi_min   : lowest weekly RSI from the peak to 10 sessions after the low (the 20 Nov deck's column)
  rsi_low    : daily RSI(14) on the low close;  rsi_min10: lowest daily RSI within +/-10 sessions
  gap200     : close vs 200-day on the low;  vix_max: highest VIX close within +/-10 sessions of the low
  vix_ts     : highest VIX/VIX3M within +/-10 sessions (2006+);  bvol: highest stock-volume ratio within -5..+1 sessions
  br200      : % of basket above its 200-day on the low;  brlows: highest % of basket at 52-week lows within +/-10
  div_d      : bullish daily RSI divergence within 10 sessions before the low (lower low, higher RSI)
  div_w      : weekly divergence: the low is a lower close than the bear's earlier weekly-RSI low, with a higher weekly RSI
  shape      : 'retest' if an earlier low within the bear came with a lower weekly RSI (div_w), else 'capitulation'
"""
import sys; sys.path.insert(0, "scripts")
import numpy as np, pandas as pd
from common import weekly_close, rsi_wilder
p = pd.read_csv("data/panel.csv", index_col=0, parse_dates=True)
S = pd.read_csv("data/signals.csv", index_col=0, parse_dates=True)
A = pd.read_csv("data/episodes_house.csv", parse_dates=["peak","low"])
c = p["close"]; idx = c.index
wc = weekly_close(c); wr = rsi_wilder(wc)
def win(d, a, b):
    i = idx.get_loc(d); return idx[max(0, i+a)], idx[min(len(idx)-1, i+b)]
rows = []
for _, a in A.iterrows():
    pk, lo = a.peak, a.low
    w_wk = wr[wr.index >= lo].iloc[0]                                   # Friday of the low week
    w_low = wr.loc[lo - pd.Timedelta(days=14): lo + pd.Timedelta(days=14)].min()   # lowest weekly reading within 2 weeks
    end10 = win(lo, 0, 10)[1]
    wmin = wr.loc[pk:end10].min(); wmin_d = wr.loc[pk:end10].idxmin()
    l10, r10 = win(lo, -10, 10); l5, r1 = win(lo, -5, 1)
    # weekly divergence: an earlier weekly-RSI low in the bear with a higher price than the final low
    div_w = (wmin_d < lo - pd.Timedelta(days=6)) and (c[wmin_d] > c[lo]) and (w_low > wmin + 2)
    rows.append(dict(episode=a.episode, peak=pk.date(), low=lo.date(), fall=a.fall, smh_fall=a.smh_fall,
        wrsi_low=w_low, wrsi_week=w_wk, wrsi_min=wmin, wrsi_min_date=wmin_d.date(), rsi_low=p.loc[lo,"rsi"], rsi_min10=p.loc[l10:r10,"rsi"].min(),
        gap200=p.loc[lo,"gap200"], vix_max=p.loc[l10:r10,"vix"].max(), vix_ts=p.loc[l10:r10,"vix_ts"].max(),
        bvol=p.loc[l5:r1,"bvol_ratio"].max(), br200=p.loc[lo,"br_above200"], brlows=p.loc[l10:r10,"br_newlow"].max(),
        div_d=bool(S.loc[win(lo,-10,0)[0]:lo,"rsidiv"].astype(bool).any()), div_w=bool(div_w),
        baa=p.loc[lo,"baa10y"], dd52=p.loc[lo,"dd52"]))
L = pd.DataFrame(rows)
L["shape"] = np.where(L.div_w, "retest (weekly RSI held above its earlier low)", "one-shot washout")
L.to_csv("data/lows_table.csv", index=False)
pd.set_option("display.width", 260)
f = L.copy()
for col in ["fall","smh_fall","gap200","dd52"]: f[col] = (f[col]*100).round(1)
for col in ["wrsi_low","wrsi_min","rsi_low","rsi_min10","vix_max","br200","brlows"]: f[col] = f[col].round(1)
for col in ["vix_ts","bvol","baa"]: f[col] = f[col].round(2)
print(f.drop(columns=["shape"]).to_string())
L20 = L[L.fall <= -0.20]
big = L[L.fall <= -0.30]
print("\n30%%+ bears (n=%d): weekly RSI in the week of the low: %s" % (len(big), sorted(big.wrsi_low.round(1).tolist())))
print("  median wrsi_low %.1f | median wrsi_min %.1f | gap200 median %.1f%% | VIX max median %.1f" % (big.wrsi_low.median(), big.wrsi_min.median(), big.gap200.median()*100, big.vix_max.median()))
print("20%%+ bears (n=%d): wrsi_low median %.1f, range %.1f-%.1f; above 35: %s; weekly divergence at the low in %d" % (len(L20), L20.wrsi_low.median(), L20.wrsi_low.min(), L20.wrsi_low.max(), list(L20[L20.wrsi_low>35].episode), L20.div_w.sum()))
