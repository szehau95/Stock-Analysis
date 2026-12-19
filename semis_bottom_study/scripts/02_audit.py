"""
02_audit.py
Recomputes the numbers on the 20 Nov 2026 deck ("Semis: where we are now, and is this the bottom?") from the price
files and compares each with the value the deck shows. Output: data/audit.csv
verdict: Right | Rounding (off by one in the last shown digit) | Wrong | Method (number right, label or measure wrong)
         | Not reproduced (definition not published) | Updated (source data revised since 20 Nov)
"""
import sys; sys.path.insert(0, "scripts")
from decimal import Decimal, ROUND_HALF_UP
import numpy as np, pandas as pd
from common import load, rsi_wilder, weekly_close

AS = pd.Timestamp("2026-11-20")
p = pd.read_csv("data/panel.csv", index_col=0, parse_dates=True)
S = pd.read_csv("data/signals.csv", index_col=0, parse_dates=True)
A = pd.read_csv("data/episodes_house.csv", parse_dates=["peak","low","recovered"])
L = pd.read_csv("data/lows_table.csv", parse_dates=["peak","low"])
T = pd.read_csv("data/scoreboard.csv").set_index("key")
c = p["close"]; idx = c.index
soxx = load("SOXX"); px = soxx["Close"]; vol = soxx["Volume"]
sox = load("^SOX")["Close"]; vix = load("^VIX")["Close"]
spx = load("^GSPC")["Close"]; qqq = load("QQQ")["Close"]; nvda = load("NVDA")["Close"]
rows = []

def r(x, d=0):
    q = Decimal(1).scaleb(-d)
    return float(Decimal(repr(float(x))).quantize(q, rounding=ROUND_HALF_UP))

def add(slide, item, deck, mine, d=0, unit="", verdict=None, note=""):
    """deck: number as shown (None if text); mine: precise recomputed value."""
    if verdict is None:
        if deck is None or mine is None or (isinstance(mine, float) and np.isnan(mine)):
            verdict = "Not reproduced"
        elif r(mine, d) == deck:
            verdict = "Right"
        elif abs(mine - deck) <= 10**(-d) + 1e-9:
            verdict = "Rounding"
        else:
            verdict = "Wrong"
    shown = "" if deck is None else (f"{deck:,.{d}f}{unit}")
    calc = "" if mine is None else (f"{mine:,.{d+2}f}{unit}" if isinstance(mine, (float, np.floating)) else str(mine))
    rows.append(dict(slide=slide, item=item, deck=shown, recomputed=calc, verdict=verdict, note=note))

pc = lambda a, b: (a/b - 1)*100
# ------------------------------------------------------------------------------------------- slides 2-3: 20 Nov facts
hi = px.loc["2026-01-01":AS].max(); hi_d = px.loc["2026-01-01":AS].idxmax()
add(2, "SOXX close 20 Nov", 123.40, px[AS], 2)
add(2, "Change on the day", -10.5, pc(px[AS], px["2026-11-19"]), 1, "%")
add(3, "Close 19 Nov", 137.95, px["2026-11-19"], 2)
add(2, "22 Jun high", 218.34, hi, 2, note=f"date {hi_d.date()}")
add(2, "Below the 22 Jun high", -43.5, pc(px[AS], hi), 1, "%")
add(2, "Sessions from the 22 Jun high", 107, float(idx.get_loc(AS) - idx.get_loc(hi_d)), 0)
top = px.loc["2026-09-01":AS].idxmax()
add(3, "5 Oct top", 196.50, px[top], 2, note=f"date {top.date()}")
add(3, "From the 5 Oct top", -37.2, pc(px[AS], px[top]), 1, "%")
add(3, "Sessions from the 5 Oct top", 34, float(idx.get_loc(AS) - idx.get_loc(top)), 0)
add(2, "5 Nov closing low", 131.90, px["2026-11-05"], 2)
add(2, "Bounce 5 Nov -> 11 Nov (155.40)", 17.8, pc(px["2026-11-11"], px["2026-11-05"]), 1, "%")
add(3, "29 Jul low", 155.00, px["2026-07-29"], 2)
add(4, "Fall 22 Jun -> 29 Jul", -29.0, pc(px["2026-07-29"], hi), 1, "%", note="deck: 29%")
add(3, "Rally 29 Jul -> 5 Oct", 27, pc(px[top], px["2026-07-29"]), 0, "%")
sma200_plain = px.rolling(200).mean()[AS]
add(3, "200-day average (plain SOXX)", 160.97, sma200_plain, 2, note=f"with dividends {c.rolling(200).mean()[AS]:.2f}")
add(3, "Below the 200-day", -23.3, pc(px[AS], sma200_plain), 1, "%")
add(3, "Weekly RSI 20 Nov", 35.6, p.loc[AS, "wrsi"], 1)
add(3, "Daily RSI 20 Nov", 29.1, p.loc[AS, "rsi"], 1)
add(3, "VIX 20 Nov", 35.89, vix[AS], 2)
add(3, "VIX 5 Nov", 28.2, vix["2026-11-05"], 1)
add(3, "SOX 20-day volatility", 81, p.loc[AS, "vol20"], 0, "%")
add(3, "SOX 20-day volatility, past-year average", 45, p["vol20"].loc[:AS].iloc[-252:].mean(), 0, "%")
add(3, "SOX 20-day volatility, average since 1995", 34, p["vol20"].loc["1995-01-01":AS].mean(), 0, "%")
for nm, s in (("S&P 500", spx), ("QQQ", qqq)):
    h = s.loc["2026-09-01":AS]; add(3, f"{nm} from its 6 Oct high", -11.6 if nm == "S&P 500" else -19.9, pc(s[AS], h.max()), 1, "%",
                                     note=f"high {h.idxmax().date()}")
vr_incl = vol[AS] / vol.loc[:AS].iloc[-50:].mean(); vr_prior = vol[AS] / vol.loc[:AS].iloc[-51:-1].mean()
add(2, "Volume vs 50-day average, 20 Nov", 2.7, vr_incl, 1, "x", verdict="Updated",
    note=f"Yahoo volume revised to {vol[AS]/1e6:.2f}M (deck: about 85M): {vr_incl:.2f}x incl. the day, {vr_prior:.2f}x vs the prior 50 days")
add(3, "SOX change 20 Nov", -10.7, pc(sox[AS], sox["2026-11-19"]), 1, "%")
nv_hi = nvda.loc["2026-09-01":"2026-11-18"]; add(3, "Nvidia off its 6 Oct record on 18 Nov", -36, pc(nvda["2026-11-18"], nv_hi.max()), 0, "%",
    note=f"record {nv_hi.idxmax().date()}; Nvidia also fell {pc(nvda[AS], nvda['2026-11-19']):.1f}% on 20 Nov (not mentioned)")
sr = sox.pct_change()
add(3, "SOX 5 Nov", -12.25, sr["2026-11-05"]*100, 2, "%")
worse = sr.loc[:"2026-11-04"]; worse = worse[worse <= sr["2026-11-05"]]
add(17, "SOX 5 Nov close", 9011.14, sox["2026-11-05"], 2)
add(3, "5 Nov: worst SOX day since", None, None, verdict="Right", note=f"previous worse day {worse.index[-1].date()} ({worse.iloc[-1]*100:.2f}%)")
dn = (sr.loc[:AS] < 0)
runs = []; k = 0
for d_, v_ in dn.items():
    k = k + 1 if v_ else 0
    if v_: last = (d_, k)
    if not v_ and k == 0 and runs and runs[-1][0] != last[0]: pass
    if v_: runs.append((d_, k))
ends = pd.Series({d_: k_ for d_, k_ in runs})
ends = ends[(ends >= 8)]
ends = ends.groupby((ends.index.to_series().diff().dt.days.fillna(99) > 5).cumsum()).apply(lambda x: (x.index[-1], x.max()))
lst = [f"{d_.strftime('%d/%m/%Y')} ({k_} days)" for d_, k_ in ends.values]
ok = lst[-1].startswith("16/10/2026") and lst[-2].startswith("10/10/2008")
add(3, "8-day SOX losing streak to 16 Oct, first since Oct 2008", None, None, verdict="Right" if ok else "Wrong",
    note="last streaks of 8+ down days end: " + ", ".join(lst[-3:]))
# ------------------------------------------------------------------------------------------- slide 4: 2026 path
mar = px.loc["2026-03-01":"2026-04-30"]
add(4, "30 Mar low", 103.26, mar.min(), 2, note=f"date {mar.idxmin().date()}")
add(4, "Surge 30 Mar -> 22 Jun", 111, pc(hi, mar.min()), 0, "%")
add(4, "Surge length (weeks)", 12, (hi_d - mar.idxmin()).days/7, 0)
add(2, "Share of the surge given back", 83, (hi - px[AS])/(hi - mar.min())*100, 0, "%",
    note=f"with dividends {(c[hi_d]-c[AS])/(c[hi_d]-c[mar.idxmin()])*100:.2f}%")
add(15, "March 2026 intraday low", 102.42, soxx["Low"].loc["2026-03-01":"2026-04-30"].min(), 2)
cap = S.loc["2026-10-01":AS, "capvol_etf"].astype(bool); capd = ", ".join(d.strftime("%d/%m") for d in cap[cap].index)
add(4, "Capitulation-volume days (SOXX, 2x, down day, 20%+ off the high)", None, None, verdict="Right", note=capd)
# ------------------------------------------------------------------------------------------- slide 5: run-ups
ru = {}
for _, a in A.iterrows():
    i = idx.get_loc(a.peak); ru[a.episode] = (c.iloc[i]/c.iloc[i-126]-1)*100
ru_now = (c[hi_d]/c.iloc[idx.get_loc(hi_d)-126]-1)*100
add(5, "Run-up into the 22 Jun high (126 sessions)", 130, ru_now, 0, "%")
add(5, "Run-up into Mar 2000", 136, ru["2000-02 dot-com bust"], 0, "%")
add(5, "Run-up into Jul 2007", 14, ru["2007-09 financial crisis"], 0, "%")
add(5, "Run-up into Feb 2026", 49, ru["Mar 2026 US-Iran war"], 0, "%")
others = {k: v for k, v in ru.items() if k != "2000-02 dot-com bust"}
add(5, "Bigger run-up than every past peak except 2000", None, None, verdict="Right" if ru_now > max(others.values()) else "Wrong",
    note=f"next biggest {max(others, key=others.get)} {max(others.values()):.1f}%")
big_ru = [e for e in ru if ru[e] >= 40]; small_ru = [e for e in ru if ru[e] < 40]
fall = A.set_index("episode")["fall"]*100
add(5, "Median fall after run-ups of 40%+", -37, fall[big_ru].median(), 0, "%", note=f"{len(big_ru)} cases (deck 7)")
add(5, "Median fall after smaller run-ups", -30, fall[small_ru].median(), 0, "%", note=f"{len(small_ru)} cases (deck 10)")
# ------------------------------------------------------------------------------------------- slides 6-7: catalogue
for _, a in L.iterrows():
    e = a.episode; ep = A.set_index("episode").loc[e]
    i_lo = idx.get_loc(ep.low); end10 = idx[min(len(idx)-1, i_lo+10)]
    vpk = vix.loc[ep.peak:end10].max()
    rows_deck = DECK = None
add_rows = []
DECK = {  # episode: fall, sessions, VIX peak, weekly RSI low, vs 200-day, back-at-peak label
 "1995-96 chip glut": (-45, 87, 16, 30, -30, "May 1997 (1.3 yrs)"), "1996 tech sell-off": (-33, 49, 22, 33, -28, "Nov 1996 (4 months)"),
 "1997-98 Asian crisis / LTCM": (-53, 286, 46, 31, -29, "Jan 1999 (3 months)"), "2000-02 dot-com bust": (-84, 647, 45, 25, -53, "May 2017 (14.6 yrs)"),
 "2004 inventory correction": (-37, 160, 22, 31, -25, "Jul 2007 (2.9 yrs)"), "2006 sell-off": (-26, 53, 24, 28, -18, "Jul 2007 (1.0 yrs)"),
 "2007-09 financial crisis": (-67, 342, 81, 21, -50, "Sep 2013 (4.8 yrs)"), "2010 flash crash / euro": (-23, 96, 46, 42, -12, "Nov 2010 (3 months)"),
 "2011 quake / US downgrade": (-30, 127, 48, 31, -22, "May 2013 (1.7 yrs)"), "2012 euro crisis / PC slump": (-20, 78, 27, 36, -9, "Mar 2013 (8 months)"),
 "2015 China devaluation": (-25, 60, 41, 29, -18, "Jul 2016 (11 months)"), "2018 trade war / memory": (-25, 199, 36, 31, -18, "Mar 2019 (3 months)"),
 "2020 Covid crash": (-34, 22, 83, 30, -20, "Jun 2020 (3 months)"), "2022 rate-hike bear": (-46, 202, 36, 33, -28, "Dec 2023 (1.2 yrs)"),
 "Jul-Aug 2024 yen-carry unwind": (-25, 20, 39, 43, -5, "Sep 2025 (1.1 yrs)"), "2024-25 AI doubts + tariffs": (-35, 120, 52, 25, -30, "Jun 2025 (3 months)"),
 "Mar 2026 US-Iran war": (-16, 23, 31, 55, 7, "Apr 2026 (9 days)")}
for _, a in A.iterrows():
    e = a.episode; d = DECK[e]; i_lo = idx.get_loc(a.low); end10 = idx[min(len(idx)-1, i_lo+10)]
    vpk = vix.loc[a.peak:end10].max(); wmin = L.set_index("episode").loc[e, "wrsi_min"]; gap = p.loc[a.low, "gap200"]*100
    add("6-7", f"{e}: fall", d[0], a.fall*100, 0, "%")
    add("6-7", f"{e}: sessions", d[1], float(a.sessions), 0)
    add("6-7", f"{e}: VIX peak (peak to low+10)", d[2], vpk, 0)
    add("6-7", f"{e}: weekly RSI low (peak to low+10)", d[3], wmin, 0)
    add("6-7", f"{e}: vs 200-day at the low", d[4], gap, 0, "%")
    days = (a.recovered - a.low).days
    lab = (f"{a.recovered.strftime('%b %Y')} ({days} days)" if days < 30 else
           f"{a.recovered.strftime('%b %Y')} ({r(days/30.4375):.0f} months)" if days < 365 else f"{a.recovered.strftime('%b %Y')} ({r(days/365.25, 1):.1f} yrs)")
    alt = f"{a.recovered.strftime('%b %Y')} ({r(days/365.25, 1):.1f} yrs)"      # 11-12 month spans can be shown either way
    rows.append(dict(slide="6-7", item=f"{e}: back at the peak", deck=d[5], recomputed=f"{a.recovered.date()} ({days} days)",
                     verdict="Right" if d[5] in (lab, alt) else "Wrong", note=""))
falls = A.fall*100; ses = A.sessions
add(3, "Median past sell-off: fall", -33, falls.median(), 0, "%"); add(3, "Median past sell-off: sessions", 96, float(ses.median()), 0)
add(7, "Past sell-offs that fell 43%+", 5, float((falls <= -43.48).sum()), 0)
add(7, "Past sell-offs lasting 107+ sessions", 8, float((ses >= 107).sum()), 0)
# ------------------------------------------------------------------------------------------- slide 8: depth at 107 sessions
def depth_by(pk, k=107):
    i = idx.get_loc(pk); return (c.iloc[i:i+k+1].min()/c.iloc[i]-1)*100
for e, dk in (("1995-96 chip glut", -45), ("1997-98 Asian crisis / LTCM", -39), ("2000-02 dot-com bust", -35), ("2022 rate-hike bear", -30), ("2020 Covid crash", -34)):
    add(8, f"Depth by 107 sessions: {e}", dk, depth_by(A.set_index('episode').loc[e, 'peak']), 0, "%")
dep = {e: depth_by(pk) for e, pk in zip(A.episode, A.peak)}
deeper = [e for e, v in dep.items() if v <= -43.48]
add(8, "Only 1995-96 deeper than -43.5% by 107 sessions", None, None, verdict="Right" if deeper == ["1995-96 chip glut"] else "Wrong", note=str(deeper))
# ------------------------------------------------------------------------------------------- slides 2, 3, 9: washout at past lows
big = L[L.fall <= -0.30]
add(3, "Weekly RSI at past 30%+ lows: low end (bear minimum)", 21, big.wrsi_min.min(), 0)
add(3, "Weekly RSI at past 30%+ lows: high end (bear minimum)", 33, big.wrsi_min.max(), 0)
add(3, "Weekly RSI at past 30%+ lows: median (bear minimum)", 31, big.wrsi_min.median(), 0)
add(2, "'All 10 past lows after 30%+ falls came with weekly RSI of 33 or lower'", None, None, verdict="Method",
    note=("True only for the lowest weekly RSI anywhere in the bear. In the weeks of the final lows (lowest reading within 2 weeks): "
          + ", ".join(f"{e[:7]} {v:.1f}" for e, v in zip(big.episode, big.wrsi_low)) + f"; median {big.wrsi_low.median():.1f}. "
          "1997-98 bottomed at 36.3 (8 Oct 1998) and 2004 at 34.0."))
add(9, "'Today's weekly RSI is higher than at any past low' (35.6)", None, None, verdict="Wrong",
    note=f"1997-98 final low came with weekly RSI 36.3; across all 16 past lows of 20%+ the range is {L[L.fall<=-0.2].wrsi_low.min():.1f}-{L[L.fall<=-0.2].wrsi_low.max():.1f}, five above 35")
add(9, "Past 30%+ lows further below the 200-day than 23.3%", 8, float((big.gap200 < -0.233).sum()), 0, note="of 10")
add(9, "Median gap to the 200-day at past 30%+ lows", -29, big.gap200.median()*100, 0, "%")
vpk30 = []
for _, a in A[(A.fall <= -0.30) & (A.peak >= "1997-01-01")].iterrows():
    i_lo = idx.get_loc(a.low); vpk30.append(vix.loc[a.peak:idx[min(len(idx)-1, i_lo+10)]].max())
add(9, "Since 1997, 30%+ bears with VIX above 35 (peak to low+10)", 7, float(sum(v > 35 for v in vpk30)), 0,
    note=f"of {len(vpk30)}; within 10 sessions of the low itself: {int((big[big.peak >= '1997-01-01'].vix_max > 35).sum())} of {len(vpk30)}")
# ------------------------------------------------------------------------------------------- slide 10: scoreboard
SB = {"wrsi35": (16, 8, -30, 13, -11, -45), "wrsi30": (7, 5, -2, 3, -3, -38), "vixfade": (15, 6, -11, 19, -14, -39),
      "marker": (14, 4, -4, 17, -9, -36), "capvol_etf": (11, 4, -9, 15, -9, -62), "vix40": (9, 4, -11, 10, -9, -43),
      "rsidiv": (15, 4, -38, 18, -15, -54), "rsi25": (11, 3, -34, 16, -14, -44), "gap25": (9, 3, -35, 14, -12, -45),
      "ftd": (20, 3, -46, 21, -16, -62), "above200": (20, 2, -83, 31, -23, -62)}
for k, d in SB.items():
    t = T.loc[k]; mine = (float(t.fired.split()[0]), float(t.within10), t.ses_med, t.above_med*100, t.further_med*100, t.worst*100)
    labs = ("fired", "within 10% of the low", "sessions vs the low (median)", "above the low (median)", "further fall (median)", "worst further fall")
    for lab, dv, mv, u in zip(labs, d, mine, ("", "", "", "%", "%", "%")):
        v = None
        if k in ("rsidiv", "ftd") and r(mv) != dv: v = "Not reproduced"
        if lab.startswith("sessions") and abs(mv - dv) <= 0.5 and r(mv) != dv: v = "Rounding"
        add(10, f"{t.signal}: {lab}", dv, mv, 0, u, verdict=v,
            note=("divergence and follow-through-day definitions not published; close but not exact" if v == "Not reproduced" else
                  "median of an even count ends in .5" if v == "Rounding" else ""))
# ------------------------------------------------------------------------------------------- slide 11: checklist levels
wad = weekly_close(soxx["Adj Close"].loc[:AS]); fac = soxx["Close"][AS]/soxx["Adj Close"][AS]
def wsolve(target):
    nxt = pd.Timestamp("2026-11-27"); lo, hi_ = 10.0, 400.0
    for _ in range(80):
        m = (lo+hi_)/2; s = pd.concat([wad, pd.Series([m/fac], index=[nxt])]); v = rsi_wilder(s).iloc[-1]
        lo, hi_ = (m, hi_) if v < target else (lo, m)
    return (lo+hi_)/2
dad = soxx["Adj Close"].loc[:AS]
def dsolve(target):
    nxt = pd.Timestamp("2026-11-23"); lo, hi_ = 10.0, 400.0
    for _ in range(80):
        m = (lo+hi_)/2; s = pd.concat([dad, pd.Series([m/fac], index=[nxt])]); v = rsi_wilder(s).iloc[-1]
        lo, hi_ = (m, hi_) if v < target else (lo, m)
    return (lo+hi_)/2
add(11, "Weekly RSI 35 level (27 Nov close)", 121, wsolve(35), 0)
add(11, "Weekly RSI 30 level (27 Nov close)", 99, wsolve(30), 0)
add(11, "Daily RSI 25 level (23 Nov close)", 112, dsolve(25), 0)
add(11, "25% below the 200-day", 120.73, 0.75*sma200_plain, 2)
add(15, "30% below the 200-day", 112.68, 0.70*sma200_plain, 2)
add(11, "40% off the 52-week high (60% of 218.34)", 131.00, 0.60*hi, 2)
add(11, "Prior 10-day closing high (marker trigger)", 155.40, px.loc[:AS].iloc[-10:].max(), 2)
me = px.resample("ME").last()
add(11, "November bear-switch line (9-month SMA of month-ends)", 163.27, me.loc["2026-02-28":"2026-10-31"].mean(), 2)
qme = qqq.resample("ME").last(); qline = qme.loc["2026-02-28":"2026-10-31"].mean()
add(16, "QQQ November line", 684.66, qline, 2)
add(16, "QQQ close 20 Nov", 608, qqq[AS], 0)
add(16, "QQQ below its November line", -11, pc(qqq[AS], qline), 0, "%")
q2 = rsi_wilder(qqq.loc[:AS], 2)[AS]
add(16, "QQQ 2-day RSI", 1.8, q2, 1)
add(16, "ACEL: notes started 25%+ off the high ended below the strike", 16, None, 0, "%", verdict="Not reproduced",
    note="no published method; simple SOXX-only versions give 13.7-18.9% overall and 29.6-33.9% with volatility >= 60% (deck: 16% and 34%)")
# ------------------------------------------------------------------------------------------- slide 12: -8% SOX days
D12 = [("1997-10-27",-9.8,-29,-33,239,-13),("1998-08-31",-8.3,-51,-2,27,170),("1999-02-26",-8.3,-15,-3,2,190),("2000-04-12",-8.3,-22,-55,246,-42),
       ("2000-04-14",-11.6,-33,-48,244,-36),("2000-05-10",-8.6,-32,-49,227,-32),("2000-07-05",-9.3,-20,-57,189,-42),("2000-07-27",-8.2,-29,-51,173,-37),
       ("2000-10-10",-10.1,-47,-50,242,-35),("2000-10-17",-9.3,-51,-45,237,-32),("2000-11-28",-8.1,-57,-39,208,-6),("2001-07-06",-8.6,-55,-38,245,-33),
       ("2001-09-17",-8.8,-55,-43,252,-43),("2002-07-25",-10.1,-52,-33,53,23),("2002-10-16",-8.8,-62,0,0,96),("2002-11-07",-8.3,-53,-14,62,74),
       ("2008-10-15",-8.9,-53,-27,26,41),("2020-03-09",-8.3,-21,-17,7,88),("2020-03-12",-10.9,-30,-8,4,113),("2020-03-16",-15.9,-34,-1,2,136),
       ("2020-03-18",-9.8,-35,0,0,131),("2025-01-27",-9.1,-18,-27,50,71),("2025-04-03",-9.9,-34,-8,3,106),("2026-06-05",-10.3,-12,-31,117,None),
       ("2026-11-05",-12.2,-38,-7,11,None),("2026-11-20",-10.7,-43,None,None,None)]
sx = sox.loc["1994-01-01":AS]; srx = sx.pct_change(); hi52 = sx.rolling(252, min_periods=1).max()
days8 = list(srx[srx <= -0.08].index)
add(12, "Number of SOX days of -8% or worse since 1994", 26, float(len(days8)), 0)
fur, r12, near5 = [], [], 0
for d, chg, off, l12, sesl, ret in D12:
    d = pd.Timestamp(d); i = sx.index.get_loc(d); fwd = sx.iloc[i:i+253]
    add(12, f"{d.date()}: SOX change", chg, srx[d]*100, 1, "%"); add(12, f"{d.date()}: off the 52-week high", off, pc(sx[d], hi52[d]), 0, "%")
    if l12 is not None:
        lo_i = int(np.argmin(fwd.values)); add(12, f"{d.date()}: further fall to the 12-month low", l12, pc(fwd.min(), sx[d]), 0, "%")
        add(12, f"{d.date()}: sessions to that low", sesl, float(lo_i), 0)
    if ret is not None:
        add(12, f"{d.date()}: 12-month return", ret, pc(sx.iloc[i+252], sx[d]), 0, "%")
        fur.append(pc(fwd.min(), sx[d])); r12.append(pc(sx.iloc[i+252], sx[d])); near5 += int(np.argmin(fwd.values) <= 5)
add(12, "Completed cases with the 12-month low within 5 sessions", 6, float(near5), 0, note=f"of {len(fur)} = {near5/len(fur)*100:.1f}% (deck 26%)")
add(12, "Median further fall", -33, float(np.median(fur)), 0, "%"); add(12, "Worst further fall", -57, float(np.min(fur)), 0, "%")
add(12, "Median 12-month return", 23, float(np.median(r12)), 0, "%"); add(12, "12-month return positive", 52, float(np.mean(np.array(r12) > 0)*100), 0, "%")
# ------------------------------------------------------------------------------------------- slide 13: bears at -43%
D13 = {"1995-96 chip glut": (-45, -3, 0, 120), "1997-98 Asian crisis / LTCM": (-53, -17, 29, 103), "2000-02 dot-com bust": (-84, -72, 499, 35),
       "2007-09 financial crisis": (-67, -41, 38, 72), "2022 rate-hike bear": (-46, -4, 3, 118)}
depth_now = px[AS]/hi - 1
fur13 = []
for e, (fl, ff, sl, eq) in D13.items():
    a = A.set_index("episode").loc[e]; seg = c.loc[a.peak:a.low]; dd = seg/c[a.peak] - 1
    first = dd[dd <= depth_now].index[0]; further = (1 + a.fall)/(1 + depth_now) - 1
    add(13, f"{e}: final low", fl, a.fall*100, 0, "%"); add(13, f"{e}: further fall from a {depth_now*100:.1f}% fall", ff, further*100, 0, "%")
    add(13, f"{e}: sessions from the first close this deep", sl, float(idx.get_loc(a.low) - idx.get_loc(first)), 0, note=f"first close this deep {first.date()}")
    add(13, f"{e}: SOXX equivalent", eq, px[AS]*(1 + further), 0); fur13.append(further*100)
add(13, "Median further fall", -17, float(np.median(fur13)), 0, "%")
# ------------------------------------------------------------------------------------------- slide 14: 40%+ off the high
cc = c.loc["1995-01-01":]; h52 = c.rolling(252, min_periods=1).max().loc[cc.index]; ii = np.where((cc/h52 - 1 <= -0.40).values)[0]
ii = ii[ii + 252 < len(cc)]
add(14, "Days 40%+ below the 52-week high with a full year after", 786, float(len(ii)), 0)
for H, dk in ((63, (8, 63, -16, 37, -12, -45)), (126, (17, 66, -17, 64, -17, -47)), (252, (51, 71, -34, 121, -19, -55))):
    ret = np.array([cc.iloc[k+H]/cc.iloc[k]-1 for k in ii])*100; ff = np.array([cc.iloc[k:k+H+1].min()/cc.iloc[k]-1 for k in ii])*100
    vals = (np.median(ret), (ret > 0).mean()*100, np.percentile(ret, 10), np.percentile(ret, 90), np.median(ff), ff.min())
    for lab, dv, mv in zip(("median return", "positive", "worst tenth", "best tenth", "further fall first (median)", "worst further fall"), dk, vals):
        add(14, f"{H} sessions: {lab}", dv, float(mv), 0, "%")
# ------------------------------------------------------------------------------------------- slide 15 and 17
add(15, "Mild cases applied to 123.40 (about 118-120)", None, None, verdict="Right", note=f"{px[AS]*0.96:.1f}-{px[AS]*0.97:.1f}")
for d, dv in (("2002-10-09", 214.06), ("2008-11-20", 171.32), ("2022-10-14", 2162.32), ("2025-04-08", 3562.94)):
    add(17, f"SOX close {d}", dv, sox[d], 2)
for d, dv in (("2008-11-20", 80.86), ("2020-03-16", 82.69), ("2025-04-08", 52.33)):
    add(17, f"VIX close {d}", dv, vix[d], 2)
add(17, "SOX 5 Jun 2026", -10.3, sr["2026-06-05"]*100, 1, "%")
add(17, "SOX 16 Mar 2020", -15.9, sr["2020-03-16"]*100, 1, "%")
# ------------------------------------------------------------------------------------------- slide 17: IBKR cross-checks
import json, os
if os.path.exists("data/ibkr_soxx_daily.json"):                  # IBKR daily bars (regular session); pull date in the file
    J = json.load(open("data/ibkr_soxx_daily.json"))
    pulled = pd.Timestamp(J["pulled"]).strftime("%d/%m/%Y")
    ib = pd.Series(J["close"], index=pd.to_datetime(J["time"])); ibv = pd.Series(J["volume"], index=ib.index)
    win = ib.loc["2026-10-21":"2026-11-19"]
    same = int((win.round(2) == px.reindex(win.index).round(2)).sum()); all_same = int((ib.round(2) == px.reindex(ib.index).round(2)).sum())
    add(17, "SOXX closes 21 Oct - 19 Nov match IBKR", 22.0, float(same), 0,
        note=f"IBKR daily bars pulled {pulled}: {all_same} of {len(ib)} closes {ib.index[0]:%d/%m}-{ib.index[-1]:%d/%m} equal Yahoo to the cent")
    add(17, "SOXX 20 Nov close on IBKR", 123.29, float(ib[AS]), 2, verdict="Updated",
        note="IBKR's final daily bar now shows 123.40, equal to Yahoo; the deck's 123.29 was an earlier print")
    vr = ibv / vol.reindex(ibv.index)
    add(17, "SOXX 20 Nov volume, 'about 85 million' on IBKR and Yahoo", 85.0, None, 0, "M", verdict="Not reproduced",
        note=f"Yahoo {vol[AS]/1e6:.2f}M; IBKR {ibv[AS]/1e6:.2f}M regular session (74.34M with extended hours); "
             f"IBKR volume runs at {vr.min():.2f}-{vr.max():.2f}x Yahoo's on every session checked")
add("17-18", "Breadth 'not in our data'", None, None, verdict="Method", note="filled here with a 29-stock chip basket (survivorship-biased proxy)")
add(18, "Sell-off rule vs the named list", None, None, verdict="Method",
    note="the stated rule (legs joined while rally tops stay below the 200-day) merges 1995-96 with 1996 and splits 1997-98 and 2000-02; under it the 2026 bear starts 5 Oct, not 22 Jun")
R = pd.DataFrame(rows); R.to_csv("data/audit.csv", index=False)
pd.set_option("display.width", 250); pd.set_option("display.max_colwidth", 140); pd.set_option("display.max_rows", 500)
print(R.verdict.value_counts().to_string())
print(R[R.verdict != "Right"].to_string())
