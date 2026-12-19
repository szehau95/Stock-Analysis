"""
08_first_pullback.py
After each past low: the first 10% pullback from the rally high, how close it came back to the low, and whether the low
then held for 12 months. Compared with now (20 Nov 2026 low, 3 Dec rally high, 15 Dec pullback low, 17 Dec close above
the rally high).
Lows tested: the 16 house sell-off lows of 20%+ and the 20 rule-based bear lows (same method, two catalogues).
Also a sensitivity grid for the bounce/pullback/rebound base rate in 07_now.py section (6).
"""
import sys; sys.path.insert(0, "scripts")
import numpy as np, pandas as pd
pd.set_option("display.width", 250)
p = pd.read_csv("data/panel.csv", index_col=0, parse_dates=True)
c = p["close"]; idx = c.index; n = len(idx); cv = c.values
L = pd.read_csv("data/lows_table.csv", parse_dates=["low"])
B = pd.read_csv("data/episodes_rule.csv", parse_dates=["peak","low","break200"])

def first_pullback(lo, th=0.10, horizon=126):
    i = idx.get_loc(lo); m = i; t = i + 1
    while t < min(n, i + horizon):
        if cv[t] < cv[i]: return dict(kind="broke before a 10% pullback", t_break=idx[t].date())
        if cv[t] > cv[m]: m = t
        if cv[t] <= (1 - th) * cv[m]: break
        t += 1
    else:
        return dict(kind="no 10% pullback in 6 months", rally=cv[i:min(n, i+horizon)].max()/cv[i]-1)
    if t >= n: return dict(kind="open")
    u = t; pl = t
    while u < min(n, t + horizon) and cv[u] <= cv[m]:
        if cv[u] < cv[pl]: pl = u
        u += 1
    return dict(kind="pullback", rally_high=idx[m].date(), rally=cv[m]/cv[i]-1, ses_to_high=m-i, pullback_low=idx[pl].date(),
                pullback_vs_low=cv[pl]/cv[i]-1, retrace=(cv[m]-cv[pl])/(cv[m]-cv[i]), done=(u < n and cv[min(u, n-1)] > cv[m]))

def held12(lo):
    i = idx.get_loc(lo); later = cv[i+1:min(n, i+253)]
    return dict(complete=(i + 252) < n, held=not bool((later < cv[i]).any()), undercut=(later.min()/cv[i]-1 if (later < cv[i]).any() else 0.0))

rows = []
for _, a in L[L.fall <= -0.20].iterrows():
    r = dict(cat="house", episode=a.episode, low=a.low.date()); r.update(first_pullback(a.low)); r.update(held12(a.low)); rows.append(r)
for _, b in B[(B.open == False) & B.break200.notna()].iterrows():
    r = dict(cat="rule", episode=f"{b.peak.date()} -> {b.low.date()}", low=b.low.date()); r.update(first_pullback(b.low)); r.update(held12(b.low)); rows.append(r)
now = dict(cat="now", episode="2026 (20 Nov low)", low=pd.Timestamp("2026-11-20").date()); now.update(first_pullback(pd.Timestamp("2026-11-20")))
rows.append(now)
R = pd.DataFrame(rows); R.to_csv("data/first_pullback.csv", index=False)
f = R.copy()
for col in ["rally","pullback_vs_low","retrace","undercut"]: f[col] = (f[col]*100).round(1)
print(f.drop(columns=["t_break"], errors="ignore").to_string())

for cat in ("house", "rule"):
    d = R[(R.cat == cat) & (R.kind == "pullback")]
    print(f"\n[{cat}] lows with a 10%+ first pullback: {len(d)} of {int((R.cat == cat).sum())}; "
          f"median rally {d.rally.median()*100:.1f}%, pullback low {d.pullback_vs_low.median()*100:.1f}% above the low, retrace {d.retrace.median()*100:.0f}%")
    deep = d[d.retrace >= 0.70]
    print(f"   retrace >= 70%: " + "; ".join(f"{e} ({x*100:.0f}%, held 12m: {h}, undercut {u*100:.1f}%)" for e, x, h, u in zip(deep.episode, deep.retrace, deep.held, deep.undercut)))
    nop = R[(R.cat == cat) & (R.kind != "pullback")]
    print(f"   no 10% pullback / other: " + "; ".join(f"{e} [{k}]" for e, k in zip(nop.episode, nop.kind)))
    print(f"   held 12 months: all {int(R[R.cat == cat].held.sum())} of {int((R.cat == cat).sum())}; with a 10% pullback {int(d.held.sum())} of {len(d)}")

# ------------------------------------------------------------------ base rate for today's pattern, with sensitivity
# Every bear-market low (20%+ off the 52-week high, below the 200-day) followed by a bounce of B% within W sessions,
# a pullback of P% from the bounce high within W sessions of it, and a rebound of R% off the pullback low while the
# bear low is still intact. Outcome: no close below the bear low in the 252 sessions after the rebound.
dd = p["dd52"].values; g = p["gap200"].values
def events(Bp=0.15, Pp=0.10, Rp=0.05, W=25):
    ev = []; t = 250; state = "seek"; rl = rh = None
    while t < n:
        x = cv[t]
        if state == "seek":
            if dd[t] <= -0.20 and g[t] < 0 and (rl is None or x < cv[rl]): rl = t
            if rl is not None and x >= (1+Bp)*cv[rl] and t - rl <= W: state = "rally"; rh = t
            if rl is not None and t - rl > 120 and state == "seek": rl = None
        elif state == "rally":
            if x > cv[rh]: rh = t
            if x < cv[rl]: state = "seek"; rl = t; rh = None
            elif t - rh > W: state = "seek"; rl = None; rh = None
            elif x <= (1-Pp)*cv[rh]:
                m = t; conf = None; u = t
                while u < min(n, t+60):
                    if cv[u] < cv[rl]: break
                    if cv[u] < cv[m]: m = u
                    if cv[u] >= (1+Rp)*cv[m]: conf = u; break
                    u += 1
                if conf is not None:
                    later = cv[conf+1:min(n, conf+253)]
                    ev.append(dict(low=idx[rl], pullback_vs_low=cv[m]/cv[rl]-1, confirm=idx[conf], complete=(conf+252) < n,
                                   held=not bool((later < cv[rl]).any()), undercut=(later.min()/cv[rl]-1 if len(later) else np.nan)))
                state = "seek"; rl = rh = None
        t += 1
    return pd.DataFrame(ev)
rows = []
for Bp in (0.12, 0.15, 0.18):
    for Pp in (0.08, 0.10, 0.12):
        for Rp in (0.03, 0.05):
            for W in (25, 40):
                E = events(Bp, Pp, Rp, W); E = E[E.complete]
                bust = (E.low >= "2000-03-10") & (E.low < "2002-10-09")
                near = E.pullback_vs_low < 0.08
                rows.append(dict(bounce=Bp, pull=Pp, rebound=Rp, W=W, n=len(E), held=int(E.held.sum()),
                                 n_xb=int((~bust).sum()), held_xb=int(E[~bust].held.sum()),
                                 n_near=int(near.sum()), held_near=int(E[near].held.sum()),
                                 n_near_xb=int((near & ~bust).sum()), held_near_xb=int(E[near & ~bust].held.sum())))
G = pd.DataFrame(rows)
for a, b in (("held","n"),("held_xb","n_xb"),("held_near","n_near"),("held_near_xb","n_near_xb")):
    G[a+"_pct"] = (G[a]/G[b]*100).round(0)
G.to_csv("data/base_rate_sensitivity.csv", index=False)
print("\nbase-rate sensitivity (held = bear low not undercut within 12 months of the rebound):")
print(G.to_string())
print("\nacross %d variants: all events held %.0f%%-%.0f%% (median %.0f%%); outside the 2000-02 bust %.0f%%-%.0f%% (median %.0f%%)" % (
    len(G), G.held_pct.min(), G.held_pct.max(), G.held_pct.median(), G.held_xb_pct.min(), G.held_xb_pct.max(), G.held_xb_pct.median()))
print("  pullback within 8%% of the low: %.0f%%-%.0f%% (median %.0f%%); outside the bust %.0f%%-%.0f%% (median %.0f%%)" % (
    G.held_near_pct.min(), G.held_near_pct.max(), G.held_near_pct.median(), G.held_near_xb_pct.min(), G.held_near_xb_pct.max(), G.held_near_xb_pct.median()))
