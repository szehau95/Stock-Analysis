"""Parse the original document's action logs into structured drills.

Input : tables_raw.json (pdfplumber export of the original PDF's tables)
Output: drills.json
"""
import json, re, sys, datetime as dt

MON = {m: i for i, m in enumerate(['Jan','Feb','Mar','Apr','May','Jun','Jul','Aug','Sep','Oct','Nov','Dec'], 1)}
MON_NAME = {v: k for k, v in MON.items()}

def norm(c):
    if c is None:
        return ''
    s = re.sub(r'\s+', ' ', c.replace('\n', ' ')).strip()
    for a, b in [('2- close', '2-close'), ('rate- hike', 'rate-hike'), ('double- dip', 'double-dip'),
                 ('fiscal- cliff', 'fiscal-cliff'), ('tariff- fear', 'tariff-fear'), ('re- entry', 're-entry'),
                 ('profit- warning', 'profit-warning'), ('accounting- scandal', 'accounting-scandal'),
                 ('emerging- market', 'emerging-market')]:
        s = s.replace(a, b)
    return s

DATE_RE = re.compile(r'^(\d{1,2}) ([A-Z][a-z]{2}) (\d{2})$')
def short_date(s):
    m = DATE_RE.match(s.strip())
    if not m:
        return None
    d, mo, y = int(m.group(1)), MON[m.group(2)], int(m.group(3))
    return dt.date(2000 + y, mo, d)

def money(s):
    m = re.match(r'\$([\d.,]+)([kM])', s.strip())
    if not m:
        return None
    v = float(m.group(1).replace(',', ''))
    return v * (1e3 if m.group(2) == 'k' else 1e6)

HL_RE = re.compile(r'(\$[\d.,]+[kM]) \((\d{1,2} [A-Z][a-z]{2} \d{2}), ([+−\-]?[\d.]+%)\)')
def hl(s):
    out = []
    for m in HL_RE.finditer(s):
        out.append({'txt': m.group(1), 'v': money(m.group(1)), 'date': short_date(m.group(2)).isoformat(), 'pct': m.group(3)})
    return out

def plan_cell(s):
    # "$102.6k (−5.4% from $108.5k)" or "$100.0k (at peak)"
    m = re.match(r'(\$[\d.,]+[kM])\s*\((.*)\)\s*$', s)
    if not m:
        return {'txt': s, 'v': money(s) if s else None, 'dd': ''}
    return {'txt': m.group(1), 'v': money(m.group(1)), 'dd': m.group(2)}

def classify(action):
    """Return (kinds, state_after) from the action text (before the first ' · ')."""
    a = action
    kinds = []
    st = None
    parts = [p.strip() for p in a.split(';')]
    for p in parts:
        pl = p.lower()
        if pl.startswith('enter tqqq'):
            kinds.append('in3'); st = 'TQQQ'
        elif pl.startswith('enter qqq'):
            kinds.append('in1'); st = 'QQQ'
        elif pl.startswith('exit to cash'):
            kinds.append('out'); st = 'CASH'
        elif pl.startswith('back to tqqq'):
            kinds.append('up'); st = 'TQQQ'
        elif pl.startswith('switch to qqq'):
            kinds.append('down'); st = 'QQQ'
        elif pl.startswith('bank two-thirds'):
            kinds.append('bank')
        elif pl.startswith('hedge on'):
            kinds.append('hedge'); st = 'HEDGE'
        elif pl.startswith('hedge off'):
            kinds.append('hedgeoff')
        elif pl.startswith('bounce buy'):
            kinds.append('bb'); st = 'BOUNCE'
        elif pl.startswith('bounce sell'):
            kinds.append('bs'); st = 'CASH'
        elif pl.startswith('you filled'):
            pass
        else:
            kinds.append('?' + p)
    # "Bounce sell (...); hedge on" -> HEDGE (hedge on comes after)
    return kinds, st

DRILLS = [
    # id, title, first row date (incl. between-drill rows), drill start (re-entry), drill end (exit)
    ('d2000', '2000–04', '2000-05-31', '2000-05-31', '2004-05-10'),
    ('d2004', '2004–08', '2004-05-12', '2004-05-12', '2008-01-07'),
    ('d2008', '2008–10', '2008-05-02', '2008-05-02', '2010-06-08'),
    ('d2010', '2010–11', '2010-06-11', '2010-06-11', '2011-06-16'),
    ('d2011', '2011–12', '2011-06-22', '2011-09-16', '2012-11-08'),
    ('d2015', '2015–18', '2012-11-14', '2015-09-17', '2018-10-25'),
    ('d2018', '2018–20', '2018-11-08', '2018-11-08', '2020-03-12'),
    ('d2020', '2020–22', '2020-04-09', '2020-04-09', '2022-01-21'),
    ('d2022', '2022–25', '2022-01-28', '2022-02-02', '2025-03-07'),
    ('d2025', '2025–26', '2025-04-04', '2025-05-13', '2026-03-23'),
    ('d2026', 'Nov 2026', '2026-03-30', '2026-11-13', '2026-11-16'),
]

def main(src, dst):
    T = json.load(open(src))
    rows = []
    for t in T:
        trows = t['rows']
        hdr_idx = None
        for k, r in enumerate(trows):
            cells = [norm(c) for c in r]
            if cells and cells[0] == 'Date' and any(c.startswith('Action') for c in cells):
                hdr_idx = k; hdr = cells; break
        if hdr_idx is None:
            continue
        def find(pred):
            for j, c in enumerate(hdr):
                if pred(c):
                    return j
        ci = {'date': find(lambda c: c == 'Date'), 'action': find(lambda c: c.startswith('Action')),
              'plan': find(lambda c: c.startswith('20/30/50 (from')), 'plan_hl': find(lambda c: c.startswith('20/30/50 until')),
              'v3': find(lambda c: c == '100% v3'), 'v3_hl': find(lambda c: c.startswith('100% v3 until')),
              'tq': find(lambda c: c.startswith('TQQQ'))}
        for r in trows[hdr_idx + 1:]:
            cells = [norm(c) for c in r]
            g = lambda key: (cells[ci[key]] if ci[key] is not None and ci[key] < len(cells) else '')
            d = short_date(g('date'))
            act = g('action')
            if d is None:
                if act in ('Between drills',) or act.startswith('Drill starts') or act.startswith('Your drill starts'):
                    rows.append({'marker': act, 'page': t['page']})
                continue
            parts = act.split(' · ')
            action, note = parts[0], ' · '.join(parts[1:])
            kinds, st = classify(action)
            p = plan_cell(g('plan')) if g('plan') else {'txt': '', 'v': None, 'dd': ''}
            rows.append({'page': t['page'], 'date': d.isoformat(), 'action': action, 'note': note,
                         'kinds': kinds, 'state': st,
                         'plan': p, 'plan_hl': hl(g('plan_hl')),
                         'v3': {'txt': g('v3'), 'v': money(g('v3')) if g('v3') else None}, 'v3_hl': hl(g('v3_hl')),
                         'tq': {'txt': g('tq'), 'v': money(g('tq')) if g('tq') else None}})
    # assign drills
    out = []
    for did, title, first, start, end in DRILLS:
        out.append({'id': did, 'title': title, 'first': first, 'start': start, 'end': end, 'rows': []})
    cur = None
    for r in rows:
        if 'marker' in r:
            if cur is not None and r['marker'] == 'Between drills':
                pass
            # attach marker to the next row via pending flag
            pending = r['marker']
            r['_pending'] = True
            out_marker = r
            continue
        d = r['date']
        target = None
        for dd in out:
            if dd['first'] <= d <= dd['end']:
                target = dd
        if target is None:
            print('UNASSIGNED', d, r['action'], file=sys.stderr)
            continue
        r['segment'] = 'drill' if d >= target['start'] else 'between'
        target['rows'].append(r)
    # sanity
    n = 0
    for dd in out:
        n += len(dd['rows'])
        bad = [r for r in dd['rows'] if any(k.startswith('?') for k in r['kinds'])]
        for b in bad:
            print('UNKNOWN KIND', dd['id'], b['date'], b['action'], b['kinds'], file=sys.stderr)
        print(dd['id'], len(dd['rows']), 'rows', dd['rows'][0]['date'], '->', dd['rows'][-1]['date'], file=sys.stderr)
    print('total rows', n, file=sys.stderr)
    json.dump(out, open(dst, 'w'), ensure_ascii=False, indent=1)

if __name__ == '__main__':
    main(sys.argv[1], sys.argv[2])
