"""SVG chart builders for the Leveraged ETF Strategy guide.

Every chart is plain inline SVG (no JavaScript) so it prints identically to PDF
and shows in a browser. Data comes from two places only:
  * the original document's tables and action logs (drills.json), and
  * QQQ daily prices (dividend-adjusted) for the market panels.
"""
import math, zlib, datetime as dt
from html import escape

FONT = "Inter, 'Helvetica Neue', Arial, sans-serif"
INK, INK2, INK3 = '#191919', '#5c5c5c', '#8a8a8a'
GRID, AXIS = '#ece9e4', '#c9c4bc'
PLAN, V3, TQ, HELD = '#257de0', '#f47230', '#8c8c8c', '#b9b3aa'
QQQH, QLDH, TQQQH = '#8db6e6', '#3a7dd0', '#173c6b'   # QQQ, QLD, TQQQ bought and held
PRICE, MA = '#191919', '#c8371e'
STATE = {'TQQQ': '#0f8a2c', 'QQQ': '#f2a600', 'BOUNCE': '#6a4ce2', 'HEDGE': '#dc3c3d', 'CASH': '#d9d5cf'}
STATE_TINT = {'TQQQ': 0.10, 'QQQ': 0.16, 'BOUNCE': 0.20, 'HEDGE': 0.09, 'CASH': 0.0}
STATE_LABEL = {'TQQQ': '3× TQQQ', 'QQQ': '1× QQQ', 'BOUNCE': 'Bounce', 'HEDGE': 'Cash + hedge', 'CASH': 'Cash'}
STATE_TEXT_ON = {'TQQQ': '#ffffff', 'QQQ': '#0b0b0b', 'BOUNCE': '#ffffff', 'HEDGE': '#ffffff', 'CASH': '#3a3a3a'}
MON = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec']


def D(s):
    return s if isinstance(s, dt.date) else dt.date.fromisoformat(s)


def fmt_money(v, digits=None):
    if v < 1e3:
        return f"${v:,.0f}"
    if v >= 1e6:
        x = v / 1e6
        if digits is None:
            digits = 2 if x < 10 else 1
        return f"${x:.{digits}f}M"
    x = v / 1e3
    if digits is None:
        digits = 0 if x >= 100 or abs(x - round(x)) < 1e-9 else 1
    return f"${x:.{digits}f}k"


def tick_money(v):
    if v >= 1e6:
        x = v / 1e6
        return f"${x:g}M"
    if v < 1e3:
        return f"${v:g}"
    return f"${v/1e3:g}k"


def fmt_date(d, year=True):
    d = D(d)
    return f"{d.day} {MON[d.month-1]}" + (f" {d.year}" if year else '')


class TimeScale:
    def __init__(self, d0, d1, x0, x1):
        self.d0, self.d1, self.x0, self.x1 = D(d0), D(d1), x0, x1
        self.span = (self.d1 - self.d0).days or 1

    def __call__(self, d):
        return self.x0 + (D(d) - self.d0).days / self.span * (self.x1 - self.x0)


class LinScale:
    def __init__(self, v0, v1, y0, y1):
        self.v0, self.v1, self.y0, self.y1 = v0, v1, y0, y1

    def __call__(self, v):
        return self.y0 + (v - self.v0) / (self.v1 - self.v0) * (self.y1 - self.y0)


class LogScale(LinScale):
    def __call__(self, v):
        return self.y0 + (math.log(v) - math.log(self.v0)) / (math.log(self.v1) - math.log(self.v0)) * (self.y1 - self.y0)


def log_ticks(lo, hi, maxn=6):
    sets = ([1], [1, 3], [1, 2, 5], [1, 2, 3, 5], [1, 1.5, 2, 3, 5, 7], [1, 1.2, 1.5, 2, 2.5, 3, 4, 5, 6, 7, 8])
    best, finest = None, []
    for mant in sets:
        ticks = []
        k = math.floor(math.log10(lo)) - 1
        while 10 ** k <= hi * 10:
            for m in mant:
                v = round(m * 10 ** k, 10)
                if lo <= v <= hi:
                    ticks.append(v)
            k += 1
        finest = ticks
        if 2 <= len(ticks) <= maxn and (best is None or len(ticks) > len(best)):
            best = ticks
    if best:
        return best
    return finest[:: max(1, math.ceil(len(finest) / maxn))]


def lin_ticks(lo, hi, maxn=5):
    span = hi - lo
    for step in [1, 2, 2.5, 5, 10, 20, 25, 50, 100, 200, 250, 500]:
        n = span / step
        if n <= maxn:
            break
    t = math.ceil(lo / step) * step
    out = []
    while t <= hi + 1e-9:
        out.append(round(t, 6))
        t += step
    return out


RATIO_CANDS = [0.05, 0.1, 0.15, 0.2, 0.25, 0.3, 0.4, 0.5, 0.6, 0.7, 0.8, 0.9, 1, 1.1, 1.2, 1.3, 1.5, 1.75,
               2, 2.5, 3, 4, 5, 6, 8, 10, 15, 20]


def ratio_ticks(lo, hi, maxn=5):
    """Nice price ratios (1 = the reference day) for a log axis."""
    cands = [c for c in RATIO_CANDS if lo <= c <= hi]
    if not cands:
        return []
    gap = math.log(hi / lo) / (maxn + 0.4)
    start = 1 if lo <= 1 <= hi else min(cands, key=lambda c: abs(math.log(c) - (math.log(lo) + math.log(hi)) / 2))
    sel = [start]
    for c in sorted(c for c in cands if c > start):
        if math.log(c / sel[-1]) >= gap:
            sel.append(c)
    last = start
    for c in sorted((c for c in cands if c < start), reverse=True):
        if math.log(last / c) >= gap:
            sel.append(c)
            last = c
    return sorted(sel)


def pct_label(r):
    p = (r - 1) * 100
    if abs(p) < 1e-9:
        return '0%'
    return f"{'+' if p > 0 else '−'}{abs(p):.0f}%"


def date_ticks(d0, d1, maxn=8):
    d0, d1 = D(d0), D(d1)
    months = (d1.year - d0.year) * 12 + d1.month - d0.month
    for step in [1, 2, 3, 6, 12, 24, 36, 48, 60]:
        if months / step <= maxn:
            break
    out = []
    y, m = d0.year, d0.month
    # start on a multiple of step (from January)
    while True:
        idx = (y * 12 + m - 1)
        if (m - 1) % min(step, 12) == 0 and (step < 12 or y % (step // 12) == 0):
            cand = dt.date(y, m, 1)
            if cand >= d0:
                break
        m += 1
        if m > 12:
            m, y = 1, y + 1
    cur = dt.date(y, m, 1)
    while cur <= d1:
        out.append(cur)
        mm = cur.month - 1 + step
        cur = dt.date(cur.year + mm // 12, mm % 12 + 1, 1)
    return out, step


def date_tick_label(d, step, first=False):
    if step >= 12:
        return str(d.year)
    if d.month == 1 or first:
        return f"{MON[d.month-1]} {d.year}"
    return MON[d.month - 1]


def path(points):
    if not points:
        return ''
    s = [f"M{points[0][0]:.1f},{points[0][1]:.1f}"]
    for x, y in points[1:]:
        s.append(f"L{x:.1f},{y:.1f}")
    return ''.join(s)


def decimate(points):
    """Keep first/min/max/last per pixel column so the line keeps its shape."""
    if len(points) < 800:
        return points
    out, bucket, col = [], [], None
    for p in points:
        c = int(p[0])
        if col is None or c == col:
            bucket.append(p)
            col = c
            continue
        out.extend(_bucket(bucket))
        bucket, col = [p], c
    out.extend(_bucket(bucket))
    return out


def _bucket(b):
    if len(b) <= 3:
        return b
    lo = min(b, key=lambda p: p[1]); hi = max(b, key=lambda p: p[1])
    mids = sorted({id(lo): lo, id(hi): hi}.values(), key=lambda p: p[0])
    return [b[0]] + [m for m in mids if m is not b[0] and m is not b[-1]] + [b[-1]]


def svg_open(w, h, label):
    return (f'<svg viewBox="0 0 {w} {h}" width="100%" role="img" aria-label="{escape(label)}" '
            f'xmlns="http://www.w3.org/2000/svg" font-family="{FONT}" style="display:block;overflow:visible">')


TS = 1.1  # text scale: chart text renders at about 11-12px when the figure is 680px wide


def text(x, y, s, size=10.5, fill=INK2, anchor='start', weight=400, extra='', cls=''):
    if cls:
        extra = f'class="{cls}" ' + extra
    return (f'<text x="{x:.1f}" y="{y:.1f}" font-size="{size*TS:.2f}" fill="{fill}" text-anchor="{anchor}" '
            f'font-weight="{weight}" {extra}>{escape(s)}</text>')


def place_labels(items, lo, hi, gap=12.5):
    """items: list of dicts with 'y' (desired). Returns adjusted y's within [lo, hi] with min gap."""
    items = sorted(items, key=lambda it: it['y'])
    for i, it in enumerate(items):
        it['ly'] = max(it['y'], lo)
        if i and it['ly'] - items[i - 1]['ly'] < gap:
            it['ly'] = items[i - 1]['ly'] + gap
    # push back up if overflowing bottom
    over = items[-1]['ly'] - hi if items else 0
    if over > 0:
        for it in items:
            it['ly'] -= over
        for i in range(1, len(items)):
            if items[i]['ly'] - items[i - 1]['ly'] < gap:
                items[i]['ly'] = items[i - 1]['ly'] + gap
    return items


# ----------------------------------------------------------------------------
# Market panel helpers
# ----------------------------------------------------------------------------

def qqq_window(Q, d0, d1):
    d0, d1 = D(d0).isoformat(), D(d1).isoformat()
    return [r for r in Q if d0 <= r['date'] <= d1]


def states_from_rows(rows, d_end, initial='CASH'):
    """Turn action-log rows into [(start, end, state)] holding segments."""
    segs = []
    cur, cur_start = None, None
    for r in rows:
        st = r.get('state')
        if st is None:
            continue
        if cur is not None and st != cur:
            segs.append((cur_start, r['date'], cur))
            cur_start = r['date']
        elif cur is None:
            cur_start = r['date']
        cur = st
    if cur is not None:
        segs.append((cur_start, D(d_end).isoformat(), cur))
    return segs


def draw_state_bands(xs, segs, y0, y1):
    out = []
    for a, b, st in segs:
        op = STATE_TINT.get(st, 0)
        if op <= 0:
            continue
        xa, xb = xs(a), xs(b)
        out.append(f'<rect x="{xa:.1f}" y="{y0:.1f}" width="{max(xb-xa,0.8):.1f}" height="{y1-y0:.1f}" '
                   f'fill="{STATE[st]}" fill-opacity="{op}"/>')
    return out


def draw_ribbon(xs, segs, y, h, x0, x1, label=True, avoid=()):
    out = [f'<rect x="{x0:.1f}" y="{y:.1f}" width="{x1-x0:.1f}" height="{h}" fill="#f4f2ee" rx="2"/>']
    for a, b, st in segs:
        xa, xb = max(xs(a), x0), min(xs(b), x1)
        w = max(xb - xa, 1.2)
        if st == 'CASH':
            fill = STATE['CASH']
        else:
            fill = STATE[st]
        out.append(f'<rect x="{xa:.1f}" y="{y:.1f}" width="{w:.1f}" height="{h}" fill="{fill}">'
                   f'<title>{escape(STATE_LABEL[st])}: {fmt_date(a)} to {fmt_date(b)}</title></rect>')
        if label:
            lab = STATE_LABEL[st]
            tw = len(lab) * 6.2 + 8
            if w >= tw:
                hits = lambda c: any(c - tw / 2 - 8 <= ax <= c + tw / 2 + 8 for ax in avoid)
                for cx in (xa + w / 2, xa + 4 + tw / 2, xb - 4 - tw / 2):
                    if not hits(cx):
                        out.append(text(cx, y + h / 2 + 3.6, lab, size=9.5, fill=STATE_TEXT_ON[st], anchor='middle', weight=600, cls='nb'))
                        break
    return out


VAULT = '#4a5a6c'


def draw_banks(xs, banks, y, h):
    """A small vault marker (diamond) on the ribbon wherever two-thirds was banked into VOO."""
    out = []
    for d in banks:
        x = xs(d)
        cy = y + h / 2
        out.append(f'<g><title>Banked two-thirds into VOO, {fmt_date(d)}</title>'
                   f'<path d="M{x:.1f},{cy-6.5:.1f} L{x+6.5:.1f},{cy:.1f} L{x:.1f},{cy+6.5:.1f} L{x-6.5:.1f},{cy:.1f} Z" '
                   f'fill="#ffffff" stroke="{VAULT}" stroke-width="1.6"/>'
                   f'<path d="M{x:.1f},{cy-2.6:.1f} L{x+2.6:.1f},{cy:.1f} L{x:.1f},{cy+2.6:.1f} L{x-2.6:.1f},{cy:.1f} Z" fill="{VAULT}"/></g>')
    return out


def callout_layout(cands, x0, x1, row_h=20, max_rows=3, min_dx=21):
    """Assign each callout to a row so circles never overlap."""
    rows_last = [-1e9] * max_rows
    for c in sorted(cands, key=lambda c: c['x']):
        for i in range(max_rows):
            if c['x'] - rows_last[i] >= min_dx:
                c['row'] = i
                rows_last[i] = c['x']
                break
        else:
            c['row'] = max_rows - 1
            rows_last[-1] = c['x']
    return cands


def draw_callouts(cands, top_y, row_h=20):
    out = []
    for c in cands:
        cy = top_y + c['row'] * row_h
        # leader from badge to the price point
        if c['py'] - cy > 10:
            out.append(f'<line x1="{c["x"]:.1f}" y1="{cy+8:.1f}" x2="{c["x"]:.1f}" y2="{c["py"]-3:.1f}" '
                       f'stroke="{INK}" stroke-opacity="0.45" stroke-width="0.9"/>')
        out.append(f'<circle cx="{c["x"]:.1f}" cy="{c["py"]:.1f}" r="3.2" fill="{INK}" stroke="#fff" stroke-width="1.5"/>')
        out.append(f'<g><title>{escape(c.get("title", ""))}</title>'
                   f'<circle cx="{c["x"]:.1f}" cy="{cy:.1f}" r="9" fill="{INK}" stroke="#fff" stroke-width="2"/>'
                   f'{text(c["x"], cy + 3.5, str(c["n"]), size=9.5, fill="#fff", anchor="middle", weight=700, cls="nb")}</g>')
    return out


# ----------------------------------------------------------------------------
# The two-panel drill chart
# ----------------------------------------------------------------------------

def value_series(rows, key, hl_key=None, extra=()):
    pts = {}
    for r in rows:
        v = r[key]['v'] if r.get(key) else None
        if v:
            pts[r['date']] = v
    if hl_key:
        for r in rows:
            for h in r.get(hl_key, []):
                pts.setdefault(h['date'], h['v'])
    for d, v in extra:
        pts.setdefault(d, v)
    return sorted(pts.items())


def ref_price(q, d):
    d = D(d).isoformat()
    best = q[0]
    for r in q:
        if r['date'] <= d:
            best = r
    return best['adj']


def drill_chart(drill, Q, callouts, d0=None, d1=None, extra_v3=(), held=None, phases=None,
                show_tq=True, label='', price_hint=None, value_floor=None, W=680, ref_date=None, banks=(),
                segs=None, seg_end=None, values=None):
    """values: optional [(name, [(d, v)], colour, width, dash)] drawn in the value panel instead of the plan lines"""
    rows = drill['rows']
    d0 = D(d0 or rows[0]['date']) - dt.timedelta(days=12)
    d1 = D(d1) if d1 else D(rows[-1]['date']) + dt.timedelta(days=12)
    L, R = 50, 128
    phase_h = 18 if phases else 0
    callout_rows = 3
    top = 10 + phase_h
    badge_area = 20 * callout_rows + 6
    p_top, p_bot = top + badge_area, top + badge_area + 200
    rib_y = p_bot + 8
    v_top, v_bot = rib_y + 16 + 28, rib_y + 16 + 28 + 165
    H = v_bot + 26
    xs = TimeScale(d0, d1, L, W - R)
    q = qqq_window(Q, d0, d1)
    lo = min(min(r['adj'] for r in q), min(r['sma200'] for r in q if r['sma200']))
    hi = max(max(r['adj'] for r in q), max(r['sma200'] for r in q if r['sma200']))
    pad = (math.log(hi) - math.log(lo)) * 0.06
    lo, hi = math.exp(math.log(lo) - pad), math.exp(math.log(hi) + pad)
    ys = LogScale(lo, hi, p_bot, p_top)
    out = [svg_open(W, H, label)]
    if segs is None:
        segs = states_from_rows(rows, seg_end or rows[-1]['date'])
    # phases strip
    if phases:
        for i, (a, b, name) in enumerate(phases):
            xa, xb = xs(a), xs(b)
            out.append(f'<rect x="{xa:.1f}" y="{top-phase_h+2:.1f}" width="{xb-xa:.1f}" height="{phase_h-4}" fill="#efece7" rx="2"/>')
            out.append(text((xa + xb) / 2, top - phase_h + 2 + 10.5, name, size=9.5, fill=INK, anchor='middle', weight=600))
    # gridlines & date ticks
    ticks, step = date_ticks(d0, d1)
    for i, t in enumerate(ticks):
        x = xs(t)
        out.append(f'<line x1="{x:.1f}" y1="{p_top}" x2="{x:.1f}" y2="{v_bot}" stroke="{GRID}" stroke-width="1"/>')
        out.append(text(x, v_bot + 15, date_tick_label(t, step, i == 0), size=10, fill=INK2, anchor='middle'))
    # state tint
    out += draw_state_bands(xs, segs, p_top, p_bot)
    # price y ticks, as % change from the reference day (the re-entry)
    ref = ref_price(q, ref_date or drill['start'])
    for t in ratio_ticks(lo / ref, hi / ref, 5):
        y = ys(t * ref)
        out.append(f'<line x1="{L}" y1="{y:.1f}" x2="{W-R}" y2="{y:.1f}" stroke="{AXIS if t == 1 else GRID}" stroke-width="1"/>')
        out.append(text(L - 6, y + 3.5, pct_label(t), size=10, fill=INK2, anchor='end'))
    out.append(f'<line x1="{L}" y1="{p_bot}" x2="{W-R}" y2="{p_bot}" stroke="{AXIS}" stroke-width="1"/>')
    # lines
    ma_pts = decimate([(xs(r['date']), ys(r['sma200'])) for r in q if r['sma200']])
    pr_pts = decimate([(xs(r['date']), ys(r['adj'])) for r in q])
    out.append(f'<path d="{path(ma_pts)}" fill="none" stroke="{MA}" stroke-width="2" stroke-linejoin="round" stroke-linecap="round"/>')
    out.append(f'<path d="{path(pr_pts)}" fill="none" stroke="{PRICE}" stroke-width="1.3" stroke-linejoin="round" stroke-linecap="round"/>')
    # end labels for the price panel
    last = q[-1]
    pl = [{'y': ys(last['adj']), 'txt': 'QQQ', 'c': PRICE}, {'y': ys(last['sma200']), 'txt': '200-day avg', 'c': MA}]
    pl = place_labels(pl, p_top + 6, p_bot - 2, gap=12)
    for it in pl:
        out.append(f'<line x1="{W-R+3}" y1="{it["ly"]-3.5:.1f}" x2="{W-R+11}" y2="{it["ly"]-3.5:.1f}" stroke="{it["c"]}" stroke-width="2"/>')
        out.append(text(W - R + 14, it['ly'], it['txt'], size=10, fill=INK2))
    # callouts
    qd = {r['date']: r for r in q}
    cands = []
    for c in callouts:
        d = D(c['date'])
        # nearest trading day on or before
        r = None
        for k in range(0, 6):
            kd = (d - dt.timedelta(days=k)).isoformat()
            if kd in qd:
                r = qd[kd]
                break
        if r is None:
            continue
        cands.append({'x': xs(d), 'py': ys(r['adj']), 'n': c['n'], 'title': c.get('title', '')})
    callout_layout(cands, L, W - R, max_rows=callout_rows)
    out += draw_callouts(cands, top + 9)
    # ribbon
    out.append(text(L - 6, rib_y + 11, 'v3 held', size=9.5, fill=INK2, anchor='end', weight=600))
    out += draw_ribbon(xs, segs, rib_y, 15, L, W - R, avoid=[xs(b) for b in banks])
    out += draw_banks(xs, banks, rib_y, 15)
    # value panel
    plan = value_series(rows, 'plan', 'plan_hl') if not values else []
    v3 = value_series(rows, 'v3', 'v3_hl', extra_v3)
    tq = value_series(rows, 'tq') if show_tq and not values else []
    allv = [v for _, v in plan + v3 + tq] + ([v for _, v in held] if held else []) + [v for s in (values or []) for _, v in s[1]]
    vlo, vhi = min(allv), max(allv)
    if value_floor:
        vlo = min(vlo, value_floor)
    padv = (math.log(vhi) - math.log(vlo)) * 0.08
    vlo, vhi = math.exp(math.log(vlo) - padv), math.exp(math.log(vhi) + padv)
    yv = LogScale(vlo, vhi, v_bot, v_top)
    for t in log_ticks(vlo, vhi, 5):
        y = yv(t)
        out.append(f'<line x1="{L}" y1="{y:.1f}" x2="{W-R}" y2="{y:.1f}" stroke="{GRID}" stroke-width="1"/>')
        out.append(text(L - 6, y + 3.5, tick_money(t), size=10, fill=INK2, anchor='end'))
    out.append(f'<line x1="{L}" y1="{v_bot}" x2="{W-R}" y2="{v_bot}" stroke="{AXIS}" stroke-width="1"/>')
    out.append(text(L, v_top - 9, 'Value of the money in each strategy (log scale)', size=10, fill=INK2, weight=600))
    series = []
    if values:
        series = list(values)
    else:
        if held:
            series.append(('QQQ held', held, HELD, 1.5, ''))
        if tq:
            series.append(('TQQQ 2-close', tq, TQ, 1.5, 'stroke-dasharray="4 3"'))
        series.append(('100% v3', v3, V3, 1.8, ''))
        series.append(('20/30/50', plan, PLAN, 2.4, ''))
    ends = []
    for name, s, col, sw, dash in series:
        pts = [(xs(d), yv(v)) for d, v in s]
        out.append(f'<path d="{path(pts)}" fill="none" stroke="{col}" stroke-width="{sw}" {dash} stroke-linejoin="round" stroke-linecap="round"/>')
        ends.append({'y': pts[-1][1], 'x': pts[-1][0], 'txt': f"{name} {fmt_money(s[-1][1])}", 'c': col, 'dash': dash})
    # mark plan low
    lowd, lowv = min(plan, key=lambda p: p[1]) if plan else (None, 0)
    if plan and lowv < plan[0][1] * 0.985:
        x, y = xs(lowd), yv(lowv)
        out.append(f'<circle cx="{x:.1f}" cy="{y:.1f}" r="4" fill="{PLAN}" stroke="#fff" stroke-width="2"/>')
        out.append(text(x, y + 14, f"Plan low {fmt_money(lowv)}", size=9.5, fill=INK, anchor='middle'))
    ends = place_labels(ends, v_top + 4, v_bot - 2, gap=12)
    for it in ends:
        out.append(f'<line x1="{it["x"]+2:.1f}" y1="{it["y"]:.1f}" x2="{W-R+3}" y2="{it["ly"]-3.5:.1f}" stroke="{it["c"]}" stroke-width="1" stroke-opacity="0.6"/>')
        out.append(text(W - R + 6, it['ly'], it['txt'], size=10, fill=INK))
    out.append('</svg>')
    return '\n'.join(out)


# ----------------------------------------------------------------------------
# Switch example charts (market panel + optional indicator panel + value panel)
# ----------------------------------------------------------------------------

def switch_chart(Q, d0, d1, segs, callouts, indicator=None, values=None, label='', W=680, ph=170, ref_date=None, banks=()):
    """indicator: dict(key, title, lines=[(value,label,color)], fmt) ; values: list of (name, [(d,v)], color, width, dash)"""
    L, R = 50, 128
    top = 8
    badge_area = 20 * 2 + 6
    p_top, p_bot = top + badge_area, top + badge_area + ph
    rib_y = p_bot + 7
    y_cursor = rib_y + 15
    i_top = i_bot = v_top = v_bot = None
    if indicator:
        i_top = y_cursor + 26
        i_bot = i_top + 92
        y_cursor = i_bot
    if values:
        v_top = y_cursor + 26
        v_bot = v_top + 110
        y_cursor = v_bot
    H = y_cursor + 24
    xs = TimeScale(d0, d1, L, W - R)
    q = qqq_window(Q, d0, d1)
    lo = min(min(r['adj'] for r in q), min(r['sma200'] for r in q))
    hi = max(max(r['adj'] for r in q), max(r['sma200'] for r in q))
    pad = (math.log(hi) - math.log(lo)) * 0.07
    lo, hi = math.exp(math.log(lo) - pad), math.exp(math.log(hi) + pad)
    ys = LogScale(lo, hi, p_bot, p_top)
    out = [svg_open(W, H, label)]
    ticks, step = date_ticks(d0, d1, maxn=9)
    bottom = y_cursor
    for i, t in enumerate(ticks):
        x = xs(t)
        out.append(f'<line x1="{x:.1f}" y1="{p_top}" x2="{x:.1f}" y2="{bottom}" stroke="{GRID}" stroke-width="1"/>')
        out.append(text(x, bottom + 15, date_tick_label(t, step, i == 0), size=10, fill=INK2, anchor='middle'))
    out += draw_state_bands(xs, segs, p_top, p_bot)
    ref = ref_price(q, ref_date or d0)
    for t in ratio_ticks(lo / ref, hi / ref, 4):
        y = ys(t * ref)
        out.append(f'<line x1="{L}" y1="{y:.1f}" x2="{W-R}" y2="{y:.1f}" stroke="{AXIS if t == 1 else GRID}" stroke-width="1"/>')
        out.append(text(L - 6, y + 3.5, pct_label(t), size=10, fill=INK2, anchor='end'))
    out.append(f'<line x1="{L}" y1="{p_bot}" x2="{W-R}" y2="{p_bot}" stroke="{AXIS}" stroke-width="1"/>')
    ma_pts = [(xs(r['date']), ys(r['sma200'])) for r in q]
    pr_pts = [(xs(r['date']), ys(r['adj'])) for r in q]
    out.append(f'<path d="{path(ma_pts)}" fill="none" stroke="{MA}" stroke-width="2" stroke-linejoin="round"/>')
    out.append(f'<path d="{path(pr_pts)}" fill="none" stroke="{PRICE}" stroke-width="1.4" stroke-linejoin="round"/>')
    last = q[-1]
    pl = place_labels([{'y': ys(last['adj']), 'txt': 'QQQ', 'c': PRICE}, {'y': ys(last['sma200']), 'txt': '200-day avg', 'c': MA}],
                      p_top + 6, p_bot - 2, gap=12)
    for it in pl:
        out.append(f'<line x1="{W-R+3}" y1="{it["ly"]-3.5:.1f}" x2="{W-R+11}" y2="{it["ly"]-3.5:.1f}" stroke="{it["c"]}" stroke-width="2"/>')
        out.append(text(W - R + 14, it['ly'], it['txt'], size=10, fill=INK2))
    qd = {r['date']: r for r in q}
    cands = []
    for c in callouts:
        d = D(c['date'])
        r = None
        for k in range(0, 6):
            kd = (d - dt.timedelta(days=k)).isoformat()
            if kd in qd:
                r = qd[kd]; break
        if r is None:
            continue
        cands.append({'x': xs(d), 'py': ys(r['adj']), 'n': c['n'], 'title': c.get('title', '')})
    callout_layout(cands, L, W - R, max_rows=2)
    out += draw_callouts(cands, top + 9)
    out.append(text(L - 6, rib_y + 11, 'v3 held', size=9.5, fill=INK2, anchor='end', weight=600))
    out += draw_ribbon(xs, segs, rib_y, 14, L, W - R, avoid=[xs(b) for b in banks])
    out += draw_banks(xs, banks, rib_y, 14)
    if indicator:
        key = indicator['key']
        vals = [(r['date'], r[key] * indicator.get('mult', 1)) for r in q if r[key] is not None]
        vmin = min(min(v for _, v in vals), min(l[0] for l in indicator['lines']))
        vmax = max(max(v for _, v in vals), max(l[0] for l in indicator['lines']))
        if 'range' in indicator:
            vmin, vmax = indicator['range']
        yi = LinScale(vmin, vmax, i_bot, i_top)
        out.append(text(L, i_top - 9, indicator['title'], size=10, fill=INK2, weight=600))
        for t in lin_ticks(vmin, vmax, 3):
            y = yi(t)
            out.append(f'<line x1="{L}" y1="{y:.1f}" x2="{W-R}" y2="{y:.1f}" stroke="{GRID}" stroke-width="1"/>')
            out.append(text(L - 6, y + 3.5, indicator['fmt'](t), size=10, fill=INK2, anchor='end'))
        out.append(f'<line x1="{L}" y1="{i_bot}" x2="{W-R}" y2="{i_bot}" stroke="{AXIS}" stroke-width="1"/>')
        for lv, lab, col in indicator['lines']:
            y = yi(lv)
            out.append(f'<line x1="{L}" y1="{y:.1f}" x2="{W-R}" y2="{y:.1f}" stroke="{col}" stroke-width="1.2" stroke-dasharray="5 3"/>')
        labs = place_labels([{'y': yi(lv) + 3.5, 'txt': lab} for lv, lab, col in indicator['lines']], i_top, i_bot + 4, gap=11.5)
        for it in labs:
            out.append(text(W - R + 6, it['ly'], it['txt'], size=9.5, fill=INK))
        clip = [(xs(d), min(max(yi(v), i_top - 4), i_bot)) for d, v in vals]
        out.append(f'<path d="{path(clip)}" fill="none" stroke="{INK}" stroke-width="1.5" stroke-linejoin="round"/>')
        for c in indicator.get('marks', []):
            d = D(c[0]).isoformat()
            rr = qd.get(d)
            if rr and rr[key] is not None:
                x, y = xs(d), yi(rr[key] * indicator.get('mult', 1))
                y = min(max(y, i_top - 4), i_bot)
                out.append(f'<circle cx="{x:.1f}" cy="{y:.1f}" r="3.6" fill="{INK}" stroke="#fff" stroke-width="1.5"/>')
                out.append(text(x + c[2], y + c[3], c[1], size=9.5, fill=INK, anchor=c[4] if len(c) > 4 else 'start', weight=600))
    if values:
        d0s, d1s = D(d0).isoformat(), D(d1).isoformat()
        allv = [v for s in values for d, v in s[1] if d0s <= d <= d1s] or [v for s in values for _, v in s[1]]
        vlo, vhi = min(allv), max(allv)
        padv = (math.log(vhi) - math.log(vlo)) * 0.1
        vlo, vhi = math.exp(math.log(vlo) - padv), math.exp(math.log(vhi) + padv)
        yv = LogScale(vlo, vhi, v_bot, v_top)
        out.append(text(L, v_top - 9, 'Value of the money in each strategy (log scale)', size=10, fill=INK2, weight=600))
        cid = 'c' + format(zlib.crc32(str(label).encode()), '08x')
        out.append(f'<clipPath id="{cid}"><rect x="{L}" y="{v_top-12}" width="{W-R-L}" height="{v_bot-v_top+14}"/></clipPath>')
        for t in log_ticks(vlo, vhi, 4):
            y = yv(t)
            out.append(f'<line x1="{L}" y1="{y:.1f}" x2="{W-R}" y2="{y:.1f}" stroke="{GRID}" stroke-width="1"/>')
            out.append(text(L - 6, y + 3.5, tick_money(t), size=10, fill=INK2, anchor='end'))
        out.append(f'<line x1="{L}" y1="{v_bot}" x2="{W-R}" y2="{v_bot}" stroke="{AXIS}" stroke-width="1"/>')
        ends = []
        for name, s, col, sw, dash in values:
            pts = [(xs(d), yv(v)) for d, v in s]
            out.append(f'<path d="{path(pts)}" fill="none" stroke="{col}" stroke-width="{sw}" {dash} stroke-linejoin="round" clip-path="url(#{cid})"/>')
            last = [(d, v) for d, v in s if d <= d1s][-1]
            ends.append({'y': yv(last[1]), 'x': xs(last[0]), 'txt': f"{name} {fmt_money(last[1])}", 'c': col})
        ends = place_labels(ends, v_top + 4, v_bot - 2, gap=12)
        for it in ends:
            out.append(f'<line x1="{it["x"]+2:.1f}" y1="{it["y"]:.1f}" x2="{W-R+3}" y2="{it["ly"]-3.5:.1f}" stroke="{it["c"]}" stroke-width="1" stroke-opacity="0.6"/>')
            out.append(text(W - R + 6, it['ly'], it['txt'], size=10, fill=INK))
    out.append('</svg>')
    return '\n'.join(out)


# ----------------------------------------------------------------------------
# Hero: growth of $100k (year-end values)
# ----------------------------------------------------------------------------

def hero_chart(series, events, W=680, H=330, label=''):
    """series: list of (name, [(date, value)], color, width, dash)"""
    L, R, T, B = 52, 118, 30, 26
    d0, d1 = series[0][1][0][0], series[0][1][-1][0]
    xs = TimeScale(d0, d1, L, W - R)
    allv = [v for s in series for _, v in s[1]]
    vlo, vhi = (50e3 if min(allv) > 52e3 else min(allv) * 0.6), max(allv) * 1.25
    ys = LogScale(vlo, vhi, H - B, T)
    out = [svg_open(W, H, label)]
    for a, b, name, row in events:
        xa, xb = xs(a), xs(b)
        out.append(f'<rect x="{xa:.1f}" y="{T}" width="{xb-xa:.1f}" height="{H-B-T}" fill="#c8371e" fill-opacity="0.07"/>')
        out.append(text(xa + 3, T - 8 - 11 * row, name, size=9.5, fill=INK2, weight=600))
        out.append(f'<line x1="{xa:.1f}" y1="{T - 5 - 11*row:.1f}" x2="{xa:.1f}" y2="{T}" stroke="{INK2}" stroke-width="0.8"/>')
    span = math.log10(vhi / vlo)
    for t in ([1e5, 3e5, 1e6, 3e6, 1e7, 3e7, 1e8] if span < 3.5 else [10 ** k for k in range(2, 9)]):
        if vlo <= t <= vhi:
            y = ys(t)
            out.append(f'<line x1="{L}" y1="{y:.1f}" x2="{W-R}" y2="{y:.1f}" stroke="{GRID}" stroke-width="1"/>')
            out.append(text(L - 6, y + 3.5, tick_money(t), size=10, fill=INK2, anchor='end'))
    for yr in range(2001, 2027, 5):
        x = xs(dt.date(yr, 1, 1))
        out.append(text(x, H - B + 15, str(yr), size=10, fill=INK2, anchor='middle'))
    out.append(f'<line x1="{L}" y1="{H-B}" x2="{W-R}" y2="{H-B}" stroke="{AXIS}" stroke-width="1"/>')
    ends = []
    for name, s, col, sw, dash in series:
        pts = [(xs(d), ys(v)) for d, v in s]
        out.append(f'<path d="{path(pts)}" fill="none" stroke="{col}" stroke-width="{sw}" {dash} stroke-linejoin="round" stroke-linecap="round"/>')
        for (d, v), (x, y) in zip(s, pts):
            out.append(f'<circle cx="{x:.1f}" cy="{y:.1f}" r="6" fill="transparent"><title>{escape(name)}: {fmt_money(v)} on {fmt_date(d)}</title></circle>')
        ends.append({'y': pts[-1][1], 'x': pts[-1][0], 'txt1': name, 'txt2': fmt_money(s[-1][1], (2 if s[-1][1] < 1e7 else 1) if s[-1][1] >= 1e6 else None), 'c': col})
    out.append(f'<circle cx="{xs(d0):.1f}" cy="{ys(1e5):.1f}" r="4" fill="{INK}" stroke="#fff" stroke-width="2"/>')
    out.append(text(xs(d0) + 7, ys(1e5) + 15, '$100k, 31 May 2000', size=9.5, fill=INK))
    ends = place_labels(ends, T + 6, H - B - 4, gap=33)
    for it in ends:
        out.append(f'<circle cx="{it["x"]:.1f}" cy="{it["y"]:.1f}" r="4" fill="{it["c"]}" stroke="#fff" stroke-width="2"/>')
        out.append(text(W - R + 10, it['ly'] - 2, it['txt2'], size=13, fill=INK, weight=700))
        out.append(text(W - R + 10, it['ly'] + 11, it['txt1'], size=10, fill=INK2))
    out.append('</svg>')
    return '\n'.join(out)


# ----------------------------------------------------------------------------
# Dot plots (falls, sharpest moves)
# ----------------------------------------------------------------------------

def dot_rows(rows, series, vmin, vmax, W=680, row_h=22, label_w=150, label='', zero=True, title_left='', value_fmt=None,
             label_series=None, right_pad=40, col_series=None):
    """rows: list of dicts with 'label', 'sub', and values per series key. series: [(key, name, color)]
    col_series: optional (key, heading): that series' value is also printed in a column at the right edge"""
    L, R, T = label_w, right_pad, 24
    H = T + row_h * len(rows) + 22
    xsc = LinScale(vmin, vmax, L, W - R)
    out = [svg_open(W, H, label)]
    for t in lin_ticks(vmin, vmax, 8):
        x = xsc(t)
        out.append(f'<line x1="{x:.1f}" y1="{T-6}" x2="{x:.1f}" y2="{H-20}" stroke="{GRID if t else AXIS}" stroke-width="1"/>')
        out.append(text(x, H - 6, (f"{t:+.0f}%" if t else '0%').replace('-', '−'), size=10, fill=INK2, anchor='middle'))
    if title_left:
        out.append(text(8, 12, title_left, size=10, fill=INK2, weight=600))
    if col_series:
        out.append(text(W - 6, T - 10, col_series[1], size=9.5, fill=INK2, anchor='end', weight=600))
    for i, r in enumerate(rows):
        yc = T + row_h * i + row_h / 2
        if i % 2 == 0:
            out.append(f'<rect x="0" y="{yc-row_h/2:.1f}" width="{W}" height="{row_h}" fill="#f7f5f2"/>')
        out.append(text(8, yc + 3.6, r['label'], size=10.5, fill=INK, weight=600))
        if r.get('sub'):
            out.append(text(L - 10, yc + 3.6, r['sub'], size=9.5, fill=INK2, anchor='end'))
        vals = [(k, r[k]) for k, _, _ in series if r.get(k) is not None]
        if len(vals) >= 2:
            xa = xsc(min(v for _, v in vals)); xb = xsc(max(v for _, v in vals))
            out.append(f'<line x1="{xa:.1f}" y1="{yc:.1f}" x2="{xb:.1f}" y2="{yc:.1f}" stroke="#d8d3cc" stroke-width="2"/>')
        for k, name, col in series:
            v = r.get(k)
            if v is None:
                continue
            x = xsc(v)
            out.append(f'<circle cx="{x:.1f}" cy="{yc:.1f}" r="5" fill="{col}" stroke="#fff" stroke-width="2"><title>{escape(r["label"])} · {escape(name)}: {v:+.0f}%</title></circle>')
        allv = [r[k] for k, _, _ in series if r.get(k) is not None]
        for k in (label_series or []):
            v = r.get(k)
            if v is None:
                continue
            x = xsc(v)
            if v >= max(allv):
                anchor, dx = 'start', 9
            elif v <= min(allv):
                anchor, dx = 'end', -9
            else:
                anchor, dx = ('end', -9) if v < 0 else ('start', 9)
            lab = (value_fmt or (lambda z: f"{z:+.0f}%"))(v).replace('-', '−')
            out.append(text(x + dx, yc + 3.6, lab, size=9.5, fill=INK, anchor=anchor, weight=600))
        if col_series and r.get(col_series[0]) is not None:
            lab = (value_fmt or (lambda z: f"{z:+.0f}%"))(r[col_series[0]]).replace('-', '−')
            out.append(text(W - 6, yc + 3.6, lab, size=10, fill=INK, anchor='end', weight=700))
    out.append('</svg>')
    return '\n'.join(out)


# ----------------------------------------------------------------------------
# Butterfly bars: deepest fall inside each drill vs result at the drill's end
# ----------------------------------------------------------------------------

def butterfly(rows, W=680, label='', keys=None, low_range=(-70, 0), res_range=(-40, 320),
              low_ticks=(-60, -40, -20, 0), res_ticks=(0, 100, 200, 300), low_w=140):
    """rows: dicts: label, sub, low: {key: %}, res: {key: %}"""
    keys = keys or [('plan', '20/30/50', PLAN), ('v3', '100% v3', V3), ('tq', 'TQQQ 2-close', TQ)]
    lab_w, mid_gap = 214, 8
    T, bar_h, gap, grp = 26, 6, 2, 12
    rowh = len(keys) * bar_h + (len(keys) - 1) * gap + grp
    H = T + rowh * len(rows) + 18
    left0, left1 = lab_w, lab_w + low_w
    right0, right1 = left1 + mid_gap + 6, W - 56
    xl = LinScale(low_range[0], low_range[1], left0, left1)
    xr = LinScale(res_range[0], res_range[1], right0, right1)
    out = [svg_open(W, H, label)]
    out.append(text(left0, 12, 'Deepest fall inside the drill', size=10, fill=INK2, weight=600))
    out.append(text(right0 + 4, 12, 'Result at the drill’s end (next exit)', size=10, fill=INK2, weight=600))
    for t in low_ticks:
        x = xl(t)
        out.append(f'<line x1="{x:.1f}" y1="{T-6}" x2="{x:.1f}" y2="{H-16}" stroke="{GRID if t else AXIS}"/>')
        out.append(text(x, H - 4, f"{t}%".replace('-', '−'), size=9.5, fill=INK2, anchor='middle'))
    for t in res_ticks:
        x = xr(t)
        out.append(f'<line x1="{x:.1f}" y1="{T-6}" x2="{x:.1f}" y2="{H-16}" stroke="{GRID if t else AXIS}"/>')
        out.append(text(x, H - 4, f"{t:+d}%" if t else '0%', size=9.5, fill=INK2, anchor='middle'))
    for i, r in enumerate(rows):
        y0 = T + rowh * i
        if i % 2 == 0:
            out.append(f'<rect x="0" y="{y0-grp/2+1:.1f}" width="{W}" height="{rowh}" fill="#f7f5f2"/>')
        out.append(text(8, y0 + 9, r['label'], size=10.5, fill=INK, weight=600))
        out.append(text(8, y0 + 21, r['sub'], size=9.5, fill=INK2))
        for j, (k, name, col) in enumerate(keys):
            y = y0 + j * (bar_h + gap)
            lv = r['low'].get(k)
            if lv is not None:
                xa = xl(lv)
                w = max(xl(0) - xa, 1.5)
                out.append(f'<rect x="{xa:.1f}" y="{y:.1f}" width="{w:.1f}" height="{bar_h}" fill="{col}" rx="1.5"><title>{escape(r["label"])} · {name}: deepest fall {lv:.1f}%</title></rect>')
            rv = r['res'].get(k)
            if rv is not None:
                x0 = xr(0)
                if rv >= 0:
                    out.append(f'<rect x="{x0:.1f}" y="{y:.1f}" width="{max(xr(rv)-x0,1.5):.1f}" height="{bar_h}" fill="{col}" rx="1.5"><title>{escape(r["label"])} · {name}: {rv:+.0f}%</title></rect>')
                    out.append(text(xr(rv) + 4, y + bar_h - 0.5, f"{rv:+.0f}%", size=8.5, fill=INK))
                else:
                    out.append(f'<rect x="{xr(rv):.1f}" y="{y:.1f}" width="{max(x0-xr(rv),1.5):.1f}" height="{bar_h}" fill="{col}" rx="1.5"><title>{escape(r["label"])} · {name}: {rv:+.0f}%</title></rect>')
                    out.append(text(x0 + 4, y + bar_h - 0.5, f"{rv:+.0f}%".replace('-', '−'), size=8.5, fill=INK))
    out.append('</svg>')
    return '\n'.join(out)


# ----------------------------------------------------------------------------
# 26-year overview: QQQ, 200-day and where each drill sits
# ----------------------------------------------------------------------------

def overview_chart(Q, drills, falls=(), W=680, H=300, label=''):
    L, R, T, B = 50, 16, 34, 26
    d0, d1 = dt.date(2000, 1, 1), dt.date(2026, 12, 1)
    xs = TimeScale(d0, d1, L, W - R)
    q = [r for r in Q if r['sma200'] and '2000-01-01' <= r['date'] <= '2026-12-01']
    ref = ref_price(q, '2000-05-31')
    lo = min(min(r['adj'] for r in q) * 0.85, 0.19 * ref)
    hi = max(r['adj'] for r in q) * 1.15
    ys = LogScale(lo, hi, H - B, T)
    out = [svg_open(W, H, label)]
    for i, (a, b, n) in enumerate(drills):
        xa, xb = xs(a), xs(b)
        out.append(f'<rect x="{xa:.1f}" y="{T}" width="{max(xb-xa,1.5):.1f}" height="{H-B-T}" fill="{PLAN}" fill-opacity="{0.10 if i%2==0 else 0.16}"/>')
        out.append(f'<circle cx="{(xa+xb)/2:.1f}" cy="{T-12}" r="8" fill="{INK}"/>')
        out.append(text((xa + xb) / 2, T - 8.6, str(n), size=9.5, fill='#fff', anchor='middle', weight=700, cls='nb'))
    for t in [20, 50, 100, 200, 500, 1000]:
        p = t / 100 * ref
        if not lo <= p <= hi:
            continue
        y = ys(p)
        out.append(f'<line x1="{L}" y1="{y:.1f}" x2="{W-R}" y2="{y:.1f}" stroke="{AXIS if t == 100 else GRID}"/>')
        out.append(text(L - 6, y + 3.5, f"{t:,}", size=10, fill=INK2, anchor='end'))
    for yr in range(2000, 2027, 2):
        x = xs(dt.date(yr, 1, 1))
        out.append(text(x, H - B + 15, f"’{yr%100:02d}", size=10, fill=INK2, anchor='middle'))
    out.append(f'<line x1="{L}" y1="{H-B}" x2="{W-R}" y2="{H-B}" stroke="{AXIS}"/>')
    ma = decimate([(xs(r['date']), ys(r['sma200'])) for r in q])
    pr = decimate([(xs(r['date']), ys(r['adj'])) for r in q])
    out.append(f'<path d="{path(ma)}" fill="none" stroke="{MA}" stroke-width="1.8"/>')
    out.append(f'<path d="{path(pr)}" fill="none" stroke="{PRICE}" stroke-width="1"/>')
    out.append('</svg>')
    return '\n'.join(out)


# ----------------------------------------------------------------------------
# State diagram: how v3 moves between holdings
# ----------------------------------------------------------------------------

def state_diagram(W=680, H=452):
    out = [svg_open(W, H, 'How v3 moves between cash, QQQ, TQQQ, the hedge, bounce trades and the VOO vault')]
    out.append('<defs><marker id="arr" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" orient="auto-start-reverse">'
               f'<path d="M0,0 L10,5 L0,10 z" fill="{INK}"/></marker></defs>')

    def box(x, y, w, h, col, title, sub):
        s = [f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="10" fill="#ffffff" stroke="#d8d3cc" stroke-width="1"/>',
             f'<rect x="{x}" y="{y}" width="7" height="{h}" rx="3" fill="{col}"/>',
             text(x + 18, y + 22, title, size=13, fill=INK, weight=700)]
        for i, line in enumerate(sub):
            s.append(text(x + 18, y + 39 + i * 14, line, size=10.5, fill=INK2))
        return s

    def arrow(x1, y1, x2, y2, curve=0):
        if curve:
            mx, my = (x1 + x2) / 2 + curve[0], (y1 + y2) / 2 + curve[1]
            return [f'<path d="M{x1},{y1} Q{mx},{my} {x2},{y2}" fill="none" stroke="{INK}" stroke-width="1.4" marker-end="url(#arr)"/>']
        return [f'<line x1="{x1}" y1="{y1}" x2="{x2}" y2="{y2}" stroke="{INK}" stroke-width="1.4" marker-end="url(#arr)"/>']

    def label(x, y, lines, anchor='start'):
        return [text(x, y + i * 13, s, size=10.2, fill=INK, anchor=anchor, weight=700 if i == 0 else 400) for i, s in enumerate(lines)]

    vault_col = '#5b6b7d'
    # left column
    out += box(20, 12, 190, 70, STATE['BOUNCE'], 'Bounce trade', ['All the cash into QQQ', 'for 10 trading days at most'])
    out += box(20, 168, 190, 70, STATE['CASH'], 'Cash (T-bills)', ['Out of the market,', 'earning interest'])
    out += box(20, 352, 190, 84, STATE['HEDGE'], 'Cash + hedge', ['Half the cash in PSQ, which', 'rises when QQQ falls. Comes', 'off at a bounce or re-entry'])
    # bounce in/out arrows and the text block to the right of the bounce box
    out += arrow(80, 166, 80, 86)
    out += arrow(140, 86, 140, 166)
    out += label(222, 30, ['↑ Bounce buy', 'The 2-day RSI closes below 5', '(QQQ is deeply oversold)'])
    out += label(222, 84, ['↓ Bounce sell', 'First close above the 5-day', 'average, RSI over 70, or day 10'])
    # cash -> hedge
    out += arrow(115, 240, 115, 348)
    out += label(124, 280, ['Hedge on', 'after 40 trading', 'days in cash'])
    # the market group
    out.append(f'<rect x="300" y="128" width="360" height="190" rx="14" fill="#f4f2ee" stroke="#d8d3cc" stroke-dasharray="4 3"/>')
    out.append(text(316, 148, 'In the market (QQQ above its 200-day)', size=10.5, fill=INK2, weight=600))
    out += box(316, 160, 150, 92, STATE['TQQQ'], '3× TQQQ', ['Calm uptrend:', 'volatility 35%', 'or lower'])
    out += box(496, 160, 150, 92, STATE['QQQ'], '1× QQQ', ['Uptrend, but wild', '(volatility over 35%)', 'or stretched'])
    out += arrow(468, 190, 494, 190)
    out += arrow(494, 224, 468, 224)
    out += label(316, 274, ['→ Step down to QQQ: volatility over 35%, or QQQ', '    about 25% above its 200-day ("stretched")'])
    out += label(316, 302, ['← Step back up to TQQQ: volatility below 32%'])
    # get in / get out
    out += arrow(212, 188, 298, 188)
    out += arrow(298, 222, 212, 222)
    out += label(255, 155, ['Get in'], anchor='middle')
    out.append(text(255, 169, '2nd close', size=10.2, fill=INK, anchor='middle'))
    out.append(text(255, 182, 'above', size=10.2, fill=INK, anchor='middle'))
    out += label(255, 240, ['Get out'], anchor='middle')
    out.append(text(255, 253, '2nd close', size=10.2, fill=INK, anchor='middle'))
    out.append(text(255, 266, 'below', size=10.2, fill=INK, anchor='middle'))
    # vault
    out += box(496, 352, 164, 84, vault_col, 'VOO vault', ['Two-thirds of a big', 'TQQQ gain parked in', 'the S&P 500'])
    out += arrow(390, 320, 492, 392, curve=(-30, 30))
    out += label(262, 352, ['Bank', 'TQQQ up about 75%:', 'move two-thirds', 'into VOO'])
    out.append('</svg>')
    return '\n'.join(out)


# ----------------------------------------------------------------------------
# Leverage arithmetic: +10% then -10%
# ----------------------------------------------------------------------------

def leverage_math(W=680, H=190):
    out = [svg_open(W, H, 'A 10% rise then a 10% fall: QQQ ends 1% down, a 3× fund ends 9% down')]
    L, R, T, B = 50, 150, 16, 30
    xs = LinScale(0, 2, L, W - R)
    ys = LinScale(85, 135, H - B, T)
    for t in (90, 100, 110, 120, 130):
        y = ys(t)
        out.append(f'<line x1="{L}" y1="{y:.1f}" x2="{W-R}" y2="{y:.1f}" stroke="{GRID}"/>')
        out.append(text(L - 6, y + 3.5, f"${t}", size=10, fill=INK2, anchor='end'))
    for i, lab in enumerate(['Start', 'Day 1', 'Day 2']):
        out.append(text(xs(i), H - B + 16, lab, size=10, fill=INK2, anchor='middle'))
    for vals, col, name, sw in (([100, 130, 91], V3, '3× fund: $91 (−9%)', 2.2), ([100, 110, 99], INK, 'QQQ: $99 (−1%)', 2.2)):
        pts = [(xs(i), ys(v)) for i, v in enumerate(vals)]
        out.append(f'<path d="{path(pts)}" fill="none" stroke="{col}" stroke-width="{sw}" stroke-linejoin="round"/>')
        for (x, y), v in zip(pts, vals):
            out.append(f'<circle cx="{x:.1f}" cy="{y:.1f}" r="4" fill="{col}" stroke="#fff" stroke-width="2"/>')
        out.append(text(pts[-1][0] + 10, pts[-1][1] + 4, name, size=11, fill=INK, weight=600))
    out.append(text(xs(1), ys(130) - 7, '+30%', size=10, fill=INK, anchor='middle', weight=600))
    out.append(text(xs(1), ys(110) + 15, '+10%', size=10, fill=INK, anchor='middle', weight=600))
    out.append('</svg>')
    return '\n'.join(out)


# ----------------------------------------------------------------------------
# Every completed trade, in order: lose small and often, win big and rarely
# ----------------------------------------------------------------------------

def trade_strip(groups, W=680, vmin=-30, vmax=200, label=''):
    """groups: [((title, subtitle), [(entry_iso, exit_iso, pct)], streaks)] drawn as stacked panels on one scale.
    streaks: [(first_idx, last_idx, line1, line2)] with indices inside the group."""
    L, R = 40, 10
    PT, PH, PB = 42, 150, 44            # panel: title band, plot height, bracket band
    panel = PT + PH + PB
    H = panel * len(groups) - 6
    LOSS = '#9e978d'
    nmax = max(len(g[1]) for g in groups)
    slot = (W - L - R) / nmax
    bw = min(slot * 0.62, 13)
    out = [svg_open(W, H, label)]
    for gi, (title, trades, streaks) in enumerate(groups):
        top = gi * panel
        ys = LinScale(vmin, vmax, top + PT + PH, top + PT)
        if gi:
            out.append(f'<line x1="0" y1="{top-8:.1f}" x2="{W}" y2="{top-8:.1f}" stroke="{AXIS}" stroke-width="1"/>')
        out.append(text(L, top + 14, title[0], size=10.5, fill=INK, weight=700))
        out.append(text(L, top + 28, title[1], size=9.5, fill=INK2))
        for t in (-20, 0, 50, 100, 150):
            y = ys(t)
            out.append(f'<line x1="{L}" y1="{y:.1f}" x2="{W-R}" y2="{y:.1f}" stroke="{AXIS if t == 0 else GRID}" stroke-width="1"/>')
            out.append(text(L - 6, y + 3.5, (f"{t:+d}%" if t else '0%').replace('-', '−'), size=9.5, fill=INK2, anchor='end'))
        labels, placed = [], []
        for i, (d0, d1, p) in enumerate(trades):
            cx = L + slot * (i + 0.5)
            y0, y1 = ys(max(p, 0)), ys(min(p, 0))
            h = max(y1 - y0, 1.5)
            col = V3 if p > 0 else LOSS
            tip = f"{fmt_date(d0)} to {fmt_date(d1)}: {p:+.0f}%".replace('-', '−')
            out.append(f'<rect x="{cx-bw/2:.1f}" y="{y0:.1f}" width="{bw:.1f}" height="{h:.1f}" rx="1.5" fill="{col}"><title>{escape(tip)}</title></rect>')
            if p > 0:
                dd = D(d0)
                ly = y0 - 5
                for px, py in placed:
                    if abs(px - cx) < 32 and py - 24 < ly < py + 24:
                        ly = py - 24
                placed.append((cx, ly))
                labels.append(text(cx, ly, f"+{p:.0f}%", size=9, fill=INK, anchor='middle', weight=700))
                labels.append(text(cx, ly - 11, f"{MON[dd.month-1]} {str(dd.year)[2:]}", size=8.5, fill=INK2, anchor='middle'))
        out.extend(labels)
        for a, b, l1, l2 in streaks:
            xa, xb = L + slot * a + 2, L + slot * (b + 1) - 2
            yb = ys(vmin) + 4
            out.append(f'<path d="M{xa:.1f},{yb-5:.1f} V{yb:.1f} H{xb:.1f} V{yb-5:.1f}" fill="none" stroke="{INK2}" stroke-width="1"/>')
            out.append(text((xa + xb) / 2, yb + 12, l1, size=8.5, fill=INK, anchor='middle', weight=600))
            out.append(text((xa + xb) / 2, yb + 23, l2, size=8.5, fill=INK2, anchor='middle'))
    out.append('</svg>')
    return '\n'.join(out)
