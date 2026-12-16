"""TA engine (reconstruction of the desk's ta-engine rules: the project doc claude/ta-engine.py was not
available in this repository). Every level printed here is computed from OHLCV, never read off a chart.

Usage:
  python3 ta_engine.py --px data/tv_nyse_orcl_1d.csv --bench QQQ=data/tv_nasdaq_qqq_1d.csv ... \
      --avwap 2026-06-01 --avwap 2026-01-02 --out out/ta_orcl.json

Rules implemented (documented so the output can be audited):
  Trend phase (1D): Stage 2 if close>SMA200, SMA50>SMA200 and SMA200 rising (20d); Stage 4 if close<SMA200,
    SMA50<SMA200 and SMA200 falling; Stage 1 (base) if Stage-4 MAs but close>SMA50 and SMA50 slope >= 0,
    or SMA200 slope flat (|20d slope| < 2%); Stage 3 (top) if Stage-2 MAs but close<SMA50. Sub-tag
    "repair" when close>EMA20>EMA50 inside Stage 4.
  Trend phase (1W): Weinstein on 30-week SMA (slope over 4 weeks) and 10-week SMA.
  Fib: retracements of the dominant swing (52-week high -> subsequent low) and extensions.
  Confluence: all candidate levels (MAs, AVWAPs, BB, Fibs, pivots, gaps, 52W extremes) clustered within
    0.5 x ATR14; a zone's score = number of distinct level families inside it.
  RSI(14) Wilder; divergence = last two pivot lows (highs) of price vs RSI within 60 bars.
  13eOBV = OBV with its 13-period EMA signal; state from OBV vs signal and 20d OBV slope.
  ATR14 Wilder; closing stop = structure - 0.5 x ATR; intraday hard stop = closing stop - 0.5 x ATR.
  RS: ratio vs each benchmark over 21/63/126/252 sessions + ratio vs its 50d SMA.
"""
import argparse, json
import numpy as np
import pandas as pd


# ---------- indicators ----------
def ema(s, n):
    return s.ewm(span=n, adjust=False).mean()


def sma(s, n):
    return s.rolling(n).mean()


def rma(s, n):
    return s.ewm(alpha=1.0 / n, adjust=False).mean()


def rsi(c, n=14):
    d = c.diff()
    up, dn = d.clip(lower=0), (-d).clip(lower=0)
    rs = rma(up, n) / rma(dn, n)
    return 100 - 100 / (1 + rs)


def atr(df, n=14):
    pc = df.c.shift()
    tr = pd.concat([df.h - df.l, (df.h - pc).abs(), (df.l - pc).abs()], axis=1).max(axis=1)
    return rma(tr, n)


def bbands(c, n=20, k=2.0):
    m = sma(c, n)
    sd = c.rolling(n).std(ddof=0)
    return m, m + k * sd, m - k * sd


def obv(c, v):
    return (np.sign(c.diff()).fillna(0) * v).cumsum()


def macd(c, f=12, s=26, sig=9):
    m = ema(c, f) - ema(c, s)
    return m, ema(m, sig)


def avwap(df, anchor):
    a = pd.Timestamp(anchor)
    w = df[df.date >= a].copy()
    tp = (w.h + w.l + w.c) / 3
    cv = (tp * w.v).cumsum() / w.v.cumsum()
    # volume-weighted std bands
    var = ((tp - cv) ** 2 * w.v).cumsum() / w.v.cumsum()
    return pd.DataFrame({'date': w.date, 'avwap': cv, 'sd': np.sqrt(var)})


def pivots(s, left=5, right=5, kind='low'):
    out = []
    vals = s.values
    for i in range(left, len(vals) - right):
        win = vals[i - left:i + right + 1]
        if kind == 'low' and vals[i] == win.min():
            out.append(i)
        if kind == 'high' and vals[i] == win.max():
            out.append(i)
    return out


def weekly(df):
    w = df.set_index('date').resample('W-FRI').agg({'o': 'first', 'h': 'max', 'l': 'min', 'c': 'last', 'v': 'sum'}).dropna()
    return w.reset_index()


# ---------- engine ----------
def phase_daily(d):
    r = d.iloc[-1]
    s200_slope = r.sma200 / d.sma200.iloc[-21] - 1
    s50_slope = r.sma50 / d.sma50.iloc[-21] - 1
    up_mas = r.sma50 > r.sma200
    if r.c > r.sma200 and up_mas and s200_slope > 0:
        ph = 'Stage 2 (advance)'
    elif r.c < r.sma200 and not up_mas and s200_slope < 0:
        ph = 'Stage 4 (decline)'
        if (r.c > r.sma50 and s50_slope >= 0) or abs(s200_slope) < 0.02:
            ph = 'Stage 1 (base attempt)'
    elif up_mas and r.c < r.sma50:
        ph = 'Stage 3 (top)'
    else:
        ph = 'Transition'
    repair = bool(r.c > r.ema20 > r.ema50) if 'Stage 4' in ph or 'Stage 1' in ph else None
    return dict(phase=ph, sma200_slope_20d=s200_slope, sma50_slope_20d=s50_slope, repair_tag=repair,
                close_vs_ema20=r.c / r.ema20 - 1, close_vs_ema50=r.c / r.ema50 - 1,
                close_vs_sma100=r.c / r.sma100 - 1, close_vs_sma200=r.c / r.sma200 - 1,
                ema20_slope_5d=r.ema20 / d.ema20.iloc[-6] - 1)


def phase_weekly(w):
    w = w.copy()
    w['sma30'] = sma(w.c, 30)
    w['sma10'] = sma(w.c, 10)
    w['rsi'] = rsi(w.c)
    r = w.iloc[-1]
    slope = r.sma30 / w.sma30.iloc[-5] - 1
    if r.c > r.sma30 and slope > 0:
        ph = 'Stage 2 (advance)'
    elif r.c < r.sma30 and slope < -0.005:
        ph = 'Stage 4 (decline)'
    elif r.c < r.sma30 and slope >= -0.005:
        ph = 'Stage 1 (base)'
    else:
        ph = 'Stage 3 (top)' if slope <= 0 else 'Transition'
    return dict(phase=ph, sma30w=r.sma30, sma30w_slope_4w=slope, sma10w=r.sma10, close_w=r.c, rsi_w=r.rsi,
                close_vs_sma30w=r.c / r.sma30 - 1)


def divergence(d, kind='bull', lookback=60, left=3, right=3):
    w = d.iloc[-lookback:].reset_index(drop=True)
    key = 'l' if kind == 'bull' else 'h'
    piv = pivots(w[key], left, right, 'low' if kind == 'bull' else 'high')
    if len(piv) < 2:
        return dict(found=False, note='fewer than 2 pivots')
    a, b = piv[-2], piv[-1]
    pa, pb, ra, rb = w[key][a], w[key][b], w.rsi[a], w.rsi[b]
    if kind == 'bull':
        found = bool(pb < pa and rb > ra)
    else:
        found = bool(pb > pa and rb < ra)
    return dict(found=found, p1_date=str(w.date[a].date()), p1=float(pa), rsi1=float(ra),
                p2_date=str(w.date[b].date()), p2=float(pb), rsi2=float(rb))


def rs_block(d, b, name):
    m = d[['date', 'c']].merge(b[['date', 'c']].rename(columns={'c': 'b'}), on='date')
    m['ratio'] = m.c / m.b
    out = {}
    for n in (21, 63, 126, 252):
        if len(m) > n:
            out[f'rel_{n}d'] = (m.c.iloc[-1] / m.c.iloc[-1 - n]) / (m.b.iloc[-1] / m.b.iloc[-1 - n]) - 1
            out[f'abs_bench_{n}d'] = m.b.iloc[-1] / m.b.iloc[-1 - n] - 1
    out['ratio_vs_sma50'] = m.ratio.iloc[-1] / m.ratio.rolling(50).mean().iloc[-1] - 1
    out['ratio_sma50_slope_10d'] = m.ratio.rolling(50).mean().iloc[-1] / m.ratio.rolling(50).mean().iloc[-11] - 1
    # Mansfield RS: ratio vs its 52-week (252d) SMA
    out['mansfield'] = (m.ratio.iloc[-1] / m.ratio.rolling(252).mean().iloc[-1] - 1) * 100
    out['bench'] = name
    return out


def beta(d, b, n=252):
    m = d[['date', 'c']].merge(b[['date', 'c']].rename(columns={'c': 'b'}), on='date').iloc[-n - 1:]
    r1, r2 = m.c.pct_change().dropna(), m.b.pct_change().dropna()
    return float(np.cov(r1, r2)[0, 1] / np.var(r2, ddof=1)), float(np.corrcoef(r1, r2)[0, 1])


def cluster(levels, width):
    levels = sorted([l for l in levels if np.isfinite(l['px'])], key=lambda x: x['px'])
    zones, cur = [], []
    for lv in levels:
        if cur and lv['px'] - cur[0]['px'] > width:
            zones.append(cur)
            cur = []
        cur.append(lv)
    if cur:
        zones.append(cur)
    out = []
    for z in zones:
        fams = sorted(set(x['fam'] for x in z))
        out.append(dict(lo=min(x['px'] for x in z), hi=max(x['px'] for x in z), mid=float(np.mean([x['px'] for x in z])),
                        score=len(fams), families=fams, members=[f"{x['name']} {x['px']:.2f}" for x in z]))
    return out


def run(px_path, benches, anchors, fib_hi_window=252, out=None):
    d = pd.read_csv(px_path, parse_dates=['date']).sort_values('date').reset_index(drop=True)
    d['ema20'], d['ema50'] = ema(d.c, 20), ema(d.c, 50)
    d['sma50'], d['sma100'], d['sma200'] = sma(d.c, 50), sma(d.c, 100), sma(d.c, 200)
    d['bbm'], d['bbu'], d['bbl'] = bbands(d.c)
    d['rsi'] = rsi(d.c)
    d['atr'] = atr(d)
    d['obv'] = obv(d.c, d.v)
    d['obv13'] = ema(d.obv, 13)
    d['macd'], d['macds'] = macd(d.c)
    d['rvol20'] = d.v / d.v.rolling(20).mean().shift()
    r = d.iloc[-1]
    res = dict(symbol=px_path, last_date=str(r.date.date()), close=float(r.c), open=float(r.o), high=float(r.h), low=float(r.l),
               volume=float(r.v), rvol20=float(r.rvol20), chg_1d=float(r.c / d.c.iloc[-2] - 1))
    res['ma'] = dict(ema20=r.ema20, ema50=r.ema50, sma50=r.sma50, sma100=r.sma100, sma200=r.sma200,
                     bb_mid=r.bbm, bb_up=r.bbu, bb_lo=r.bbl, bb_width=(r.bbu - r.bbl) / r.bbm)
    res['phase_1d'] = phase_daily(d)
    w = weekly(d)
    res['phase_1w'] = phase_weekly(w)
    # 52w stats
    y = d.iloc[-252:]
    hi_i, lo_i = y.h.idxmax(), y.l.idxmin()
    res['range_52w'] = dict(high=float(d.h[hi_i]), high_date=str(d.date[hi_i].date()), low=float(d.l[lo_i]),
                            low_date=str(d.date[lo_i].date()), pct_off_high=float(r.c / d.h[hi_i] - 1),
                            pct_above_low=float(r.c / d.l[lo_i] - 1))
    # Fib on dominant swing: 52w high -> lowest low after it
    after = d.loc[hi_i:]
    sl_i = after.l.idxmin()
    H, L = float(d.h[hi_i]), float(d.l[sl_i])
    fib = {f'{k:.3f}': L + (H - L) * k for k in (0.236, 0.382, 0.5, 0.618, 0.786)}
    res['fib'] = dict(swing_high=H, swing_high_date=str(d.date[hi_i].date()), swing_low=L, swing_low_date=str(d.date[sl_i].date()),
                      retrace_levels=fib, position=(float(r.c) - L) / (H - L),
                      ext_down_1272=H - (H - L) * 1.272)
    # AVWAPs
    av = {}
    for a in anchors:
        t = avwap(d, a)
        av[a] = dict(avwap=float(t.avwap.iloc[-1]), sd=float(t.sd.iloc[-1]), close_vs=float(r.c / t.avwap.iloc[-1] - 1),
                     anchor_bar_tp=float(t.avwap.iloc[0]))
    res['avwap'] = av
    # Momentum
    res['rsi'] = dict(rsi14=float(r.rsi), rsi14_5d_ago=float(d.rsi.iloc[-6]), min_60d=float(d.rsi.iloc[-60:].min()),
                      bull_div=divergence(d, 'bull'), bear_div=divergence(d, 'bear'))
    res['macd'] = dict(macd=float(r.macd), signal=float(r.macds), hist=float(r.macd - r.macds),
                       hist_5d_ago=float(d.macd.iloc[-6] - d.macds.iloc[-6]))
    obv_slope = float(d.obv.iloc[-1] - d.obv.iloc[-21])
    res['obv13'] = dict(obv=float(r.obv), obv_ema13=float(r.obv13), above_signal=bool(r.obv > r.obv13),
                        obv_change_20d=obv_slope, obv_change_60d=float(d.obv.iloc[-1] - d.obv.iloc[-61]),
                        price_change_60d=float(r.c / d.c.iloc[-61] - 1),
                        obv_at_low_vs_now=float(d.obv.iloc[-1] - d.obv[lo_i]))
    res['atr'] = dict(atr14=float(r.atr), atr_pct=float(r.atr / r.c),
                      rv20_ann=float(d.c.pct_change().iloc[-20:].std() * np.sqrt(252)),
                      rv60_ann=float(d.c.pct_change().iloc[-60:].std() * np.sqrt(252)))
    # Gaps (last 30 sessions, unfilled)
    gaps = []
    for i in range(len(d) - 30, len(d)):
        prev, cur = d.iloc[i - 1], d.iloc[i]
        if cur.l > prev.h:  # gap up
            filled = bool((d.l.iloc[i + 1:] <= prev.h).any()) if i + 1 < len(d) else False
            gaps.append(dict(date=str(cur.date.date()), type='up', lo=float(prev.h), hi=float(cur.l), filled=filled))
        if cur.h < prev.l:
            filled = bool((d.h.iloc[i + 1:] >= prev.l).any()) if i + 1 < len(d) else False
            gaps.append(dict(date=str(cur.date.date()), type='down', lo=float(cur.h), hi=float(prev.l), filled=filled))
    res['gaps_30d'] = gaps
    # pivots (swing levels) last 120 sessions
    z = d.iloc[-120:].reset_index(drop=True)
    ph = [dict(date=str(z.date[i].date()), px=float(z.h[i])) for i in pivots(z.h, 5, 5, 'high')]
    pl = [dict(date=str(z.date[i].date()), px=float(z.l[i])) for i in pivots(z.l, 5, 5, 'low')]
    res['pivots_120d'] = dict(highs=ph, lows=pl)
    # Confluence
    lv = []
    for k in ('ema20', 'ema50', 'sma50', 'sma100', 'sma200'):
        lv.append(dict(name=k.upper(), px=float(r[k]), fam='MA'))
    lv += [dict(name='BB upper', px=float(r.bbu), fam='BB'), dict(name='BB mid', px=float(r.bbm), fam='BB'),
           dict(name='BB lower', px=float(r.bbl), fam='BB')]
    for k, v in fib.items():
        lv.append(dict(name=f'Fib {k}', px=float(v), fam='FIB'))
    for a, v in av.items():
        lv.append(dict(name=f'AVWAP {a}', px=v['avwap'], fam='AVWAP'))
    for p in ph:
        lv.append(dict(name=f"Pivot H {p['date']}", px=p['px'], fam='PIVOT'))
    for p in pl:
        lv.append(dict(name=f"Pivot L {p['date']}", px=p['px'], fam='PIVOT'))
    for g in gaps:
        if not g['filled']:
            lv += [dict(name=f"Gap {g['date']} lo", px=g['lo'], fam='GAP'), dict(name=f"Gap {g['date']} hi", px=g['hi'], fam='GAP')]
    lv.append(dict(name='52W low', px=res['range_52w']['low'], fam='EXTREME'))
    lv.append(dict(name='52W high', px=res['range_52w']['high'], fam='EXTREME'))
    for rn in range(int(L // 10) * 10, int(H // 10) * 10 + 10, 10):
        lv.append(dict(name=f'Round {rn}', px=float(rn), fam='ROUND'))
    zones = cluster(lv, 0.5 * float(r.atr))
    for zz in zones:
        zz['side'] = 'support' if zz['hi'] < r.c else ('resistance' if zz['lo'] > r.c else 'pivot zone (price inside)')
        zz['dist_pct'] = (zz['mid'] / r.c - 1)
    res['confluence'] = sorted([zz for zz in zones if abs(zz['dist_pct']) < 0.45], key=lambda x: x['mid'])
    # RS + beta
    res['rs'] = {}
    for name, path in benches.items():
        b = pd.read_csv(path, parse_dates=['date']).sort_values('date')
        res['rs'][name] = rs_block(d, b, name)
        if name == 'SPX':
            res['beta_spx_1y'], res['corr_spx_1y'] = beta(d, b, 252)
            bw = weekly(b)
            m = w[['date', 'c']].merge(bw[['date', 'c']].rename(columns={'c': 'b'}), on='date').iloc[-105:]
            r1, r2 = m.c.pct_change().dropna(), m.b.pct_change().dropna()
            res['beta_spx_2y_weekly'] = float(np.cov(r1, r2)[0, 1] / np.var(r2, ddof=1))
    res['perf'] = {f'{n}d': float(r.c / d.c.iloc[-1 - n] - 1) for n in (5, 21, 63, 126, 252)}
    ytd0 = d[d.date < pd.Timestamp(year=r.date.year, month=1, day=1)].c.iloc[-1]
    res['perf']['ytd'] = float(r.c / ytd0 - 1)
    res['perf']['ytd_base_close'] = float(ytd0)
    if out:
        json.dump(res, open(out, 'w'), indent=1, default=float)
    return res, d


if __name__ == '__main__':
    ap = argparse.ArgumentParser()
    ap.add_argument('--px', required=True)
    ap.add_argument('--bench', action='append', default=[])
    ap.add_argument('--avwap', action='append', default=[])
    ap.add_argument('--out')
    a = ap.parse_args()
    benches = dict(x.split('=', 1) for x in a.bench)
    res, _ = run(a.px, benches, a.avwap, out=a.out)
    print(json.dumps(res, indent=1, default=lambda x: round(float(x), 4))[:20000])
