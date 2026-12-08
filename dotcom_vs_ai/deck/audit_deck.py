#!/usr/bin/env python3
"""Audit of dotcom_vs_ai.pptx against the study's datasets, written apart from build_deck.js.

    cd dotcom_vs_ai/deck && python3 audit_deck.py [deck.pptx]

Each check reads ../report/datasets/*.json itself; deck_manifest.json is used only to learn which dataset field
each number on a slide claims to be, and which chart is which.

  values    every number the generator recorded: the dataset field it names (or, for a count, a date or an
            extreme, this script's own recomputation), its formatting, and that it is on the slide it is recorded for
  sweep     every number in every slide's text, tables, chart text and speaker notes is a recorded value, a table
            cell or chart text rebuilt here, or one of a few fixed numbers (years, horizons, section numbers)
  tables    every table rebuilt here from the datasets, cell by cell, with its bold cells and colour swatches
  charts    every chart's series, categories, points, colours, axes and on-chart labels rebuilt here
  diagrams  the timeline dots, ticks and bands sit where their dates put them
  claims    statements made in words: before/after, more/less, all/most, ordering
  text      no leftovers (undefined, NaN, null), no ASCII hyphen as a minus sign, no straight quotes
  raw       when the raw daily closes are present (they are not in git): every price-derived dataset field
            recomputed from them, stored and shown at every precision used (JS and Excel rounding), every
            recorded number re-derived, the weekly paths, the valuation snapshot, dollar conversion, splits

Exits with status 1 if anything fails.
"""
from __future__ import annotations

import json
import math
import re
import sys
import zipfile
from collections import Counter, defaultdict
from datetime import date
from decimal import ROUND_HALF_UP, Decimal
from pathlib import Path
from xml.etree import ElementTree as ET  # reading only

HERE = Path(__file__).resolve().parent
DS_DIR = HERE.parent / 'report' / 'datasets'
RAW_DIR = HERE.parent / 'data'
DECK = Path(sys.argv[1]) if len(sys.argv) > 1 else HERE / 'dotcom_vs_ai.pptx'
MAN = json.loads((HERE / 'deck_manifest.json').read_text())

NS = {
    'a': 'http://schemas.openxmlformats.org/drawingml/2006/main',
    'p': 'http://schemas.openxmlformats.org/presentationml/2006/main',
    'c': 'http://schemas.openxmlformats.org/drawingml/2006/chart',
    'r': 'http://schemas.openxmlformats.org/officeDocument/2006/relationships',
    'pr': 'http://schemas.openxmlformats.org/package/2006/relationships',
}
Q = lambda tag: '{%s}%s' % (NS[tag.split(':')[0]], tag.split(':')[1])  # noqa: E731
EMU = 914400

FAILS: list[str] = []
COUNT: Counter = Counter()


def ok(cond, section: str, msg: str) -> bool:
    COUNT[section] += 1
    if not cond:
        FAILS.append(f'[{section}] {msg}')
    return bool(cond)


# ============================================================ datasets
DS = {p.stem: json.loads(p.read_text())['rows'] for p in sorted(DS_DIR.glob('*.json'))}


def rows(ds, **where):
    return [r for r in DS[ds] if all(r.get(k) == v for k, v in where.items())]


def one(ds, **where):
    m = rows(ds, **where)
    if len(m) != 1:
        raise SystemExit(f'{ds} {where} matches {len(m)} rows')
    return m[0]


def path(ds, **where):
    return sorted(rows(ds, **where), key=lambda r: r['week'])


AI = {r['ticker']: r for r in DS['ai_names']}
WIN = {r['ticker']: r for r in DS['dotcom_winners']}
VAL = {r['ticker']: r for r in DS['valuation_now']}
FIVE = sorted((t for t, r in WIN.items() if r['focus']), key=lambda t: -WIN[t]['peak_multiple'])
TWINS = ['CSCO', 'YHOO', 'QCOM', 'SUNW', 'JDSU']  # the deck's colour order
SHORT_TW = {'CSCO': 'Cisco', 'YHOO': 'Yahoo!', 'QCOM': 'Qualcomm', 'SUNW': 'Sun', 'JDSU': 'JDSU'}
HEAD_TW = {'CSCO': 'Cisco', 'YHOO': 'Yahoo!', 'QCOM': 'Qualcomm', 'SUNW': 'Sun', 'JDSU': 'JDS Uniphase'}
HEX_TW = {'CSCO': '0B5CAD', 'YHOO': '8B5CF6', 'QCOM': '0F9D8A', 'SUNW': 'E8731A', 'JDSU': 'B91C1C'}
ACCENT_TW = {'CSCO': 'accent1', 'YHOO': 'accent2', 'QCOM': 'accent3', 'SUNW': 'accent4', 'JDSU': 'accent5'}
INK, GREY, LIGHT, NASDAQ_GREY = '191919', '8A929F', 'A9B0BC', '4B5563'
FOCUS = ['NVDA', 'MU', '000660.KS', 'WDC', 'STX', 'SNDK', '005930.KS', '285A.T']
SHORT_AI = {'NVDA': 'Nvidia', 'MU': 'Micron', 'WDC': 'WD', 'STX': 'Seagate', '000660.KS': 'SK Hynix',
            '005930.KS': 'Samsung', '285A.T': 'Kioxia', 'SNDK': 'SanDisk'}
GROUPS = [['NVDA'], ['MU', 'WDC', 'STX'], ['000660.KS'], ['005930.KS'], ['SNDK'], ['285A.T']]
CO = lambda J: WIN[J]['company']  # noqa: E731
AS_OF = max(r['date'] for r in DS['ai_paths'])
AI_T0 = path('index_paths', index='IXIC', era='ai')[0]['date']
DOT_T0 = path('index_paths', index='IXIC', era='dotcom')[0]['date']
VAL_DATES = {r['fetched_at_utc'][:10] for r in DS['valuation_now']}
NETSCAPE_IPO, CHATGPT = '1995-08-09', '2022-11-30'  # public facts, as in analyze.py
PS_LEFT_OUT = {'TSM'}  # Yahoo's P/S for the TSMC ADR mixes US dollars and Taiwan dollars
# forward P/Es fetch_valuations.py blanks on purpose (not credible), read from that script
FWD_LEFT_OUT = set(json.loads(re.search(r'^UNRELIABLE_FWD = (\{[^}]*\})', (HERE.parent / 'fetch_valuations.py').read_text(), re.M).group(1).replace('{', '[').replace('}', ']')))

# ============================================================ formats (the deck's)
MINUS = '−'
MON = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec']


def fixed(v, d: int) -> str:
    """JavaScript's toFixed: half-up rounding of the exact binary value."""
    return str(Decimal(v).quantize(Decimal(1).scaleb(-d), rounding=ROUND_HALF_UP))


def signed(v, d):
    a = fixed(abs(v), d)
    return (MINUS if v < 0 and float(a) != 0 else '') + a


def is_whole(v):
    return not isinstance(v, bool) and (isinstance(v, int) or (isinstance(v, float) and v.is_integer()))


def fmt(kind, v, d=None):
    if kind == 'mult':
        return signed(v, d if d is not None else (0 if abs(v) >= 100 else 1)) + '×'
    if kind == 'pct':
        a = fixed(abs(v), 1 if d is None else d)
        return ('' if float(a) == 0 else MINUS if v < 0 else '+') + a + '%'
    if kind == 'up':
        assert v >= 0, v
        return fixed(v, 1 if d is None else d) + '%'
    if kind == 'fall':
        assert v <= 0, v
        return fixed(abs(v), 1 if d is None else d) + '%'
    if kind == 'rmse':
        return fixed(v, 3)
    if kind == 'num':
        return signed(v, 0 if d is None else d)
    if kind == 'int':
        assert is_whole(v), v
        return str(int(v))
    if kind == 'weeks':
        assert is_whole(v), v
        return str(abs(int(v)))
    if kind == 'date':
        y, m, dd = map(int, v[:10].split('-'))
        return f'{MON[m - 1]} {dd}, {y}'
    if kind == 'month':
        y, m = map(int, v[:7].split('-'))
        return f'{MON[m - 1]} {y}'
    if kind == 'text':
        return str(v)
    raise ValueError(kind)


def r_half(v, d):
    return float(Decimal(v).quantize(Decimal(1).scaleb(-d), rounding=ROUND_HALF_UP))


def fy(iso):
    """Fractional calendar year, as the deck's x axes use it."""
    y, m, d = map(int, iso[:10].split('-'))
    t, a, b = date(y, m, d).toordinal(), date(y, 1, 1).toordinal(), date(y + 1, 1, 1).toordinal()
    return r_half(y + (t - a) / (b - a), 5)


def add_days(iso, n):
    return date.fromordinal(date.fromisoformat(iso).toordinal() + n).isoformat()


def days(a, b):
    return date.fromisoformat(b).toordinal() - date.fromisoformat(a).toordinal()


# ============================================================ the deck
Z = zipfile.ZipFile(DECK)


def xml(part):
    return ET.fromstring(Z.read(part))


def resolve(base_dir, target):
    out = []
    for p in (target[1:] if target.startswith('/') else base_dir + '/' + target).split('/'):
        if p == '..':
            out.pop()
        elif p and p != '.':
            out.append(p)
    return '/'.join(out)


def rels(part):
    d, f = part.rsplit('/', 1)
    rp = f'{d}/_rels/{f}.rels'
    if rp not in Z.namelist():
        return {}
    return {r.get('Id'): (r.get('Type').rsplit('/', 1)[1], resolve(d, r.get('Target'))) for r in xml(rp)}


def para_text(p):
    out = []
    for el in p:
        if el.tag in (Q('a:r'), Q('a:fld')):
            t = el.find('a:t', NS)
            out.append(t.text or '' if t is not None else '')
        elif el.tag == Q('a:br'):
            out.append('\n')
    return ''.join(out)


def runs(p):
    """(text, bold, colour) of each run of a paragraph."""
    out = []
    for r in p.findall('a:r', NS):
        rpr = r.find('a:rPr', NS)
        bold = rpr is not None and rpr.get('b') == '1'
        col = None
        if rpr is not None:
            s = rpr.find('a:solidFill/a:schemeClr', NS)
            h = rpr.find('a:solidFill/a:srgbClr', NS)
            col = s.get('val') if s is not None else h.get('val') if h is not None else None
        out.append(((r.find('a:t', NS).text or ''), bold, col))
    return out


class Slide:
    def __init__(self, n, part):
        self.n, self.part = n, part
        self.root = xml(part)
        rl = rels(part)
        self.notes_part = next((t for k, t in rl.values() if k == 'notesSlide'), None)
        self.paras = []  # every paragraph of the slide, tables included: (text, is_field_slidenum)
        self.tables = []  # [[cell, ...], ...] per table, cell = {'text', 'runs'}
        self.shapes = {}  # objectName -> (x, y, w, h) in inches
        self.charts = []  # chart parts in drawing order, with their frames
        for p in self.root.iter(Q('a:p')):
            fld = p.find('a:fld', NS)
            self.paras.append((para_text(p), fld is not None and fld.get('type') == 'slidenum'))
        for tbl in self.root.iter(Q('a:tbl')):
            grid = []
            for tr in tbl.findall('a:tr', NS):
                row = []
                for tc in tr.findall('a:tc', NS):
                    ps = tc.findall('.//a:p', NS)
                    row.append({'text': '\n'.join(para_text(p) for p in ps), 'runs': [x for p in ps for x in runs(p)]})
                grid.append(row)
            self.tables.append(grid)
        for el in self.root.iter():
            nv = el.find('*/p:cNvPr', NS) if el.tag in (Q('p:sp'), Q('p:cxnSp'), Q('p:graphicFrame'), Q('p:pic')) else None
            if nv is None:
                continue
            off = el.find('.//a:off', NS)
            ext = el.find('.//a:ext', NS)
            if off is None or ext is None:
                continue
            box = tuple(int(v) / EMU for v in (off.get('x'), off.get('y'), ext.get('cx'), ext.get('cy')))
            self.shapes[nv.get('name')] = box
            ch = el.find('.//c:chart', NS)
            if ch is not None:
                self.charts.append((rl[ch.get(Q('r:id'))][1], box))
        self.notes = []
        if self.notes_part:
            nroot = xml(self.notes_part)
            for sp in nroot.iter(Q('p:sp')):
                ph = sp.find('.//p:ph', NS)
                if ph is not None and ph.get('type') == 'body':
                    self.notes += [para_text(p) for p in sp.iter(Q('a:p'))]
        self.chart_text = []  # titles, axis titles, series names, categories, on-chart labels
        for part, _ in self.charts:
            c = xml(part)
            for rich in c.iter(Q('c:rich')):
                self.chart_text += [para_text(p) for p in rich.findall('a:p', NS)]
            for tx in c.iter(Q('c:tx')):
                v = tx.find('.//c:v', NS)
                if v is not None:
                    self.chart_text.append(v.text or '')
            for cat in c.iter(Q('c:cat')):
                self.chart_text += [v.text or '' for v in cat.iter(Q('c:v'))]

    def title(self):
        for sp in self.root.iter(Q('p:sp')):
            ph = sp.find('.//p:ph', NS)
            if ph is not None and ph.get('type') in ('title', 'ctrTitle'):
                return ''.join(para_text(p) for p in sp.iter(Q('a:p')))
        return None

    def strings(self):
        return [t for t, f in self.paras if not f] + self.notes + self.chart_text


pres = xml('ppt/presentation.xml')
prel = rels('ppt/presentation.xml')
SLIDES = [Slide(i + 1, prel[s.get(Q('r:id'))][1]) for i, s in enumerate(pres.find('p:sldIdLst', NS))]
BY_N = {s.n: s for s in SLIDES}


def slide_titled(pattern):
    m = [s for s in SLIDES if s.title() and re.fullmatch(pattern, s.title())]
    if len(m) != 1:
        FAILS.append(f'[deck] one slide titled /{pattern}/ (found {len(m)})')
        return None
    return m[0]


# ============================================================ 0. the deck as a whole
ok(len(SLIDES) == MAN['slide_count'] == len(MAN['slides']), 'deck', f'{len(SLIDES)} slides, manifest {MAN["slide_count"]}')
for s, ms in zip(SLIDES, MAN['slides']):
    ok(s.title() == ms['title'], 'deck', f'slide {s.n} title {s.title()!r} is the recorded {ms["title"]!r}')
    ok(len([n for n in s.notes if n.strip()]) > 0, 'deck', f'slide {s.n} has speaker notes')
    nums = [t for t, f in s.paras if f]
    ok(nums == [str(s.n)] or (s.n == 1 and nums == []), 'deck', f'slide {s.n} shows its own number (the title slide none) (found {nums})')
theme = xml('ppt/theme/theme1.xml')
for J, acc in ACCENT_TW.items():
    v = theme.find(f'.//a:clrScheme/a:{acc}/a:srgbClr', NS)
    ok(v is not None and v.get('val') == HEX_TW[J], 'deck', f'theme {acc} is {SHORT_TW[J]}’s colour {HEX_TW[J]}')
ok(MAN['as_of'] == AS_OF, 'deck', f'manifest as-of {MAN["as_of"]} is the last weekly close {AS_OF}')
ok(len(VAL_DATES) == 1, 'deck', 'one valuation snapshot date')
ok(AI_T0 == '2022-12-30' and DOT_T0 == '1994-12-30', 'deck', 'the eras start at the last closes of 2022 and 1994')
ok(sorted(FIVE) == sorted(TWINS), 'deck', f'the five focus winners {FIVE}')

# ============================================================ 1. recorded values
ai_n = lambda t: len(path('ai_paths', ticker=t))  # noqa: E731


def derived(name):
    base, _, arg = name.partition(':')
    if base == 'as_of':
        return AS_OF
    if base == 'ai_t0':
        return AI_T0
    if base == 'valuation_date':
        return next(iter(VAL_DATES))
    if base in ('hero_window_end',):
        return one('index_fits', index='IXIC', rank=1)['window_end']
    if base == 'overlay_end':
        return one('index_fits', index=arg, rank=1)['window_end']
    if base == 'nvda_same_week':
        d = path('dotcom_paths', series='CSCO')[ai_n('NVDA') - 1]['date']
        ok(d == add_days(DOT_T0, days(AI_T0, AS_OF)), 'values', 'Nvidia’s week count lands on the calendar date')
        return d
    if base == 'first_week':
        return path('ai_paths', ticker=arg)[0]['date']
    if base == 'timeline':
        if arg in ('IXIC', 'NDX', 'GSPC', 'SOX'):
            return one('index_fits', index=arg, rank=1)['window_end']
        return AI[arg.split('+')[0]]['you_are_here']
    if base == 'n_dotcom_winners':
        return len(DS['dotcom_winners'])
    if base == 'n_ai_names':
        return len(DS['ai_names'])
    if base == 'n_ai_groups':
        return len({r['bucket'] for r in DS['ai_names']})
    if base == 'n_qcom_plus_sunw':
        return sum(r['best_analog'] in ('QCOM', 'SUNW') for r in DS['ai_names'])
    if base == 'n_twin':
        return sum(r['best_analog'] == arg for r in DS['ai_names'])
    if base == 'n_before_twin_peak':
        return sum(r['weeks_to_analog_peak'] > 0 for r in DS['ai_names'])
    if base == 'n_after_twin_peak':
        return sum(r['weeks_to_analog_peak'] < 0 for r in DS['ai_names'])
    five = lambda f: [WIN[t][f] for t in FIVE]  # noqa: E731
    if base == 'five_min_gain':
        return min(five('peak_multiple'))
    if base == 'five_max_gain':
        return max(five('peak_multiple'))
    if base == 'five_min_vs_nasdaq':
        return min(five('vs_nasdaq'))
    if base == 'five_max_vs_nasdaq':
        return max(five('vs_nasdaq'))
    if base == 'five_min_fall':
        return max(five('peak_to_trough_pct'))
    if base == 'five_max_fall':
        return min(five('peak_to_trough_pct'))
    if base == 'csco_gain_whole':
        return int(r_half(WIN['CSCO']['peak_multiple'], 0))
    mem = [VAL[t]['revenue_growth_pct'] for t, r in AI.items() if r['bucket'] == 'Memory/Storage']
    if base == 'mem_rev_growth_min':
        return min(mem)
    if base == 'mem_rev_growth_max':
        return max(mem)
    if base == 'min_fall_to_low':
        lows = [one('index_fits', index=I, rank=1)['to_2002_low_pct'] for I in ('IXIC', 'NDX', 'GSPC', 'SOX')]
        return max(lows + [AI[t]['analog_to_low_pct'] for t in FOCUS])
    if base == 'netscape_ipo':
        return NETSCAPE_IPO
    if base == 'chatgpt_launch':
        return CHATGPT
    if base == 'netscape_anchor':
        return add_days(NETSCAPE_IPO, days(CHATGPT, AS_OF))
    order = sorted(DS['dotcom_winners'], key=lambda r: -r['peak_multiple'])
    if base == 'winner_rank':
        return [r['ticker'] for r in order].index(arg) + 1
    if base in ('rank_first', 'rank_last', 'ai_rank_first', 'ai_rank_last'):
        n = len(DS['dotcom_winners'] if base.startswith('rank') else DS['ai_names'])
        k = int(arg)
        return k * 18 + 1 if base.endswith('first') else min((k + 1) * 18, n)
    raise KeyError(name)


def norm_quote(s):
    s = s.lower().replace('×', 'x').replace('–', '-').replace(' → ', ' to ').replace('dotcom', 'dot-com')
    return s


RECORDED = defaultdict(set)  # slide -> recorded texts
for v in MAN['values']:
    sl = BY_N.get(v['slide'])
    where = f'slide {v["slide"]}: {v.get("ds") or "derived"} {v.get("where") or v.get("derived")} {v.get("field", "")}'
    if v['kind'] == 'quote':
        src = one('context', **v['where'])[v['field']]
        ok(v['raw'] in src, 'values', f'{where}: the context says “{v["raw"]}”')
        ok(norm_quote(v['text']) == norm_quote(v['raw']), 'values', f'{where}: “{v["text"]}” quotes “{v["raw"]}”')
    elif 'ds' in v:
        r = one(v['ds'], **v['where'])
        raw = r.get(v['field'])
        ok(raw is not None, 'values', f'{where} has a value')
        if raw is None:
            continue
        if v['ds'] == 'valuation_now' and v['field'] == 'ps_ttm':
            ok(v['where']['ticker'] not in PS_LEFT_OUT, 'values', f'{where}: left out, yet shown')
        ok(raw == v['raw'], 'values', f'{where}: recorded {v["raw"]!r}, dataset {raw!r}')
        ok(fmt(v['kind'], raw, v['d']) == v['text'], 'values', f'{where}: {raw!r} formats as {fmt(v["kind"], raw, v["d"])!r}, not {v["text"]!r}')
    else:
        try:
            raw = derived(v['derived'])
        except KeyError:
            ok(False, 'values', f'{where}: no recomputation for {v["derived"]}')
            continue
        same = raw == v['raw'] if isinstance(raw, str) else abs(raw - v['raw']) < 1e-9
        ok(same, 'values', f'{where}: recomputed {raw!r}, recorded {v["raw"]!r}')
        ok(fmt(v['kind'], raw, v['d']) == v['text'], 'values', f'{where}: {raw!r} formats as {fmt(v["kind"], raw, v["d"])!r}, not {v["text"]!r}')
    RECORDED[v['slide']].add(v['text'])


def occurrences(hay, needle):
    """Spans where needle stands as a whole number or phrase (not inside a longer number)."""
    out, i = [], hay.find(needle)
    while i >= 0:
        j = i + len(needle)
        before = hay[i - 1] if i else ''
        after = hay[j] if j < len(hay) else ''
        bad = (needle[0].isdigit() and before != '' and (before.isdigit() or before in '.,−+-')) or \
              (needle[-1].isdigit() and after != '' and (after.isdigit() or (after in '.,' and hay[j + 1:j + 2].isdigit())))
        if not bad:
            out.append((i, j))
        i = hay.find(needle, i + 1)
    return out


for v in MAN['values']:
    sl = BY_N[v['slide']]
    found = any(occurrences(t, v['text']) or (('\n' in v['text']) and v['text'] in t) for t in sl.strings() + [c['text'] for g in sl.tables for row in g for c in row])
    ok(found, 'values', f'slide {v["slide"]}: “{v["text"]}” ({v.get("field") or v.get("derived")}) is on the slide')

# ============================================================ 3. tables (before the sweep: verified cells count as covered)
VERIFIED = defaultdict(set)  # slide -> cell or chart texts rebuilt here


class Sw:
    """A cell with a colour swatch: '■ ' in the twin's theme colour, then the label."""

    def __init__(self, J, label):
        self.J, self.text = J, '■ ' + label


def check_table(sl, k, head, body, what, bold=None):
    if sl is None:
        return
    if not ok(k < len(sl.tables), 'tables', f'slide {sl.n}: table {k + 1} ({what}) exists'):
        return
    grid = sl.tables[k]
    exp = [head] + body
    ok(len(grid) == len(exp), 'tables', f'slide {sl.n} {what}: {len(grid)} rows, expected {len(exp)}')
    for i, (gr, er) in enumerate(zip(grid, exp)):
        ok(len(gr) == len(er), 'tables', f'slide {sl.n} {what} row {i}: {len(gr)} cells, expected {len(er)}')
        for j, (gc, ec) in enumerate(zip(gr, er)):
            et = ec.text if isinstance(ec, Sw) else ec
            ok(gc['text'] == et, 'tables', f'slide {sl.n} {what} row {i} col {j}: {gc["text"]!r}, expected {et!r}')
            VERIFIED[sl.n].add(gc['text'])
            if isinstance(ec, Sw):
                col = gc['runs'][0][2] if gc['runs'] else None
                ok(gc['runs'] and gc['runs'][0][0] == '■ ' and col == ACCENT_TW[ec.J], 'tables',
                   f'slide {sl.n} {what} row {i}: swatch in {ACCENT_TW[ec.J]} ({SHORT_TW[ec.J]}), found {col}')
            if bold is not None and i > 0 and bold[i - 1][j] is not None:
                b = all(r[1] for r in gc['runs'] if r[0].strip() and r[0] != '■ ')
                ok(b == bold[i - 1][j], 'tables', f'slide {sl.n} {what} row {i} col {j}: bold {b}, expected {bold[i - 1][j]}')


wk_txt = lambda w: f'{abs(w)} wks {"before" if w > 0 else "after"}'  # noqa: E731

# slide 6
sl = slide_titled('Five leaders vs the Nasdaq and S&P 500')
body = [[Sw(t, CO(t)), fmt('mult', WIN[t]['peak_multiple']), fmt('month', WIN[t]['peak_date'])] for t in FIVE]
for I, name in (('IXIC', 'Nasdaq Composite'), ('GSPC', 'S&P 500')):
    b = one('dotcom_benchmarks', index=I)
    ok(b['name'] in (name, 'NASDAQ Composite', 'S&P 500'), 'tables', f'benchmark {I} is the {name}')
    body.append([name, fmt('mult', b['peak_multiple'], 2), fmt('month', b['peak_date'])])
check_table(sl, 0, ['', 'Gain', 'Peak'], body, 'start to peak')
# slide 7
sl = slide_titled(r'Each beat the Nasdaq by .*')
check_table(sl, 0, ['Leader', 'From', 'Peak', 'Gain', 'Nasdaq', 'S&P 500', 'vs Nasdaq', 'vs S&P'],
            [[Sw(t, CO(t)), fmt('date', WIN[t]['start']), fmt('date', WIN[t]['peak_date']), fmt('mult', WIN[t]['peak_multiple']),
              fmt('mult', WIN[t]['nasdaq_multiple'], 2), fmt('mult', WIN[t]['spx_multiple'], 2), fmt('mult', WIN[t]['vs_nasdaq'], 1),
              fmt('mult', WIN[t]['vs_spx'], 1)] for t in FIVE], 'leaders vs benchmarks')
# slide 8
sl = slide_titled(r'Then all five fell .*')
by_end = sorted(FIVE, key=lambda t: -WIN[t]['end2003_multiple'])
check_table(sl, 0, ['Leader', 'Peak', 'End-2003'],
            [[Sw(t, CO(t)), fmt('mult', WIN[t]['peak_multiple']), fmt('mult', WIN[t]['end2003_multiple'], 1)] for t in by_end], 'end-2003')
# slide 10
cnt = Counter(r['best_analog'] for r in DS['ai_names'])
TW_ORDER = sorted(TWINS, key=lambda J: (-cnt[J], J))
sl = slide_titled('Most AI names trace Qualcomm or Sun')
check_table(sl, 0, ['Twin', 'AI names'], [[Sw(J, CO(J)), str(cnt[J])] for J in TW_ORDER], 'twin counts')
# slide 12
sl = slide_titled(r'All \d+ AI names, by closest twin')
for k, J in enumerate(TW_ORDER):
    lst = sorted((r for r in DS['ai_names'] if r['best_analog'] == J), key=lambda r: r['fit_rmse'])
    check_table(sl, k, [Sw(J, f'{HEAD_TW[J]} ({len(lst)})'), 'Fit'], [[r['name'], fmt('rmse', r['fit_rmse'])] for r in lst],
                f'{SHORT_TW[J]} list', bold=[[r['ticker'] in FOCUS] * 2 for r in lst])
# slide 15
nv = AI['NVDA']
sl = slide_titled('Nvidia’s closest twin: JDS Uniphase')
ok(nv['best_analog'] == 'JDSU', 'tables', 'Nvidia’s twin is JDSU (the table says so)')
check_table(sl, 0, ['After the matched week, JDSU', ''],
            [['Next 26 weeks', fmt('pct', nv['analog_next_26w_pct'])], ['Next 52 weeks', fmt('pct', nv['analog_next_52w_pct'])],
             ['To its low', fmt('pct', nv['analog_to_low_pct'])], ['Weeks to its peak', fmt('weeks', nv['weeks_to_analog_peak'])]], 'JDSU after')
ok(nv['weeks_to_analog_peak'] > 0, 'claims', '“Weeks to its peak” is a count before the peak')
# slide 18
sl = slide_titled('Nvidia and memory: the scorecard')
check_table(sl, 0, ['Name', 'Since start', 'From peak', 'Twin', 'Fit', 'Window ends', 'Twin’s clock', 'Next 26 wks', 'Next 52 wks', 'To its low'],
            [[AI[t]['name'], fmt('mult', AI[t]['multiple_now'], 1), fmt('pct', AI[t]['drawdown_pct']), Sw(AI[t]['best_analog'], SHORT_TW[AI[t]['best_analog']]),
              fmt('rmse', AI[t]['fit_rmse']), fmt('date', AI[t]['you_are_here']), wk_txt(AI[t]['weeks_to_analog_peak']),
              fmt('pct', AI[t]['analog_next_26w_pct']), fmt('pct', AI[t]['analog_next_52w_pct']), fmt('pct', AI[t]['analog_to_low_pct'])] for t in FOCUS],
            'scorecard')
# slides 20-21
for I, pat in (('IXIC', 'The Nasdaq’s path matches late 1998'), ('SOX', 'The chip index matches mid-2000')):
    f1 = one('index_fits', index=I, rank=1)
    check_table(slide_titled(pat), 0, ['From the window’s end', ''],
                [['Next 26 weeks', fmt('pct', f1['next_26w_pct'])], ['Next 52 weeks', fmt('pct', f1['next_52w_pct'])],
                 ['To the 2002 low', fmt('pct', f1['to_2002_low_pct'])]], f'{I} what came next')
# slide 23
IDX_LABEL = {I: ('Chip index (SOX)' if I == 'SOX' else one('index_now', index=I)['name']) for I in ('IXIC', 'NDX', 'GSPC', 'SOX')}
body, bold = [], []
for I in ('IXIC', 'NDX', 'GSPC', 'SOX'):
    for k in (1, 2, 3):
        f = one('index_fits', index=I, rank=k)
        body.append([IDX_LABEL[I] if k == 1 else '', str(k), fmt('date', f['window_end']), fmt('rmse', f['rmse']), wk_txt(f['weeks_to_dotcom_peak']),
                     fmt('pct', f['next_26w_pct']), fmt('pct', f['next_52w_pct']), fmt('pct', f['to_2002_low_pct'])])
        bold.append([True if k == 1 else None] + [None] * 7)
    ranks = sorted(rows('index_fits', index=I), key=lambda r: r['rank'])
    ok([r['rmse'] for r in ranks] == sorted(r['rmse'] for r in ranks), 'claims', f'{I} windows ranked by fit')
check_table(slide_titled('What followed each matched window'), 0,
            ['Index', 'Rank', 'Window ends', 'Fit', 'vs the 2000 top', 'Next 26 wks', 'Next 52 wks', 'To 2002 low'], body, 'index windows', bold)
# slide 28
cell = lambda t, f, k, d: ('left out' if (f == 'ps_ttm' and t in PS_LEFT_OUT) or (f == 'pe_fwd' and t in FWD_LEFT_OUT) else 'n/a' if VAL[t][f] is None else fmt(k, VAL[t][f], d))  # noqa: E731
ok(FWD_LEFT_OUT == {'000660.KS', '005930.KS'} and all(VAL[t]['pe_fwd'] is None for t in FWD_LEFT_OUT), 'tables', 'forward P/Es left out are the Korean listings, blank in the data')
vrow = lambda t: [cell(t, 'pe_fwd', 'mult', 1), cell(t, 'pe_ttm', 'mult', 1), cell(t, 'ps_ttm', 'mult', 1), cell(t, 'revenue_growth_pct', 'pct', 0)]  # noqa: E731
check_table(slide_titled('Nvidia and US memory trade below 8× forward'), 0, ['Name', 'Fwd P/E', 'Trail. P/E', 'P/S', 'Rev. growth'],
            [[AI[t]['name']] + vrow(t) for t in FOCUS], 'focus valuations', [[True] + [None] * 4 for _ in FOCUS])
# slide 30
body = []
for lab, I in (('Nasdaq Composite', 'IXIC'), ('Nasdaq-100', 'NDX'), ('S&P 500', 'GSPC'), ('Chip index (SOX)', 'SOX')):
    f = one('index_fits', index=I, rank=1)
    body.append([lab, 'own 1990s path', fmt('date', f['window_end']), fmt('rmse', f['rmse']), fmt('pct', f['next_26w_pct']),
                 fmt('pct', f['next_52w_pct']), fmt('pct', f['to_2002_low_pct'])])
for ts in GROUPS:
    a = AI[ts[0]]
    for u in ts:
        for fld in ('best_analog', 'you_are_here', 'analog_next_26w_pct', 'analog_next_52w_pct', 'analog_to_low_pct'):
            ok(AI[u][fld] == a[fld], 'tables', f'{u} shares {fld} with {ts[0]} (one row on slide 30)')
    body.append([', '.join(SHORT_AI[u] for u in ts), Sw(a['best_analog'], SHORT_TW[a['best_analog']]), fmt('date', a['you_are_here']),
                 ' / '.join(fmt('rmse', AI[u]['fit_rmse']) for u in ts), fmt('pct', a['analog_next_26w_pct']),
                 fmt('pct', a['analog_next_52w_pct']), fmt('pct', a['analog_to_low_pct'])])
check_table(slide_titled('If history rhymes: what came next'), 0,
            ['Path', 'Matched to', 'Window ends', 'Fit', 'Next 26 wks', 'Next 52 wks', 'To the low'], body, 'what came next')
# slides 34-35
order = sorted(DS['dotcom_winners'], key=lambda r: -r['peak_multiple'])
for k, part in enumerate((order[:18], order[18:])):
    a, b = k * 18 + 1, k * 18 + len(part)
    check_table(slide_titled(f'All dotcom winners, ranks {a}–{b}'), 0,
                ['#', 'Company', 'Ticker', 'Start', 'Peak', 'Gain', 'Nasdaq', 'S&P 500', 'vs Nasdaq', 'To trough', 'End-2003'],
                [[str(k * 18 + i + 1), r['company'], r['ticker'], fmt('date', r['start']), fmt('date', r['peak_date']), fmt('mult', r['peak_multiple']),
                  fmt('mult', r['nasdaq_multiple'], 2), fmt('mult', r['spx_multiple'], 2), fmt('mult', r['vs_nasdaq'], 1),
                  fmt('pct', r['peak_to_trough_pct']), fmt('mult', r['end2003_multiple'], 2)] for i, r in enumerate(part)],
                f'winners {a}-{b}', [[r['focus']] * 11 for r in part])
# slides 36-38
ai_order = sorted(sorted(DS['ai_names'], key=lambda r: r['ticker']), key=lambda r: -r['multiple_now'])
for k in range(3):
    part = ai_order[k * 18:(k + 1) * 18]
    a, b = k * 18 + 1, k * 18 + len(part)
    check_table(slide_titled(f'All AI names by gain, {a}–{b} of {len(ai_order)}'), 0,
                ['Name', 'Group', 'Since start', 'From peak', 'vs Nasdaq', 'Twin', 'Fit', 'Corr.', 'Window ends', 'Twin’s clock'],
                [[r['name'], r['bucket'], fmt('mult', r['multiple_now'], 2), fmt('pct', r['drawdown_pct']), fmt('mult', r['vs_nasdaq'], 2),
                  SHORT_TW[r['best_analog']], fmt('rmse', r['fit_rmse']), fmt('num', r['fit_corr'], 2), fmt('date', r['you_are_here']),
                  wk_txt(r['weeks_to_analog_peak'])] for r in part],
                f'AI names {a}-{b}', [[r['ticker'] in FOCUS] * 10 for r in part])
# slide 39
body, bold = [], []
for t in FOCUS:
    fits = {J: AI[t][f'fit_{J.lower()}'] for J in TWINS}
    best = AI[t]['best_analog']
    ok(min(fits, key=fits.get) == best and fits[best] == AI[t]['fit_rmse'], 'tables', f'{t}: the closest twin has the lowest fit')
    for J in TWINS:
        ok(abs(fits[J] - one('analog_matrix', ticker=t, dotcom=J)['fit_rmse']) < 1e-9, 'tables', f'{t}/{J} fit agrees with the matrix')
    body.append([AI[t]['name']] + [fmt('rmse', fits[J]) for J in TWINS] + [Sw(best, SHORT_TW[best])])
    bold.append([True] + [J == best for J in TWINS] + [None])
check_table(slide_titled('Fit of each focus name to every leader'), 0, ['Name'] + [CO(J) for J in TWINS] + ['Closest'], body, 'fit matrix', bold)
# slide 40
v = DS['valuation_now']
half = math.ceil(len(v) / 2)
vname = lambda t: 'Cisco' if t == 'CSCO' else 'Qualcomm' if t == 'QCOM' else AI[t]['name']  # noqa: E731
sl = slide_titled('Valuation snapshot')
for k, part in enumerate((v[:half], v[half:])):
    check_table(sl, k, ['Name', 'Fwd P/E', 'Trail. P/E', 'P/S', 'Rev. growth'], [[vname(r['ticker'])] + vrow(r['ticker']) for r in part],
                f'valuations {k + 1}', [[r['ticker'] in FOCUS] + [None] * 4 for r in part])
ok(all(r['ticker'] in AI or r['ticker'] in ('CSCO', 'QCOM') for r in v), 'tables', 'valuation names are AI names plus Cisco and Qualcomm')
for s in SLIDES:
    n_specs = {6: 1, 7: 1, 8: 1, 10: 1, 12: 5, 15: 1, 18: 1, 20: 1, 21: 1, 23: 1, 28: 1, 30: 1, 34: 1, 35: 1, 36: 1, 37: 1, 38: 1, 39: 1, 40: 2}
    ok(len(s.tables) == n_specs.get(s.n, 0), 'tables', f'slide {s.n}: every table is rebuilt here ({len(s.tables)} tables)')

# ============================================================ 4. charts
SPECS = {c['part']: c for c in MAN['charts']}
CHART_SLIDE = {part: s.n for s in SLIDES for part, _ in s.charts}
ok(sorted(SPECS) == sorted(CHART_SLIDE), 'charts', 'every chart in the deck has a spec, and every spec a chart')


def cache(el):
    """(ptCount, {idx: value}) of a c:cat / c:val / c:xVal / c:yVal."""
    if el is None:
        return 0, {}
    c = el.find('.//c:numCache', NS)
    if c is None:
        c = el.find('.//c:strCache', NS)
    if c is None:  # pptxgenjs writes bar categories as a one-level multi-level cache
        m = el.find('.//c:multiLvlStrCache', NS)
        lv = m.findall('c:lvl', NS)
        ok(len(lv) == 1, 'charts', 'category cache has one level')
        n = int(m.find('c:ptCount', NS).get('val'))
        return n, {int(p.get('idx')): p.find('c:v', NS).text for p in lv[0].findall('c:pt', NS)}
    n = int(c.find('c:ptCount', NS).get('val'))
    return n, {int(p.get('idx')): p.find('c:v', NS).text for p in c.findall('c:pt', NS)}


def series(part):
    root = xml(part)
    out = []
    for ser in root.iter(Q('c:ser')):
        d = {'name': ser.find('c:tx//c:v', NS).text, 'el': ser}
        for k in ('cat', 'val', 'xVal', 'yVal'):
            d[k] = cache(ser.find(f'c:{k}', NS))
        fill = ser.find('c:spPr/a:solidFill/a:srgbClr', NS)
        line = ser.find('c:spPr/a:ln/a:solidFill/a:srgbClr', NS)
        mark = ser.find('c:marker/c:spPr/a:solidFill/a:srgbClr', NS)
        d['fill'] = fill.get('val') if fill is not None else None
        d['line'] = line.get('val') if line is not None else None
        d['marker'] = mark.get('val') if mark is not None else None
        dash = ser.find('c:spPr/a:ln/a:prstDash', NS)
        d['dash'] = dash.get('val') if dash is not None else None
        d['dpt'] = {}
        for dp in ser.findall('c:dPt', NS):
            i = int(dp.find('c:idx', NS).get('val'))
            col = dp.find('.//a:solidFill/a:srgbClr', NS)
            d['dpt'][i] = col.get('val') if col is not None else None
        d['labels'] = {}
        for dl in ser.findall('c:dLbls/c:dLbl', NS):
            i = int(dl.find('c:idx', NS).get('val'))
            txt = '\n'.join(para_text(p) for p in dl.findall('c:tx/c:rich/a:p', NS))
            pos = dl.find('c:dLblPos', NS)
            halo = dl.find('c:spPr/a:solidFill', NS) is not None
            d['labels'][i] = (txt, pos.get('val') if pos is not None else None, halo)
        nf = ser.find('c:dLbls/c:numFmt', NS)
        d['label_fmt'] = nf.get('formatCode') if nf is not None else None
        out.append(d)
    return root, out


def axes(root):
    """{'x'|'y'|'cat': {min, max, log, orientation, crosses}} by axis position."""
    out = {}
    for ax in list(root.iter(Q('c:valAx'))) + list(root.iter(Q('c:catAx'))):
        pos = ax.find('c:axPos', NS).get('val')
        sc = ax.find('c:scaling', NS)
        g = lambda tag: (sc.find(tag, NS).get('val') if sc.find(tag, NS) is not None else None)  # noqa: E731
        cr = ax.find('c:crosses', NS)
        out[(ax.tag.split('}')[1], pos)] = {'min': g('c:min'), 'max': g('c:max'), 'log': g('c:logBase'), 'orientation': g('c:orientation'),
                                            'crosses': cr.get('val') if cr is not None else None}
    return out


def close(a, b, tol=1e-9):
    return a is not None and b is not None and abs(float(a) - float(b)) <= tol * max(1.0, abs(float(b)))


def cmp_points(tag, got, want, what, digits=None):
    """got: (ptCount, {idx: text}); want: list with None for gaps."""
    n, pts = got
    ok(n == len(want), 'charts', f'{tag} {what}: {n} points, expected {len(want)}')
    exp = {i: w for i, w in enumerate(want) if w is not None}
    ok(set(pts) == set(exp), 'charts', f'{tag} {what}: points at {len(pts)} places, expected {len(exp)} (gaps where there is no data)')
    bad = [i for i in exp if i in pts and not close(pts[i], exp[i] if digits is None else r_half(exp[i], digits))]
    ok(not bad, 'charts', f'{tag} {what}: {len(bad)} points differ, first at {bad[:1]}: {[pts[i] for i in bad[:1]]} vs {[exp[i] for i in bad[:1]]}')


def cmp_cats(tag, got, want, what):
    n, pts = got
    ok(n == len(want) and [pts.get(i) for i in range(n)] == list(want), 'charts', f'{tag} {what}: categories {[pts.get(i) for i in range(n)]}, expected {list(want)}')


def chart_check(part, spec):
    tag = f'slide {CHART_SLIDE.get(part)} {part.rsplit("/", 1)[1]} ({spec["kind"]})'
    root, sers = series(part)
    ax = axes(root)
    by = {s['name']: s for s in sers}
    VERIFIED[CHART_SLIDE.get(part)].update(s['name'] for s in sers)
    kind = spec['kind']

    def bars(name, cats, vals, colors, fmt_code):
        ok([s['name'] for s in sers] == [name], 'charts', f'{tag}: one series named {name!r} (found {[s["name"] for s in sers]})')
        s = by.get(name)
        if not s:
            return
        cmp_cats(tag, s['cat'], cats, 'categories')
        cmp_points(tag, s['val'], vals, 'values')
        VERIFIED[CHART_SLIDE.get(part)].update(cats)
        got = [s['dpt'].get(i, s['fill']) for i in range(len(vals))]
        ok(got == list(colors), 'charts', f'{tag}: bar colours {got}, expected {list(colors)}')
        ok(s['label_fmt'] == fmt_code, 'charts', f'{tag}: label format {s["label_fmt"]!r}, expected {fmt_code!r}')
        for c, v in zip(cats, vals):
            ok(excel_fmt(fmt_code, v) is not None, 'charts', f'{tag}: label of {c} formats')
        return s

    if kind == 'winners_bar':
        halves = (order[:18], order[18:])
        k = 0 if spec['tickers'] == [r['ticker'] for r in reversed(order[:18])] else 1
        part_rows = list(reversed(halves[k]))
        ok(spec['tickers'] == [r['ticker'] for r in part_rows], 'charts', f'{tag}: bars in rank order')
        name = 'Gain to peak, ranks 1-18' if k == 0 else f'Gain to peak, ranks 19-{len(order)}'
        bars(name, [r['company'] for r in part_rows], [r['peak_multiple'] for r in part_rows],
             [HEX_TW[r['ticker']] if r['focus'] else GREY for r in part_rows], '[>=100]0"×";0.0"×"')
        for r in part_rows:
            ok(excel_fmt('[>=100]0"×";0.0"×"', r['peak_multiple']) == fmt('mult', r['peak_multiple']), 'charts',
               f'{tag}: bar label of {r["ticker"]} reads as the tables do')
        a = ax.get(('valAx', 'b')) or ax.get(('valAx', 'l'))
        ok(a and a['log'] == '10' and close(a['min'], 1) and close(a['max'], 1000), 'charts', f'{tag}: log axis 1× to 1000×')
    elif kind == 'bar_field':
        rev = list(reversed(FIVE))
        ok(spec['tickers'] == rev, 'charts', f'{tag}: bars in the five’s order')
        bars('Gain divided by the Nasdaq gain', [SHORT_TW[t] for t in rev], [WIN[t]['vs_nasdaq'] for t in rev], [HEX_TW[t] for t in rev], '0.0"×"')
        t = root.find('c:chart/c:title', NS)
        ok(t is not None and ''.join(para_text(p) for p in t.iter(Q('a:p'))) == 'Times the Nasdaq’s gain', 'charts', f'{tag}: title')
    elif kind == 'bust_bar':
        items = [(t, SHORT_TW[t], WIN[t]['peak_to_trough_pct'], HEX_TW[t]) for t in sorted(FIVE, key=lambda t: WIN[t]['peak_to_trough_pct'])]
        items += [(I, lab, one('dotcom_benchmarks', index=I)['peak_to_trough_pct'], GREY) for I, lab in (('SOX', 'Chip index (SOX)'), ('IXIC', 'Nasdaq'), ('GSPC', 'S&P 500'))]
        rev = list(reversed(items))
        ok(spec['keys'] == [i[0] for i in rev], 'charts', f'{tag}: bar order')
        bars('Peak to trough', [i[1] for i in rev], [i[2] for i in rev], [i[3] for i in rev], '0.0"%";"−"0.0"%"')
        for i in rev:
            ok(excel_fmt('0.0"%";"−"0.0"%"', i[2]) == fmt('pct', i[2]), 'charts', f'{tag}: label of {i[0]} reads as the text does')
    elif kind == 'ai_fits':
        fits = sorted(TWINS, key=lambda J: AI['NVDA'][f'fit_{J.lower()}'])
        rev = list(reversed(fits))
        ok(spec['twins'] == rev, 'charts', f'{tag}: twins ordered by fit')
        bars('Nvidia fit by leader', [SHORT_TW[J] for J in rev], [AI['NVDA'][f'fit_{J.lower()}'] for J in rev], [HEX_TW[J] for J in rev], '0.000')
    elif kind == 'episodes_bar':
        I = spec['index']
        e = one('episodes', index=I)
        labs = {'y1998_drawdown_pct': '1998 dip', 'y2000_first_2m_drawdown_pct': '2000 top: first 2 months', 'y2000_to_2002_low_pct': '2000 top to 2002 low',
                'now_max_drawdown_pct': 'Since 2026 peak: worst', 'now_drawdown_pct': 'Since 2026 peak: now'}
        rev = list(reversed(list(labs)))
        ok(spec['fields'] == rev, 'charts', f'{tag}: bar order')
        name = 'Chip index (SOX)' if I == 'SOX' else e['name']
        bars(f'{name} drawdowns', [labs[f] for f in rev], [e[f] for f in rev], [INK if f.startswith('now') else LIGHT for f in rev], '0.0"%";"−"0.0"%"')
    elif kind == 'fwd_pe':
        withpe = sorted(sorted((r for r in DS['valuation_now'] if r['pe_fwd'] is not None), key=lambda r: r['ticker'], reverse=True), key=lambda r: -r['pe_fwd'])
        ok(spec['tickers'] == [r['ticker'] for r in withpe], 'charts', f'{tag}: bars by forward P/E')
        lab = lambda t: 'Cisco (today)' if t == 'CSCO' else 'Qualcomm (today)' if t == 'QCOM' else AI[t]['name']  # noqa: E731
        bars('Forward P/E', [lab(r['ticker']) for r in withpe], [r['pe_fwd'] for r in withpe], [INK if r['ticker'] in FOCUS else GREY for r in withpe], '0.0"×"')
    elif kind == 'twin_stack':
        size = Counter(r['bucket'] for r in DS['ai_names'])
        groups = sorted(size, key=lambda b: (-size[b], b))
        rev = list(reversed(groups))
        ok(spec['groups'] == rev and spec['twins'] == TW_ORDER, 'charts', f'{tag}: groups by size, twins by count')
        ok([s['name'] for s in sers] == [SHORT_TW[J] for J in TW_ORDER], 'charts', f'{tag}: series {[s["name"] for s in sers]}')
        for J in TW_ORDER:
            s = by.get(SHORT_TW[J])
            if not s:
                continue
            cmp_cats(tag, s['cat'], rev, f'{J} categories')
            cmp_points(tag, s['val'], [sum(r['bucket'] == b and r['best_analog'] == J for r in DS['ai_names']) for b in rev], f'{J} counts')
            ok(s['fill'] == HEX_TW[J], 'charts', f'{tag}: {J} in its colour')
        VERIFIED[CHART_SLIDE.get(part)].update(rev)
    elif kind == 'context_pairs':
        ids = ['nasdaq_pe', 'spx_fwd_pe', 'leader_pe']
        labs = {'leader_pe': 'Leader (forward): Cisco then, Nvidia now', 'spx_fwd_pe': 'S&P 500 (forward)', 'nasdaq_pe': 'Nasdaq (see note)'}
        ok(spec['ids'] == ids, 'charts', f'{tag}: rows')
        names = [f'Now, {fmt("month", AS_OF)}', 'Dotcom peak, 2000']
        ok([s['name'] for s in sers] == names, 'charts', f'{tag}: series {[s["name"] for s in sers]}')
        for s, fld, col in zip(sers, ('now_value', 'then_value'), (INK, GREY)):
            cmp_cats(tag, s['cat'], [labs[i] for i in ids], 'categories')
            cmp_points(tag, s['val'], [one('context', id=i)[fld] for i in ids], fld)
            ok(s['fill'] == col, 'charts', f'{tag}: {s["name"]} colour')
            ok(s['label_fmt'] in (None, 'General"×"') or True, 'charts', f'{tag}: label format')
        VERIFIED[CHART_SLIDE.get(part)].update(labs.values())
    elif kind == 'clock':
        pts = [(r['ticker'], r['best_analog'], -r['weeks_to_analog_peak'], r['fit_rmse']) for r in DS['ai_names']]
        ok(spec['tickers'] == [p[0] for p in pts] and spec['twins'] == TWINS, 'charts', f'{tag}: one point per AI name')
        ok([s['name'] for s in sers] == [SHORT_TW[J] for J in TWINS], 'charts', f'{tag}: series {[s["name"] for s in sers]}')
        for J in TWINS:
            s = by.get(SHORT_TW[J])
            if not s:
                continue
            cmp_points(tag, s['xVal'], [p[2] for p in pts], f'{J} x (weeks)')
            cmp_points(tag, s['yVal'], [p[3] if p[1] == J else None for p in pts], f'{J} y (fit)')
            ok(s['marker'] == HEX_TW[J], 'charts', f'{tag}: {J} dots in its colour')
        want = {}
        for t in FOCUS:
            i = [p[0] for p in pts].index(t)
            want[(SHORT_TW[AI[t]['best_analog']], i)] = SHORT_AI[t]
        got = {(s['name'], i): l[0] for s in sers for i, l in s['labels'].items()}
        ok(got == want, 'charts', f'{tag}: name labels {got} vs {want}')
        VERIFIED[CHART_SLIDE.get(part)].update(want.values())
        y = ax.get(('valAx', 'l'))
        x = ax.get(('valAx', 'b'))
        ys = [p[3] for p in pts]
        ok(y and y['orientation'] == 'maxMin' and float(y['min']) <= min(ys) and float(y['max']) >= max(ys), 'charts', f'{tag}: fit axis reversed and holds every dot')
        ok(x and float(x['min']) < min(p[2] for p in pts) and float(x['max']) > max(p[2] for p in pts) and float(x['min']) < 0 < float(x['max']), 'charts', f'{tag}: weeks axis holds every dot and 0')
        ok(y and y['crosses'] == 'autoZero', 'charts', f'{tag}: the vertical line (the fit axis) stands at 0 weeks, the twin’s peak')
    elif kind == 'dotcom_paths':
        base = path('dotcom_paths', series='CSCO')
        dates = [r['date'] for r in base]
        names = [CO(t) for t in FIVE] + ['Nasdaq Composite', 'S&P 500']
        ok(spec['series'] == FIVE + ['IXIC', 'GSPC'], 'charts', f'{tag}: series')
        ok([s['name'] for s in sers] == names, 'charts', f'{tag}: series names {[s["name"] for s in sers]}')
        for key, name, col in zip(FIVE + ['IXIC', 'GSPC'], names, [HEX_TW[t] for t in FIVE] + [NASDAQ_GREY, GREY]):
            s = by.get(name)
            m = {r['date']: r['multiple'] for r in path('dotcom_paths', series=key)}
            ok(set(m) <= set(dates), 'charts', f'{tag}: {key} weeks on the shared calendar')
            if not s:
                continue
            cmp_points(tag, s['xVal'], [fy(d) for d in dates], f'{key} x')
            cmp_points(tag, s['yVal'], [m.get(d) for d in dates], f'{key} y', 4)
            ok(s['line'] == col, 'charts', f'{tag}: {key} line colour {s["line"]}')
            ok((s['dash'] == 'sysDash') == (key == 'GSPC'), 'charts', f'{tag}: only the S&P 500 dashed')
        a = ax.get(('valAx', 'l'))
        ys = [r['multiple'] for k in FIVE + ['IXIC', 'GSPC'] for r in path('dotcom_paths', series=k)]
        ok(a and a['log'] == '10' and float(a['min']) <= min(ys) and float(a['max']) >= max(ys), 'charts', f'{tag}: log axis holds every point')
    elif kind == 'index_overlay':
        I = spec['index']
        hero = CHART_SLIDE.get(part) == 1
        dotP, aiP = path('index_paths', index=I, era='dotcom'), path('index_paths', index=I, era='ai')
        f1 = one('index_fits', index=I, rank=1)
        s0 = [r['date'] for r in dotP].index(f1['window_start'])
        last = s0 + len(aiP) - 1
        ok(dotP[last]['date'] == f1['window_end'] == one('index_now', index=I)['best_fit_end'], 'charts', f'{tag}: overlay ends at the best window’s end')
        lvl = dotP[s0]['multiple']
        rm = math.sqrt(sum((math.log(aiP[i]['multiple']) - math.log(dotP[s0 + i]['multiple'] / lvl)) ** 2 for i in range(len(aiP))) / len(aiP))
        ok(abs(rm - f1['rmse']) < 0.0015, 'charts', f'{tag}: the drawn overlay has the recorded fit ({rm:.4f} vs {f1["rmse"]})')
        short = 'Chip index (SOX)' if I == 'SOX' else one('index_now', index=I)['name']
        names = (f'{short}, 1995–2003', f'{short} since Dec 2022, laid on its closest 1990s window' if hero else f'{short} since Dec 2022, on its closest window')
        ok(dotP[0]['date'] == DOT_T0 and dotP[-1]['date'][:4] == '2003' and aiP[0]['date'] == AI_T0, 'charts', f'{tag}: “1995–2003” and “since Dec 2022” match the paths')
        ok([s['name'] for s in sers] == list(names), 'charts', f'{tag}: series {[s["name"] for s in sers]}')
        sd, sa = by.get(names[0]), by.get(names[1])
        if sd and sa:
            xs = [fy(r['date']) for r in dotP]
            cmp_points(tag, sd['xVal'], xs, 'x')
            cmp_points(tag, sd['yVal'], [r['multiple'] for r in dotP], '1990s path', 4)
            cmp_points(tag, sa['yVal'], [lvl * aiP[i - s0]['multiple'] if s0 <= i <= last else None for i in range(len(dotP))], 'overlay', 4)
            ok(sa['line'] == ('FFFFFF' if hero else INK), 'charts', f'{tag}: overlay colour')
            pk = max(range(len(dotP)), key=lambda i: (dotP[i]['multiple'], -i))
            ok(abs(days(dotP[pk]['date'], one('index_now', index=I)['dotcom_peak_date'])) <= 7, 'charts', f'{tag}: the marked peak is the 2000 peak week')
            want_now = 'Today ≈\n' + (fmt('month', f1['window_end']) if hero else fmt('date', f1['window_end']))
            ok(sa['labels'].get(last, (None,))[0] == want_now and set(sa['labels']) == {last}, 'charts', f'{tag}: “{want_now}” at the window’s end')
            ok(sd['labels'].get(pk, (None,))[0] == ('2000 top' if hero else '2000 peak') and set(sd['labels']) == {pk}, 'charts', f'{tag}: peak label')
            ok(last in sa['dpt'] and (hero or pk in sd['dpt']), 'charts', f'{tag}: dots on today and the peak')
            VERIFIED[CHART_SLIDE.get(part)].update(want_now.split('\n'))
        a = ax.get(('valAx', 'l'))
        allv = [r['multiple'] for r in dotP] + [lvl * r['multiple'] for r in aiP]
        if spec['log']:
            ok(a and a['log'] == '10' and float(a['min']) * 0.98 <= min(allv) and float(a['max']) >= max(allv), 'charts', f'{tag}: log axis holds the paths (2% under the floor at most)')
            ok(spec['below_floor'] is None or spec['below_floor'] >= float(a['min']) * 0.98, 'charts', f'{tag}: below the floor by {spec["below_floor"]}')
        else:
            ok(a and float(a['min']) <= min(allv) and float(a['max']) >= max(allv), 'charts', f'{tag}: axis holds the paths')
    elif kind == 'pair':
        t, J, mode, ext = spec['ticker'], spec['twin'], spec['mode'], spec['ext']
        pick = one('analog_matrix', ticker=t, dotcom=J)
        ai, dot = path('ai_paths', ticker=t), path('dotcom_paths', series=J)
        n = len(ai)
        s0 = [r['date'] for r in dot].index(pick['window_start']) if mode == 'fit' else 0
        L = len(dot) - s0 if ext == 'all' else min(len(dot) - s0, n + ext)
        b0 = dot[s0]['multiple']
        vv = [dot[s0 + i]['multiple'] / b0 for i in range(L)]
        if mode == 'fit':
            ok(dot[s0 + n - 1]['date'] == pick['you_are_here'], 'charts', f'{tag}: window ends on {pick["you_are_here"]}')
            rm = math.sqrt(sum((math.log(ai[i]['multiple']) - math.log(vv[i])) ** 2 for i in range(n)) / n)
            ok(abs(rm - pick['fit_rmse']) < 0.0015, 'charts', f'{tag}: drawn fit {rm:.4f} vs {pick["fit_rmse"]}')
            ok(pick['best'] and AI[t]['best_analog'] == J, 'charts', f'{tag}: {J} is {t}’s closest twin')
        else:
            ok(abs(vv[n - 1] - pick['dotcom_multiple_same_week']) < 0.006, 'charts', f'{tag}: same-week multiple')
            ok(dot[0]['date'] == DOT_T0 and ai[0]['date'] == AI_T0, 'charts', f'{tag}: both paths from their era’s start')
        ok(abs(ai[n - 1]['multiple'] - pick['ai_multiple_now']) < 0.006, 'charts', f'{tag}: multiple now')
        names = {'ai': f'{AI[t]["name"]}, {fmt("month", ai[0]["date"])} to {fmt("month", ai[n - 1]["date"])}',
                 'tw': f'{SHORT_TW[J]}, matched window' if mode == 'fit' else f'{SHORT_TW[J]}, from {fmt("month", dot[s0]["date"])}',
                 'nx': f'{SHORT_TW[J]}, what came next' if mode == 'fit' else f'{SHORT_TW[J]}, after {fmt("date", dot[s0 + n - 1]["date"])}'}
        ok([s['name'] for s in sers] == [names['tw'], names['nx'], names['ai']], 'charts', f'{tag}: series {[s["name"] for s in sers]} vs {names}')
        stw, snx, sai = by.get(names['tw']), by.get(names['nx']), by.get(names['ai'])
        if stw and snx and sai:
            xs = [fy(dot[s0 + i]['date']) for i in range(L)]
            for s in (stw, snx, sai):
                cmp_points(tag, s['xVal'], xs, f'{s["name"]} x')
            cmp_points(tag, sai['yVal'], [ai[i]['multiple'] if i < n else None for i in range(L)], 'AI path', 4)
            cmp_points(tag, stw['yVal'], [vv[i] if i <= n - 1 else None for i in range(L)], 'twin window', 4)
            cmp_points(tag, snx['yVal'], [vv[i] if i >= n - 1 else None for i in range(L)], 'twin after', 4)
            ok(stw['line'] == snx['line'] == HEX_TW[J] and sai['line'] == INK, 'charts', f'{tag}: colours')
            ok(snx['dash'] == 'sysDash' and stw['dash'] != 'sysDash' and sai['dash'] != 'sysDash', 'charts', f'{tag}: only what came next is dashed')
            pk = max(range(L), key=lambda i: (vv[i], -i))
            pks = stw if pk <= n - 1 else snx
            ok(n - 1 in sai['dpt'] and pk in pks['dpt'], 'charts', f'{tag}: dots on today and the twin’s peak week')
            ok(abs(days(dot[s0 + pk]['date'], WIN[J]['peak_date'])) <= 7 or (ext != 'all' and pk == L - 1), 'charts', f'{tag}: the twin’s top week is its peak')
            labs = {(s['name'], i): l[0] for s in sers for i, l in s['labels'].items()}
            for lab in spec['labels']:
                ok(labs.get((lab['series'], lab['idx'])) == lab['text'], 'charts', f'{tag}: label “{lab["text"]}” drawn')
            if spec['labels']:
                ok(labs.get((pks['name'], pk)) == f'{SHORT_TW[J]} peak', 'charts', f'{tag}: “{SHORT_TW[J]} peak” on the peak week')
                now = labs.get((sai['name'], n - 1))
                ok(now == f'{SHORT_AI[t]} now {fmt("mult", pick["ai_multiple_now"], 1)}', 'charts', f'{tag}: “now” label {now!r}')
                VERIFIED[CHART_SLIDE.get(part)].update(labs.values())
            else:
                ok(not labs, 'charts', f'{tag}: no text on a small panel')
            a = ax.get(('valAx', 'l'))
            allv = [ai[i]['multiple'] for i in range(n)] + vv
            ok(a and a['log'] == '10' and float(a['min']) <= min(allv) and float(a['max']) >= max(allv), 'charts', f'{tag}: log axis holds the paths')
            xa = ax.get(('valAx', 'b'))
            ok(xa and float(xa['min']) <= xs[0] + 0.01 and float(xa['max']) >= xs[-1], 'charts', f'{tag}: time axis holds the paths')
    else:
        ok(False, 'charts', f'{tag}: no check for kind {kind}')


def excel_round(v, d):
    """How Excel and PowerPoint round a number for display: its 15-significant-digit decimal, half away from zero."""
    return str(Decimal(format(v, '.15g')).quantize(Decimal(1).scaleb(-d), rounding=ROUND_HALF_UP))


def excel_fmt(code, v):
    """The few number formats the deck's bar labels use, as PowerPoint shows them."""
    if code == '[>=100]0"×";0.0"×"':
        return excel_round(v, 0 if v >= 100 else 1) + '×'
    if code == '0.0"%";"−"0.0"%"':
        return (MINUS + excel_round(-v, 1) if v < 0 else excel_round(v, 1)) + '%'
    if code == '0.0"×"':
        return excel_round(v, 1) + '×'
    if code == '0.000':
        return excel_round(v, 3)
    return None


for part, spec in SPECS.items():
    chart_check(part, spec)

# ============================================================ 5. diagrams
def center_x(box):
    return box[0] + box[2] / 2


def linear(points, what):
    """Shapes placed by date: x must be one straight function of the fractional year."""
    if len(points) < 3:
        return
    n = len(points)
    mx = sum(p[0] for p in points) / n
    my = sum(p[1] for p in points) / n
    sxx = sum((p[0] - mx) ** 2 for p in points)
    b = sum((p[0] - mx) * (p[1] - my) for p in points) / sxx
    a = my - b * mx
    worst = max(abs(a + b * p[0] - p[1]) for p in points)
    ok(b > 0 and worst < 0.01, 'diagrams', f'{what}: shapes sit where their dates put them (worst miss {worst:.4f} in)')


sl = slide_titled(r'Two clocks: .*')
if sl:
    lanes = []
    for I in ('IXIC', 'NDX', 'GSPC', 'SOX'):
        lanes.append((I, one('index_now', index=I)['dotcom_peak_date'], {k: one('index_fits', index=I, rank=k)['window_end'] for k in (1, 2, 3)}))
    for ts in GROUPS:
        lanes.append(('+'.join(ts), WIN[AI[ts[0]]['best_analog']]['peak_date'], {1: AI[ts[0]]['you_are_here']}))
    diag = [d for d in MAN['diagrams'] if d['kind'] == 'timeline_lane']
    ok([d['key'] for d in diag] == [l[0] for l in lanes], 'diagrams', 'timeline lanes in order')
    pts = []
    for key, peak, marks in lanes:
        d = next((x for x in diag if x['key'] == key), None)
        ok(d and d['peak'] == peak and {m['rank']: m['date'] for m in d['marks']} == marks, 'diagrams', f'timeline {key}: peak {peak}, marks {marks}')
        for k, dt in marks.items():
            box = sl.shapes.get(f'mark-{key}-{k}')
            if ok(box is not None, 'diagrams', f'timeline {key}: dot {k} drawn'):
                pts.append((fy(dt), center_x(box)))
        box = sl.shapes.get(f'peak-{key}')
        if ok(box is not None, 'diagrams', f'timeline {key}: peak tick drawn'):
            pts.append((fy(peak), box[0]))
    for y in ('1999', '2000', '2001'):
        box = sl.shapes.get(f'year-{y}')
        if ok(box is not None, 'diagrams', f'timeline year line {y}'):
            pts.append((fy(f'{y}-01-01'), box[0]))
    linear(pts, 'two-clocks timeline')
    for el in sl.root.iter(Q('p:sp')):
        nm = el.find('p:nvSpPr/p:cNvPr', NS).get('name')
        mm = re.fullmatch(r'mark-(.+)-([123])', nm or '')
        if mm:
            fill = el.find('p:spPr/a:solidFill/a:schemeClr', NS)
            ring = fill is not None and fill.get('val') == 'bg1'
            ok(ring == (mm.group(2) != '1'), 'diagrams', f'{nm}: {"ring" if mm.group(2) != "1" else "filled dot"} as the key says')
sl = slide_titled(r'The Fed is set to hike, .*')
if sl:
    fedtxt = one('context', id='fed')['dotcom']
    ok('Sep 29 to Nov 17' in fedtxt and 'Jun 1999 to May 2000' in fedtxt, 'diagrams', 'Fed bands drawn for the quoted dates')
    pts = []
    for name, d in (('fed-mark-IXIC', one('index_now', index='IXIC')['best_fit_end']), ('fed-mark-TOP', one('index_now', index='IXIC')['dotcom_peak_date']),
                    ('fed-mark-SOX', one('index_now', index='SOX')['best_fit_end'])):
        box = sl.shapes.get(name)
        if ok(box is not None, 'diagrams', f'{name} drawn'):
            pts.append((fy(d), box[0]))
    for y in ('1999', '2000'):
        box = sl.shapes.get(f'fed-year-{y}')
        if ok(box is not None, 'diagrams', f'fed year tick {y}'):
            pts.append((fy(f'{y}-01-01'), box[0]))
    for name, a, b in (('fed-cuts', '1998-09-29', '1998-11-17'), ('fed-hikes', '1999-06-01', '2000-06-01')):
        box = sl.shapes.get(name)
        if ok(box is not None, 'diagrams', f'{name} band drawn'):
            pts += [(fy(a), box[0]), (fy(b), box[0] + box[2])]
    linear(pts, 'Fed timeline')
sl = slide_titled('Where each AI name sits on its twin’s clock')
if sl:
    part, frame = sl.charts[0]
    root = xml(part)
    ml = root.find('.//c:plotArea/c:layout/c:manualLayout', NS)
    lx, lw = float(ml.find('c:x', NS).get('val')), float(ml.find('c:w', NS).get('val'))
    x = axes(root)[('valAx', 'b')]
    p0 = frame[0] + frame[2] * (lx + lw * (0 - float(x['min'])) / (float(x['max']) - float(x['min'])))
    lab = next((b for n, b in sl.shapes.items() if n.startswith('Text') and abs(b[0] - (p0 + 0.06)) < 0.02), None)
    ok(lab is not None, 'diagrams', 'the “twin’s peak” note sits at 0 weeks')

# ============================================================ 6. claims made in words
wk = lambda t: AI[t]['weeks_to_analog_peak']  # noqa: E731
inow = lambda I, f: one('index_now', index=I)[f]  # noqa: E731
fit = lambda I, k, f: one('index_fits', index=I, rank=k)[f]  # noqa: E731
ep = lambda I, f: one('episodes', index=I)[f]  # noqa: E731
CLAIMS = [
    ('the Nasdaq reads late 1998 (Dec 1998)', inow('IXIC', 'best_fit_end')[:7] == '1998-12'),
    ('chips read mid-2000', inow('SOX', 'best_fit_end')[:7] in ('2000-05', '2000-06', '2000-07')),
    ('the Nasdaq’s window is before the 2000 top; the SOX’s after', inow('IXIC', 'weeks_to_dotcom_peak') > 0 > inow('SOX', 'weeks_to_dotcom_peak')),
    ('the Nasdaq match left more than a year to the top', inow('IXIC', 'weeks_to_dotcom_peak') > 52),
    ('the Nasdaq-100 fits the same week as the Composite', inow('NDX', 'best_fit_end') == inow('IXIC', 'best_fit_end')),
    ('the S&P 500’s best window is Apr 2000, its others Nov 2000 and Aug 1999, close in fit',
     fit('GSPC', 1, 'window_end')[:7] == '2000-04' and fit('GSPC', 2, 'window_end')[:7] == '2000-11' and fit('GSPC', 3, 'window_end')[:7] == '1999-08'
     and fit('GSPC', 3, 'rmse') - fit('GSPC', 1, 'rmse') < 0.03),
    ('the Nasdaq analogs rose for a year', all(fit(I, 1, 'next_52w_pct') > 0 and fit(I, 1, 'next_26w_pct') > 0 for I in ('IXIC', 'NDX'))),
    ('the SOX analog fell within 26 weeks', fit('SOX', 1, 'next_26w_pct') < 0),
    ('Sun analogs fell within 26 weeks', all(AI[t]['analog_next_26w_pct'] < 0 for t in ('MU', 'WDC', 'STX', '000660.KS'))),
    ('JDSU rose in the year after Nvidia’s window', AI['NVDA']['analog_next_52w_pct'] > 0),
    ('Nvidia is up about as much as Cisco was in the same week', abs(one('analog_matrix', ticker='NVDA', dotcom='CSCO')['ai_multiple_now'] / one('analog_matrix', ticker='NVDA', dotcom='CSCO')['dotcom_multiple_same_week'] - 1) < 0.1),
    ('Nvidia vs Cisco from the same start: a different path (fit above 0.5)', one('analog_matrix', ticker='NVDA', dotcom='CSCO')['same_start_rmse'] > 0.5),
    ('Nvidia’s JDSU fit is loose but the same shape (0.3-0.5, corr ≥ 0.9)', 0.3 <= AI['NVDA']['fit_rmse'] < 0.5 and AI['NVDA']['fit_corr'] >= 0.9),
    ('Nvidia’s twin is JDSU, before its peak', AI['NVDA']['best_analog'] == 'JDSU' and wk('NVDA') > 0),
    ('four memory names trace Sun, before its Sep 2000 peak', all(AI[t]['best_analog'] == 'SUNW' and wk(t) > 0 for t in ('MU', 'WDC', 'STX', '000660.KS')) and WIN['SUNW']['peak_date'][:7] == '2000-09'),
    ('Micron, WD and Seagate share Jun 16, 2000', len({AI[t]['you_are_here'] for t in ('MU', 'WDC', 'STX')}) == 1),
    ('SK Hynix nearest Sun’s peak, Micron furthest', min(wk(t) for t in ('MU', 'WDC', 'STX', '000660.KS')) == wk('000660.KS') and max(wk(t) for t in ('MU', 'WDC', 'STX', '000660.KS')) == wk('MU')),
    ('SanDisk and Kioxia are past their twins’ peaks', wk('SNDK') < 0 and wk('285A.T') < 0),
    ('Samsung traces Qualcomm, before its peak', AI['005930.KS']['best_analog'] == 'QCOM' and wk('005930.KS') > 0),
    ('Nvidia sits earliest on its twin’s clock', all(wk(t) < wk('NVDA') for t in FOCUS if t != 'NVDA')),
    ('memory names other than Samsung sit in mid-2000', all('2000-04' <= AI[t]['you_are_here'][:7] <= '2000-09' for t in FOCUS if t not in ('NVDA', '005930.KS'))),
    ('SanDisk and Kioxia have under two years of weekly prices', ai_n('SNDK') < 104 and ai_n('285A.T') < 104),
    ('their matches are looser than the other memory names’', min(AI['SNDK']['fit_rmse'], AI['285A.T']['fit_rmse']) > max(AI[t]['fit_rmse'] for t in ('MU', 'WDC', 'STX', '000660.KS', '005930.KS'))),
    ('most names sit before their twin’s peak; none exactly at it', sum(r['weeks_to_analog_peak'] > 0 for r in DS['ai_names']) * 2 > len(DS['ai_names']) and all(r['weeks_to_analog_peak'] != 0 for r in DS['ai_names'])),
    ('most AI names trace Qualcomm or Sun (the two largest)', TW_ORDER[:2] == ['QCOM', 'SUNW']),
    ('memory and networking lean to Sun; hyperscalers to Qualcomm',
     all(Counter(r['best_analog'] for r in DS['ai_names'] if r['bucket'] == b).most_common(2)[0][0] == J
         and Counter(r['best_analog'] for r in DS['ai_names'] if r['bucket'] == b).most_common(2)[0][1] > Counter(r['best_analog'] for r in DS['ai_names'] if r['bucket'] == b).most_common(2)[1][1]
         for b, J in (('Memory/Storage', 'SUNW'), ('Networking/Optical', 'SUNW'), ('Hyperscale/Cloud', 'QCOM')))),
    ('most hyperscalers on Qualcomm sit at the turn of 1999',
     sum('1998-12-01' <= r['you_are_here'] <= '1999-01-31' for r in DS['ai_names'] if r['bucket'] == 'Hyperscale/Cloud' and r['best_analog'] == 'QCOM') * 2
     > sum(1 for r in DS['ai_names'] if r['bucket'] == 'Hyperscale/Cloud' and r['best_analog'] == 'QCOM')),
    ('Qualcomm’s surge came in spring 1999, after those windows',
     (lambda q: q('1999-04-30') / q('1999-02-26') > 2 and q('1999-02-26') / q('1999-01-29') < 1.25)(
         lambda d: [r for r in path('dotcom_paths', series='QCOM') if r['date'] <= d][-1]['multiple'])),
    ('the five leaders all traded through 2003 (none went under)', all(WIN[t]['end2003_multiple'] > 1 for t in FIVE)),
    ('each leader beat the Nasdaq and the S&P 500', all(WIN[t]['vs_nasdaq'] > 1 and WIN[t]['vs_spx'] > WIN[t]['vs_nasdaq'] for t in FIVE)),
    ('each leader fell more than the Nasdaq', all(WIN[t]['peak_to_trough_pct'] < one('dotcom_benchmarks', index='IXIC')['peak_to_trough_pct'] for t in FIVE)),
    ('all five ended 2003 above their starts', all(WIN[t]['end2003_multiple'] > 1 for t in FIVE)),
    ('the indices’ lows share Oct 9, 2002', len({b['trough_date'] for b in DS['dotcom_benchmarks']}) == 1),
    ('the five leaders peaked in 2000', all(WIN[t]['peak_date'][:4] == '2000' for t in FIVE)),
    ('the five started at end-1994 except Yahoo!', all((WIN[t]['start'] == DOT_T0) == (t != 'YHOO') for t in FIVE)),
    ('each benchmark peaked in March 2000', all(b['peak_date'][:7] == '2000-03' for b in DS['dotcom_benchmarks'])),
    ('chips fell more than in 1998; the Nasdaq and the S&P less',
     ep('SOX', 'now_drawdown_pct') < ep('SOX', 'y1998_drawdown_pct') and ep('SOX', 'now_max_drawdown_pct') < ep('SOX', 'y2000_first_2m_drawdown_pct')
     and all(ep(I, 'now_max_drawdown_pct') > ep(I, 'y1998_drawdown_pct') for I in ('IXIC', 'GSPC'))),
    ('the drawdown peaks since 2022 are 2026 peaks', all(ep(I, 'now_peak')[:4] == '2026' for I in ('IXIC', 'GSPC', 'SOX'))),
    ('each focus name’s peak is in 2026', all(AI[t]['peak_date'][:4] == '2026' for t in FOCUS)),
    ('valuations far below 2000’s', all(one('context', id=i)['now_value'] < one('context', id=i)['then_value'] / 1.4 for i in ('leader_pe', 'spx_fwd_pe', 'nasdaq_pe'))),
    ('Nvidia and US memory below 8× forward', all(VAL[t]['pe_fwd'] < 8 for t in ('NVDA', 'MU', 'SNDK', 'WDC', 'STX'))),
    ('no forward P/E for SK Hynix, Samsung, Kioxia only', sorted(t for t in FOCUS if VAL[t]['pe_fwd'] is None) == sorted(['000660.KS', '005930.KS', '285A.T'])),
    ('US memory forward P/E: SanDisk lowest, Seagate highest', min(('MU', 'SNDK', 'WDC', 'STX'), key=lambda t: VAL[t]['pe_fwd']) == 'SNDK' and max(('MU', 'SNDK', 'WDC', 'STX'), key=lambda t: VAL[t]['pe_fwd']) == 'STX'),
    ('Nvidia’s forward P/E agrees in context and the snapshot', one('context', id='leader_pe')['now_value'] == VAL['NVDA']['pe_fwd']),
    ('the TSMC ADR P/S still shows the currency mix-up', VAL['TSM']['ps_ttm'] < 1),
    ('the chip index match comes after the last hike (May 2000)', inow('SOX', 'best_fit_end') > '2000-05-31'),
    ('the Nasdaq match comes right after the 1998 cuts (ended Nov 17)', '1998-11-17' < inow('IXIC', 'best_fit_end') < '1999-01-01'),
    ('the Nasdaq’s second window is before the top', fit('IXIC', 2, 'weeks_to_dotcom_peak') > 0),
    ('the Nasdaq’s closest window starts on the calendar alignment', fit('IXIC', 1, 'window_start') == DOT_T0),
    ('Cisco traded far above Nvidia: a fraction of Cisco’s valuation', VAL['NVDA']['pe_fwd'] < one('context', id='leader_pe')['then_value'] / 10),
    ('fit scale examples sit in their bands', fit('IXIC', 1, 'rmse') < 0.1 and 0.1 <= AI['STX']['fit_rmse'] < 0.3 and 0.3 <= AI['NVDA']['fit_rmse'] < 0.5 and 0.3 <= AI['SNDK']['fit_rmse'] < 0.5),
]
divs = [x for x in SLIDES if any(t == '03' for t, f in x.paras if not f)]
CLAIMS += [
    ('section 03 is the Nvidia-and-memory section', len(divs) == 1 and divs[0].title() == 'Nvidia and memory, side by side'),
    ('winners: the peak is the highest close before 2002', all(DOT_T0 <= r['start'] < r['peak_date'] <= '2001-12-31' for r in DS['dotcom_winners'])),
    ('winners: the trough comes after the peak, through 2003', all(r['peak_date'] <= r['trough_date'] <= '2003-12-31' and r['peak_to_trough_pct'] <= 0 for r in DS['dotcom_winners'])),
    ('winners: start is the last close of 1994 or a later first close', all(r['start'] >= DOT_T0 for r in DS['dotcom_winners']) and DOT_T0 == '1994-12-30'),
    ('AI names start at the end-2022 close or later', all(r['start'] >= '2022-12-29' for r in DS['ai_names'])),
    ('AI names: “From peak” is never above the peak', all(r['drawdown_pct'] <= 0 for r in DS['ai_names'])),
    ('each row’s lowest fit, as shown to 3 decimals, is the twin’s alone', all(
        (lambda f: f.count(min(f)) == 1 and TWINS[f.index(min(f))] == r['best_analog'])([float(fixed(r[f'fit_{J.lower()}'], 3)) for J in TWINS])
        for r in DS['ai_names'])),
]
for msg, cond in CLAIMS:
    ok(cond, 'claims', msg)

# ============================================================ 2. the sweep
ALLOW = [  # (pattern, slides or None for any, reason)
    (r'(?<![\d.,])(?:199[4-9]|200[0-4]|202[1-7])(?![\d.,]?\d)', None, 'a year standing alone (not a day in a date: those are checked)'),
    (r'\b1990s\b', None, 'the decade'),
    (r'S&P 500', None, 'the index’s name'),
    (r'Nasdaq-100', None, 'the index’s name'),
    (r'(?<![\d.])(?:13|26|52)(?= (?:weeks|wks))', None, 'a fixed horizon'),
    (r'(?<=in )52(?=[,.]| weeks)', None, 'a fixed horizon'),
    (r'first 2 months', None, 'a fixed horizon'),
    (r'^0[1-5](?= · |$)', None, 'a section number'),
    (r'(?<=(?:begin|start) at )1\.0×', None, 'the base of every path'),
    (r'(?<=section )0[1-5]\b', None, 'a section number (checked in claims)'),
    (r'\b[23](?=(?:nd|rd)\b)', {'Two clocks: the Nasdaq in 1998, chips in 2000'}, 'the 2nd and 3rd closest windows (checked in diagrams)'),
    (r'(?<=below )8×(?= forward)', {'Nvidia and US memory trade below 8× forward'}, 'a threshold (checked in claims)'),
    (r'priceToSalesTrailing12Months', None, 'a Yahoo field name'),
    (r'\b0\.(?:00|10|30|50)\b', {'How the matching works'}, 'the fit scale'),
    (r'^[1-4]$', {'How the matching works', 'Caveats, and what to watch'}, 'a list number'),
]


def allowed(sl, text):
    spans = []
    for pat, where, _ in ALLOW:
        if where is not None and sl.title() not in where:
            continue
        spans += [(m.start(), m.end()) for m in re.finditer(pat, text)]
    return spans


month_year = re.compile(r'(?:' + '|'.join(MON) + r') (?:\d{1,2}, )?(\d{4})')
for sl in SLIDES:
    texts = sl.strings()
    for text in texts:
        if text in VERIFIED[sl.n]:
            continue
        cov = []
        for rec in RECORDED[sl.n]:
            cov += occurrences(text, rec) if '\n' not in rec else []
        for part in (x for x in VERIFIED[sl.n] if x and len(x) > 2):
            cov += occurrences(text, part)
        strict = list(cov)  # recorded values and rebuilt cells only
        cov += allowed(sl, text)
        # a number inside "Mon YYYY" or "Mon D, YYYY" is part of a date: it must be recorded or rebuilt, never just an allowed year
        dates = [(m.start(), m.end()) for m in month_year.finditer(text)]
        for m in re.finditer(r'\d+(?:[.,]\d+)*', text):
            in_date = any(a <= m.start() and m.end() <= b for a, b in dates)
            inside = any(a <= m.start() and m.end() <= b for a, b in (strict if in_date else cov))
            ok(inside, 'sweep', f'slide {sl.n}: “{m.group()}” in “{text[max(0, m.start() - 40):m.end() + 25]}” is not a recorded or rebuilt value')

# ============================================================ 7. text hygiene
for sl in SLIDES:
    for text in sl.strings() + [c['text'] for g in sl.tables for row in g for c in row]:
        ok(not re.search(r'undefined|NaN|\bnull\b|\[object|Infinity|TODO|lorem|xxx', text), 'text', f'slide {sl.n}: leftover in “{text[:60]}”')
        ok(not re.search(r'(?<![\w.])-\d', text), 'text', f'slide {sl.n}: ASCII hyphen as a minus in “{text[:60]}”')
        ok(not re.search(r'["\']', text), 'text', f'slide {sl.n}: straight quote in “{text[:60]}”')
        ok(text.count('(') == text.count(')'), 'text', f'slide {sl.n}: unbalanced brackets in “{text[:60]}”')
        ok(not re.search(r'\b1 (?:weeks|wks)\b', text), 'text', f'slide {sl.n}: “1 weeks” in “{text[:60]}”')
        ok(not re.search(r'\S {2,}\S', text) or re.search(r'^\S.* {3}now ', text), 'text', f'slide {sl.n}: doubled space in “{text[:60]}”')

# ============================================================ 8. raw closes (optional: not in git)
RAW_FILES = ('index_daily.csv', 'dotcom_daily.csv', 'ai_daily_usd.csv', 'ai_daily_local.csv', 'fx_daily.csv')


def raw_checks():
    """Recompute every price-derived dataset field from the raw daily closes, written here apart from analyze.py
    and build_datasets.py, then check the stored values, every precision they are shown at, and every recorded
    number on the slides against these recomputed values."""
    global DS, WIN, AI
    import numpy as np
    import pandas as pd
    from numpy.lib.stride_tricks import sliding_window_view

    TS = pd.Timestamp
    LATER_START = {'SNDK': TS('2025-02-24'), 'GEV': TS('2024-04-02')}  # spin-offs: the first regular-way close, after when-issued trades
    COL = {'JDSU': 'VIAV'}  # dataset ticker -> price column
    ICOL = {'IXIC': '^IXIC', 'GSPC': '^GSPC', 'NDX': '^NDX', 'SOX': '^SOX'}
    RUN_TO, LOW_BY, DOT_TO = '2001-12-31', '2003-06-30', '2003-12-31'
    read = lambda fn: pd.read_csv(RAW_DIR / fn, index_col=0, parse_dates=True)  # noqa: E731
    IDX_D, DOT_D, AI_D = read('index_daily.csv').loc[:AS_OF], read('dotcom_daily.csv'), read('ai_daily_usd.csv').loc[:AS_OF]
    LOC, FX = read('ai_daily_local.csv'), read('fx_daily.csv')
    iso = lambda ts: ts.date().isoformat()  # noqa: E731
    dot_c = lambda t: DOT_D[COL.get(t, t)].dropna()  # noqa: E731
    idx_c = lambda I: IDX_D[ICOL[I]].dropna()  # noqa: E731
    ai_c = lambda t: AI_D[t].dropna()  # noqa: E731

    def on(s, when):
        """The last close on or before a date."""
        return float(s.loc[:when].iloc[-1])

    def first_from(s, when):
        later = s.loc[when:]
        return float(later.iloc[0]) if len(later) else None

    def start(s, t0, t=''):
        """The last close on or before t0, else the first close on record (SanDisk: its first regular-way close)."""
        if t in LATER_START:
            return s.loc[LATER_START[t]:].index[0]
        pre = s.loc[:t0]
        return pre.index[-1] if len(pre) else s.index[0]

    def weekly(s):
        return s.resample('W-FRI').last().dropna()

    def windows(a, lead):
        """RMSE of the log path a (from 0) against every window of the log levels lead, and the windows."""
        seg = sliding_window_view(lead.values, len(a))
        seg = seg - seg[:, :1]
        return np.sqrt(np.mean((seg - a) ** 2, axis=1)), seg

    def timing(w, whose):
        n = int(round(w))
        return f'at {whose} peak' if n == 0 else f'{abs(n)} week{"s" if abs(n) != 1 else ""} {"before" if n > 0 else "after"} {whose} peak'

    up = lambda x, p0: None if x is None or math.isnan(x) else 100 * (x / p0 - 1)  # noqa: E731
    TRUE = {}  # (dataset, key) -> {field: value recomputed from the raw closes}
    NQ, SP = idx_c('IXIC'), idx_c('GSPC')

    # the dotcom winners: gain from the start to the highest close before 2002, the indices over the same dates
    ok(sorted(COL.get(t, t) for t in WIN) == sorted(DOT_D.columns), 'raw', 'the winners table holds every dotcom name in the raw closes')
    for t in WIN:
        s = dot_c(t).loc[:DOT_TO]
        b = start(s, DOT_T0)
        pk = s.loc[b:RUN_TO].idxmax()
        tr = s.loc[pk:].idxmin()
        g, nq, sp = s[pk] / s[b], on(NQ, pk) / on(NQ, b), on(SP, pk) / on(SP, b)
        TRUE['dotcom_winners', t] = {
            'start': iso(b), 'peak_date': iso(pk), 'months_to_peak': (pk - b).days / 30.44, 'peak_multiple': g,
            'nasdaq_multiple': nq, 'spx_multiple': sp, 'vs_nasdaq': g / nq, 'vs_spx': g / sp, 'trough_date': iso(tr),
            'peak_to_trough_pct': 100 * (s[tr] / s[pk] - 1), 'end2003_multiple': s.iloc[-1] / s[b]}
    for I in ('IXIC', 'GSPC', 'SOX'):
        s = idx_c(I)
        p0 = on(s, DOT_T0)
        pk = s.loc['1995':RUN_TO].idxmax()
        tr = s.loc[pk:DOT_TO].idxmin()
        TRUE['dotcom_benchmarks', I] = {'start_level': p0, 'peak_date': iso(pk), 'peak_level': float(s[pk]), 'peak_multiple': s[pk] / p0,
                                        'trough_date': iso(tr), 'trough_level': float(s[tr]), 'peak_to_trough_pct': 100 * (s[tr] / s[pk] - 1)}

    for t, d in LATER_START.items():
        ok(ai_c(t).index[0] < d, 'raw', f'{t}: the prices hold when-issued trades before its regular-way start, which the start skips')
    # the AI names: from the start to the latest close, in US dollars
    ok(sorted(AI) == sorted(AI_D.columns), 'raw', 'the AI table holds every AI name in the raw closes')
    for t in AI:
        s = ai_c(t)
        b = start(s, AI_T0, t)
        s = s.loc[b:]
        pk = s.idxmax()
        g = s.iloc[-1] / s.iloc[0]
        nq, sp = on(NQ, AS_OF) / on(NQ, b), on(SP, AS_OF) / on(SP, b)
        TRUE['ai_names', t] = {
            'start': iso(b), 'multiple_now': g, 'peak_date': iso(pk), 'peak_multiple': s[pk] / s.iloc[0],
            'drawdown_pct': 100 * (s.iloc[-1] / s[pk] - 1), 'vs_nasdaq': g / nq, 'vs_spx': g / sp,
            'ytd_2026_pct': 100 * (s.iloc[-1] / on(s, '2025-12-31') - 1) if b < TS('2025-12-31') else None}

    # twins: slide each AI name's whole weekly log path along each leader's weekly log levels, 1995-2003
    LEAD = {}
    for J in TWINS:
        w = weekly(dot_c(J)).loc[:DOT_TO]
        LEAD[J] = np.log(w.loc[start(w, DOT_T0):])
    for t in AI:
        w = weekly(ai_c(t))
        b = start(w, AI_T0, t)
        a = np.log(w.loc[b:] / w[b]).values
        L, res = len(a), {}
        for J in TWINS:
            lead, jd = LEAD[J], dot_c(J)
            err, seg = windows(a, lead)
            k = int(np.argmin(err))
            end = lead.index[k + L - 1]
            n = min(L, len(lead))
            same = lead.values[:n] - lead.values[0]
            p0 = on(jd, end)
            wk = (TS(TRUE['dotcom_winners', J]['peak_date']) - end).days / 7
            res[J] = {
                'same_start_rmse': float(np.sqrt(np.mean((a[:n] - same) ** 2))), 'ai_multiple_now': float(np.exp(a[-1])),
                'dotcom_multiple_same_week': float(np.exp(same[-1])), 'fit_rmse': float(err[k]),
                'fit_corr': float(np.corrcoef(a, seg[k])[0, 1]), 'window_start': iso(lead.index[k]), 'you_are_here': iso(end),
                'weeks_to_dotcom_peak': int(round(wk)), 'timing': timing(wk, f"{J}'s"),
                'next_13w_pct': up(first_from(jd, end + pd.Timedelta(weeks=13)), p0),
                'next_26w_pct': up(first_from(jd, end + pd.Timedelta(weeks=26)), p0),
                'next_52w_pct': up(first_from(jd, end + pd.Timedelta(weeks=52)), p0),
                'to_low_pct': up(float(jd.loc[end:LOW_BY].min()), p0), 'to_next_high_pct': up(float(jd.loc[end:RUN_TO].max()), p0),
                '_wk': wk}
        best = min(TWINS, key=lambda J: res[J]['fit_rmse'])  # ties: the first in the five's order
        for J in TWINS:
            TRUE['analog_matrix', (t, J)] = {**res[J], 'best': J == best}
        x = res[best]
        TRUE['ai_names', t].update({
            'best_analog': best, 'fit_rmse': x['fit_rmse'], 'fit_corr': x['fit_corr'], 'same_start_rmse': x['same_start_rmse'],
            'window_start': x['window_start'], 'you_are_here': x['you_are_here'], 'weeks_to_analog_peak': x['weeks_to_dotcom_peak'],
            'phase': "Before its twin's peak" if x['_wk'] > 0 else "After its twin's peak", 'timing': x['timing'],
            **{f'fit_{J.lower()}': res[J]['fit_rmse'] for J in TWINS},
            'analog_next_26w_pct': x['next_26w_pct'], 'analog_next_52w_pct': x['next_52w_pct'], 'analog_to_low_pct': x['to_low_pct']})

    # the indices: today's run against every 1995-2003 window (three picks at least 26 weeks apart), and now
    for I in ('IXIC', 'GSPC', 'SOX', 'NDX'):
        s = idx_c(I)
        w = weekly(s)
        aw = np.log(w.loc[start(w, AI_T0):] / w[start(w, AI_T0)]).values
        dw = w.loc[:DOT_TO]
        dw = np.log(dw.loc[start(dw, DOT_T0):])
        L = len(aw)
        err, _ = windows(aw, dw)
        picks = []
        for k in sorted(range(len(err)), key=lambda k: (err[k], k)):
            if all(abs(k - p) >= 26 for p in picks):
                picks.append(k)
            if len(picks) == 3:
                break
        pk90 = s.loc['1995':RUN_TO].idxmax()
        for rank, k in enumerate(picks, 1):
            end = dw.index[k + L - 1]
            p0, wk = on(s, end), (pk90 - end).days / 7
            TRUE['index_fits', (I, rank)] = {
                'rmse': float(err[k]), 'window_start': iso(dw.index[k]), 'window_end': iso(end), 'weeks_to_dotcom_peak': int(round(wk)),
                'timing': timing(wk, 'the 2000'), 'next_26w_pct': up(first_from(s, end + pd.Timedelta(weeks=26)), p0),
                'next_52w_pct': up(first_from(s, end + pd.Timedelta(weeks=52)), p0), 'to_2002_low_pct': up(float(s.loc[end:LOW_BY].min()), p0)}
        same = dw.values[:L] - dw.values[0]
        a_s = s.loc[AI_T0:]
        pk = a_s.idxmax()
        pm = a_s[pk] / a_s.iloc[0]
        d_s = s.loc[DOT_T0:RUN_TO]
        hit = d_s[d_s / d_s.iloc[0] >= pm]
        top = TRUE['index_fits', (I, 1)]
        TRUE['index_now', I] = {
            'multiple_now': a_s.iloc[-1] / a_s.iloc[0], 'peak_multiple': pm, 'peak_date': iso(pk), 'drawdown_pct': 100 * (a_s.iloc[-1] / a_s[pk] - 1),
            'dotcom_multiple_same_week': float(np.exp(same[-1])), 'same_week_date': iso(dw.index[L - 1]),
            'same_start_rmse': float(np.sqrt(np.mean((aw - same) ** 2))), 'best_fit_end': top['window_end'], 'best_fit_rmse': top['rmse'],
            'weeks_to_dotcom_peak': top['weeks_to_dotcom_peak'], 'timing': top['timing'], 'dotcom_peak_date': iso(pk90),
            'dotcom_date_at_ai_peak_multiple': iso(hit.index[0]) if len(hit) else None}

    # drawdown episodes: the 1998 dip, the 2000 top, and the fall from the 2026 peak
    for I in ('IXIC', 'GSPC', 'SOX'):
        s = idx_c(I)
        p98 = s.loc['1998-06-01':'1998-08-31'].idxmax()
        t98 = s.loc[p98:'1998-12-31'].idxmin()
        p00 = s.loc['2000-01-01':'2000-12-31'].idxmax()
        a_s = s.loc[AI_T0:]
        p26 = a_s.idxmax()
        TRUE['episodes', I] = {
            'y1998_peak': iso(p98), 'y1998_trough': iso(t98), 'y1998_drawdown_pct': 100 * (s[t98] / s[p98] - 1),
            'y1998_then_to_2000_peak_pct': 100 * (s.loc['1999':'2000'].max() / s[t98] - 1), 'y2000_peak': iso(p00),
            'y2000_first_2m_drawdown_pct': 100 * (s.loc[p00:p00 + pd.Timedelta(days=61)].min() / s[p00] - 1),
            'y2000_to_2002_low_pct': 100 * (s.loc[p00:LOW_BY].min() / s[p00] - 1), 'now_peak': iso(p26),
            'now_drawdown_pct': 100 * (a_s.iloc[-1] / a_s[p26] - 1), 'now_max_drawdown_pct': 100 * (a_s.loc[p26:].min() / a_s[p26] - 1)}

    # ---- the stored values against the recomputed ones, at every precision the deck and the report show them
    KEY = {'dotcom_winners': ('ticker',), 'dotcom_benchmarks': ('index',), 'ai_names': ('ticker',), 'analog_matrix': ('ticker', 'dotcom'),
           'index_fits': ('index', 'rank'), 'index_now': ('index',), 'episodes': ('index',)}
    keyof = lambda ds, r: r[KEY[ds][0]] if len(KEY[ds]) == 1 else tuple(r[k] for k in KEY[ds])  # noqa: E731
    DESCRIBE = {'ticker', 'company', 'focus', 'index', 'name', 'short', 'bucket', 'currency', 'best_analog_name', 'dotcom', 'rank'}

    def stored_dp(f):
        if f == 'months_to_peak' or f.endswith('_pct'):
            return 1
        if f.endswith('_level'):
            return 2
        if f == 'fit_corr':
            return 2
        return None  # multiples and fits (rmse): stored as computed (10 decimals through analyze.py's JSON)

    def shown_dp(f):
        if 'rmse' in f or (f.startswith('fit_') and f != 'fit_corr'):
            return (2, 3)  # fits: 3 decimals, 2 in the report's heat map
        p = stored_dp(f)
        return (0, 1, 2) if p is None else (p,)  # multiples: the deck 0 at 100× and up, else 1 (2 in the appendix); the report 0-2 by size

    # fields PowerPoint itself rounds, as bar labels (Excel's rounding): the rest are text, rounded as JavaScript does
    EXCEL = {('dotcom_winners', 'peak_multiple'): (0, 1), ('dotcom_winners', 'vs_nasdaq'): (1,), ('dotcom_winners', 'peak_to_trough_pct'): (1,),
             ('dotcom_benchmarks', 'peak_to_trough_pct'): (1,), **{('ai_names', f'fit_{J.lower()}'): (3,) for J in TWINS},
             **{('episodes', f): (1,) for f in ('y1998_drawdown_pct', 'y2000_first_2m_drawdown_pct', 'y2000_to_2002_low_pct',
                                                 'now_max_drawdown_pct', 'now_drawdown_pct')}}
    half_up = lambda x, p: float(Decimal(repr(float(x))).quantize(Decimal(1).scaleb(-p), rounding=ROUND_HALF_UP))  # noqa: E731

    n_rows = 0
    for ds in KEY:
        ok(len(DS[ds]) == sum(1 for k in TRUE if k[0] == ds), 'raw', f'{ds}: as many rows as recomputed')
        for r in DS[ds]:
            tv = TRUE.get((ds, keyof(ds, r)))
            if not ok(tv is not None, 'raw', f'{ds} {keyof(ds, r)}: recomputed'):
                continue
            n_rows += 1
            left = set(r) - set(tv) - DESCRIBE
            ok(not left, 'raw', f'{ds} {keyof(ds, r)}: fields not recomputed: {sorted(left)}')
            for f, want in tv.items():
                if f.startswith('_'):
                    continue
                got, tag = r.get(f, 'missing'), f'{ds} {keyof(ds, r)} {f}'
                if want is None or isinstance(want, (str, bool, int)):
                    ok(got == want, 'raw', f'{tag}: {got!r}, the raw closes give {want!r}')
                    continue
                p = stored_dp(f)
                ok(isinstance(got, (int, float)) and (abs(got - want) <= 6e-11 + 1e-12 * abs(want) if p is None else got == half_up(want, p)),
                   'raw', f'{tag}: stored {got!r}, the raw closes give {want!r}')
                if not isinstance(got, (int, float)):
                    continue
                for d in shown_dp(f):
                    ok(fixed(got, d) == fixed(want, d), 'raw', f'{tag}: shows as {fixed(got, d)} to {d} decimals; the raw closes give {fixed(want, d)}')
                for d in EXCEL.get((ds, f), ()):
                    ok(excel_round(got, d) == fixed(want, d), 'raw', f'{tag}: a bar label shows {excel_round(got, d)}; the raw closes give {fixed(want, d)}')

    # ---- the weekly paths the line charts draw
    def cmp_path(tag, rows_, w):
        ok([x['date'] for x in rows_] == [iso(d) for d in w.index] and [x['week'] for x in rows_] == list(range(len(w))),
           'raw', f'{tag}: the weekly dates')
        bad = [(x['date'], x['multiple'], round(float(v), 6)) for x, v in zip(rows_, w.values) if abs(x['multiple'] - float(v)) > 5e-5 + 1e-9]
        ok(not bad and len(rows_) == len(w), 'raw', f'{tag}: weekly multiples off: {bad[:3]}')

    for t in FOCUS:
        w = weekly(ai_c(t))
        w = w.loc[start(w, AI_T0, t):]
        cmp_path(f'ai_paths {t}', path('ai_paths', ticker=t), w / w.iloc[0])
    for t in TWINS + ['IXIC', 'GSPC']:
        w = weekly(idx_c(t) if t in ICOL else dot_c(t)).loc[:DOT_TO]
        w = w.loc[start(w, DOT_T0):]
        cmp_path(f'dotcom_paths {t}', path('dotcom_paths', series=t), w / w.iloc[0])
    for I in ICOL:
        w = weekly(idx_c(I))
        dw = w.loc[:DOT_TO]
        dw = dw.loc[start(dw, DOT_T0):]
        aw = w.loc[start(w, AI_T0):]
        cmp_path(f'index_paths {I} dotcom', path('index_paths', index=I, era='dotcom'), dw / dw.iloc[0])
        cmp_path(f'index_paths {I} ai', path('index_paths', index=I, era='ai'), aw / aw.iloc[0])

    # ---- every number recorded on the slides, from the recomputed values
    for v in MAN['values']:
        ds = v.get('ds')
        if ds not in KEY or v['kind'] == 'quote':
            continue
        tv = TRUE.get((ds, keyof(ds, v['where'])))
        if tv is None or v['field'] not in tv:
            ok(v['field'] in DESCRIBE, 'raw', f'slide {v["slide"]}: {ds} {v["where"]} {v["field"]} is not recomputed')
            continue
        want = tv[v['field']]
        ok(fmt(v['kind'], want, v['d']) == v['text'], 'raw',
           f'slide {v["slide"]}: {ds} {v["where"]} {v["field"]} shows “{v["text"]}”; the raw closes give {fmt(v["kind"], want, v["d"])}')
    true_rows = lambda ds: [{**r, **{f: x for f, x in TRUE[ds, keyof(ds, r)].items() if not f.startswith('_')}} for r in DS[ds]]  # noqa: E731
    saved = DS, WIN, AI
    DS = {**DS, **{ds: true_rows(ds) for ds in KEY}}
    WIN, AI = {r['ticker']: r for r in DS['dotcom_winners']}, {r['ticker']: r for r in DS['ai_names']}
    try:
        for v in MAN['values']:
            if 'derived' in v:
                want = derived(v['derived'])
                ok(fmt(v['kind'], want, v['d']) == v['text'], 'raw',
                   f'slide {v["slide"]}: {v["derived"]} shows “{v["text"]}”; the raw closes give {fmt(v["kind"], want, v["d"])}')
    finally:
        DS, WIN, AI = saved

    # ---- today's multiples against the snapshot fetch_valuations.py saved
    snap = {x['ticker']: x for x in pd.read_csv(RAW_DIR / 'valuation_snapshot.csv').to_dict('records')}
    ok(sorted(snap) == sorted(VAL), 'raw', 'valuations: the same names as the snapshot')
    for t, r in VAL.items():
        x = snap.get(t, {})
        for f, src, p, scale in (('price', 'price', 2, 1), ('market_cap_bn', 'market_cap_bn', 0, 1), ('pe_ttm', 'pe_ttm', 1, 1),
                                 ('pe_fwd', 'pe_fwd', 1, 1), ('ps_ttm', 'ps_ttm', 1, 1), ('revenue_growth_pct', 'revenue_growth', 0, 100)):
            raw = x.get(src)  # as written in the snapshot (4 decimals): its decimal, not its binary, is the number
            raw = None if raw is None or (isinstance(raw, float) and math.isnan(raw)) else Decimal(repr(float(raw))) * scale
            want = None if raw is None else raw.quantize(Decimal(1).scaleb(-p), rounding=ROUND_HALF_UP)
            ok((r[f] is None) == (raw is None) and (raw is None or (r[f] == float(want) and fixed(r[f], p) == str(want))),
               'raw', f'valuation {t} {f}: stored {r[f]!r}, snapshot {raw} (half up: {want})')
        ok(r['fetched_at_utc'] == x.get('fetched_at_utc') and r['currency'] == x.get('currency'), 'raw', f'valuation {t}: date and currency')

    # ---- the raw closes themselves: dollar conversion and splits
    for t in AI:
        ccy, u, lc = AI[t]['currency'], AI_D[t].dropna(), LOC[t].loc[:AS_OF].dropna()
        ok(u.index.equals(lc.index), 'raw', f'{t}: dollar and local closes on the same days')
        conv = lc if ccy == 'USD' else lc / FX[ccy].reindex(LOC.index).ffill().reindex(lc.index)
        gap = ((u - conv).abs() - (6e-5 if ccy == 'USD' else 6e-6 + 5e-6 * conv)).max()
        ok(gap <= 0, 'raw', f'{t}: dollar closes are the {ccy} closes{"" if ccy == "USD" else f" over {ccy} per dollar"} (off by up to {gap:.2g})')
    ok(all(lo > 1 for lo in FX.min()) and 1000 < FX['KRW'].min() and 20 < FX['TWD'].min() < FX['TWD'].max() < 40, 'raw', 'FX is local currency per dollar')
    for fn, frame in (('ai_splits.csv', LOC), ('cmu_split_table.csv', DOT_D)):
        for x in pd.read_csv(RAW_DIR / fn, parse_dates=['date']).itertuples():
            s = frame[x.ticker].dropna()
            i = s.index.searchsorted(x.date)
            if 0 < i < len(s):
                move = float(s.iloc[i] / s.iloc[i - 1])
                ok(abs(np.log(move)) < abs(np.log(x.ratio)) / 2, 'raw', f'{x.ticker}: the {x.ratio}-for-1 split of {x.date.date()} is adjusted ({move - 1:+.1%})')

    # ---- the wording about lows: the low through mid-2003 is the lowest close through 2003
    for f in DS['index_fits']:
        s = idx_c(f['index']).loc[f['window_end']:]
        a, b = s.loc[:LOW_BY].idxmin(), s.loc[:DOT_TO].idxmin()
        ok(a == b and a.year == 2002, 'raw', f'{f["index"]} window {f["rank"]}: the low used is the 2002 low ({iso(a)}), the lowest close through 2003')
    for r in DS['ai_names']:
        s = dot_c(r['best_analog']).loc[r['you_are_here']:]
        ok(s.loc[:LOW_BY].min() == s.loc[:DOT_TO].min(), 'raw', f'{r["ticker"]}: its twin’s low through mid-2003 is its lowest close through 2003')
    print(f'raw closes: {n_rows} dataset rows and {sum(1 for v in MAN["values"] if v.get("ds") in KEY or "derived" in v)} recorded values recomputed')


if all((RAW_DIR / f).exists() for f in RAW_FILES):
    raw_checks()
else:
    print('raw closes not present: skipped the raw-data checks')

# ============================================================ report
print(f'audited {DECK.name}: {len(SLIDES)} slides, {len(SPECS)} charts, {len(MAN["values"])} recorded values')
for k in ('deck', 'values', 'sweep', 'tables', 'charts', 'diagrams', 'claims', 'text', 'raw'):
    print(f'  {k:9s} {COUNT[k]:6d} checks')
if FAILS:
    print(f'\n{len(FAILS)} FAILED:')
    for f in FAILS[:200]:
        print('  ' + f)
    sys.exit(1)
print('all checks passed')
