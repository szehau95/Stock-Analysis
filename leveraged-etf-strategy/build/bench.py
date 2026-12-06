"""Buy-and-hold benchmarks for the v3 guide: QQQ, QLD (2x) and TQQQ (3x).

QQQ uses its dividend-adjusted close. QLD and TQQQ use their own dividend-adjusted closes
from launch (21 Jun 2006 and 11 Feb 2010). Before launch each is modelled as

    L x (QQQ's daily price change) - (L - 1) x (T-bill rate + spread) - fees

with the spread chosen so that the model, run over the years the real fund exists,
ends exactly where the real fund ends. Input: data/bench_raw.json (fetch_benchmarks.py).
"""
import bisect
import datetime as dt
import json
import math
import os

HERE = os.path.dirname(os.path.abspath(__file__))
DOC_END = '2026-11-17'
FUNDS = {'QLD': (2, 0.0095), 'TQQQ': (3, 0.0095)}     # leverage, yearly fees

RAW = json.load(open(os.path.join(HERE, 'data', 'bench_raw.json')))
QQQ = [r for r in RAW['QQQ'] if r[0] <= DOC_END]
DATES = [r[0] for r in QQQ]
_irx = RAW['^IRX']
_irx_d = [r[0] for r in _irx]


def tbill(date):
    """13-week T-bill yield (as a fraction) on the last trading day on or before date."""
    i = bisect.bisect_right(_irx_d, date) - 1
    return _irx[max(i, 0)][1] / 100


def _days(a, b):
    return (dt.date.fromisoformat(b) - dt.date.fromisoformat(a)).days


def model_returns(L, fee, spread):
    """Daily returns of the modelled L x fund on every QQQ trading day (index 0 has none)."""
    out = [None]
    for i in range(1, len(QQQ)):
        d0, c0 = QQQ[i - 1][0], QQQ[i - 1][1]
        d1, c1 = QQQ[i][0], QQQ[i][1]
        yrs = _days(d0, d1) / 365
        out.append(L * (c1 / c0 - 1) - (L - 1) * (tbill(d0) + spread) * yrs - fee * yrs)
    return out


def real_returns(sym):
    rows = {r[0]: r[2] for r in RAW[sym] if r[0] <= DOC_END}
    out = [None]
    for i in range(1, len(QQQ)):
        a, b = rows.get(DATES[i - 1]), rows.get(DATES[i])
        out.append(b / a - 1 if a and b else None)
    return out


def calibrate(sym):
    L, fee = FUNDS[sym]
    real = real_returns(sym)
    first = next(i for i, r in enumerate(real) if r is not None)
    target = sum(math.log1p(r) for r in real[first:])

    def gap(s):
        m = model_returns(L, fee, s)
        return sum(math.log1p(r) for r in m[first:]) - target

    lo, hi = -0.05, 0.08
    for _ in range(50):
        mid = (lo + hi) / 2
        if gap(mid) > 0:
            lo = mid
        else:
            hi = mid
    return (lo + hi) / 2, first


def spliced(sym):
    """Daily index (start 1.0 on QQQ's first day) of buying and holding sym, as [(date, value)]."""
    if sym == 'QQQ':
        base = QQQ[0][2]
        return [(d, a / base) for d, _, a in QQQ], None
    s, first = calibrate(sym)
    L, fee = FUNDS[sym]
    model, real = model_returns(L, fee, s), real_returns(sym)
    v, out = 1.0, [(DATES[0], 1.0)]
    for i in range(1, len(QQQ)):
        r = real[i] if i >= first and real[i] is not None else model[i]
        v *= 1 + r
        out.append((DATES[i], v))
    return out, {'spread': s, 'launch': DATES[first - 1] if first else DATES[0]}


def at(series, date):
    """Value on the last trading day on or before date."""
    ds = [d for d, _ in series]
    i = bisect.bisect_right(ds, date) - 1
    return series[max(i, 0)][1]


def window(series, a, b):
    return [(d, v) for d, v in series if a <= d <= b]


def max_fall(series, a, b):
    """Deepest fall from a high to a later low inside [a, b]: (fall, peak date, low date, recovery date or None)."""
    w = window(series, a, b)
    peak_d, peak_v, best = w[0][0], w[0][1], (0, None, None)
    for d, v in w:
        if v > peak_v:
            peak_d, peak_v = d, v
        f = v / peak_v - 1
        if f < best[0]:
            best = (f, peak_d, d)
    rec = None
    if best[1]:
        pv = at(series, best[1])
        rec = next((d for d, v in series if d > best[2] and v >= pv), None)
    return best[0], best[1], best[2], rec


def worst_change(series, a, b, years):
    """Worst change over any `years`-long stretch that starts and ends inside [a, b]."""
    w = window(series, a, b)
    ds = [d for d, _ in w]
    worst = (math.inf, None, None)
    for i, (d, v) in enumerate(w):
        end = (dt.date.fromisoformat(d) + dt.timedelta(days=round(365.25 * years))).isoformat()
        if end > b:
            break
        j = bisect.bisect_right(ds, end) - 1
        r = w[j][1] / v - 1
        if r < worst[0]:
            worst = (r, d, w[j][0])
    return worst


def yearly(series, a, b):
    out = []
    y0, y1 = int(a[:4]), int(b[:4])
    for y in range(y0, y1 + 1):
        s = a if y == y0 else f'{y - 1}-12-31'
        e = b if y == y1 else f'{y}-12-31'
        out.append((y, at(series, e) / at(series, s) - 1))
    return out


def cagr(series, a, b):
    yrs = _days(a, b) / 365.25
    return (at(series, b) / at(series, a)) ** (1 / yrs) - 1


if __name__ == '__main__':
    A, B = '2000-05-31', '2026-11-13'
    for sym in ['QQQ', 'QLD', 'TQQQ']:
        s, meta = spliced(sym)
        print(sym, meta)
        g = at(s, B) / at(s, A)
        f = max_fall(s, A, B)
        print(f'  $100k -> ${100e3 * g:,.0f}  {cagr(s, A, B) * 100:.1f}%/yr  worst fall {f[0] * 100:.1f}% '
              f'({f[1]} -> {f[2]}, back {f[3]})')
        w12, w5 = worst_change(s, A, B, 1), worst_change(s, A, B, 5)
        print(f'  worst 12m {w12[0] * 100:.0f}% ({w12[1]}..{w12[2]})  worst 5y {w5[0] * 100:.0f}% ({w5[1]}..{w5[2]})')
        ys = yearly(s, A, B)
        print('  losing years', sum(r < 0 for _, r in ys), 'of', len(ys))
        print('  since 2010:', f'{cagr(s, "2009-12-31", B) * 100:.1f}%/yr', 'worst fall', f'{max_fall(s, "2009-12-31", B)[0] * 100:.1f}%',
              max_fall(s, "2009-12-31", B)[1:3])
        print('  years:', ' '.join(f'{y}:{r * 100:+.0f}' for y, r in ys))
