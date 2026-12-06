#!/usr/bin/env python3
"""Build the Leveraged ETF Strategy guide.

    python3 build.py            -> writes ../index.html from the templates in tpl/

Inputs (see README.md):
  data/drills.json      every action-log row of the original document (made by data.py)
  data/qqq_ind.json     QQQ daily prices with the indicators v3 reads (made by fetch_qqq.py)
"""
import json, os, re, sys, datetime as dt
from html import escape

import charts as C

HERE = os.path.dirname(os.path.abspath(__file__))
DATA = os.path.join(HERE, 'data')
OUT = os.path.join(HERE, '..', 'index.html')
DOC_END = '2026-11-17'          # the original document's last trading day; nothing after it is shown

DRILLS = json.load(open(os.path.join(DATA, 'drills.json')))
DR = {d['id']: d for d in DRILLS}
Q = [r for r in json.load(open(os.path.join(DATA, 'qqq_ind.json'))) if r['date'] <= DOC_END]
QI = {r['date']: r for r in Q}
ROWS = [r for d in DRILLS for r in d['rows']]
SEGS = C.states_from_rows(ROWS, DOC_END)
BANKS = [r['date'] for r in ROWS if 'bank' in r['kinds']]
MAIN = {'in3', 'in1', 'out', 'up', 'down', 'bank'}

NUM = '①②③④⑤⑥⑦⑧⑨⑩⑪⑫⑬⑭⑮⑯⑰⑱⑲⑳'


# ----------------------------------------------------------------------------
# formatting
# ----------------------------------------------------------------------------

def fdate(d, year=True):
    return C.fmt_date(d, year)


def minus(s):
    return s.replace('-', '−')


def fpct(x, digits=1, sign=True):
    s = f"{x:+.{digits}f}%" if sign else f"{x:.{digits}f}%"
    return minus(s)


def fvol(v):
    p = v * 100
    if any(abs(p - t) < 1.0 for t in (35, 32)):
        return f"{p:.1f}%"
    return f"{p:.0f}%"


def fdist(v):
    return minus(f"{v*100:+.1f}%")


def reading(date):
    """Indicator readings on the signal day (the row's date; the 13 Nov 2026 row is a fill, so use 12 Nov)."""
    if date == '2026-11-13':
        date = '2026-11-12'
    d = C.D(date)
    for k in range(6):
        r = QI.get((d - dt.timedelta(days=k)).isoformat())
        if r:
            return r
    return None


# ----------------------------------------------------------------------------
# "why it switched here": plain-English reasons for every action
# ----------------------------------------------------------------------------

def prev_down_reason(row):
    """For a 'Back to TQQQ' row: was the step down caused by volatility or by a stretched market?"""
    i = ROWS.index(row)
    for r in reversed(ROWS[:i]):
        if 'down' in r['kinds']:
            return 'stretched' if 'stretched' in r['action'] else 'vol'
        if set(r['kinds']) & {'in1', 'in3', 'out'}:
            return 'vol'
    return 'vol'


def next_exit(row):
    i = ROWS.index(row)
    for r in ROWS[i + 1:]:
        if 'out' in r['kinds']:
            return r
    return None


def trade_result(row):
    if row['date'] == '2026-11-13':
        return 'Sold at the 17 Nov open for $663.05: −4.0% on the trade.'
    ex = next_exit(row)
    if not ex or not ex['v3']['v'] or not row['v3']['v']:
        return ''
    ch = ex['v3']['v'] / row['v3']['v'] - 1
    days = (C.D(ex['date']) - C.D(row['date'])).days
    span = f"{days} days" if days < 60 else (f"{days/30.4:.0f} months" if days < 730 else f"{days/365.25:.1f} years")
    return (f"100% v3 went from {row['v3']['txt']} to {ex['v3']['txt']} ({fpct(ch*100, 0)}) "
            f"by the {fdate(ex['date'])} exit, {span} later.")


def side(q, above):
    """Distance from the 200-day, left out when our data would put it on the wrong side or within a whisker."""
    d = q['dist']
    if (above and d < 0.003) or (not above and d > -0.003):
        return 'QQQ just above it' if above else 'QQQ just below it'
    return f"QQQ {abs(d)*100:.1f}% {'above' if above else 'below'} it"


def why(row, override=None):
    if override and row['date'] in override:
        return override[row['date']]
    q = reading(row['date'])
    v = q['vol20'] * 100
    out = []
    for k in row['kinds']:
        if k == 'in3':
            vol = f"Volatility {fvol(q['vol20'])} is" if v <= 35.0 else 'Volatility is'
            out.append(f"Second close above the 200-day average ({side(q, True)}). {vol} calm, 35% or less, so v3 buys TQQQ.")
        elif k == 'in1':
            vol = f"Volatility {fvol(q['vol20'])} is" if v > 35.0 else 'Volatility is'
            out.append(f"Second close above the 200-day average ({side(q, True)}). {vol} over 35%, so v3 buys plain QQQ, not TQQQ.")
        elif k == 'out':
            out.append(f"Second close below the 200-day average ({side(q, False)}). v3 sells everything and waits in cash.")
        elif k == 'down':
            if 'stretched' in row['action']:
                lvl = f"QQQ is {q['dist']*100:.1f}% above its 200-day average" if q['dist'] >= 0.2495 else 'QQQ is about 25% above its 200-day average'
                out.append(f"{lvl}: stretched. v3 swaps TQQQ for QQQ.")
            else:
                lvl = f"Volatility rose to {fvol(q['vol20'])}" if v > 35.0 else 'Volatility rose'
                out.append(f"{lvl}, over the 35% limit. v3 swaps TQQQ for QQQ.")
        elif k == 'up':
            if prev_down_reason(row) == 'stretched':
                lvl = f"back to {q['dist']*100:.1f}%" if q['dist'] <= 0.2005 else 'back to about 20%'
                out.append(f"QQQ is {lvl} above its 200-day, no longer stretched. v3 goes back to TQQQ.")
            else:
                lvl = f"Volatility fell to {fvol(q['vol20'])}" if v < 32.0 else 'Volatility fell'
                out.append(f"{lvl}, below 32%. v3 goes back to TQQQ.")
        elif k == 'bank':
            out.append("TQQQ was up about 75%. v3 moves two-thirds of it into the VOO vault.")
        elif k == 'bb':
            rsi = f"closed at {q['rsi2']:.1f}" if q['rsi2'] < 5 else 'closed'
            out.append(f"The 2-day RSI {rsi}, below 5: deeply oversold. v3 puts all the cash into QQQ for a short bounce.")
        elif k == 'bs':
            m = re.search(r'\(([^)]*)\)', row['action'])
            res = minus(m.group(1)) if m else ''
            if q['rsi2'] > 70:
                out.append(f"The 2-day RSI jumped to {q['rsi2']:.1f}, above 70: the bounce trade is sold ({res}).")
            else:
                out.append(f"Sell signal for the bounce trade (the first close above the 5-day average, an RSI above 70, or day 10): sold ({res}).")
        elif k == 'hedge':
            out.append("40 trading days in cash: half the cash goes into PSQ, which rises when QQQ falls.")
        elif k == 'hedgeoff':
            out.append("The PSQ hedge comes off.")
    if set(row['kinds']) & {'in1', 'in3'}:
        t = trade_result(row)
        if t:
            out.append(t)
    return ' '.join(out)


def short_action(row):
    s = row['action']
    s = s.replace('Bank two-thirds into VOO', 'Bank ⅔ into VOO')
    return s


# ----------------------------------------------------------------------------
# callouts: number the main switches of a drill, merging ones too close to draw apart
# ----------------------------------------------------------------------------

def make_callouts(rows, d0, d1, extra=(), skip=(), W=680, L=50, R=128, rows_avail=3, min_dx=21):
    xs = C.TimeScale(d0, d1, L, W - R)
    pick = [r for r in rows if r['date'] not in skip and (set(r['kinds']) & MAIN or r['date'] in extra)]
    groups, last = [], [-1e9] * rows_avail
    for r in pick:
        x = xs(r['date'])
        for i in range(rows_avail):
            if x - last[i] >= min_dx:
                last[i] = x
                groups.append([r])
                break
        else:
            groups[-1].append(r)
    calls, keys = [], []
    for n, g in enumerate(groups, 1):
        calls.append({'n': n, 'date': g[0]['date'], 'title': f"{n}: " + '; '.join(short_action(r) for r in g)})
        keys.append((n, g))
    return calls, keys


def key_html(keys, note='', override=None):
    items = []
    for n, g in keys:
        if len(g) == 1:
            r = g[0]
            items.append(f'<li><span class="kn">{n}</span><div><b>{fdate(r["date"])} · {escape(short_action(r))}</b>'
                         f'<span>{escape(why(r, override))}</span></div></li>')
        else:
            head = f'{fdate(g[0]["date"], g[0]["date"][:4] != g[-1]["date"][:4])} – {fdate(g[-1]["date"])}'
            sub = ''.join(f'<span class="sub"><b>{fdate(r["date"], False)}</b> {escape(short_action(r))}: {escape(why(r, override))}</span>' for r in g)
            items.append(f'<li><span class="kn">{n}</span><div><b>{head} · {len(g)} actions in quick succession</b>{sub}</div></li>')
    return f'<ol class="key">{"".join(items)}</ol>' + (f'<p class="keynote">{note}</p>' if note else '')


# ----------------------------------------------------------------------------
# action logs (every row of the original, unchanged)
# ----------------------------------------------------------------------------

CHIP = {'in3': 'tq', 'up': 'tq', 'in1': 'qq', 'down': 'qq', 'out': 'cash', 'bank': 'bank',
        'hedge': 'hedge', 'hedgeoff': 'hedge-off', 'bb': 'bounce', 'bs': 'bounce-off'}


def chips(row):
    parts = [p.strip() for p in row['action'].split(';')]
    out = []
    for p, k in zip(parts, row['kinds'] + [''] * (len(parts) - len(row['kinds']))):
        if p.lower().startswith('you filled'):
            out.append(f'<span class="fill">{escape(p)}</span>')
            continue
        cls = CHIP.get(k, 'cash')
        out.append(f'<span class="chip {cls}">{escape(p[0].upper() + p[1:])}</span>')
    return ' '.join(out)


def hl_cell(items):
    if not items:
        return ''
    hi, lo = items[0], items[1] if len(items) > 1 else None
    s = f'<span class="hi">▲ {hi["txt"]} <small>{short_d(hi["date"])}, {minus(hi["pct"])}</small></span>'
    if lo:
        s += f'<span class="lo">▼ {lo["txt"]} <small>{short_d(lo["date"])}, {minus(lo["pct"])}</small></span>'
    return s


def short_d(iso):
    d = C.D(iso)
    return f"{d.day} {C.MON[d.month-1]} {d.year % 100:02d}"


def log_table(drill, callmap):
    rows = drill['rows']
    body = []
    first_between = rows[0]['segment'] == 'between'
    if first_between:
        body.append('<tr class="mark"><td colspan="8">Between drills</td></tr>')
    seen_drill = False
    for r in rows:
        if r['segment'] == 'drill' and not seen_drill:
            seen_drill = True
            if first_between:
                lab = 'Your drill starts: the “correction is over” re-entry' if drill['id'] == 'd2026' else 'Drill starts: the “correction is over” re-entry'
                body.append(f'<tr class="mark"><td colspan="8">{lab}</td></tr>')
        n = callmap.get(r['date'])
        badge = f'<span class="kn">{n}</span>' if n else ''
        note = f' <i>{escape(r["note"])}</i>' if r['note'] else ''
        p = r['plan']
        dd = f'<small>({minus(escape(p["dd"]))})</small>' if p['dd'] else ''
        body.append(
            f'<tr class="k-{CHIP.get(r["kinds"][0], "cash") if r["kinds"] else "cash"}"><td class="n">{badge}</td>'
            f'<td class="d">{short_d(r["date"])}</td>'
            f'<td class="a">{chips(r)}{note}</td>'
            f'<td class="v">{p["txt"]}{dd}</td>'
            f'<td class="hl">{hl_cell(r["plan_hl"])}</td>'
            f'<td class="v">{r["v3"]["txt"]}</td>'
            f'<td class="hl">{hl_cell(r["v3_hl"])}</td>'
            f'<td class="v">{r["tq"]["txt"]}</td></tr>')
    head = ('<thead><tr><th></th><th>Date</th><th>Action</th><th>20/30/50<small>(from previous peak)</small></th>'
            '<th>20/30/50 until next action<small>high · low</small></th><th>100% v3</th>'
            '<th>100% v3 until next action<small>high · low</small></th><th>TQQQ 2-close</th></tr></thead>')
    return f'<div class="scroll"><table class="log">{head}<tbody>{"".join(body)}</tbody></table></div>'


# ----------------------------------------------------------------------------
# charts
# ----------------------------------------------------------------------------

def clip_segs(d0, d1):
    d0, d1 = C.D(d0).isoformat(), C.D(d1).isoformat()
    out = []
    for a, b, st in SEGS:
        if b <= d0 or a >= d1:
            continue
        out.append((max(a, d0), min(b, d1), st))
    return out


def held_series(start, end, v0=100e3):
    q = [r for r in Q if start <= r['date'] <= end]
    base = q[0]['adj']
    pts = [(r['date'], v0 * r['adj'] / base) for r in q]
    return pts[::5] + [pts[-1]]


def window_values(d0, d1, key, hl):
    """Logged values (actions, plus highs and lows between actions) in a window, with the last
    logged value before the window as an anchor so the line enters from the left edge."""
    pts = []
    before = [r for r in ROWS if r['date'] < d0 and r[key]['v']]
    if before:
        pts.append((before[-1]['date'], before[-1][key]['v']))
    for r in ROWS:
        if d0 <= r['date'] <= d1 and r[key]['v']:
            pts.append((r['date'], r[key]['v']))
        for h in (r.get(hl) or []) if hl else []:
            if d0 <= h['date'] <= d1:
                pts.append((h['date'], h['v']))
    seen = {}
    for d, v in pts:
        seen.setdefault(d, v)
    return sorted(seen.items())


EXTRA_V3 = [('2000-09-11', 91e3), ('2008-10-10', 66e3), ('2009-01-07', 108e3), ('2010-06-17', 110e3),
            ('2010-07-16', 78e3), ('2011-12-28', 76.5e3), ('2015-07-20', 113e3), ('2015-08-24', 96e3),
            ('2019-05-03', 113e3), ('2020-02-19', 170e3), ('2020-05-13', 1.06e6), ('2020-08-07', 1.85e6),
            ('2023-03-10', 2.85e6), ('2023-06-06', 4.84e6), ('2026-04-10', 13.6e6), ('2026-05-08', 20.1e6),
            ('2026-10-06', 23.1e6), ('2026-11-05', 19.4e6)]

OVERRIDE = {   # 2000-04 uses the original document's own numbers for every reading
    '2000-05-31': 'Second close above the 200-day average (QQQ 0.4% above it). Volatility 73%, more than double the 35% limit, so v3 buys QQQ, not TQQQ.',
    '2000-07-31': 'Second close below the 200-day average (QQQ 0.8% below it). v3 sells all its QQQ, +7% on the trade.',
    '2000-08-08': 'Second close above the 200-day (QQQ 3.4% above it). Volatility 42–43%, so QQQ again.',
    '2000-08-11': 'Second close below the 200-day (QQQ 0.5% below it): out, three days after going in.',
    '2000-08-15': 'Second close above the 200-day (QQQ 1.3% above it), volatility still over 35%: QQQ again.',
    '2000-08-25': 'Volatility fell to 29%, below the 32% re-entry level, with QQQ 5.5% above its 200-day: all the QQQ is switched into TQQQ.',
    '2000-09-12': 'Second close below the 200-day (QQQ 3.0% below it), even though the 2-day RSI of 7.6 looked badly oversold. The TQQQ trade lost 21% in 12 days; TQQQ fell another 42% over the next four weeks.',
    '2000-11-07': '40 trading days out of the market: half the cash goes into PSQ, which rises when QQQ falls.',
    '2001-01-02': 'Bounce buy on a 2-day RSI below 5. The surprise Fed cut on 3 Jan sent QQQ up 16.8% in a day, and the bounce was sold at once.',
    '2001-09-04': '2-day RSI 3.0, QQQ 29% below its 200-day: a routine bounce buy, at 100% v3’s peak of $215k. Held through 9/11 and sold at the 10-day limit on 24 Sep for −16.5%, the worst bounce in 26 years.',
    '2001-12-06': 'Back above the 200-day for the first time since Sep 2000 (QQQ 4.8% above it). Volatility 40%, so QQQ. The hedge comes off.',
    '2001-12-14': 'Two closes below the 200-day: exit to cash.',
    '2001-12-18': 'Two closes above, volatility 43%: enter QQQ.',
    '2001-12-21': 'Two closes below: exit to cash.',
    '2002-01-04': 'Two closes above, volatility 36%: enter QQQ.',
    '2002-01-14': 'Volatility down to 32%: switch to TQQQ.',
    '2002-01-17': 'Two closes below: exit to cash. The six whipsaw trades together cost 100% v3 about $25k.',
    '2003-01-10': 'Second close above the 200-day (QQQ 2.4% above it), volatility 33%, inside the calm zone: everything into TQQQ, and the hedge comes off. The false start.',
    '2003-01-21': 'Second close below the 200-day (QQQ 4.4% below it) and a 2-day RSI of 2.3: exit and a bounce buy the same day. The TQQQ trade lost 22% in 6 trading days, the worst in 26 years.',
    '2003-03-14': 'Second close above the 200-day (QQQ 3.8% above it), volatility 32%: everything into TQQQ. This trade made +103% over 14 months.',
    '2003-04-02': 'Volatility hit 36% during the invasion: switch to QQQ.',
    '2003-04-10': 'Volatility fell back to 30%: back to TQQQ.',
    '2003-07-07': 'TQQQ was up 75% since the 10 Apr switch back: two-thirds moved into the VOO vault.',
    '2004-05-10': 'Second close below the 200-day: exit to cash, and the drill ends with 100% v3 at $240k.',
}

DRILL_OPTS = {
    'd2000': dict(phases=[('2000-05-31', '2000-09-30', 'Phase 1'), ('2000-10-01', '2001-08-31', 'Phase 2'),
                          ('2001-09-01', '2002-01-31', 'Phase 3'), ('2002-02-01', '2003-12-31', 'Phase 4')],
                  held=True, extra=('2000-11-07', '2001-01-02', '2001-09-04'), skip=()),
    'd2004': dict(extra=('2004-07-14', '2006-06-12')),
    'd2008': dict(extra=('2008-10-06', '2008-11-20', '2009-03-02')),
    'd2010': dict(),
    'd2011': dict(extra=('2011-08-08',)),
    'd2015': dict(extra=()),
    'd2018': dict(extra=('2018-12-17', '2019-01-11')),
    'd2020': dict(),
    'd2022': dict(extra=('2022-02-23', '2022-04-04', '2022-06-10', '2022-10-11')),
    'd2025': dict(extra=('2025-04-04', '2025-04-09', '2025-05-05')),
    'd2026': dict(extra=('2026-03-30',)),
}


def drill_assets(did):
    d = DR[did]
    o = DRILL_OPTS[did]
    rows = d['rows']
    d0 = C.D(rows[0]['date']) - dt.timedelta(days=12)
    d1 = min(C.D(rows[-1]['date']) + dt.timedelta(days=12), C.D(DOC_END))
    calls, keys = make_callouts(rows, d0, d1, extra=o.get('extra', ()), skip=o.get('skip', ()))
    held = held_series(rows[0]['date'], d1.isoformat()) if o.get('held') else None
    extra = [(a, v) for a, v in EXTRA_V3 if rows[0]['date'] <= a <= rows[-1]['date']]
    end = DOC_END if did == 'd2026' else rows[-1]['date']
    segs = [s for s in clip_segs(rows[0]['date'], end)]
    svg = C.drill_chart(d, Q, calls, d0=rows[0]['date'], d1=d1.isoformat() if did == 'd2026' else None, extra_v3=extra,
                        held=held, phases=o.get('phases'), label=f"Drill {d['title']}: QQQ, the 200-day average, what v3 held and the value of each strategy",
                        ref_date=d['start'], banks=[b for b in BANKS if rows[0]['date'] <= b <= end], segs=segs)
    callmap = {}
    for n, g in keys:
        for r in g:
            callmap[r['date']] = n
    return svg, key_html(keys, override=OVERRIDE if did == 'd2000' else None), log_table(d, callmap), len(keys)


def switch_assets():
    out = {}
    pct0 = lambda f: f"{f:.0f}%"
    # 1. getting in: the false start and the real one, 2003
    a, b = '2002-12-02', '2003-08-15'
    calls = [{'n': 1, 'date': '2003-01-10'}, {'n': 2, 'date': '2003-01-21'}, {'n': 3, 'date': '2003-03-14'},
             {'n': 4, 'date': '2003-04-02'}, {'n': 5, 'date': '2003-04-10'}, {'n': 6, 'date': '2003-07-07'}]
    out['sw_in'] = C.switch_chart(Q, a, b, clip_segs(a, b), calls, indicator={
        'key': 'dist', 'mult': 100, 'title': 'How far QQQ is above (+) or below (−) its 200-day average',
        'lines': [(0, '0%: the 200-day line', C.MA)], 'fmt': lambda t: minus(f"{t:+.0f}%") if t else '0%',
        'marks': [('2003-01-10', '2nd close above', 6, -8), ('2003-03-14', '2nd close above', 6, -8)]},
        values=[('20/30/50', window_values(a, b, 'plan', 'plan_hl'), C.PLAN, 2.2, ''),
                ('100% v3', window_values(a, b, 'v3', 'v3_hl'), C.V3, 1.8, '')],
        ref_date='2003-01-10', banks=['2003-07-07'], label='Getting in, 2003: a false start in January and the real re-entry in March')
    # 2. getting out: 12 Sep 2000
    a, b = '2000-07-17', '2000-11-17'
    calls = [{'n': 1, 'date': '2000-08-25'}, {'n': 2, 'date': '2000-09-01'}, {'n': 3, 'date': '2000-09-12'},
             {'n': 4, 'date': '2000-10-10'}, {'n': 5, 'date': '2000-11-07'}]
    out['sw_out'] = C.switch_chart(Q, a, b, clip_segs(a, b), calls, indicator={
        'key': 'rsi2', 'title': '2-day RSI (below 5 = deeply oversold)', 'lines': [(5, 'RSI 5: bounce level', C.STATE['BOUNCE'])],
        'fmt': lambda t: f"{t:.0f}", 'range': (0, 100),
        'marks': [('2000-09-12', 'RSI 7.6 on the exit day', 6, 4)]},
        values=[('20/30/50', window_values(a, b, 'plan', 'plan_hl'), C.PLAN, 2.2, ''),
                ('100% v3', window_values(a, b, 'v3', 'v3_hl') , C.V3, 1.8, '')],
        ref_date='2000-09-12', label='Getting out, 12 Sep 2000: the hardest sell of the dot-com drill')
    # 3. too wild: step down to QQQ, 2020
    a, b = '2020-01-15', '2020-06-30'
    calls = [{'n': 1, 'date': '2020-03-03'}, {'n': 2, 'date': '2020-03-12'},
             {'n': 3, 'date': '2020-04-09'}, {'n': 4, 'date': '2020-05-07'}]
    out['sw_vol'] = C.switch_chart(Q, a, b, clip_segs(a, b), calls, indicator={
        'key': 'vol20', 'mult': 100, 'title': '20-day volatility of QQQ (yearly rate)',
        'lines': [(35, '35%: step down', C.STATE['QQQ']), (32, '32%: step up', C.STATE['TQQQ'])],
        'fmt': lambda t: f"{t:.0f}%", 'range': (0, 100),
        'marks': [('2020-03-03', '36%', 6, -6), ('2020-04-09', '80%', 6, -4), ('2020-05-07', '31.7%', 6, 12)]},
        values=None, ref_date='2020-02-19', label='Too wild: stepping down to QQQ when volatility passed 35%, and back up below 32%, 2020')
    # 4. stretched, 2020
    a, b = '2020-06-01', '2020-11-13'
    calls = [{'n': 1, 'date': '2020-08-05'}, {'n': 2, 'date': '2020-08-06'}, {'n': 3, 'date': '2020-09-08'},
             {'n': 4, 'date': '2020-09-23'}, {'n': 5, 'date': '2020-10-06'}]
    out['sw_stretch'] = C.switch_chart(Q, a, b, clip_segs(a, b), calls, indicator={
        'key': 'dist', 'mult': 100, 'title': 'How far QQQ is above its 200-day average',
        'lines': [(25, '25%: stretched', C.STATE['QQQ']), (20, '20%: back to TQQQ', C.STATE['TQQQ'])],
        'fmt': lambda t: f"{t:.0f}%", 'range': (5, 30),
        'marks': [('2020-08-06', '25.2%', -6, -7, 'end'), ('2020-09-08', '18.0%', 6, 13)]},
        values=[('20/30/50', window_values(a, b, 'plan', 'plan_hl'), C.PLAN, 2.2, ''),
                ('100% v3', window_values(a, b, 'v3', 'v3_hl'), C.V3, 1.8, ''),
                ('TQQQ 2-close', window_values(a, b, 'tq', None), C.TQ, 1.5, 'stroke-dasharray="4 3"')],
        ref_date='2020-08-06', banks=['2020-08-05'], label='Stretched: stepping down to QQQ 25% above the 200-day, and back to TQQQ near 20%, 2020')
    # 5. banking, 2019-20
    a, b = '2019-03-01', '2020-03-31'
    calls = [{'n': 1, 'date': '2019-03-12'}, {'n': 2, 'date': '2019-05-03'}, {'n': 3, 'date': '2020-01-09'},
             {'n': 4, 'date': '2020-02-19'}, {'n': 5, 'date': '2020-03-03'}, {'n': 6, 'date': '2020-03-12'}]
    out['sw_bank'] = C.switch_chart(Q, a, b, clip_segs(a, '2020-03-12') + [('2020-03-12', '2020-03-31', 'CASH')], calls,
        values=[('20/30/50', window_values(a, b, 'plan', 'plan_hl'), C.PLAN, 2.2, ''),
                ('100% v3', window_values(a, b, 'v3', 'v3_hl') + [], C.V3, 1.8, ''),
                ('TQQQ 2-close', window_values(a, b, 'tq', None), C.TQ, 1.5, 'stroke-dasharray="4 3"')],
        ref_date='2019-03-12', banks=['2020-01-09'], label='Banking: two-thirds into VOO in January 2020, before the Covid crash')
    # 6. hedge and bounces, 2000-01
    a, b = '2000-09-01', '2001-09-28'
    calls = [{'n': 1, 'date': '2000-09-12'}, {'n': 2, 'date': '2000-11-07'}, {'n': 3, 'date': '2001-01-02'},
             {'n': 4, 'date': '2001-04-03'}, {'n': 5, 'date': '2001-09-04'}]
    out['sw_hedge'] = C.switch_chart(Q, a, b, clip_segs(a, b), calls,
        values=[('20/30/50', window_values(a, b, 'plan', 'plan_hl'), C.PLAN, 2.2, ''),
                ('100% v3', window_values(a, b, 'v3', 'v3_hl'), C.V3, 1.8, ''),
                ('QQQ held', [(d, v * 86.3e3 / 100e3) for d, v in held_series('2000-09-12', b, 100e3)], C.HELD, 1.5, '')],
        ref_date='2000-09-12', label='The hedge and bounce trades, Sep 2000 – Sep 2001: making money while QQQ fell')
    # 7. bounce trade, 2025
    a, b = '2025-02-18', '2025-05-30'
    calls = [{'n': 1, 'date': '2025-03-07'}, {'n': 2, 'date': '2025-04-04'}, {'n': 3, 'date': '2025-04-09'},
             {'n': 4, 'date': '2025-05-05'}, {'n': 5, 'date': '2025-05-13'}]
    out['sw_bounce'] = C.switch_chart(Q, a, b, clip_segs(a, b), calls, indicator={
        'key': 'rsi2', 'title': '2-day RSI', 'lines': [(70, '70: sell signal', C.INK2), (5, '5: bounce buy', C.STATE['BOUNCE'])],
        'fmt': lambda t: f"{t:.0f}", 'range': (0, 100),
        'marks': [('2025-04-04', '3.2', 6, 4), ('2025-04-09', '84.9', 6, 4)]},
        values=[('100% v3', window_values(a, b, 'v3', 'v3_hl'), C.V3, 1.8, '')],
        ref_date='2025-04-04', label='A bounce trade: bought on 4 Apr 2025 at RSI 3.2, sold on 9 Apr for +10.3%')
    return out


# year-by-year table of the original (scorecard)
YEARS = [('2000 (from 31 May)', 1, 19, -8, '—', '', ''), ('2001', 1, 10, -27, '1%', '', ''), ('2002', 1, 12, -14, '1%', '', ''),
         ('2003', 37, 78, 90, '10%', '', ''), ('2004', 8, -1, -11, '9%', '', ''), ('2005', 5, -23, -29, '8%', '9%', '11%'),
         ('2006', 16, 7, 12, '9%', '12%', '10%'), ('2007', 18, 36, 36, '11%', '16%', '15%'), ('2008', -15, -3, -39, '7%', '6%', '2%'),
         ('2009', 47, 115, 101, '11%', '12%', '19%'), ('2010', 24, 27, -3, '12%', '16%', '31%'), ('2011', 1, -19, -41, '11%', '13%', '24%'),
         ('2012', 20, 41, 16, '12%', '14%', '25%'), ('2013', 21, 89, 119, '12%', '22%', '43%'), ('2014', 12, 26, 57, '12%', '15%', '28%'),
         ('2015', -3, -1, -15, '11%', '10%', '22%'), ('2016', 8, -14, -18, '11%', '11%', '23%'), ('2017', 28, 68, 118, '12%', '13%', '28%'),
         ('2018', -3, -2, 1, '11%', '8%', '12%'), ('2019', 32, 55, 61, '12%', '11%', '17%'), ('2020', 34, 82, 69, '13%', '19%', '32%'),
         ('2021', 20, 38, 82, '13%', '21%', '45%'), ('2022', -6, 7, -37, '13%', '14%', '33%'), ('2023', 32, 90, 121, '13%', '21%', '51%'),
         ('2024', 27, 36, 58, '14%', '21%', '48%'), ('2025', 40, 65, 32, '15%', '22%', '45%'), ('2026 to 13 Nov', 13, 39, -13, '15%', '20%', '45%')]
END_VALUES = {'plan': 3.81e6, 'v3': 74.0e6, 'tq': 5.74e6}


def hero():
    series = []
    for i, (key, name, col, sw, dash) in enumerate([('tq', 'TQQQ 2-close', C.TQ, 1.6, 'stroke-dasharray="4 3"'),
                                                    ('v3', '100% v3', C.V3, 2.0, ''), ('plan', '20/30/50', C.PLAN, 2.8, '')]):
        v = 100e3
        pts = [('2000-05-31', v)]
        for y in YEARS:
            r = y[1 + ['plan', 'v3', 'tq'].index(key)]
            v *= 1 + r / 100
            yr = 2000 + YEARS.index(y)
            pts.append((f'{yr}-12-31' if yr < 2026 else '2026-11-13', v))
        scale = (END_VALUES[key] / v) ** (1 / (len(pts) - 1))      # spread the rounding drift evenly over the years
        pts = [(d, val * scale ** k) for k, (d, val) in enumerate(pts)]
        print(f'hero {key}: compounded {v/1e6:.2f}M vs reported {END_VALUES[key]/1e6:.2f}M (scale {scale:.4f}/yr)', file=sys.stderr)
        series.append((name, pts, col, sw, dash))
    events = [('2000-05-31', '2002-10-09', 'Dot-com bust', 0), ('2007-10-31', '2009-03-09', '2008 crash', 0),
              ('2020-02-19', '2020-03-23', 'Covid', 0), ('2021-12-27', '2022-10-12', '2022 bear', 1)]
    return C.hero_chart(series, events, label='Growth of $100k from 31 May 2000: 20/30/50, 100% v3 and TQQQ 2-close')


FALLS = [('1 Sep 2000', '12 Oct 2000', -14, '1½ months', '27 Apr 2001 (6½ months)', -33, -30),
         ('22 May 2001', '23 Jul 2002', -16, '14 months', '28 May 2003 (10 months)', -16, -39),
         ('9 May 2006', '13 Jun 2006', -13, '1 month', '15 Nov 2006 (5 months)', -14, -13),
         ('19 Jul 2007', '16 Aug 2007', -11, '4 weeks', '19 Sep 2007 (1 month)', -26, -28),
         ('31 Oct 2007', '27 Oct 2008', -33, '12 months', '21 Aug 2009 (10 months)', -38, -53),
         ('19 Jan 2010', '8 Feb 2010', -11, '3 weeks', '11 Mar 2010 (1 month)', -23, -24),
         ('23 Apr 2010', '6 Jul 2010', -13, '2½ months', '13 Oct 2010 (3½ months)', -31, -47),
         ('22 Jul 2011', '3 Oct 2011', -14, '2½ months', '3 Feb 2012 (4 months)', -29, -39),
         ('18 May 2015', '20 Jan 2016', -13, '8 months', '27 Jul 2016 (6 months)', -22, -41),
         ('26 Jan 2018', '24 Dec 2018', -14, '11 months', '8 Apr 2019 (3½ months)', -18, -23),
         ('19 Feb 2020', '20 Mar 2020', -25, '4½ weeks', '9 Jun 2020 (2½ months)', -33, -62),
         ('27 Dec 2021', '27 Sep 2022', -15, '9 months', '2 Feb 2023 (4 months)', -6, -40),
         ('19 Feb 2025', '8 Apr 2025', -11, '1½ months', '6 May 2025 (4 weeks)', -12, -25),
         ('28 Jan 2026', '30 Mar 2026', -11, '2 months', '17 Apr 2026 (2½ weeks)', -11, -22)]


def falls_chart():
    rows = [{'label': f[0].split()[1] + ' ' + f[0].split()[2], 'sub': '', 'plan': f[2], 'v3': f[5], 'tq': f[6]} for f in FALLS]
    for r, f in zip(rows, FALLS):
        r['label'] = f"{f[0]} → {f[1]}"
    return C.dot_rows(rows, [('tq', 'TQQQ 2-close', C.TQ), ('v3', '100% v3', C.V3), ('plan', '20/30/50', C.PLAN)], -70, 0,
                      label_w=212, label_series=['plan'], label='Every 20/30/50 fall of 10% or more, with 100% v3 and TQQQ 2-close over the same dates',
                      row_h=23, right_pad=24)


SHARP_FALLS = [('1–11 Sep 2000', -7, -27), ('10–21 Sep 2001', -9, -17), ('14–22 Jan 2003', -7, -22), ('26 Feb – 5 Mar 2007', -9, -19),
               ('19 Jul – 16 Aug 2007', -12, -28), ('5 Jun – 3 Jul 2008', -9, -27), ('17 Jun – 16 Jul 2010', -10, -30),
               ('29 Jul – 5 Aug 2011', -7, -19), ('20 Jul – 24 Aug 2015', -8, -15), ('24 Jun 2016', -2, -11),
               ('3 May – 3 Jun 2019', -9, -28), ('19 Feb – 18 Mar 2020', -24, -33), ('11 Jun 2020', -6, -14), ('6 Oct – 5 Nov 2026', -7, -16)]
SHARP_RALLIES = [('28 Dec 2000 – 5 Jan 2001', 5, 31), ('10 Oct 2008 – 7 Jan 2009', 15, 64), ('11 Apr – 9 Jul 2003', 25, 87),
                 ('7 Jul – 30 Sep 2009', 30, 90), ('28 Dec 2011 – 26 Mar 2012', 24, 72), ('13 May – 7 Aug 2020', 30, 75),
                 ('10 Mar – 6 Jun 2023', 19, 70), ('9 Apr 2025', 9, 12), ('10 Apr – 8 May 2026', 14, 48)]


def sharp_chart():
    rows = [{'label': a, 'plan': p, 'v3': v} for a, p, v in SHARP_FALLS]
    f = C.dot_rows(rows, [('v3', '100% v3', C.V3), ('plan', '20/30/50', C.PLAN)], -40, 0, label_w=170,
                   label_series=['plan', 'v3'], label='Sharpest pullbacks: 20/30/50 against 100% v3 over the same days', row_h=22, right_pad=24)
    rows = [{'label': a, 'plan': p, 'v3': v} for a, p, v in SHARP_RALLIES]
    g = C.dot_rows(rows, [('v3', '100% v3', C.V3), ('plan', '20/30/50', C.PLAN)], 0, 100, label_w=170,
                   label_series=['plan', 'v3'], label='Sharpest rallies: 20/30/50 against 100% v3 over the same days', row_h=22, right_pad=24)
    return f, g


GLANCE = [('2000–04', 'Second leg of the dotcom crash', -6, 35, -17, 140, -58, -11),
          ('2004–08', 'Two years of chop', -3, 54, -36, 6, -37, -3),
          ('2008–10', 'Bear-market rally, then the crash', -29, 33, -34, 159, -38, 25),
          ('2010–11', 'Three failed re-entries', -7, 22, -27, 25, -28, 9),
          ('2011–12', 'Three failed re-entries', -10, 13, -24, 21, -33, -7),
          ('2015–18', 'A year of chop, then Brexit', -7, 41, -31, 60, -36, 116),
          ('2018–20', 'Q4 crash, May 2019 dip, then Covid', -10, 7, -18, 15, -29, -28),
          ('2020–22', 'Worked straight away', -0.7, 62, 0, 171, 0, 309),
          ('2022–25', 'Failed in 2 days, then the 2022 bear', -11, 67, -11, 202, -17, 176),
          ('2025–26', 'Worked straight away', -0.4, 28, -4, 49, -4, 30)]


def butterfly_chart():
    rows = [{'label': g[0], 'sub': g[1], 'low': {'plan': g[2], 'v3': g[4], 'tq': g[6]}, 'res': {'plan': g[3], 'v3': g[5], 'tq': g[7]}}
            for g in GLANCE]
    return C.butterfly(rows, label='Each drill: the deepest fall inside it, and the result at its end, for the three strategies')


def overview():
    drills = [(d['start'], d['end'] if d['id'] != 'd2026' else DOC_END, i + 1) for i, d in enumerate(DRILLS)]
    return C.overview_chart(Q, drills, label='QQQ from 2000 to 2026 with its 200-day average, and the eleven drills')


def sw(cls, label, line=False, dash=False):
    if line:
        return f'<span class="lg"><i class="ln {cls}{" dash" if dash else ""}"></i>{label}</span>'
    return f'<span class="lg"><i class="bx {cls}"></i>{label}</span>'


LEGEND_VALUES = ('<div class="legend">' + sw('plan', '20/30/50 (your plan)', True) + sw('v3', '100% v3', True) +
                 sw('tq', 'TQQQ 2-close', True, True) + sw('held', 'QQQ bought and held', True) + '</div>')
LEGEND_STATES = ('<div class="legend">' + sw('price', 'QQQ price', True) + sw('ma', '200-day average', True) +
                 sw('s-tq', '3× TQQQ') + sw('s-qq', '1× QQQ') + sw('s-cash', 'Cash (T-bills)') + sw('s-hedge', 'Cash + PSQ hedge') +
                 sw('s-bounce', 'Bounce trade') + '<span class="lg"><i class="vault"></i>Two-thirds banked into VOO</span>'
                 '<span class="lg"><i class="badge">1</i>Numbered switch, explained below the chart</span></div>')


def heat(v, scale_pos=120, scale_neg=45):
    if v >= 0:
        a = min(v / scale_pos, 1) * 0.42 + 0.05
        return f'background:rgba(37,125,224,{a:.2f})'
    a = min(-v / scale_neg, 1) * 0.5 + 0.08
    return f'background:rgba(220,60,61,{a:.2f})'


def years_table():
    rows = []
    for y in YEARS:
        cells = ''.join(f'<td class="h" style="{heat(v)}">{minus(f"{v:+d}%")}</td>' for v in y[1:4])
        rest = ''.join(f'<td class="r">{c}</td>' for c in y[4:])
        rows.append(f'<tr><td class="nw"><b>{y[0]}</b></td>{cells}{rest}</tr>')
    head = ('<thead><tr><th>Year</th><th class="r">20/30/50</th><th class="r">100% v3</th><th class="r">TQQQ 2-close</th>'
            '<th class="r">20/30/50: a year since 2000</th><th class="r">20/30/50: a year over the last 5 years</th>'
            '<th class="r">100% v3: a year over the last 5 years</th></tr></thead>')
    return f'<div class="scroll"><table class="tbl heat">{head}<tbody>{"".join(rows)}</tbody></table></div>'


def back(s):
    m = re.match(r'(.*) \((.*)\)$', s)
    return f'{m.group(1)}<small>{m.group(2)} after the bottom</small>' if m else s


def falls_table():
    rows = []
    for f in FALLS:
        rows.append(f'<tr><td class="nw">{f[0]}</td><td class="nw">{f[1]}</td><td class="r"><b>{minus(f"{f[2]:+d}%")}</b></td>'
                    f'<td class="nw">{f[3]}</td><td class="nw">{back(f[4])}</td><td class="r">{minus(f"{f[5]:+d}%")}</td><td class="r">{minus(f"{f[6]:+d}%")}</td></tr>')
    head = ('<thead><tr><th>Peak</th><th>Bottom</th><th class="r">20/30/50 fall</th><th>Time falling</th><th>Back to the old high</th>'
            '<th class="r">100% v3, same dates</th><th class="r">TQQQ 2-close, same dates</th></tr></thead>')
    return f'<div class="scroll"><table class="tbl">{head}<tbody>{"".join(rows)}</tbody></table></div>'


def trades_chart():
    """Every completed entry-to-exit trade from the drill logs, measured on the 100% v3 values logged at the two signal closes."""
    g = lambda r: (r.get('v3') or {}).get('v')
    tr, cur = [], None
    for r in ROWS:
        k = set(r['kinds'])
        if k & {'in3', 'in1'} and cur is None:
            cur = r
        elif 'out' in k and cur is not None:
            if g(cur) and g(r):
                tr.append((cur['date'], r['date'], (g(r) / g(cur) - 1) * 100))
            cur = None
    pre = [t for t in tr if t[0] < '2010-01-01']
    post = [t for t in tr if t[0] >= '2010-01-01']
    assert len(pre) == 23 and sum(t[2] > 0 for t in pre) == 5, (len(pre), sum(t[2] > 0 for t in pre))
    assert len(post) == 27 and sum(t[2] > 0 for t in post) == 9, (len(post), sum(t[2] > 0 for t in post))
    return C.trade_strip([
        (('2000–2009: 23 trades, 5 winners (22%)', 'Average winner +62%; winners added about 2.5× what the losers took away'), pre,
         [(1, 6, '6 losses', '2000–03'), (8, 15, '8 losses', '2004–05'), (18, 21, '4 losses', '2008–09')]),
        (('2010 – Nov 2026: 27 trades, 9 winners (33%)', 'Average winner +90%, average loser −7% (worst −16%); winners added about 6× what the losers took away'), post,
         [(0, 2, '3 losses', '2010'), (4, 7, '4 losses', '2011'), (9, 11, '3 losses', 'Dec 2012'), (13, 17, '5 losses', '2015–16')])],
        label='Every completed v3 trade since 2000, in order: the gain or loss of 100% v3 from entry to exit')


def build():
    A = {}
    A['hero'] = hero()
    A['leverage'] = C.leverage_math()
    A['flow'] = C.state_diagram()
    A.update(switch_assets())
    A['falls'] = falls_chart()
    A['sharp_falls'], A['sharp_rallies'] = sharp_chart()
    A['butterfly'] = butterfly_chart()
    A['years_table'] = years_table()
    A['falls_table'] = falls_table()
    A['trades'] = trades_chart()
    A['overview'] = overview()
    A['legend_values'] = LEGEND_VALUES
    A['legend_states'] = LEGEND_STATES
    for did in DR:
        svg, key, log, n = drill_assets(did)
        A[f'chart_{did}'], A[f'key_{did}'], A[f'log_{did}'] = svg, key, log
        A[f'n_{did}'] = str(len(DR[did]['rows']))
    return A


def main():
    A = build()
    tdir = os.path.join(HERE, 'tpl')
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
    open(OUT, 'w', encoding='utf-8').write(html)
    print('wrote', os.path.normpath(OUT), f'{len(html)/1e6:.2f} MB', file=sys.stderr)


if __name__ == '__main__':
    main()
