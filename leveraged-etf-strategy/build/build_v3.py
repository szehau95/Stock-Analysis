#!/usr/bin/env python3
"""Build the v3-only edition: the v3 rules against QQQ, QLD and TQQQ bought and held.

    python3 build_v3.py            -> writes ../v3-only/index.html from the templates in tpl_v3/
    python3 build_v3.py --facts    -> also prints the benchmark numbers that the text quotes

v3's own numbers (every value, yearly return, fall and trade) are the original document's, exactly as in
build.py. The benchmarks are worked out here from daily prices (bench.py): the same money as v3, on the
same day, put into QQQ, QLD or TQQQ and held without ever trading.
Inputs: data/drills.json, data/qqq_ind.json and data/bench_raw.json (see README.md).
"""
import bisect
import datetime as dt
import os
import re
import statistics
import sys
from html import escape

import build as P
import charts as C
import bench as B

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, '..', 'v3-only', 'index.html')
A0, A1 = '2000-05-31', '2026-11-13'      # the original's full run: $100k put in on 31 May 2000, valued on 13 Nov 2026

# (symbol, name, colour, css class, leverage)
FUNDS = [('QQQ', 'QQQ held', C.QQQH, 'qqqh', '1×'), ('QLD', 'QLD held', C.QLDH, 'qldh', '2×'),
         ('TQQQ', 'TQQQ held', C.TQQQH, 'tqqqh', '3×')]
SER, META = {}, {}
for _sym, *_ in FUNDS:
    SER[_sym], META[_sym] = B.spliced(_sym)
DATES = [d for d, _ in SER['QQQ']]
VAL = {s: [v for _, v in SER[s]] for s in SER}

# v3's figures, as the original reports them for 100% v3 (the rules running all of the money)
V3 = {'end': 74.0e6, 'cagr': 0.284, 'fall': -0.48, 'fall_when': 'Sep 2001 – Mar 2003', 'w12': -0.44, 'w5': -0.26,
      'losing': 7, 'cagr10': 0.327, 'fall10': -0.38, 'fall10_when': '2015–16',
      'cagr09': 0.362, 'fall09': -0.38, 'losing09': 4, 'losing09_txt': '2011 −19%, 2015 −1%,<br>2016 −14%, 2018 −2%',
      'anyday': {1: (0.86, -0.36, 0.33), 3: (1.00, 0.05, 1.45), 5: (1.00, 0.49, 2.93)}}


# ----------------------------------------------------------------------------
# benchmark arithmetic (all on QQQ's trading days)
# ----------------------------------------------------------------------------

def D(s):
    return dt.date.fromisoformat(s)


def idx(date):
    """Index of the last trading day on or before date."""
    return max(bisect.bisect_right(DATES, date) - 1, 0)


def growth(sym, a, b):
    return VAL[sym][idx(b)] / VAL[sym][idx(a)]


def held(sym, a, b, v0):
    """v0 put into sym at the close on a, held to the close on b: [(date, value)]."""
    i, j = idx(a), idx(b)
    base = VAL[sym][i]
    return [(DATES[k], v0 * VAL[sym][k] / base) for k in range(i, j + 1)]


def thin(pts, n=420):
    """Keep about n points for drawing, always including the first, last, lowest and highest."""
    if len(pts) <= n:
        return pts
    step = len(pts) / n
    keep = {int(i * step) for i in range(n)} | {len(pts) - 1}
    keep |= {min(range(len(pts)), key=lambda i: pts[i][1]), max(range(len(pts)), key=lambda i: pts[i][1])}
    return [pts[i] for i in sorted(keep)]


def low_from_start(sym, a, b):
    """Deepest point inside [a, b], measured from the value on a (0 if it never went below)."""
    i, j = idx(a), idx(b)
    return min(0.0, min(VAL[sym][i:j + 1]) / VAL[sym][i] - 1)


def max_fall(sym, a, b):
    """Deepest fall from a high to a later low inside [a, b]: (fall, high date, low date, date back at the high)."""
    i, j = idx(a), idx(b)
    v = VAL[sym]
    pk, best = i, (0.0, i, i)
    for k in range(i, j + 1):
        if v[k] > v[pk]:
            pk = k
        f = v[k] / v[pk] - 1
        if f < best[0]:
            best = (f, pk, k)
    f, p, lo = best
    back = next((DATES[k] for k in range(lo, len(v)) if v[k] >= v[p]), None)
    return f, DATES[p], DATES[lo], back


def worst_change(sym, a, b, years):
    """Worst change over any stretch of `years` that starts and ends inside [a, b]."""
    v = VAL[sym]
    worst = (9e9, None, None)
    for k in range(idx(a), idx(b) + 1):
        e = (D(DATES[k]) + dt.timedelta(days=round(365.25 * years))).isoformat()
        if e > b:
            break
        j = idx(e)
        r = v[j] / v[k] - 1
        if r < worst[0]:
            worst = (r, DATES[k], DATES[j])
    return worst


def anyday(sym, years, a='2010-01-01', b=A1):
    """Every trading day from a as a start, held `years`: (share that made money, worst, median)."""
    v = VAL[sym]
    k0 = bisect.bisect_left(DATES, a)
    res = []
    for k in range(k0, idx(b) + 1):
        e = (D(DATES[k]) + dt.timedelta(days=round(365.25 * years))).isoformat()
        if e > b:
            break
        res.append(v[idx(e)] / v[k] - 1)
    return sum(r > 0 for r in res) / len(res), min(res), statistics.median(res)


def yearly(sym, a=A0, b=A1):
    out = []
    for y in range(int(a[:4]), int(b[:4]) + 1):
        s = a if y == int(a[:4]) else f'{y - 1}-12-31'
        e = b if y == int(b[:4]) else f'{y}-12-31'
        out.append((y, growth(sym, s, e) - 1))
    return out


def cagr(sym, a, b):
    return growth(sym, a, b) ** (365.25 / (D(b) - D(a)).days) - 1


# ----------------------------------------------------------------------------
# formatting
# ----------------------------------------------------------------------------

def pct(x, digits=0, sign=True):
    """A fraction as a percentage: -0.583 -> '−58%'. Falls past 99.5% keep a decimal so they don't read as −100%."""
    p = x * 100
    if digits == 0 and -100 < p <= -99.5:
        digits = 1
    s = f"{p:+.{digits}f}%" if sign else f"{p:.{digits}f}%"
    return P.minus(s)


def money(v):
    return C.fmt_money(v)


def mon_year(iso):
    d = D(iso)
    return f"{C.MON[d.month - 1]} {d.year}"


def fdate(iso):
    return C.fmt_date(iso)


def parse_d(s):
    return dt.datetime.strptime(s, '%d %b %Y').date().isoformat()


def v3_row(rows, date):
    return next(r for r in rows if r['date'] == date)


def to_v3(s):
    """The original calls the rules on all the money '100% v3'; in this edition it is simply 'v3'."""
    return s.replace('100% v3', 'v3')


# ----------------------------------------------------------------------------
# summary numbers
# ----------------------------------------------------------------------------

def summary():
    S = {}
    for sym, *_ in FUNDS:
        f = max_fall(sym, A0, A1)
        f10 = max_fall(sym, '2009-12-31', A1)
        f09 = max_fall(sym, '2009-03-09', A1)
        ys = yearly(sym)
        S[sym] = {'end': 100e3 * growth(sym, A0, A1), 'cagr': cagr(sym, A0, A1), 'fall': f,
                  'w12': worst_change(sym, A0, A1, 1), 'w5': worst_change(sym, A0, A1, 5),
                  'losing': [(y, r) for y, r in ys if r < 0], 'years': ys,
                  'cagr10': cagr(sym, '2009-12-31', A1), 'fall10': f10,
                  'cagr09': cagr(sym, '2009-03-09', A1), 'fall09': f09,
                  'losing09': [(y, r) for y, r in ys if 2010 <= y <= 2025 and r < 0],
                  'anyday': {n: anyday(sym, n) for n in (1, 3, 5)}}
    return S


S = summary()
COLS = ['v3'] + [f[0] for f in FUNDS]
HEAD = {'v3': 'v3', 'QQQ': 'QQQ held', 'QLD': 'QLD held', 'TQQQ': 'TQQQ held'}


def th_cols(extra=''):
    return ''.join(f'<th class="r">{HEAD[c]}{extra}</th>' for c in COLS)


def summary_table():
    def when(f):
        return f'<small>{mon_year(f[1])} – {mon_year(f[2])}</small>'
    rows = [
        ('$100k on 31 May 2000 became', [f'<b>{money(V3["end"])}</b>'] + [f'<b>{money(S[s]["end"])}</b>' for s in COLS[1:]]),
        ('Return a year', [f'{V3["cagr"]*100:.1f}%'] + [f'{S[s]["cagr"]*100:.1f}%' for s in COLS[1:]]),
        ('Worst fall', [f'{pct(V3["fall"])} <small>{V3["fall_when"]}</small>'] + [f'{pct(S[s]["fall"][0])} {when(S[s]["fall"])}' for s in COLS[1:]]),
        ('Worst 12 months', [pct(V3['w12'])] + [pct(S[s]['w12'][0]) for s in COLS[1:]]),
        ('Worst 5 years', [pct(V3['w5'])] + [pct(S[s]['w5'][0]) for s in COLS[1:]]),
        ('Losing calendar years', [f'{V3["losing"]} of 27'] + [f'{len(S[s]["losing"])} of 27' for s in COLS[1:]]),
    ]
    since = [
        ('Return a year', [f'{V3["cagr10"]*100:.1f}%'] + [f'{S[s]["cagr10"]*100:.1f}%' for s in COLS[1:]]),
        ('Worst fall', [f'{pct(V3["fall10"])} <small>{V3["fall10_when"]}</small>'] + [f'{pct(S[s]["fall10"][0])} {when(S[s]["fall10"])}' for s in COLS[1:]]),
    ]
    body = ''.join(f'<tr><td>{a}</td>' + ''.join(f'<td class="r">{c}</td>' for c in cells) + '</tr>' for a, cells in rows)
    body += '<tr class="mark"><td colspan="5">Since January 2010</td></tr>'
    body += ''.join(f'<tr><td>{a}</td>' + ''.join(f'<td class="r">{c}</td>' for c in cells) + '</tr>' for a, cells in since)
    return f'<div class="scroll"><table class="tbl" id="summary-t"><thead><tr><th></th>{th_cols()}</tr></thead><tbody>{body}</tbody></table></div>'


def years_table():
    ys = {s: dict(S[s]['years']) for s in COLS[1:]}
    rows = []
    for k, y in enumerate(P.YEARS):
        yr = 2000 + k
        vals = [y[2]] + [round(ys[s][yr] * 100) for s in COLS[1:]]
        cells = ''.join(f'<td class="h" style="{P.heat(v)}">{P.minus(f"{v:+d}%")}</td>' for v in vals)
        rows.append(f'<tr><td class="nw"><b>{y[0]}</b></td>{cells}</tr>')
    return (f'<div class="scroll"><table class="tbl heat" id="years-t"><thead><tr><th>Year</th>{th_cols()}</tr></thead>'
            f'<tbody>{"".join(rows)}</tbody></table></div>')


BEARS = [('2000–02', 'Dot-com bust, from 31 May 2000 to 31 Dec 2002', A0, '2002-12-31', (2000, 2001, 2002)),
         ('2008', 'The financial crisis, calendar 2008', '2007-12-31', '2008-12-31', (2008,)),
         ('2022', 'Inflation and rate rises, calendar 2022', '2021-12-31', '2022-12-31', (2022,))]


def bears():
    out = []
    for name, sub, a, b, yrs in BEARS:
        g = 1.0
        for y in yrs:
            g *= 1 + P.YEARS[y - 2000][2] / 100
        out.append((name, sub, g - 1, {s: growth(s, a, b) - 1 for s in COLS[1:]}))
    return out


def bears_table():
    body = ''.join(f'<tr><td><b>{n}</b><small>{sub}</small></td><td class="r"><b>{pct(v)}</b></td>'
                   + ''.join(f'<td class="r">{pct(b[s])}</td>' for s in COLS[1:]) + '</tr>' for n, sub, v, b in bears())
    return f'<div class="scroll"><table class="tbl" id="bears-t"><thead><tr><th>Bear market</th>{th_cols()}</tr></thead><tbody>{body}</tbody></table></div>'


# the fourteen sell-offs (the original's falls of 10% or more), with v3 and the funds over the same dates
def falls():
    out = []
    for f in P.FALLS:
        a, b = parse_d(f[0]), parse_d(f[1])
        out.append({'peak': f[0], 'bottom': f[1], 'time': f[3], 'v3': f[5],
                    **{s: (growth(s, a, b) - 1) * 100 for s in COLS[1:]}})
    return out


FALLS = falls()


def falls_chart():
    rows = [dict(r, label=f"{r['peak']} → {r['bottom']}") for r in FALLS]
    series = [('TQQQ', 'TQQQ held', C.TQQQH), ('QLD', 'QLD held', C.QLDH), ('QQQ', 'QQQ held', C.QQQH), ('v3', 'v3', C.V3)]
    return C.dot_rows(rows, series, -100, 0, label_w=212, label_series=[], col_series=('v3', 'v3'), right_pad=44, row_h=23,
                      label='Fourteen sell-offs since 2000: how far v3, QQQ, QLD and TQQQ fell over the same dates')


def falls_table():
    body = []
    for r in FALLS:
        cells = ''.join(f'<td class="r">{P.minus(f"{r[s]:+.0f}%")}</td>' for s in COLS[1:])
        body.append(f'<tr><td class="nw">{r["peak"]}</td><td class="nw">{r["bottom"]}</td><td class="nw">{r["time"]}</td>'
                    f'<td class="r"><b>{P.minus(f"{r["v3"]:+d}%")}</b></td>{cells}</tr>')
    return (f'<div class="scroll"><table class="tbl" id="falls-t"><thead><tr><th>From</th><th>To</th><th>Time falling</th>{th_cols()}</tr></thead>'
            f'<tbody>{"".join(body)}</tbody></table></div>')


def since09_table():
    def losing(s):
        lst = S[s]['losing09']
        return f'<b>{len(lst)}</b><small>{", ".join(f"{y} {pct(r)}" for y, r in lst)}</small>' if lst else '<b>0</b>'
    rows = [('Return a year', [f'<b>{V3["cagr09"]*100:.1f}%</b>'] + [f'<b>{S[s]["cagr09"]*100:.1f}%</b>' for s in COLS[1:]]),
            ('Worst fall', [f'<b>{pct(V3["fall09"])}</b><small>{V3["fall10_when"]}</small>']
             + [f'<b>{pct(S[s]["fall09"][0])}</b><small>{mon_year(S[s]["fall09"][1])} – {mon_year(S[s]["fall09"][2])}</small>' for s in COLS[1:]]),
            ('Calendar years 2010–2025 that lost money', [f'<b>{V3["losing09"]}</b><small>{V3["losing09_txt"]}</small>'] + [losing(s) for s in COLS[1:]])]
    body = ''.join(f'<tr><td>{a}</td>' + ''.join(f'<td class="r">{c}</td>' for c in cells) + '</tr>' for a, cells in rows)
    return f'<div class="scroll"><table class="tbl" id="since09-t"><thead><tr><th>Since 9 Mar 2009</th>{th_cols()}</tr></thead><tbody>{body}</tbody></table></div>'


def anyday_table():
    body = []
    for n in (1, 3, 5):
        for k, s in enumerate(COLS):
            share, worst, typ = V3['anyday'][n] if s == 'v3' else S[s]['anyday'][n]
            first = f'<td rowspan="4"><b>{n} year{"s" if n > 1 else ""}</b></td>' if k == 0 else ''
            name = '<b>v3</b>' if s == 'v3' else HEAD[s]
            sh = f'{share*100:.2f}%' if 0.995 <= share < 1 else f'{share*100:.0f}%'      # never round a loser away to 100%
            body.append(f'<tr>{first}<td>{name}</td><td class="r"><b>{sh}</b></td><td class="r">{pct(worst)}</td><td class="r">{pct(typ)}</td></tr>')
    return ('<div class="scroll"><table class="tbl" id="anyday-t"><thead><tr><th>Held for</th><th></th><th class="r">Start days that made money</th>'
            f'<th class="r">Worst result</th><th class="r">Typical result</th></tr></thead><tbody>{"".join(body)}</tbody></table></div>')


# ----------------------------------------------------------------------------
# growth of $100k (year ends)
# ----------------------------------------------------------------------------

def year_ends():
    return [A0] + [f'{y}-12-31' for y in range(2000, 2026)] + [A1]


def hero():
    ends = year_ends()
    v, pts = 100e3, [(A0, 100e3)]
    for k, y in enumerate(P.YEARS):
        v *= 1 + y[2] / 100
        pts.append((ends[k + 1], v))
    scale = (V3['end'] / v) ** (1 / (len(pts) - 1))      # spread the rounding drift evenly over the years, as in build.py
    v3 = [(d, x * scale ** k) for k, (d, x) in enumerate(pts)]
    series = [(name, [(d, 100e3 * growth(sym, A0, d)) for d in ends], col, 1.7, '') for sym, name, col, *_ in reversed(FUNDS)]
    series.append(('v3', v3, C.V3, 2.8, ''))
    events = [('2000-05-31', '2002-10-09', 'Dot-com bust', 0), ('2007-10-31', '2009-03-09', '2008 crash', 0),
              ('2020-02-19', '2020-03-23', 'Covid', 0), ('2021-12-27', '2022-10-12', '2022 bear', 1)]
    return C.hero_chart(series, events, label='Growth of $100k from 31 May 2000: v3 against QQQ, QLD and TQQQ bought and held')


# ----------------------------------------------------------------------------
# the drills
# ----------------------------------------------------------------------------

def bench_start(did):
    """The benchmarks start at the drill's re-entry with v3's value that day; the 2026 drill is only days long, so its
    benchmarks start with the chart, at the 30 Mar 2026 bounce."""
    d = P.DR[did]
    a = d['rows'][0]['date'] if did == 'd2026' else d['start']
    return a, v3_row(d['rows'], a)['v3']['v']


def bench_end(did):
    """The drill's exit; for the 2026 drill, 13 Nov 2026, v3's last logged value."""
    return '2026-11-13' if did == 'd2026' else P.DR[did]['end']


GLANCE = []
for _k, _d in enumerate(P.DRILLS[:10]):
    _g = P.GLANCE[_k]
    _a, _v0 = bench_start(_d['id'])
    _b = bench_end(_d['id'])
    _v1 = v3_row(_d['rows'], _b)['v3']['v']
    assert abs((_v1 / _v0 - 1) * 100 - _g[5]) < 1.5, (_d['id'], _v1 / _v0, _g[5])
    GLANCE.append({'id': _d['id'], 'label': _g[0], 'sub': _g[1], 'start': _a, 'end': _b, 'v0': _v0, 'v1': _v1,
                   'res': {'v3': _g[5] / 100, **{s: growth(s, _a, _b) - 1 for s in COLS[1:]}},
                   'low': {'v3': _g[4] / 100, **{s: low_from_start(s, _a, _b) for s in COLS[1:]}}})


def low_txt(x):
    return 'never below' if x > -0.0005 else f'low {pct(x)}'


def glance_table():
    body = []
    for k, g in enumerate(GLANCE):
        if k == 3:
            body.append('<tr class="mark"><td colspan="7">2010–2018: each drill starts fresh with $100k</td></tr>')
        if k == 7:
            body.append('<tr class="mark"><td colspan="7">From 9 Apr 2020: one $1M fund, rolled over from drill to drill</td></tr>')
        best = max(COLS, key=lambda s: g['res'][s])
        cells = ''
        for s in COLS:
            v1 = g['v1'] if s == 'v3' else g['v0'] * (1 + g['res'][s])
            cls = ' best' if s == best else ''
            cells += f'<td class="r{cls}">{money(g["v0"])} → {money(v1)}<small>{pct(g["res"][s])} · {low_txt(g["low"][s])}</small></td>'
        extra = '<small>in full detail</small>' if g['id'] == 'd2000' else ''
        body.append(f'<tr><td class="nw"><a href="#{g["id"]}">{fdate(g["start"])}</a>{extra}</td><td>{g["sub"]}</td>'
                    f'<td class="nw">{fdate(g["end"])}</td>{cells}</tr>')
    return (f'<div class="scroll"><table class="tbl" id="glance-t"><thead><tr><th>Re-entry</th><th>What came next</th>'
            f'<th>Drill ends (next exit)</th>{th_cols()}</tr></thead><tbody>{"".join(body)}</tbody></table></div>')


def butterfly_chart():
    rows = [{'label': g['label'], 'sub': g['sub'], 'low': {s: g['low'][s] * 100 for s in COLS}, 'res': {s: g['res'][s] * 100 for s in COLS}}
            for g in GLANCE]
    keys = [('v3', 'v3', C.V3), ('QQQ', 'QQQ held', C.QQQH), ('QLD', 'QLD held', C.QLDH), ('TQQQ', 'TQQQ held', C.TQQQH)]
    return C.butterfly(rows, keys=keys, low_range=(-100, 0), res_range=(-100, 330), low_ticks=(-100, -50, 0),
                       res_ticks=(-100, 0, 100, 200, 300), low_w=120,
                       label='Each drill: the deepest fall inside it and the result at its end, for v3 and for QQQ, QLD and TQQQ held')


def log_table(drill, callmap, a, v0):
    rows = drill['rows']
    body = []
    first_between = rows[0]['segment'] == 'between'
    if first_between:
        body.append('<tr class="mark"><td colspan="8">Between drills</td></tr>')
    seen = False
    for r in rows:
        if r['segment'] == 'drill' and not seen:
            seen = True
            if first_between:
                lab = 'Your drill starts: the “correction is over” re-entry' if drill['id'] == 'd2026' else 'Drill starts: the “correction is over” re-entry'
                body.append(f'<tr class="mark"><td colspan="8">{lab}</td></tr>')
        n = callmap.get(r['date'])
        badge = f'<span class="kn">{n}</span>' if n else ''
        note = f' <i>{escape(r["note"])}</i>' if r['note'] else ''
        bench = ''.join(f'<td class="v b">{money(v0 * growth(s, a, r["date"])) if r["date"] >= a else "—"}</td>' for s in COLS[1:])
        body.append(
            f'<tr class="k-{P.CHIP.get(r["kinds"][0], "cash") if r["kinds"] else "cash"}"><td class="n">{badge}</td>'
            f'<td class="d">{P.short_d(r["date"])}</td><td class="a">{P.chips(r)}{note}</td>'
            f'<td class="v">{r["v3"]["txt"]}</td><td class="hl">{P.hl_cell(r["v3_hl"])}</td>{bench}</tr>')
    head = ('<thead><tr><th></th><th>Date</th><th>Action</th><th>v3</th><th>v3 until next action<small>high · low</small></th>'
            f'<th>QQQ held<small>from {P.short_d(a)}</small></th><th>QLD held</th><th>TQQQ held</th></tr></thead>')
    return f'<div class="scroll"><table class="log v3log">{head}<tbody>{"".join(body)}</tbody></table></div>'


def drill_assets(did):
    d = P.DR[did]
    o = P.DRILL_OPTS[did]
    rows = d['rows']
    d0 = C.D(rows[0]['date']) - dt.timedelta(days=12)
    d1 = min(C.D(rows[-1]['date']) + dt.timedelta(days=12), C.D(P.DOC_END))
    calls, keys = P.make_callouts(rows, d0, d1, extra=o.get('extra', ()), skip=o.get('skip', ()))
    extra = [(x, v) for x, v in P.EXTRA_V3 if rows[0]['date'] <= x <= rows[-1]['date']]
    end = P.DOC_END if did == 'd2026' else rows[-1]['date']
    a, v0 = bench_start(did)
    b = bench_end(did)
    values = [(name, thin(held(sym, a, b, v0)), col, 1.5, '') for sym, name, col, *_ in reversed(FUNDS)]
    values.append(('v3', C.value_series(rows, 'v3', 'v3_hl', extra), C.V3, 2.3, ''))
    svg = C.drill_chart(d, P.Q, calls, d0=rows[0]['date'], d1=d1.isoformat() if did == 'd2026' else None, extra_v3=extra,
                        phases=o.get('phases'), label=f"Drill {d['title']}: QQQ, the 200-day average, what v3 held, and v3 against QQQ, QLD and TQQQ held",
                        ref_date=d['start'], banks=[x for x in P.BANKS if rows[0]['date'] <= x <= end], segs=P.clip_segs(rows[0]['date'], end),
                        values=values)
    callmap = {r['date']: n for n, g in keys for r in g}
    key = to_v3(P.key_html(keys, override=P.OVERRIDE if did == 'd2000' else None))
    return svg, key, log_table(d, callmap, a, v0)


def result_line(g):
    """'v3: $100k → $240k (+140%), lowest −17%.' plus the same money in each fund over the same dates."""
    low = 'never below its start' if g['low']['v3'] > -0.0005 else f'lowest {pct(g["low"]["v3"])}'
    head = f'v3: {money(g["v0"])} → {money(g["v1"])} ({pct(g["res"]["v3"])}), {low}.'
    funds = ', '.join(f'{s} {money(g["v0"] * (1 + g["res"][s]))} ({pct(g["res"][s])})' for s in COLS[1:])
    return head, f'Held from the re-entry to {fdate(g["end"])}, the same {money(g["v0"])} became: {funds}.'


# ----------------------------------------------------------------------------
# the seven switch examples, with the funds held over the same days
# ----------------------------------------------------------------------------

def sw_values(a, b, upto=None):
    """v3's logged values in the window, and the funds held from v3's first value in the window to its last, so the
    end labels compare the same money on the same two dates. upto cuts the window short (the 2020 fund reset)."""
    v3 = [(d, v) for d, v in P.window_values(a, b, 'v3', 'v3_hl') if not upto or d <= upto]
    first = next((d, v) for d, v in v3 if d >= a)
    last = v3[-1][0]
    out = [(name, thin(held(sym, first[0], last, first[1]), 260), col, 1.4, '') for sym, name, col, *_ in reversed(FUNDS)]
    out.append(('v3', v3, C.V3, 2.0, ''))
    return out, first, v3[-1]


def switch_assets():
    out, starts = {}, {}
    minus = P.minus

    def add(key, a, b, **kw):
        vals, first, last = sw_values(a, b, kw.pop('upto', None))
        starts[key] = (first, last)
        out[key] = C.switch_chart(P.Q, a, b, kw.pop('segs', None) or P.clip_segs(a, b), kw.pop('calls'), values=vals, **kw)

    add('sw_in', '2002-12-02', '2003-08-15',
        calls=[{'n': 1, 'date': '2003-01-10'}, {'n': 2, 'date': '2003-01-21'}, {'n': 3, 'date': '2003-03-14'},
               {'n': 4, 'date': '2003-04-02'}, {'n': 5, 'date': '2003-04-10'}, {'n': 6, 'date': '2003-07-07'}],
        indicator={'key': 'dist', 'mult': 100, 'title': 'How far QQQ is above (+) or below (−) its 200-day average',
                   'lines': [(0, '0%: the 200-day line', C.MA)], 'fmt': lambda t: minus(f"{t:+.0f}%") if t else '0%',
                   'marks': [('2003-01-10', '2nd close above', 6, -8), ('2003-03-14', '2nd close above', 6, -8)]},
        ref_date='2003-01-10', banks=['2003-07-07'], label='Getting in, 2003: a false start in January and the real re-entry in March')
    add('sw_out', '2000-07-17', '2000-11-17',
        calls=[{'n': 1, 'date': '2000-08-25'}, {'n': 2, 'date': '2000-09-01'}, {'n': 3, 'date': '2000-09-12'},
               {'n': 4, 'date': '2000-10-10'}, {'n': 5, 'date': '2000-11-07'}],
        indicator={'key': 'rsi2', 'title': '2-day RSI (below 5 = deeply oversold)', 'lines': [(5, 'RSI 5: bounce level', C.STATE['BOUNCE'])],
                   'fmt': lambda t: f"{t:.0f}", 'range': (0, 100), 'marks': [('2000-09-12', 'RSI 7.6 on the exit day', 6, 4)]},
        ref_date='2000-09-12', label='Getting out, 12 Sep 2000: the hardest sell of the dot-com drill')
    add('sw_vol', '2020-01-15', '2020-06-30', upto='2020-03-12',
        calls=[{'n': 1, 'date': '2020-03-03'}, {'n': 2, 'date': '2020-03-12'}, {'n': 3, 'date': '2020-04-09'}, {'n': 4, 'date': '2020-05-07'}],
        indicator={'key': 'vol20', 'mult': 100, 'title': '20-day volatility of QQQ (yearly rate)',
                   'lines': [(35, '35%: step down', C.STATE['QQQ']), (32, '32%: step up', C.STATE['TQQQ'])],
                   'fmt': lambda t: f"{t:.0f}%", 'range': (0, 100),
                   'marks': [('2020-03-03', '36%', 6, -6), ('2020-04-09', '80%', 6, -4), ('2020-05-07', '31.7%', 6, 12)]},
        ref_date='2020-02-19', label='Too wild: stepping down to QQQ when volatility passed 35%, and back up below 32%, 2020')
    add('sw_stretch', '2020-06-01', '2020-11-13',
        calls=[{'n': 1, 'date': '2020-08-05'}, {'n': 2, 'date': '2020-08-06'}, {'n': 3, 'date': '2020-09-08'},
               {'n': 4, 'date': '2020-09-23'}, {'n': 5, 'date': '2020-10-06'}],
        indicator={'key': 'dist', 'mult': 100, 'title': 'How far QQQ is above its 200-day average',
                   'lines': [(25, '25%: stretched', C.STATE['QQQ']), (20, '20%: back to TQQQ', C.STATE['TQQQ'])],
                   'fmt': lambda t: f"{t:.0f}%", 'range': (5, 30),
                   'marks': [('2020-08-06', '25.2%', -6, -7, 'end'), ('2020-09-08', '18.0%', 6, 13)]},
        ref_date='2020-08-06', banks=['2020-08-05'], label='Stretched: stepping down to QQQ 25% above the 200-day, and back to TQQQ near 20%, 2020')
    add('sw_bank', '2019-03-01', '2020-03-31',
        calls=[{'n': 1, 'date': '2019-03-12'}, {'n': 2, 'date': '2019-05-03'}, {'n': 3, 'date': '2020-01-09'},
               {'n': 4, 'date': '2020-02-19'}, {'n': 5, 'date': '2020-03-03'}, {'n': 6, 'date': '2020-03-12'}],
        segs=P.clip_segs('2019-03-01', '2020-03-12') + [('2020-03-12', '2020-03-31', 'CASH')],
        ref_date='2019-03-12', banks=['2020-01-09'], label='Banking: two-thirds into VOO in January 2020, before the Covid crash')
    add('sw_hedge', '2000-09-01', '2001-09-28',
        calls=[{'n': 1, 'date': '2000-09-12'}, {'n': 2, 'date': '2000-11-07'}, {'n': 3, 'date': '2001-01-02'},
               {'n': 4, 'date': '2001-04-03'}, {'n': 5, 'date': '2001-09-04'}],
        ref_date='2000-09-12', label='The hedge and bounce trades, Sep 2000 – Sep 2001: making money while QQQ fell')
    add('sw_bounce', '2025-02-18', '2025-05-30',
        calls=[{'n': 1, 'date': '2025-03-07'}, {'n': 2, 'date': '2025-04-04'}, {'n': 3, 'date': '2025-04-09'},
               {'n': 4, 'date': '2025-05-05'}, {'n': 5, 'date': '2025-05-13'}],
        indicator={'key': 'rsi2', 'title': '2-day RSI', 'lines': [(70, '70: sell signal', C.INK2), (5, '5: bounce buy', C.STATE['BOUNCE'])],
                   'fmt': lambda t: f"{t:.0f}", 'range': (0, 100), 'marks': [('2025-04-04', '3.2', 6, 4), ('2025-04-09', '84.9', 6, 4)]},
        ref_date='2025-04-04', label='A bounce trade: bought on 4 Apr 2025 at RSI 3.2, sold on 9 Apr for +10.3%')
    for k, ((d, v), (e, w)) in starts.items():
        out[f'from_{k}'] = (f'v3, with the same {money(v)} put into QQQ, QLD and TQQQ on {fdate(d)} and held '
                            f'to {fdate(e)}, v3’s last logged value in the window')
    return out, starts


# ----------------------------------------------------------------------------
# legends, page assembly
# ----------------------------------------------------------------------------

LEGEND_VALUES = ('<div class="legend">' + P.sw('v3', 'v3', True) + P.sw('qqqh', 'QQQ held (1×)', True) +
                 P.sw('qldh', 'QLD held (2×)', True) + P.sw('tqqqh', 'TQQQ held (3×)', True) + '</div>')
LEGEND_DOTS = ('<div class="legend"><span class="lg"><i class="dt v3"></i>v3 (value at right)</span><span class="lg"><i class="dt qqqh"></i>QQQ held</span>'
               '<span class="lg"><i class="dt qldh"></i>QLD held</span><span class="lg"><i class="dt tqqqh"></i>TQQQ held</span></div>')
LEGEND_BARS = ('<div class="legend"><span class="lg"><i class="bx" style="background:var(--v3)"></i>v3</span><span class="lg"><i class="bx" style="background:var(--qqqh)"></i>QQQ held</span>'
               '<span class="lg"><i class="bx" style="background:var(--qldh)"></i>QLD held</span><span class="lg"><i class="bx" style="background:var(--tqqqh)"></i>TQQQ held</span></div>')

CSS_NOTE = '''/* VOICE  work: a plain-English handbook for one trading strategy, measured against three simple ways to own the same index
   IDEA   a printed rulebook with a scoreboard: each switch, the reading that fires it, and what holding QQQ, QLD or TQQQ did instead
   PICTURE growth of $100k since May 2000 for v3 and the three funds bought and held, the big crashes shaded
   COLOUR white paper, near-black ink, warm stone bands, brick red for the 200-day line; orange v3, a blue ramp light to dark for 1x, 2x, 3x held
   TYPE   Schibsted Grotesk 800 for headings, Inter for text and tables
   LAYOUT one 920px column: title and finding over key figures, then the growth chart full width; each part opens on a stone band */'''

CSS_EXTRA = '''
:root{--qqqh:#8db6e6;--qldh:#3a7dd0;--tqqqh:#173c6b}
.ln.qqqh{border-color:var(--qqqh)}.ln.qldh{border-color:var(--qldh)}.ln.tqqqh{border-color:var(--tqqqh)}
.dt.qqqh{background:var(--qqqh)}.dt.qldh{background:var(--qldh)}.dt.tqqqh{background:var(--tqqqh)}
.kpis{grid-template-columns:repeat(auto-fit,minmax(160px,1fr))}
.kpi .big{font-size:clamp(28px,3.8vw,36px)}
table.log.v3log{min-width:760px}
table.log td.v.b{font-weight:400;color:var(--ink2)}
.tbl td.best{font-weight:700}
.tbl td.best small{font-weight:400}
.res small{display:block;font-size:15px;font-weight:400;color:var(--ink2);margin-top:4px}
/* in dark mode, legends sit on a white card like the charts, so every series swatch keeps its contrast */
:root[data-theme=dark] .legend{background:#fff;color:#5a554e;padding:8px 12px;border-radius:8px}
@media(prefers-color-scheme:dark){:root:not([data-theme=light]) .legend{background:#fff;color:#5a554e;padding:8px 12px;border-radius:8px}}
.legend+.legend{margin-top:6px}
html{scroll-padding-top:80px}
.tw{grid-template-columns:repeat(auto-fit,minmax(180px,1fr))}
@media print{.res small{font-size:9pt}.tw{grid-template-columns:repeat(3,minmax(0,1fr));gap:10pt 16pt;break-inside:avoid}.scen p{font-size:9.4pt}.tw+.pull{break-before:avoid}.keep{break-inside:avoid}}
'''


def css():
    head = open(os.path.join(HERE, 'tpl', '00_head.html'), encoding='utf-8').read()
    s = re.search(r'<style>(.*?)</style>', head, re.S).group(1)
    s = re.sub(r'/\*.*?\*/', lambda m: CSS_NOTE, s, count=1, flags=re.S)
    return s.rstrip() + '\n' + CSS_EXTRA.strip() + '\n'


def kpis():
    def card(var, name, end, c, fall):
        return (f'<div class="kpi" style="--c:var(--{var})"><div class="nm">{name}</div><div class="big">{money(end)}</div>'
                f'<div class="sm"><b>{c*100:.1f}%</b> a year · worst fall <b>{pct(fall)}</b></div></div>')
    out = [card('v3', 'v3: the rules', V3['end'], V3['cagr'], V3['fall'])]
    for sym, name, col, cls, lev in FUNDS:
        out.append(card(cls, f'{sym} held ({lev})', S[sym]['end'], S[sym]['cagr'], S[sym]['fall'][0]))
    return '<div class="kpis">' + ''.join(out) + '</div>'


def build():
    A = {'css': css(), 'kpis': kpis(), 'hero': hero(), 'leverage': C.leverage_math(), 'flow': C.state_diagram(),
         'summary_table': summary_table(), 'years_table': years_table(), 'bears_table': bears_table(),
         'falls': falls_chart(), 'falls_table': falls_table(), 'since09_table': since09_table(), 'anyday_table': anyday_table(),
         'trades': to_v3(P.trades_chart()), 'overview': P.overview(), 'butterfly': butterfly_chart(), 'glance_table': glance_table(),
         'legend_values': LEGEND_VALUES, 'legend_states': P.LEGEND_STATES, 'legend_dots': LEGEND_DOTS, 'legend_bars': LEGEND_BARS}
    sw, _ = switch_assets()
    A.update(sw)
    gl = {g['id']: g for g in GLANCE}
    for did in P.DR:
        svg, key, log = drill_assets(did)
        A[f'chart_{did}'], A[f'key_{did}'], A[f'log_{did}'] = svg, key, log
        A[f'n_{did}'] = str(len(P.DR[did]['rows']))
        if did in gl:
            A[f'res_{did}'], A[f'bench_{did}'] = result_line(gl[did])
    return A


def facts():
    """Every computed number the text quotes, for writing and checking the templates."""
    p = lambda *a: print(*a, file=sys.stderr)
    for s in COLS[1:]:
        x = S[s]
        p(f"{s}: end {money(x['end'])} cagr {x['cagr']*100:.1f}% fall {pct(x['fall'][0])} {x['fall'][1:]} "
          f"w12 {pct(x['w12'][0])} {x['w12'][1:]} w5 {pct(x['w5'][0])} {x['w5'][1:]} losing {[(y, round(r*100,1)) for y, r in x['losing']]}")
        p(f"   since2010 {x['cagr10']*100:.1f}% fall {pct(x['fall10'][0])} {x['fall10'][1:]} | since Mar09 {x['cagr09']*100:.1f}% "
          f"fall {pct(x['fall09'][0])} losing09 {[(y, round(r*100,1)) for y, r in x['losing09']]}")
        p('   anyday', {n: tuple(round(v * 100) for v in t) for n, t in x['anyday'].items()})
        p('   meta', META[s])
    p('bears', [(n, pct(v), {s: pct(b[s]) for s in b}) for n, _, v, b in bears()])
    for r in FALLS:
        p('fall', r['peak'], r['bottom'], r['v3'], {s: round(r[s]) for s in COLS[1:]})
    for g in GLANCE:
        p('glance', g['id'], g['start'], g['end'], money(g['v0']), money(g['v1']),
          {s: (pct(g['res'][s]), pct(g['low'][s])) for s in COLS})
    _, starts = switch_assets()
    for k, ((d, v), (e, w)) in starts.items():
        p('switch', k, d, money(v), '->', e, 'v3', money(w), {s: money(v * growth(s, d, e)) for s in COLS[1:]})
    a, v0 = bench_start('d2026')
    p('d2026', a, money(v0), {s: money(v0 * growth(s, a, '2026-11-13')) for s in COLS[1:]})
    for s in COLS[1:]:
        f = max_fall(s, '2020-01-01', '2020-12-31')
        p('covid', s, pct(f[0]), f[1:3])


def main():
    A = build()
    if '--facts' in sys.argv:
        facts()
    tdir = os.path.join(HERE, 'tpl_v3')
    tpl = ''.join(open(os.path.join(tdir, f), encoding='utf-8').read() for f in sorted(os.listdir(tdir)) if f.endswith('.html'))
    missing = []

    def sub(m):
        k = m.group(1)
        if k not in A:
            missing.append(k)
            return m.group(0)
        return A[k]
    html = re.sub(r'\{\{(\w+)\}\}', sub, tpl)
    if missing:
        print('MISSING:', missing, file=sys.stderr)
    unused = [k for k in A if '{{' + k + '}}' not in tpl]
    if unused:
        print('unused assets:', unused, file=sys.stderr)
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    open(OUT, 'w', encoding='utf-8').write(html)
    print('wrote', os.path.normpath(OUT), f'{len(html)/1e6:.2f} MB', file=sys.stderr)


if __name__ == '__main__':
    main()
