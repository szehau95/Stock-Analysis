"""
06_marker_retest.py
(a) Bottom marker (20 Nov deck definition) in each completed rule-based bear: did the low before the marker hold?
(b) Bounce-then-pullback: inside bears (below the 200-day at the low), every rally of 15%+ off the running low that is
    followed by a pullback of 10%+ from the rally high. Did the running low hold, or did a lower close follow?
(c) What happened after each final low: first rally high in 20 sessions, depth of the first pullback (retest).
"""
import sys; sys.path.insert(0, "scripts")
import numpy as np, pandas as pd
p = pd.read_csv("data/panel.csv", index_col=0, parse_dates=True)
S = pd.read_csv("data/signals.csv", index_col=0, parse_dates=True)
B = pd.read_csv("data/episodes_rule.csv", parse_dates=["peak","low","break200"])
A = pd.read_csv("data/episodes_house.csv", parse_dates=["peak","low"])
c = p["close"]; idx = c.index; n = len(idx)
nxt = list(B.peak.iloc[1:]) + [idx[-1]]
mk = S["marker"].astype(bool)

# (a)
rows = []
for j, b in B.iterrows():
    if pd.isna(b.break200): continue
    end = nxt[j] if not b.open else idx[-1]
    f = mk.loc[b.break200:end]; fires = f[f].index
    if len(fires) == 0:
        rows.append(dict(bear=f"{b.peak.date()}->{b.low.date()}", open=b.open, marker=None)); continue
    F = fires[0]
    pre_low = c.loc[b.peak:F].min(); pre_low_d = c.loc[b.peak:F].idxmin()
    after = c.loc[F:end]
    broke = bool((after < pre_low).any())
    rows.append(dict(bear=f"{b.peak.date()}->{b.low.date()}", open=b.open, marker=F.date(), marker_vs_prelow=c[F]/pre_low-1,
                     pre_low=pre_low_d.date(), low_held=(not broke), final_low=b.low.date(),
                     further_after_marker=after.min()/c[F]-1, new_low_depth=(after.min()/pre_low-1 if broke else 0.0),
                     sessions_to_final=idx.get_loc(b.low)-idx.get_loc(F)))
M = pd.DataFrame(rows); M.to_csv("data/marker_outcomes.csv", index=False)
pd.set_option("display.width", 250)
fm = M.copy()
for col in ["marker_vs_prelow","further_after_marker","new_low_depth"]: fm[col] = (fm[col]*100).round(1)
print(fm.to_string())
done = M[(M.open == False) & M.marker.notna()]
print(f"\n(a) completed bears with a marker: {len(done)}; pre-marker low held in {int(done.low_held.sum())}; broke in {int((~done.low_held.astype(bool)).sum())}")
print("    when it broke, new low below the pre-marker low: median %.1f%%, range %.1f%% to %.1f%%" % (
      done[~done.low_held.astype(bool)].new_low_depth.median()*100, done[~done.low_held.astype(bool)].new_low_depth.min()*100, done[~done.low_held.astype(bool)].new_low_depth.max()*100))

# (b) bounce-then-pullback episodes inside bears: running low must be 20%+ below the 52-week high and below the
#     200-day. Outcome: did any close in the next 252 sessions undercut the running low?
ev = []
cv = c.values; dd = p["dd52"].values; g = p["gap200"].values
t = 250; state = "seek"; rl = None; rh = None
while t < n:
    x = cv[t]
    if state == "seek":
        if dd[t] <= -0.20 and g[t] < 0 and (rl is None or x < cv[rl]): rl = t
        if rl is not None and x >= 1.15*cv[rl] and t - rl <= 25: state = "rally"; rh = t
        if rl is not None and t - rl > 120 and state == "seek": rl = None     # stale low
    elif state == "rally":
        if x > cv[rh]: rh = t
        if x < cv[rl]: state = "seek"; rl = t; rh = None
        elif t - rh > 25: state = "seek"; rl = None; rh = None        # no 10% pullback within 25 sessions of the rally high
        elif x <= 0.90*cv[rh]:
            later = cv[t+1:min(n, t+253)]
            complete = (t + 252) < n
            broke = bool((later < cv[rl]).any())
            ev.append(dict(low=idx[rl].date(), low_px=p["px"].iloc[rl], rally_high=idx[rh].date(), rally=cv[rh]/cv[rl]-1,
                           pull_low_vs_low=(cv[t:min(n, t+15)].min()/cv[rl]-1),
                           trigger=idx[t].date(), held=(not broke), complete=complete,
                           undercut=(later.min()/cv[rl]-1 if broke else 0.0), dd_at_low=dd[rl]))
            state = "seek"; rl = None; rh = None
    t += 1
E = pd.DataFrame(ev); E.to_csv("data/bounce_pullback.csv", index=False)
fe = E.copy()
for col in ["rally","undercut","dd_at_low"]: fe[col] = (fe[col]*100).round(1)
print("\n(b) bounce >=15% off a bear-market low (20%+ off the 52w high, below the 200-day), then a 10%+ pullback:")
print(fe.to_string())
d2 = E[E.complete]
print(f"completed: {len(d2)} events; low held for 12 months in {int(d2.held.sum())} ({d2.held.mean()*100:.0f}%); undercut median {d2[~d2.held].undercut.median()*100:.1f}%")
deep = d2[d2.dd_at_low <= -0.35]
print(f"  lows 35%+ below the 52w high: {len(deep)} events, held {int(deep.held.sum())}")
