"""
03_episodes.py
(A) House catalogue: the 16 named semis sell-offs of 20%+ since 1995 plus the Mar 2026 shock (dates verified),
    measured on the semis series, the SOX index alone and SMH (with dividends) where it exists.
(B) Rule-based catalogue: 20% zigzag on daily closes; legs joined while the rally top between them stays below
    the 200-day (the rule stated on the 20 Nov deck's method page).
"""
import sys; sys.path.insert(0, "scripts")
import numpy as np, pandas as pd
from common import load, rsi_wilder, weekly_close, ASOF

p = pd.read_csv("data/panel.csv", index_col=0, parse_dates=True)
c = p["close"]; idx = c.index
sox = load("^SOX")["Close"].reindex(idx)
smh = load("SMH")["Adj Close"].reindex(idx)
soxx_px = p["px"]

HOUSE = [("1995-96 chip glut","1995-09","1996-01"),("1996 tech sell-off","1996-05","1996-07"),
("1997-98 Asian crisis / LTCM","1997-08","1998-10"),("2000-02 dot-com bust","2000-03","2002-10"),
("2004 inventory correction","2004-01","2004-09"),("2006 sell-off","2006-05","2006-07"),
("2007-09 financial crisis","2007-07","2008-11"),("2010 flash crash / euro","2010-04","2010-08"),
("2011 quake / US downgrade","2011-02","2011-08"),("2012 euro crisis / PC slump","2012-03","2012-07"),
("2015 China devaluation","2015-06","2015-08"),("2018 trade war / memory","2018-03","2018-12"),
("2020 Covid crash","2020-02","2020-03"),("2022 rate-hike bear","2021-12","2022-10"),
("Jul-Aug 2024 yen-carry unwind","2024-07","2024-08"),("2024-25 AI doubts + tariffs","2024-10","2025-04"),
("Mar 2026 US-Iran war","2026-02","2026-03")]

def peak_low(series, pk_guess, lo_guess, pad=15):
    s = series.dropna()
    if s.empty or s.index[0] > pk_guess: return None
    i0 = max(0, s.index.get_indexer([pk_guess], method="nearest")[0]-pad)
    j0 = s.index.get_indexer([lo_guess], method="nearest")[0]
    pk = s.iloc[i0:j0+1].idxmax()
    lo = s.loc[pk:].iloc[:(j0 - s.index.get_loc(pk)) + pad + 1].idxmin()
    return pk, lo, s[lo]/s[pk]-1, s.index.get_loc(lo)-s.index.get_loc(pk)

def recovery(series, pk, lo):
    s = series.dropna(); after = s.loc[lo:]; rec = after[after >= s[pk]]
    return rec.index[0] if len(rec) else None

rows = []
for name, pm, lm in HOUSE:
    pk = c.loc[pm].idxmax(); lo = c.loc[lm].idxmin()
    ses = idx.get_loc(lo) - idx.get_loc(pk)
    rec = recovery(c, pk, lo)
    r = dict(episode=name, peak=pk.date(), low=lo.date(), fall=c[lo]/c[pk]-1, sessions=ses,
             recovered=(rec.date() if rec is not None else None),
             yrs_to_recover=((rec-lo).days/365.25 if rec is not None else np.nan))
    a = peak_low(sox, pk, lo); r["sox_fall"] = a[2] if a else np.nan
    b = peak_low(smh, pk, lo)
    if b:
        r.update(smh_peak=b[0].date(), smh_low=b[1].date(), smh_fall=b[2], smh_sessions=b[3])
        rs = recovery(smh, b[0], b[1]); r["smh_recovered"] = rs.date() if rs is not None else None
    rows.append(r)
A = pd.DataFrame(rows)
A.to_csv("data/episodes_house.csv", index=False)

# ---------- rule-based ----------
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

piv, mode, last_i = zigzag(c)
legs = []
for k in range(len(piv)):
    if piv[k][0] != "P": continue
    pi = piv[k][1]; ti = piv[k+1][1] if k+1 < len(piv) else last_i
    legs.append(dict(pi=pi, ti=ti, open=(k+1 >= len(piv))))
gap = p["gap200"].values
bears = []
for L in legs:
    if bears and gap[L["pi"]] < 0:           # rally top below the 200-day -> same bear
        b = bears[-1]; b["legs"].append(L)
        if c.iloc[L["ti"]] < c.iloc[b["ti"]]: b["ti"] = L["ti"]
        b["open"] = L["open"]
    else:
        bears.append(dict(pi=L["pi"], ti=L["ti"], legs=[L], open=L["open"]))
out = []
n_obs = len(c)
for b in bears:
    pk, lo = idx[b["pi"]], idx[b["ti"]]
    seg = p["gap200"].iloc[b["pi"]:b["ti"]+1]
    brk = seg[seg < 0].index[0] if (seg < 0).any() else None
    # A 20% rally ends a leg, but a later leg can still join the latest bear (rally top below the 200-day) and set a
    # lower low. So the latest bear counts as completed for the history only once its low has stood for 252 sessions or
    # price has regained its peak; until then it is provisional and stays open (the 2026 bear after its 20% rally in Dec).
    provisional = (b is bears[-1]) and (b["ti"] > n_obs - 1 - 252) and not bool((c.iloc[b["ti"]:] >= c.iloc[b["pi"]]).any())
    out.append(dict(peak=pk.date(), low=lo.date(), fall=c[lo]/c[pk]-1, sessions=b["ti"]-b["pi"], legs=len(b["legs"]),
                    break200=(brk.date() if brk is not None else None), open=bool(b["open"] or provisional),
                    swing_done=not b["open"], provisional=bool(provisional and not b["open"])))
B = pd.DataFrame(out)
B.to_csv("data/episodes_rule.csv", index=False)
pd.set_option("display.width", 250)
print(A.assign(fall=(A.fall*100).round(1), sox_fall=(A.sox_fall*100).round(1), smh_fall=(A.smh_fall*100).round(1),
               yrs_to_recover=A.yrs_to_recover.round(2)).to_string())
print()
print(B.assign(fall=(B.fall*100).round(1)).to_string())
print("completed rule-based bears with a 200-day break:", int(((~B.open) & B.break200.notna()).sum()))
