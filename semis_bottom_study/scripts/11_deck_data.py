"""
11_deck_data.py
Collects every number the deck shows into deck/deck_data.json, so the slide builder (deck/build_deck.js) types no
figures by hand. Text that carries numbers is composed here from the data files.
"""
import sys; sys.path.insert(0, "scripts")
import json, re
from decimal import Decimal, ROUND_HALF_UP
import numpy as np, pandas as pd
from common import load, rsi_wilder, weekly_close, ASOF

M = "\u2212"                                          # typographic minus
def num(x, d=1, sign=False, pct=False):
    if x is None or (isinstance(x, float) and np.isnan(x)): return "n/a"
    q = Decimal(repr(float(abs(x)))).quantize(Decimal(1).scaleb(-d), rounding=ROUND_HALF_UP)
    s = f"{q:,.{d}f}"
    if x < 0 and float(s.replace(",", "")) != 0: s = M + s
    elif sign and x > 0: s = "+" + s
    return s + ("%" if pct else "")
def pc(x, d=1, sign=True): return num(x*100, d, sign, True)
def hr(x, d=0):                      # numeric rounding, half away from zero (Python's hr() is half-to-even on the binary value)
    q = Decimal(repr(float(x))).quantize(Decimal(1).scaleb(-d), rounding=ROUND_HALF_UP)
    return int(q) if d == 0 else float(q)
def dt(d): return pd.Timestamp(d).strftime("%d/%m/%Y")
def dshort(d): return pd.Timestamp(d).strftime("%d/%m")
def nm_(e): return re.sub(r"(\d{4})-(\d{2})", "\\1–\\2", e).replace("Jul-Aug", "Jul–Aug").replace("US-Iran", "US–Iran")
def runs_of(dates, index):           # consecutive sessions -> [(first, last), ...]
    pos = [index.get_loc(pd.Timestamp(x)) for x in dates]; out_ = []
    for k, i in enumerate(pos):
        if k and i == pos[k-1] + 1: out_[-1][1] = dates[k]
        else: out_.append([dates[k], dates[k]])
    return out_
def span(a, b):                       # 24/11 and 25/11 -> 24–25/11; 27/11 and 18/12 -> 27/11–18/12
    a, b = pd.Timestamp(a), pd.Timestamp(b)
    if a == b: return dshort(a)
    return f"{a.day:02d}–{dshort(b)}" if a.month == b.month else f"{dshort(a)}–{dshort(b)}"

p = pd.read_csv("data/panel.csv", index_col=0, parse_dates=True)
S = pd.read_csv("data/signals.csv", index_col=0, parse_dates=True)
A = pd.read_csv("data/episodes_house.csv", parse_dates=["peak","low","recovered","smh_peak","smh_low"])
L = pd.read_csv("data/lows_table.csv", parse_dates=["peak","low"])
T = pd.read_csv("data/scoreboard.csv").set_index("key")
TS = pd.read_csv("data/smh_scoreboard.csv").set_index("key")
AU = pd.read_csv("data/audit.csv")
NOW = json.load(open("data/now_summary.json"))
R = pd.read_csv("data/now_vs_past_lows.csv").set_index("key")
TL = pd.read_csv("data/now_signal_timeline.csv").set_index("key")
H = pd.read_csv("data/higher_low_events.csv", parse_dates=["low","confirm"])
G = pd.read_csv("data/base_rate_sensitivity.csv")
MK = pd.read_csv("data/marker_outcomes.csv", parse_dates=["marker","pre_low","final_low"])
FP = pd.read_csv("data/first_pullback.csv")
D10 = pd.read_csv("data/declines10_semis.csv"); D10s = pd.read_csv("data/declines10_SMH.csv")
c = p["close"]; idx = c.index
soxx = load("SOXX"); px = soxx["Close"]; smh = load("SMH"); vix = load("^VIX")["Close"]
cur = NOW["current"]; X = cur["SOXX"]; Y = cur["SMH"]; LV = NOW["levels"]
NEXT, NEXT_WK = pd.Timestamp(LV["next_session"]), pd.Timestamp(LV["next_weekly_close"])
NEW_HI_D = pd.Timestamp(LV["new_high_date"])
out = {"asof": dt(ASOF), "asof_short": dshort(ASOF), "next_session": dshort(NEXT), "next_weekly": dshort(NEXT_WK)}

# ------------------------------------------------------------------ audit
vc = AU.verdict.value_counts().to_dict()
out["audit_counts"] = {k: int(vc.get(k, 0)) for k in ["Right","Rounding","Updated","Method","Wrong","Not reproduced"]}
out["audit_total"] = int(len(AU))
big = L[L.fall <= -0.30].copy()
lab = {"1995-96 chip glut":"1995–96","1996 tech sell-off":"1996","1997-98 Asian crisis / LTCM":"1997–98","2000-02 dot-com bust":"2000–02",
       "2004 inventory correction":"2004","2007-09 financial crisis":"2007–09","2011 quake / US downgrade":"2011","2020 Covid crash":"2020",
       "2022 rate-hike bear":"2022","2024-25 AI doubts + tariffs":"2024–25"}
out["rsi_chart"] = {"labels": [lab[e] for e in big.episode], "bear_min": [hr(v, 1) for v in big.wrsi_min],
                    "at_low": [hr(v, 1) for v in big.wrsi_low], "now": hr(float(p.loc["2026-11-20","wrsi"]), 1),
                    "median_at_low": hr(float(big.wrsi_low.median()), 1), "median_bear_min": hr(float(big.wrsi_min.median()), 1),
                    "below_now": int((big.wrsi_low < p.loc["2026-11-20","wrsi"]).sum()),
                    "min_at_low": hr(float(big.wrsi_low.min()), 1), "max_at_low": hr(float(big.wrsi_low.max()), 1),
                    "smh_now": hr(float(rsi_wilder(weekly_close(load("SMH")["Adj Close"])).loc[:"2026-11-20"].iloc[-1]), 1)}
a9798 = L.set_index("episode").loc["1997-98 Asian crisis / LTCM"]
out["rsi_9798"] = {"bear_min": hr(float(a9798.wrsi_min), 1), "bear_min_date": dt(a9798.wrsi_min_date), "at_low": hr(float(a9798.wrsi_low), 1),
                   "low": dt(a9798.low)}

# ------------------------------------------------------------------ catalogue (house list + now)
def back_label(rec, lo):
    if pd.isna(rec): return "Not yet"
    days = (rec - lo).days
    span = f"{days} days" if days < 30 else (f"{hr(days/30.4375)} mo" if days < 335 else f"{days/365.25:.1f} yrs")
    return f"{dt(rec)} ({span})"
LL = L.set_index("episode"); rows = []
for _, a in A.iterrows():
    i_lo = idx.get_loc(a.low); end10 = idx[min(len(idx)-1, i_lo+10)]
    smh_f = "n/a" if pd.isna(a.smh_fall) else pc(a.smh_fall, 1)
    rows.append([nm_(a.episode), f"{dt(a.peak)} → {dt(a.low)}", pc(a.fall, 1), smh_f,
                 str(int(a.sessions)), num(vix.loc[a.peak:end10].max(), 1), num(LL.loc[a.episode, "wrsi_min"], 1),
                 num(LL.loc[a.episode, "wrsi_low"], 1), pc(p.loc[a.low, "gap200"], 1), back_label(a.recovered, a.low), bool(a.fall <= -0.30)])
hi_d = pd.Timestamp(X["high_date"]); lo_d = pd.Timestamp("2026-11-20"); top = pd.Timestamp("2026-10-05")
smh_cl = smh["Close"]
vpk_now = vix.loc[hi_d:"2026-12-04"].max()
wr_now = float(p.loc["2026-11-20","wrsi"])
rows.append(["2026, from the 22/06 high", f"{dt(hi_d)} → {dt(lo_d)}", pc(px[lo_d]/px[hi_d]-1, 1), pc(smh_cl[lo_d]/smh_cl.loc["2026-01-01":].max()-1, 1),
             str(idx.get_loc(lo_d)-idx.get_loc(hi_d)), num(vpk_now, 1), num(wr_now, 1), num(wr_now, 1), pc(p.loc[lo_d, "gap200"], 1), "Not yet", "now"])
rows.append(["2026, from the 05/10 top", f"{dt(top)} → {dt(lo_d)}", pc(px[lo_d]/px[top]-1, 1), pc(smh_cl[lo_d]/smh_cl.loc["2026-09-01":"2026-10-31"].max()-1, 1),
             str(idx.get_loc(lo_d)-idx.get_loc(top)), num(vix.loc[top:"2026-12-04"].max(), 1), num(wr_now, 1), num(wr_now, 1),
             pc(p.loc[lo_d, "gap200"], 1), "Not yet", "now"])
out["catalogue"] = rows
falls = A.fall; out["cat_stats"] = {"median_fall": pc(falls.median(), 0), "median_sessions": int(A.sessions.median()),
    "n_43": int((falls <= -0.4348).sum()), "n_107": int((A.sessions >= 107).sum()), "n": len(A)}

# ------------------------------------------------------------------ declines (10% swings) and depth odds
bins = [10, 15, 20, 30, 40, 50, 101]; labels = ["10–15%","15–20%","20–30%","30–40%","40–50%","50%+"]
def buckets(D):
    d = D[~D.open]; b = pd.cut(-d.fall*100, bins, right=False, labels=labels); return [int(x) for x in b.value_counts().sort_index().values], len(d)
sb, sn = buckets(D10); mb, mn = buckets(D10s)
out["declines"] = {"labels": labels, "semis": sb, "smh": mb, "n_semis": sn, "n_smh": mn,
                   "share_under20": hr((sb[0]+sb[1])/sn*100), "n20": sum(sb[2:]), "n30": sum(sb[3:]),
                   "median_ses": {lbl: int(v) for lbl, v in D10[~D10.open].assign(b=pd.cut(-D10[~D10.open].fall*100, bins, right=False, labels=labels))
                                  .groupby("b", observed=True).sessions.median().items()}}
deep = A[A.fall <= -0.30].sort_values("fall")
depth_now = px[lo_d]/px[hi_d]-1
out["depth_odds"] = [[nm_(e), pc(f, 1), pc((1+f)/(1+depth_now)-1, 0) if f <= depth_now else "Stopped short", num(px[lo_d]*(1+f)/(1+depth_now), 0) if f <= depth_now else "—"]
                     for e, f in zip(deep.episode, deep.fall)]

# ------------------------------------------------------------------ readings at the lows
spec = [("wrsi_low", "Weekly RSI (lowest within 2 weeks)", 1, "", "lower"), ("rsi_low", "Daily RSI on the low", 1, "", "lower"),
        ("gap200", "Close vs 200-day", 1, "pct", "lower"), ("vix_max", "VIX high within 10 sessions", 1, "", "higher"),
        ("br200", "Chip stocks above 200-day", 0, "%", "lower"), ("brlows", "Chip stocks at 52-week lows", 0, "%", "higher"),
        ("bvol", "Chip-stock $ volume vs 50-day", 2, "x", "higher"), ("baa", "Baa − 10-yr Treasury spread", 2, "", "higher"),
        ("dd52", "Close vs 52-week high", 1, "pct", "lower")]
def _n(k, c): return int(R.loc[k, c])
N20 = int(R.loc["baa", "n20"])
reads = {"wrsi_low": f"Less washed out than {_n('wrsi_low','more_extreme20')} of {_n('wrsi_low','n20')}", "rsi_low": "Typical",
         "gap200": f"Typical; shallower than {_n('gap200','more_extreme30')} of {_n('gap200','n30')} big bears",
         "vix_max": "Typical", "br200": "Near the usual washout", "brlows": "Not comparable: the spring surge lifted 52-week lows",
         "bvol": f"Heavier than {_n('bvol','n20') - _n('bvol','more_extreme20')} of {_n('bvol','n20')}: capitulation-like",
         "baa": f"No credit stress (calmer than {_n('baa','more_extreme20')} of {_n('baa','n20')})",
         "dd52": f"Deep: {_n('dd52','more_extreme20')} of {_n('dd52','n20')} deeper"}
assert _n("rsi_low", "more_extreme20") in range(4, 13) and _n("vix_max", "more_extreme20") in range(4, 13)  # "Typical" = middle of the range
rr = []
for k, nm, d, u, w in spec:
    r = R.loc[k]
    f = (lambda v: pc(v, d, True)) if u == "pct" else (lambda v: num(v, d) + ("%" if u == "%" else ("×" if u == "x" else "")))
    rr.append([nm, f(r.now_20nov), f"{f(r.med20)}  ({f(r.min20)} to {f(r.max20)})", f(r.med30),
               f"{int(r.more_extreme20)} of {int(r.n20)}", f"{int(r.more_extreme30)} of {int(r.n30)}", reads[k]])
out["readings"] = rr

# ------------------------------------------------------------------ scoreboard (semis 20 bears; SMH 14 bears)
order = ["wrsi35","br_u200_10","wrsi30","vix35","vix40","vixfade","capvol_etf","capvol","marker","br_lows50","gap25","rsi25",
         "rsidiv","ftd","thrust8","vix_inv","br_thrust","above50","above200"]
names = {"wrsi35":"Weekly RSI < 35","br_u200_10":"Breadth: ≤10% of chip stocks above 200-day","wrsi30":"Weekly RSI < 30","vix35":"VIX 35+",
         "vix40":"VIX 40+","vixfade":"VIX fading from a 30+ peak","capvol_etf":"Capitulation volume (ETF 2×, down day)",
         "capvol":"Capitulation volume (chip stocks 2×)","marker":"Checklist bottom marker","br_lows50":"Breadth: 50%+ at 52-week lows",
         "gap25":"25% below the 200-day","rsi25":"Daily RSI < 25","rsidiv":"Bullish RSI divergence","ftd":"Follow-through day (+2.5%)",
         "thrust8":"Up 8%+ in a day","vix_inv":"VIX above VIX3M","br_thrust":"Breadth thrust (≤15% → 75%+ above 50-day)",
         "above50":"Reclaim the 50-day","above200":"Reclaim the 200-day"}
smh_key = {"capvol_etf": "capvol", "capvol": "capvol_stocks"}
sbr = []
for k in order:
    t = T.loc[k]; s_ = TS.loc[smh_key.get(k, k)]
    new = k in ("br_u200_10", "br_lows50", "capvol", "br_thrust", "thrust8", "vix_inv", "vix35", "above50")
    sbr.append([names[k] + (" *" if new else ""), t.fired.split()[0], str(int(t.within10)), num(t.ses_med, 0), pc(t.above_med, 0, False),
                pc(t.further_med, 0), pc(t.worst, 0), pc(t.r252, 0), f"{s_.fired.split()[0]} / {int(s_.within10)}"])
out["scoreboard"] = sbr

# ------------------------------------------------------------------ now snapshot
def g(v, d=2): return num(v, d)
nv = cur["NVDA"]; q = cur["QQQ"]; br = cur["breadth"]
out["snapshot"] = [
 [f"Close, {dt(ASOF)}", g(X["close"]), g(Y["close"])],
 ["vs 2026 high (22/06)", f"{pc(X['off_high'])} (high {g(X['high'])})", f"{pc(Y['off_high'])} (high {g(Y['high'])})"],
 ["vs 20/11 closing low", f"{pc(X['from_low'])} (low {g(X['low'])})", f"{pc(Y['from_low'])} (low {g(Y['low'])})"],
 [f"Intraday low, {dshort(X['intraday_low_date'])}", g(X["intraday_low"]), g(Y["intraday_low"])],
 ["50-day average", f"{g(X['sma50'])} ({pc(X['gap50'])})", f"{g(Y['sma50'])} ({pc(Y['gap50'])})"],
 ["200-day average", f"{g(X['sma200'])} ({pc(X['gap200'])})", f"{g(Y['sma200'])} ({pc(Y['gap200'])})"],
 ["December bear-switch line", f"{g(X['dec_line'])} ({pc(X['gap_dec_line'])})", f"{g(Y['dec_line'])} ({pc(Y['gap_dec_line'])})"],
 ["Daily RSI (14)", num(X["rsi"], 1), num(Y["rsi"], 1)],
 [f"Weekly RSI: {dshort(X['wrsi_prev_date'])} · {dshort(X['wrsi_now_date'])}" + ("" if LV["week_complete"] else " (so far)"),
  f"{num(X['wrsi_prev'],1)} · {num(X['wrsi_now'],1)}", f"{num(Y['wrsi_prev'],1)} · {num(Y['wrsi_now'],1)}"],
 ["Weekly RSI at the 20/11 low", num(wr_now, 1), num(out["rsi_chart"]["smh_now"], 1)]]
vinv = S["vix_inv"].astype(bool).loc["2026-10-05":ASOF]; vinv = vinv[vinv]
bnl = p.br_newlow.loc["2026-10-05":ASOF]
FRED_LAST = pd.read_csv("data/fred_baa10y.csv").dropna().iloc[-1]
baa_d = pd.Timestamp(FRED_LAST.iloc[0])
out["snapshot2"] = [
 ["VIX", f"{num(cur['VIX']['close'], 2)} (peak {num(cur['VIX']['peak'], 2)} on {dshort(cur['VIX']['peak_date'])})"],
 ["VIX / VIX3M", f"{num(cur['VIX']['vix_ts'], 2)} (above 1.00 on {len(vinv)} days since 05/10, last {dshort(vinv.index[-1])})"],
 ["Chip stocks above 50-day · 200-day", f"{num(br['above50'],0)}% · {num(br['above200'],0)}%  (20/11: {num(br['above50_at_low'],0)}% · {num(br['above200_at_low'],0)}%)"],
 ["Chip stocks at 52-week lows", f"{num(br['newlow'],0)}%  (peak {num(bnl.max(),0)}% on {dshort(bnl.idxmax())}; 20/11: {num(br['newlow_at_low'],0)}%)"],
 ["Baa − 10-yr Treasury spread", f"{num(float(FRED_LAST.iloc[1]), 2)} pts on {dshort(baa_d)} ({N20} past lows: median {num(R.loc['baa','med20'], 2)})"],
 ["SOX 20-day volatility", f"{num(cur['vol20']['now'],0)}% (20/11: {num(cur['vol20']['at_low'],0)}%; since 1995: {num(p.vol20.loc['1995-01-01':ASOF].mean(),0)}%)"],
 ["Nvidia", f"{num(nv['close'], 2)}, {pc(nv['off_high'])} from {num(nv['high'], 2)} ({dshort(nv['high_date'])})"],
 ["QQQ vs its December line", f"{num(q['close'], 2)} vs {num(q['dec_line'], 2)} ({pc(q['gap_dec_line'])})"]]

# ------------------------------------------------------------------ 2026 path chart
cl = px.loc["2026-01-02":ASOF]; s50 = px.rolling(50).mean().loc[cl.index]; s200 = px.rolling(200).mean().loc[cl.index]
out["path"] = {"labels": [d.strftime("%d/%m") for d in cl.index], "close": [hr(v, 2) for v in cl],
               "sma50": [hr(v, 2) for v in s50], "sma200": [hr(v, 2) for v in s200]}
# path events: text composed after the facts below (needs the daily moves); filled further down

# ------------------------------------------------------------------ bear-switch lines: 9-month average of month-end closes
me_ = px.resample("ME").last(); NOV_LINE = float(me_.loc["2026-02":"2026-10"].mean()); DEC_LINE = float(me_.loc["2026-03":"2026-11"].mean())
assert abs(DEC_LINE - X["dec_line"]) < 0.01
# ------------------------------------------------------------------ calendar and daily moves used in the text
NYSE_HOL = ["2026-12-25", "2027-01-01", "2027-01-18", "2027-02-15"]
FWD = pd.bdate_range(ASOF + pd.Timedelta(days=1), "2027-03-31", freq="C", holidays=NYSE_HOL)   # sessions after ASOF
def session_plus(d, k):                     # the k-th session after d (d inside the data or the forward calendar)
    allidx = c.index.append(FWD); return allidx[allidx.get_loc(pd.Timestamp(d)) + k]
sox = load("^SOX")["Close"]; sr = sox.pct_change(); xr = px.pct_change(); nvda = load("NVDA")["Close"]
# ------------------------------------------------------------------ checklist now: the 20/11 deck's 11 signs, then 7 added
def fired_list(k):                     # sessions on which signal k fired since the 05/10 top
    f = S[k].astype(bool).loc["2026-10-05":ASOF]; return list(f[f].index)
def fired(k):                          # dates since 05/10, consecutive sessions joined (24–25/11)
    return ", ".join(span(a, b) for a, b in runs_of(fired_list(k), idx))
pl = px.loc[:ASOF]; cl0 = float(pl.iloc[-1]); vv = soxx["Volume"].loc[:ASOF]
trig = {"sma50": pl.iloc[-49:].sum()/49, "sma200": pl.iloc[-199:].sum()/199, "gap25": 0.75*pl.iloc[-199:].sum()/199.25,
        "capvol_shares": 2*vv.iloc[-49:].sum()/48}
def rsi_next(x):                                   # daily RSI if the next close is x (series is dividend-adjusted; = plain from 15/12)
    s_ = pd.concat([c, pd.Series([x], index=[c.index[-1] + pd.Timedelta(days=1)])]); return float(rsi_wilder(s_).iloc[-1])
lo_, hi_ = 50.0, cl0
for _ in range(60):
    mid = (lo_ + hi_)/2
    if rsi_next(mid) < 25: lo_ = mid
    else: hi_ = mid
trig["rsi25"] = lo_
def last_fire(k, before=None):
    f = S[k].astype(bool).loc[:before or ASOF]; f = f[f]; return f.index[-1] if len(f) else None
below200_since = c.index[(c <= p.sma200)][-1] if False else None
run = (c > p.sma200).loc[:ASOF]; below200_since = run[run].index[-1]          # last close above the 200-day
b50 = p.br_above50.loc[:ASOF]; last_le15 = b50[b50 <= 15].index[-1]
ses_since_le15 = len(c.loc[last_le15:ASOF]) - 1
rsi_lo = p.rsi.loc["2026-10-05":ASOF]
TT = T.copy()
def past(k): t = TT.loc[k]; return f"{int(t.within10)} of {t.fired.split()[0]}"
vr_now = float(p.soxx_vol_ratio.loc[ASOF]); bv_now = float(p.bvol_ratio.loc[ASOF])
ftd_d = fired_list("ftd"); ftd_ok = [x for x in ftd_d if x > lo_d]; ftd_bad = [x for x in ftd_d if x <= lo_d]
ftd_txt = ", ".join(dshort(x) for x in ftd_ok) + (f" ({', '.join(dshort(x) for x in ftd_bad)} failed)" if ftd_bad else "")
ck = [
 ["H", "ORIG"],
 ["Capitulation volume, SOXX (2×, down day)", "Yes", fired("capvol_etf"), f"{num(vr_now, 2)}×", "Already fired", past("capvol_etf")],
 ["Bullish RSI divergence", "Yes", fired("rsidiv"), f"Daily RSI {num(X['rsi'],1)}", "Already fired", past("rsidiv")],
 ["40%+ below the 52-week high", "Yes", fired("dd40"), pc(X['close']/X['high']-1), "Already fired", past("dd40")],
 ["Weekly RSI < 35", "No", f"Low {num(wr_now,1)} on 20/11 (SMH {num(out['rsi_chart']['smh_now'],1)})", f"{num(X['wrsi_now'],1)} (week to {dshort(X['wrsi_now_date'])})", f"{dshort(NEXT_WK)} close ≤ {num(LV['wrsi35_next'], 2)}", past("wrsi35")],
 ["Weekly RSI < 30", "No", f"Low {num(wr_now,1)} on 20/11", f"{num(X['wrsi_now'],1)} (week to {dshort(X['wrsi_now_date'])})", f"{dshort(NEXT_WK)} close ≤ {num(LV['wrsi30_next'], 2)}", past("wrsi30")],
 ["Daily RSI < 25", "No", f"Low {num(rsi_lo.min(),1)} on {dshort(rsi_lo.idxmin())}", num(X['rsi'],1), f"{dshort(NEXT)} close ≤ {num(trig['rsi25'], 2)}", past("rsi25")],
 ["25% below the 200-day", "No", f"Low {pc(px[lo_d]/px.rolling(200).mean()[lo_d]-1)} on 20/11", pc(X['gap200']), f"{dshort(NEXT)} close ≤ {num(trig['gap25'], 2)}", past("gap25")],
 ["VIX 35+ (40+)", "Yes", f"{fired('vix35')} ({num(cur['VIX']['peak'], 2)}); 40+ not reached", num(cur['VIX']['close'], 2), "VIX close ≥ 40 for 40+", f"{past('vix35')} (40+: {past('vix40')})"],
 ["VIX fading 25%+ from a 30+ peak", "Yes", fired("vixfade"), f"{pc(cur['VIX']['close']/cur['VIX']['peak']-1, 0)} from the peak", "Already fired", past("vixfade")],
 ["Checklist bottom marker", "Yes", fired("marker"), f"Armed to {dt(session_plus('2026-11-20', 29))}", f"{dshort(NEXT)} close > {num(LV['prior10_high'], 2)} re-fires", past("marker")],
 ["Bear switch off (month-end close ≥ line)", "No", f"November close {num(X['nov_close'], 2)} < line {num(NOV_LINE, 2)}", f"December line {num(X['dec_line'], 2)} ({pc(X['gap_dec_line'])})", f"31/12 close ≥ {num(X['dec_line'], 2)}", "Confirms trend"],
 ["H", "ADDED"],
 ["Capitulation volume, chip stocks (2× $ volume)", "Yes", fired("capvol"), f"{num(bv_now, 2)}×", "Already fired", past("capvol")],
 ["Breadth: ≤10% of chip stocks above 200-day", "Yes", fired("br_u200_10"), f"{num(br['above200'],0)}% above", "Already fired", past("br_u200_10")],
 ["SOX up 8%+ in a day", "Yes", f"{fired('thrust8')} ({', '.join(pc(sr[x], 2) for x in fired_list('thrust8'))})", f"{pc(sr[ASOF], 2)} on {dshort(ASOF)}", "Already fired", past("thrust8")],
 ["Follow-through day (+2.5%, day 4–10)", "Yes", ftd_txt, f"None since {dshort(fired_list('ftd')[-1])}", "Already fired", past("ftd")],
 ["Reclaim the 50-day", "No", f"Last fired {dshort(last_fire('above50'))}", f"{num(X['sma50'], 2)} ({pc(X['gap50'])})", f"{dshort(NEXT)} close > {num(trig['sma50'], 2)}", past("above50")],
 ["Reclaim the 200-day", "No", f"Below since {dshort(below200_since + pd.offsets.BDay(1))}", f"{num(X['sma200'], 2)} ({pc(X['gap200'])})", f"{dshort(NEXT)} close > {num(trig['sma200'], 2)}", past("above200")],
 ["Breadth thrust (≤15% → 75%+ above 50-day)", "No", f"Last fired {dshort(last_fire('br_thrust'))}", f"{num(br['above50'],0)}% above 50-day", f"75%+ by {dshort(session_plus(last_le15, 14))}", past("br_thrust")]]
rows_ = [r for r in ck if r[0] != "H"]
orig_keys = ["capvol_etf", "rsidiv", "dd40", "wrsi35", "wrsi30", "rsi25", "gap25", "vix35", "vixfade", "marker"]
by_2011 = sum(1 for k in orig_keys if isinstance(TL.loc[k].first, str) and pd.Timestamp(TL.loc[k].first) <= lo_d)
n_orig = sum(r[1] == "Yes" for r in rows_[:11]); n_add = sum(r[1] == "Yes" for r in rows_[11:])
ck[0] = ["H", f"The 20/11 deck's checklist: {n_orig} of 11 now ({by_2011} on 20/11)"]
ck[12] = ["H", f"Added in this study: {n_add} of {len(rows_) - 11}"]
out["checklist"] = ck
out["checklist_n"] = [sum(r[1] == "Yes" for r in rows_), len(rows_)]
out["checklist_orig_n"] = [sum(r[1] == "Yes" for r in rows_[:11]), 11]
out["checklist_trig"] = {k: hr(float(v), 2) for k, v in trig.items()}
out["checklist_meta"] = {"last_le15": dt(last_le15), "ses_since_le15": ses_since_le15, "below200_last_above": dt(below200_since)}

# ------------------------------------------------------------------ retest scatter and base rates
hc = H[H.confirm.notna() & (H.complete == True)].copy()
bust = (hc.low >= "2000-03-10") & (hc.low < "2002-10-09")
out["scatter"] = {"held": [[hr(r.rally*100, 1), hr(r.pullback_vs_low*100, 1)] for r in hc[hc.held == True].itertuples()],
                  "broke": [[hr(r.rally*100, 1), hr(r.pullback_vs_low*100, 1)] for r in hc[hc.held == False].itertuples()]}
o = H[H.confirm.notna() & (H.complete == False)].iloc[0]
out["scatter"]["now"] = [[hr(o.rally*100, 1), hr(o.pullback_vs_low*100, 1)]]
near = hc.pullback_vs_low < 0.08
fails = hc[hc.held == False]
GV, GX, GN = G.held/G.n*100, G.held_xb/G.n_xb*100, G.held_near/G.n_near*100   # exact rates per variant (CSV columns are pre-rounded)
out["base"] = {"n": len(hc), "held": int(hc.held.sum()), "pct": hr(hc.held.mean()*100),
               "n_xb": int((~bust).sum()), "held_xb": int(hc[~bust].held.sum()), "pct_xb": hr(hc[~bust].held.mean()*100),
               "n_near": int(near.sum()), "held_near": int(hc[near].held.sum()), "pct_near": hr(hc[near].held.mean()*100),
               "n_near_xb": int((near & ~bust).sum()), "held_near_xb": int(hc[near & ~bust].held.sum()),
               "var_lo": hr(GV.min()), "var_hi": hr(GV.max()), "var_med": hr(GV.median()),
               "var_xb_lo": hr(GX.min()), "var_xb_hi": hr(GX.max()),
               "var_near_med": hr(GN.median()), "var_near_lower_all": bool((GN < GV).all()),
               "n_var": len(G), "undercut_med": pc(fails.undercut.median(), 1), "undercut_med_xb": pc(fails[~bust[fails.index]].undercut.median(), 1),
               "now_rally": pc(o.rally, 1), "now_pull": pc(o.pullback_vs_low, 1)}
BO = pd.read_csv("data/breakout_after_higher_low.csv", parse_dates=["low", "confirm"])
bo_c = BO[BO.complete & BO.breakout.notna()]                        # completed cases that closed above the first rally high
bo_f = bo_c[bo_c.held_after == False]
bo_bust = (bo_c.low >= "2000-03-10") & (bo_c.low < "2002-10-09")
bo_near = bo_c.pullback_vs_low < 0.08
bo_fast = bo_c.ses_to_breakout <= 10
nb = BO[BO.complete & BO.breakout.isna()]
bo_now = BO[~BO.complete].iloc[0]
assert int(NOW["breakout"]["n_bo"]) == len(bo_c) and int(NOW["breakout"]["held_after"]) == int(bo_c.held_after.sum())
out["breakout"] = {"n": len(bo_c), "held": int(bo_c.held_after.sum()), "pct": hr(bo_c.held_after.mean()*100),
                   "n_xb": int((~bo_bust).sum()), "held_xb": int(bo_c[~bo_bust].held_after.sum()), "pct_xb": hr(bo_c[~bo_bust].held_after.mean()*100),
                   "n_fast": int(bo_fast.sum()), "held_fast": int(bo_c[bo_fast].held_after.sum()), "pct_fast": hr(bo_c[bo_fast].held_after.mean()*100),
                   "n_near": int(bo_near.sum()), "held_near": int(bo_c[bo_near].held_after.sum()), "pct_near": hr(bo_c[bo_near].held_after.mean()*100),
                   "n_nobo": len(nb), "held_nobo": int(nb.held.astype(bool).sum()), "n_broke_first": int(nb.broke_first.sum()),
                   "fail_med": pc(bo_f.undercut_after.median(), 1), "fail_list": ", ".join(f"{pd.Timestamp(r.low).year} {pc(r.undercut_after, 1)}" for r in bo_f.itertuples()),
                   "n_fail": len(bo_f), "now_ses": int(bo_now.ses_to_breakout), "now_date": dshort(bo_now.breakout),
                   "now_gap200": pc(bo_now.gap200_at_breakout, 1)}
# split by where the breakout close stood against the 200-day (now: below it)
bo_u = bo_c.gap200_at_breakout < 0
out["breakout"].update({"n_u200": int(bo_u.sum()), "held_u200": int(bo_c[bo_u].held_after.sum()), "pct_u200": hr(bo_c[bo_u].held_after.mean()*100),
                        "n_u200_xb": int((bo_u & ~bo_bust).sum()), "held_u200_xb": int(bo_c[bo_u & ~bo_bust].held_after.sum()),
                        "pct_u200_xb": hr(bo_c[bo_u & ~bo_bust].held_after.mean()*100),
                        "n_a200": int((~bo_u).sum()), "held_a200": int(bo_c[~bo_u].held_after.sum()), "pct_a200": hr(bo_c[~bo_u].held_after.mean()*100)})
assert bo_now.gap200_at_breakout < 0
R20 = pd.read_csv("data/rally20_legs.csv", parse_dates=["low", "confirm"])
r20 = R20[(R20.gap200_at_confirm < 0) & R20.complete]
r20_bust = (r20.low >= "2000-03-10") & (r20.low < "2002-10-09")
r20_now = R20[~R20.complete & (R20.low == lo_d)].iloc[0]
out["rally20"] = {"n": len(r20), "held": int(r20.held.sum()), "pct": hr(r20.held.mean()*100), "n_xb": int((~r20_bust).sum()),
                  "held_xb": int(r20[~r20_bust].held.sum()), "pct_xb": hr(r20[~r20_bust].held.mean()*100),
                  "fail_med": pc(r20[~r20.held].undercut.median(), 1), "now_date": dshort(r20_now.confirm), "now_ses": int(r20_now.ses)}
# first-pullback table (house lows) for the retest slide
fh = FP[(FP.cat == "house")]
out["first_pullback"] = [[nm_(e), dt(lw), (pc(r_, 1) if k == "pullback" else "No 10% pullback"),
                          (pc(pv, 1) if k == "pullback" else "—"), (num(rt*100, 0) + "%" if k == "pullback" else "—"),
                          ("Held" if h else f"Broke ({pc(u, 1)})")]
                         for e, lw, k, r_, pv, rt, h, u in zip(fh.episode, fh.low, fh.kind, fh.rally, fh.pullback_vs_low, fh.retrace, fh.held, fh.undercut)]
nfp = FP[FP.cat == "now"].iloc[0]
out["first_pullback_now"] = ["2026 (now)", "20/11/2026", pc(nfp.rally, 1), pc(nfp.pullback_vs_low, 1), num(nfp.retrace*100, 0) + "%",
                             f"Open; new high {dshort(NEW_HI_D)}" if bool(nfp.done) else "Open"]

# ------------------------------------------------------------------ marker outcomes
mk = MK[MK.marker.notna()].copy()
mrows = []
for r in mk.itertuples():
    pk, lw = r.bear.split("->")
    if r.open:
        mrows.append([f"2026 (open)", dt(r.marker), dt(r.pre_low), pc(r.marker_vs_prelow, 1), "So far", "None yet", "Open", "now"])
        continue
    held = bool(r.low_held)
    mrows.append([f"{pd.Timestamp(pk).strftime('%m/%Y')} → {pd.Timestamp(lw).strftime('%m/%Y')}", dt(r.marker), dt(r.pre_low), pc(r.marker_vs_prelow, 1),
                  "Yes" if held else "No", "—" if held else pc(r.new_low_depth, 1), ("—" if held else str(int(r.sessions_to_final))),
                  "held" if held else ("double" if r.new_low_depth > -0.02 else "broke")])
out["markers"] = mrows
cm = mk[mk.open == False]
brk = cm[cm.low_held == False]; mat = brk[brk.new_low_depth <= -0.02]
out["marker_stats"] = {"n": len(cm), "held": int(cm.low_held.sum()), "double": int((brk.new_low_depth > -0.02).sum()), "material": len(mat),
                       "mat_med": pc(mat.new_low_depth.median(), 1), "mat_lo": pc(mat.new_low_depth.max(), 1), "mat_hi": pc(mat.new_low_depth.min(), 1),
                       "brk_med_ses": hr(brk.sessions_to_final.median()), "n_brk": len(brk)}
lowpx = float(px[lo_d])
out["marker_levels"] = {"double": f"{num(lowpx*0.98, 2)}–{num(lowpx, 2)}", "mat_med": num(lowpx*(1+mat.new_low_depth.median()), 2),
                        "mat_lo": num(lowpx*(1+mat.new_low_depth.max()), 2), "mat_hi": num(lowpx*(1+mat.new_low_depth.min()), 2)}

# ------------------------------------------------------------------ levels
dbl_years = sorted(pd.Timestamp(r.marker).year for r in mk[(mk.open == False) & (mk.low_held == False) & (mk.new_low_depth > -0.02)].itertuples())
dbl_rng = sorted(abs(r.new_low_depth)*100 for r in mk[(mk.open == False) & (mk.low_held == False) & (mk.new_low_depth > -0.02)].itertuples())
out["levels_below"] = [
 [num(LV["rally_high"], 2), f"03/12 rally high, cleared on {dshort(NEW_HI_D)}: first support"],
 [num(LV["higher_low"], 2), f"15/12 higher low ({pc(LV['higher_low']/lowpx-1, 1, False)} above the low): a close below is the warning"],
 [num(LV["closing_low"], 2), "20/11 closing low: the line that decides"],
 [num(lowpx*0.98, 2), f"2% under the low: past double bottoms ({' and '.join(map(str, dbl_years))}) undercut by {num(dbl_rng[0], 1)}–{num(dbl_rng[-1], 1)}%"],
 [num(LV["intraday_low"], 2), f"{dshort(X['intraday_low_date'])} intraday low"],
 [out["marker_levels"]["mat_med"], f"Median material break after past markers ({out['marker_stats']['mat_med']})"],
 [num(LV["march_low"], 2), "30/03/2026 closing low"]]
out["levels_above"] = [
 [num(LV["prior10_high"], 2), f"Prior 10-day closing high ({dshort(NEW_HI_D)}): a {dshort(NEXT)} close above re-fires the marker"],
 [num(LV["sma50"], 2), f"50-day average; a {dshort(NEXT)} close above {num(trig['sma50'], 2)} reclaims it"],
 [num(LV["eleven_nov_high"], 2), "11/11 failed-bounce high"],
 [num(LV["sma200"], 2), f"200-day average; {num(trig['sma200'], 2)} needed on {dshort(NEXT)}"],
 [num(LV["dec_line"], 2), "December bear-switch line (needs the 31/12 month-end close)"]]
# ------------------------------------------------------------------ narrative facts (every number the slide text quotes)
s94 = sr.loc["1994-01-01":ASOF]; d23 = pd.Timestamp("2026-11-23")
better = s94[s94 > sr[d23]].sort_values(ascending=False)
vol = soxx["Volume"]; div = soxx["Dividends"] if "Dividends" in soxx.columns else pd.Series(dtype=float)
ib_note = AU.loc[AU.item.astype(str).str.contains("match IBKR"), "note"].iloc[0]
m_ = re.search(r"pulled (\d\d/\d\d/\d{4}): (\d+) of (\d+) closes (\d\d/\d\d)-(\d\d/\d\d)", ib_note)
ibkr_pulled, ibkr_match, ibkr_window = m_.group(1), f"{m_.group(2)} of {m_.group(3)}", f"{m_.group(4)}–{m_.group(5)}"
FILLS = pd.read_csv("data/fills_last_session.csv") if __import__("os").path.exists("data/fills_last_session.csv") else pd.DataFrame(columns=["date"])
out["facts"] = {
 "sox_2311": pc(sr[d23], 2), "soxx_2311": pc(xr[d23], 2), "sox_2311_rank": int(len(better)) + 1,
 "sox_better": [[dt(d), pc(v, 2)] for d, v in better.items()],
 "sox_2411": pc(sr["2026-11-24"], 2), "soxx_2411": pc(xr["2026-11-24"], 2),
 "sox_now": pc(sr[ASOF], 2), "soxx_now": pc(xr[ASOF], 2), "sox_1612": pc(sr["2026-12-16"], 2), "soxx_1612": pc(xr["2026-12-16"], 2),
 "sox_hh": pc(sr[NEW_HI_D], 2), "soxx_hh": pc(xr[NEW_HI_D], 2), "new_high": num(LV["new_high"], 2), "new_high_date": dshort(NEW_HI_D),
 "from_low_hh": pc(LV["new_high"]/px[lo_d]-1, 1),
 "sox_2011": pc(sr[lo_d], 2), "soxx_2011": pc(xr[lo_d], 2), "nvda_2011": pc(nvda.pct_change()[lo_d], 1),
 "sox_down8_since_low": int((sr.loc[lo_d + pd.Timedelta(days=1):ASOF] <= -0.08).sum()),
 "rally_plain": pc(px["2026-12-03"]/px[lo_d]-1, 1), "pullback_plain": pc(px["2026-12-15"]/px["2026-12-03"]-1, 1),
 "retest_plain": pc(px["2026-12-15"]/px[lo_d]-1, 1), "retest_adj": pc(c["2026-12-15"]/c[lo_d]-1, 1),
 "retrace_plain": num((px["2026-12-03"]-px["2026-12-15"])/(px["2026-12-03"]-px[lo_d])*100, 0) + "%",
 "retrace_adj": num((c["2026-12-03"]-c["2026-12-15"])/(c["2026-12-03"]-c[lo_d])*100, 0) + "%",
 "depth_plain": pc(px[lo_d]/px[hi_d]-1, 1), "depth_adj": pc(c[lo_d]/c[hi_d]-1, 1),
 "vol_2011_m": num(vol[lo_d]/1e6, 2), "volx_2011": num(vol[lo_d]/vol.loc[:lo_d].iloc[-50:].mean(), 1),
 "volx_2011_prior": num(vol[lo_d]/vol.loc[:lo_d].iloc[-51:-1].mean(), 2),
 "div_1512": num(float(div.get(pd.Timestamp("2026-12-15"), np.nan)), 3), "div_1509": num(float(div.get(pd.Timestamp("2026-09-15"), np.nan)), 3),
 "acel_fix": num(px["2026-11-25"], 2), "acel_strike": num(px["2026-11-25"]*0.8, 2),
 "acel_vs_close": pc(px["2026-11-25"]*0.8/px[ASOF]-1, 1), "acel_vs_march": pc(px["2026-11-25"]*0.8/LV["march_low"]-1, 1),
 "eq_9798": num(px[lo_d]*(1+A.set_index("episode").loc["1997-98 Asian crisis / LTCM"].fall)/(1+(px[lo_d]/px[hi_d]-1)), 2),
 "capvol_shares_m": num(trig["capvol_shares"]/1e6, 1),
 "marker_armed_to": dt(session_plus("2026-11-20", 29)), "thrust_window_to": dt(session_plus(last_le15, 14)),
 "nov_close": num(X["nov_close"], 2), "qqq_nov_close": num(q["nov_close"], 2), "qqq_nov_line": num(q["nov_line"], 2),
 "qqq_dec_line": num(q["dec_line"], 2), "qqq_close": num(q["close"], 2), "qqq_gap_dec": pc(q["gap_dec_line"]),
 "ibkr_match": ibkr_match, "ibkr_window": ibkr_window, "ibkr_pulled": ibkr_pulled,
 "fills_n": int(len(FILLS)), "fills_date": dt(FILLS.date.iloc[0]) if len(FILLS) else "", "baa_date": dshort(baa_d)}
# SMH's own rally high (same window as SOXX) and its first close above it
smh_c = smh["Close"]; smh_rh = smh_c.loc["2026-11-20":"2026-12-14"].max(); smh_rh_d = smh_c.loc["2026-11-20":"2026-12-14"].idxmax()
smh_hh = smh_c.loc["2026-12-15":][smh_c.loc["2026-12-15":] > smh_rh]
out["facts"].update({"smh_rally_high": num(smh_rh, 2), "smh_rally_high_date": dshort(smh_rh_d),
                     "smh_hh_date": dshort(smh_hh.index[0]) if len(smh_hh) else "not yet", "smh_1712": num(smh_c["2026-12-17"], 2)})

# ------------------------------------------------------------------ 2026 path events (text from the data)
FF = out["facts"]; mlow_d = px.loc["2026-03-01":"2026-04-30"].idxmin()
ev = [(mlow_d, "March low, after the US–Iran war shock"),
      (hi_d, f"High: {pc(X['high']/LV['march_low']-1, 0)} in {hr((hi_d - mlow_d).days/7)} weeks"),
      ("2026-07-29", f"First leg: {pc(px['2026-07-29']/px[hi_d]-1, 1)}"),
      (top, "Second top"),
      ("2026-11-05", f"SOX {pc(sr['2026-11-05'], 2)}; capitulation volume"),
      (lo_d, f"Washout low: VIX {num(vix[lo_d], 2)}, volume {FF['volx_2011']}×"),
      ("2026-11-23", f"{FF['soxx_2311']} (SOX {FF['sox_2311']}, {FF['sox_2311_rank']}{'st' if FF['sox_2311_rank'] == 1 else ('nd' if FF['sox_2311_rank'] == 2 else ('rd' if FF['sox_2311_rank'] == 3 else 'th'))}-best day since 1994)"),
      (fired_list("marker")[0], "Checklist bottom marker fires"),
      ("2026-12-03", f"Rally high: {FF['rally_plain']} off the low"),
      ("2026-12-15", f"Higher low: {FF['retest_plain'].lstrip('+')} above the 20/11 close"),
      (NEW_HI_D, f"Higher high: {FF['soxx_hh']} (SOX {FF['sox_hh']}); marker re-fires")]
out["path_events"] = [[dt(d_), num(px[d_], 2), t] for d_, t in ev]

# ------------------------------------------------------------------ indicator ranking (semis scoreboard, 20 bears)
rk = []
for k in order:
    t = T.loc[k]; f_ = int(t.fired.split()[0]); w_ = int(t.within10)
    rk.append([names[k], w_, f_ - w_, f_])
rk.sort(key=lambda r: (-r[1], -r[3]))
out["ranking"] = {"labels": [r[0] for r in rk], "near": [r[1] for r in rk], "away": [r[2] for r in rk], "fired": [r[3] for r in rk], "n": int(len(T.loc["wrsi35"].fired.split()) and T.loc["wrsi35"].fired.split()[-1])}

# ------------------------------------------------------------------ SMH: its own bears and the 20/11 washout
SB = pd.read_csv("data/smh_bears.csv", parse_dates=["peak", "low", "break200"])
sc = smh["Adj Close"].dropna(); sidx = sc.index
s_wrsi = rsi_wilder(weekly_close(sc)); s_sma200 = sc.rolling(200).mean()
sb_rows = []
for r in SB.itertuples():
    lw = r.low; w2 = s_wrsi.loc[lw - pd.Timedelta(days=14): lw + pd.Timedelta(days=14)]
    i_lo = sidx.get_loc(lw); e10 = sidx[min(len(sidx)-1, i_lo+10)]
    g = sc[lw]/s_sma200[lw]-1 if not np.isnan(s_sma200[lw]) else np.nan
    sb_rows.append([f"{dt(r.peak)} → {dt(lw)}", pc(r.fall, 1), str(int(r.sessions)), num(w2.min(), 1) if len(w2) else "n/a",
                    pc(g, 1) if not np.isnan(g) else "n/a (data)", num(vix.loc[r.peak:e10].max(), 1),
                    "Open" if r.open else ("Yes" if pd.notna(r.break200) else "No"), bool(r.fall <= -0.30)])
out["smh_bears"] = sb_rows
done_smh = SB[(~SB.open) & SB.break200.notna()]
out["smh_stats"] = {"n_all": int((~SB.open).sum()), "n_break": len(done_smh), "med_fall": pc(done_smh.fall.median(), 1),
                    "med_ses": hr(done_smh.sessions.median()), "n30": int((done_smh.fall <= -0.30).sum())}
# SMH washout signs at the 20/11 low (same definitions as the semis checklist, on SMH's own prices and volume)
s_ret = sc.pct_change(); s_rsi = rsi_wilder(sc); s_dd52 = sc/sc.rolling(252, min_periods=1).max()-1
s_vr = smh["Volume"]/smh["Volume"].rolling(50).mean()
s_low20 = sc <= sc.rolling(20).min(); i20 = sidx.get_loc(lo_d)
j20 = (i20-40) + int(np.argmin(sc.values[i20-40:i20-4]))
smh_div = bool(s_low20[lo_d] and sc.iloc[i20] < sc.iloc[j20] and s_rsi.iloc[j20] < 30 and s_rsi.iloc[i20] > s_rsi.iloc[j20])
smh_w = {"wrsi35": [bool(s_wrsi.loc[:lo_d].iloc[-1] < 35), f"{num(s_wrsi.loc[:lo_d].iloc[-1], 1)}"],
         "gap25": [bool(sc[lo_d]/s_sma200[lo_d]-1 <= -0.25), pc(sc[lo_d]/s_sma200[lo_d]-1, 1)],
         "vix35": [bool(vix[lo_d] >= 35), num(vix[lo_d], 2)],
         "capvol": [bool((s_ret[lo_d] < 0) and (s_vr[lo_d] >= 2) and (s_dd52[lo_d] <= -0.20)), f"{num(s_vr[lo_d], 2)}×"],
         "rsidiv": [smh_div, f"RSI {num(s_rsi[lo_d], 1)} vs {num(s_rsi.iloc[j20], 1)} on {dshort(sidx[j20])}"]}
out["smh_washout"] = smh_w
out["smh_washout_n"] = sum(v[0] for v in smh_w.values())
# SMH marker on its own prices (same rule as the semis marker)
s_vix = vix.reindex(sidx); s_isw = sidx.isin(weekly_close(sc).index); s_wr_d = s_wrsi.reindex(sidx).ffill()
SS = pd.DataFrame(index=sidx)
SS["wrsi35"] = s_isw & (s_wr_d < 35); SS["gap25"] = (sc/s_sma200-1) <= -0.25; SS["vix35"] = s_vix >= 35
SS["capvol"] = (s_ret < 0) & (s_vr >= 2) & (s_dd52 <= -0.20)
s_div = pd.Series(False, index=sidx); s_rs = s_rsi.values; s_cv = sc.values
for i in np.where(s_low20.values)[0]:
    if i < 45: continue
    j = (i-40) + int(np.argmin(s_cv[i-40:i-4]))
    if s_cv[i] < s_cv[j] and s_rs[j] < 30 and s_rs[i] > s_rs[j]: s_div.iloc[i] = True
SS["rsidiv"] = s_div
s_n5 = pd.DataFrame({k: SS[k].rolling(30, min_periods=1).max().astype(bool) for k in ["wrsi35","gap25","vix35","capvol","rsidiv"]}).sum(axis=1)
SS["marker"] = (s_n5 >= 3) & (sc > sc.shift(1).rolling(10).max())
def sdates(k): f = SS[k].loc["2026-10-05":ASOF].astype(bool); return ", ".join(d.strftime("%d/%m") for d in f[f].index)
out["smh_signal_dates"] = {k: sdates(k) for k in ["wrsi35","gap25","vix35","capvol","rsidiv","marker"]}
out["smh_n5_2011"] = int(s_n5[lo_d])


# ------------------------------------------------------------------ key display values quoted in slide text
Rg = R  # readings at past lows
out["k"] = {
 "close": num(X["close"], 2), "low": num(X["low"], 2), "high": num(X["high"], 2), "top_0510": num(px[top], 2),
 "depth": pc(X["low_off_high"]), "from_low": pc(X["from_low"]), "off_high": pc(X["off_high"]),
 "intraday_low": num(LV["intraday_low"], 2), "higher_low": num(LV["higher_low"], 2), "rally_high": num(LV["rally_high"], 2),
 "sma50": num(X["sma50"], 2), "sma200": num(X["sma200"], 2), "dec_line": num(X["dec_line"], 2), "nov_line": num(NOV_LINE, 2),
 "gap50": pc(X["gap50"]), "gap200": pc(X["gap200"]), "gap_dec": pc(X["gap_dec_line"]), "to_dec_line": pc(X["dec_line"]/X["close"]-1),
 "to_sma200": pc(X["sma200"]/X["close"]-1),
 "vix_peak": num(cur["VIX"]["peak"], 2), "vix_now": num(cur["VIX"]["close"], 2), "vix_fade": pc(cur["VIX"]["close"]/cur["VIX"]["peak"]-1, 0),
 "br50_low": num(br["above50_at_low"], 0) + "%", "br200_low": num(br["above200_at_low"], 0) + "%",
 "br50_now": num(br["above50"], 0) + "%", "br200_now": num(br["above200"], 0) + "%", "brlows_low": num(br["newlow_at_low"], 0) + "%",
 "baa_low": num(Rg.loc["baa", "now_20nov"], 2), "baa_now": num(cur["credit"]["baa10y"], 2), "baa_med": num(Rg.loc["baa", "med20"], 2),
 "wrsi_low": num(wr_now, 1), "smh_wrsi_low": num(out["rsi_chart"]["smh_now"], 1), "wrsi_now": num(X["wrsi_now"], 1),
 "wrsi_prev": num(X["wrsi_prev"], 1), "wrsi_now_date": dshort(X["wrsi_now_date"]), "rsi_now": num(X["rsi"], 1),
 "wrsi_med_low30": num(out["rsi_chart"]["median_at_low"], 1), "wrsi_below_n": str(out["rsi_chart"]["below_now"]),
 "gap200_low": pc(px[lo_d]/px.rolling(200).mean()[lo_d]-1), "gap200_med30": pc(Rg.loc["gap200", "med30"]),
 "bvolx_low": num(Rg.loc["bvol", "now_20nov"], 2) + "×", "nvda_close": num(nv["close"], 2), "nvda_off": pc(nv["off_high"]),
 "nvda_high": num(nv["high"], 2), "nvda_high_date": dshort(nv["high_date"]),
 "smh_close": num(Y["close"], 2), "smh_low": num(Y["low"], 2), "smh_from_low": pc(Y["from_low"]), "smh_depth": pc(Y["low_off_high"]),
 "smh_gap200": pc(Y["gap200"]), "marker_dates": fired("marker"), "ftd_date": "27/11",
 "prior10_next": num(LV["prior10_high"], 2), "wrsi35_trigger": num(LV["wrsi35_next"], 2),
 "new_high": num(LV["new_high"], 2), "new_high_date": dshort(NEW_HI_D), "above_rally_high": pc(X["close"]/LV["rally_high"]-1),
 "to_sma50": pc(X["sma50"]/X["close"]-1), "to_higher_low": pc(LV["higher_low"]/X["close"]-1), "to_low": pc(LV["closing_low"]/X["close"]-1),
 "march_low": num(LV["march_low"], 2), "eleven_nov_high": num(LV["eleven_nov_high"], 2)}

# ------------------------------------------------------------------ audit corrections table (values from data/audit.csv)
def au(sub, col="recomputed"):
    m = AU[AU["item"].astype(str).str.contains(sub, regex=False)]
    assert len(m) == 1, sub
    return m.iloc[0][col]
def fnum(v): return float(str(v).replace("%", "").replace("x", "").replace(",", ""))
LLx = L.set_index("episode")
n_above35 = int(((L.fall <= -0.20) & (L.wrsi_low > 35)).sum()); n_lows20 = int((L.fall <= -0.20).sum())
r04 = LLx.loc["2004 inventory correction"]
acel_note = au("ACEL", "note"); rng = re.findall(r"(\d+\.\d)-(\d+\.\d)%", acel_note)
ib_note = au("about 85 million", "note"); ibm = re.search(r"IBKR (\d+\.\d+)M regular", ib_note).group(1)
dv = {r[0].replace(" *", ""): r for r in out["scoreboard"]}
dvr, ftd = dv["Bullish RSI divergence"], dv["Follow-through day (+2.5%)"]
out["audit_rows"] = [
 ["Wrong", "9", "“Today’s weekly RSI is higher than at any past low” (35.6)",
  f"1997–98’s final low ({out['rsi_9798']['low']}) came at {out['rsi_9798']['at_low']}; {n_above35} of {n_lows20} past lows were above 35"],
 ["Method", "2, 3, 9", "“All 10 past lows after 30%+ falls came with weekly RSI of 33 or lower”",
  f"True only for each bear’s minimum. At the final lows: {out['rsi_chart']['min_at_low']}–{out['rsi_chart']['max_at_low']}, median {out['rsi_chart']['median_at_low']} (1997–98 {out['rsi_9798']['at_low']}, 2004 {num(r04.wrsi_low, 1)})"],
 ["Method", "18", "Sell-offs: 20% swings, legs joined while rallies stay below the 200-day",
  "That rule merges 1995–96 with 1996 and splits 1997–98 and 2000–02; under it this bear starts 05/10"],
 ["Method", "17–18", "Breadth “not in our data”",
  f"Added: 29-stock chip basket (survivorship-biased): {num(br['above50_at_low'], 0)}% above the 50-day, {num(br['above200_at_low'], 0)}% above the 200-day on 20/11"],
 ["Updated", "2, 3, 11", "Volume 2.7× the 50-day average (about 85M shares)",
  f"Yahoo now {out['facts']['vol_2011_m']}M: {out['facts']['volx_2011']}× including the day ({out['facts']['volx_2011_prior']}× the prior 50 days)"],
 ["Updated", "17", "IBKR close 123.29 on 20/11", f"IBKR’s final bar is {num(fnum(au('SOXX 20 Nov close on IBKR')), 2)}, equal to Yahoo; all 22 closes 21/10–19/11 match"],
 ["Rounding", "3", "Nvidia “36%” off its 06/10 record on 18/11",
  f"{num(abs(fnum(au('Nvidia off its 6 Oct record'))), 2)}% → {num(abs(fnum(au('Nvidia off its 6 Oct record'))), 0)}%; Nvidia also fell {out['facts']['nvda_2011'].replace(M, '')} on 20/11, not mentioned"],
 ["Rounding", "6, 10", "1995–96 weekly RSI low “30”; median sessions −30 and −4",
  f"{num(fnum(au('1995-96 chip glut: weekly RSI low')), 2)} → {num(fnum(au('1995-96 chip glut: weekly RSI low')), 0)}; "
  f"{num(fnum(au('Weekly RSI < 35: sessions vs the low')), 1)} → {num(fnum(au('Weekly RSI < 35: sessions vs the low')), 0)} (weekly RSI < 35); "
  f"{num(fnum(au('Checklist bottom marker: sessions vs the low')), 1)} → {num(fnum(au('Checklist bottom marker: sessions vs the low')), 0)} (marker)"],
 ["Not reproduced", "10", "RSI-divergence and follow-through rows (10 figures)",
  f"Definitions not published; ours: divergence {dvr[1]} / {dvr[2]} / {dvr[3]} / {dvr[4]} / {dvr[5]}, follow-through {ftd[2]} / {ftd[3]} / {ftd[4]} / {ftd[5]} / {ftd[6]}"],
 ["Not reproduced", "16, 17", "ACEL breach odds 16% / 34%; IBKR volume “about 85M”",
  f"Simple SOXX-only tests give {rng[0][0]}–{rng[0][1]}% and {rng[1][0]}–{rng[1][1]}%; IBKR shows {num(float(ibm), 1)}M (regular session)"]]
for r in out["audit_rows"]:
    r[3] = r[3].replace("-", M) if False else r[3]
# ------------------------------------------------------------------ odds details used in slide text
fpd = FP[(FP.cat == "house") & (FP.kind == "pullback") & (FP.retrace >= 0.70)]
out["deep_retest"] = {"n": len(fpd), "held": int(fpd.held.sum()),
                      "broke_years": " and ".join(re.search(r"\d{4}(–\d{2})?", nm_(e)).group(0) for e in fpd[fpd.held == False].episode)}
dbl = mk[(mk.open == False) & (mk.low_held == False) & (mk.new_low_depth > -0.02)]
out["marker_doubles"] = ", ".join(f"{pd.Timestamp(r.marker).year} {pc(r.new_low_depth, 1)}" for r in dbl.itertuples())
out["k"]["surge"] = pc(X["high"]/LV["march_low"]-1, 0)
out["k"]["eq_0709"] = [r[3] for r in out["depth_odds"] if r[0].startswith("2007")][0]
out["levels_raw"] = {k: (hr(v, 2) if isinstance(v, float) else v) for k, v in LV.items()}
json.dump(out, open("deck/deck_data.json", "w"), ensure_ascii=False, indent=1)
print(json.dumps({k: out[k] for k in ["audit_counts","audit_total","rsi_chart","rsi_9798","cat_stats","declines","base","marker_stats","marker_levels","checklist_n"]}, ensure_ascii=False, indent=1))
for k in ("catalogue","depth_odds","readings","scoreboard","snapshot","snapshot2","path_events","checklist","first_pullback","markers","levels_below","levels_above","smh_bears"):
    print("\n==", k); [print("  ", r) for r in out[k]]
print(out["first_pullback_now"])
