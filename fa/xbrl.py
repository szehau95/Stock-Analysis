"""XBRL extractor for SEC companyfacts JSON -> quarterly / annual / instant tables.
Source: SEC EDGAR XBRL companyfacts API (Tier 1). All derived quarters are computed here, never by hand.
"""
import json, sys
import pandas as pd
import numpy as np

def load(path):
    d = json.load(open(path))
    return d

def facts(d, tag, unit=None, tax='us-gaap'):
    obj = d['facts'].get(tax, {}).get(tag)
    if obj is None:
        return pd.DataFrame()
    units = obj['units']
    if unit is None:
        unit = list(units.keys())[0]
    if unit not in units:
        return pd.DataFrame()
    df = pd.DataFrame(units[unit])
    df['tag'] = tag
    if 'start' in df:
        df['start'] = pd.to_datetime(df['start'])
    df['end'] = pd.to_datetime(df['end'])
    df['filed'] = pd.to_datetime(df['filed'])
    # periodic reports only: proxy (DEF 14A pay-vs-performance) and 8-K tags can carry different definitions
    df = df[df['form'].isin(['10-K', '10-Q', '10-K/A', '10-Q/A', '10-KT'])]
    return df

def _dedupe(df, keys):
    # latest filing wins (restatements/recasts), primary forms preferred
    df = df.sort_values('filed')
    return df.drop_duplicates(keys, keep='last')

def flow_series(d, tags, unit='USD', fy_end_month=5, derive=True):
    """Return dict: quarterly (3M) Series indexed by period end, annual (12M) Series.
    tags: list of alternative tags, earlier = preferred; merged on period."""
    frames = []
    for t in tags:
        f = facts(d, t, unit)
        if not f.empty and 'start' in f:
            f = f.dropna(subset=['start'])
            frames.append(f)
    if not frames:
        return pd.Series(dtype=float), pd.Series(dtype=float)
    f = pd.concat(frames)
    f['days'] = (f['end'] - f['start']).dt.days
    f['pri'] = f['tag'].map({t: i for i, t in enumerate(tags)})
    f = f.sort_values(['pri', 'filed'], ascending=[False, True])
    # keep preferred tag where overlapping: drop_duplicates keep last after sorting pri desc => lowest pri index last
    f = f.drop_duplicates(['start', 'end'], keep='last')
    q = f[(f.days > 80) & (f.days < 100)].set_index('end')['val'].sort_index()
    a = f[(f.days > 350) & (f.days < 380)].set_index('end')['val'].sort_index()
    ytd = f[(f.days >= 100) & (f.days <= 350)][['start', 'end', 'val']]
    # derive missing quarters from YTD differences (cash-flow items are YTD only) and FY - 9M
    q = q.copy()
    allv = f[['start', 'end', 'val', 'days']]
    for _, r in allv.iterrows():
        pass
    if not derive:
        # per-share / weighted-share items: only Q4 = FY - 9M EPS is derived (flagged by caller); never difference weighted shares
        return q.sort_index(), a
    # build cumulative by fiscal-year start
    cum = allv.copy()
    cum = cum[cum.days > 80]
    for start, g in cum.groupby('start'):
        g = g.sort_values('end')
        prev_end, prev_val = None, 0.0
        # quarter ends within this fiscal year chain
        for _, r in g.iterrows():
            if prev_end is None:
                # first segment must be a quarter
                if 80 < r.days < 100 and r.end not in q.index:
                    q.loc[r.end] = r.val
                prev_end, prev_val = r.end, r.val
                continue
            gap = (r.end - prev_end).days
            if 80 < gap < 100 and r.end not in q.index:
                q.loc[r.end] = r.val - prev_val
            prev_end, prev_val = r.end, r.val
    q = q.sort_index()
    return q, a

def instant_series(d, tags, unit='USD', tax='us-gaap'):
    frames = []
    for t in tags:
        f = facts(d, t, unit, tax)
        if not f.empty:
            f = f[f.get('start').isna()] if 'start' in f else f
            frames.append(f)
    if not frames:
        return pd.Series(dtype=float)
    f = pd.concat(frames)
    f['pri'] = f['tag'].map({t: i for i, t in enumerate(tags)})
    f = f.sort_values(['pri', 'filed'], ascending=[False, True]).drop_duplicates(['end'], keep='last')
    return f.set_index('end')['val'].sort_index()

def fiscal_label(ts, fy_end_month=5):
    # Oracle FY ends 31 May. FY label = year of the May that ends the FY.
    y = ts.year + (1 if ts.month > fy_end_month else 0)
    qmap = {8: 1, 11: 2, 2: 3, 5: 4}
    return f"Q{qmap.get(ts.month, '?')} FY{str(y)[2:]}"

def reconcile_q4(q, a, tol=0.01):
    """Fix mis-tagged quarterly facts: for each annual period, if the 4 quarters inside it do not sum to the
    annual value (within tol), reset Q4 = FY - (Q1+Q2+Q3). Returns (fixed_series, list_of_fixes)."""
    q = q.sort_index().copy(); fixes = []
    for end, fy in a.items():
        inside = q[(q.index > end - pd.Timedelta(days=340)) & (q.index <= end)]
        if len(inside) != 4 or end not in inside.index:
            continue
        s = inside.sum()
        if fy != 0 and abs(s / fy - 1) > tol:
            new = fy - inside.drop(end).sum()
            fixes.append((end.date().isoformat(), float(q.loc[end]), float(new)))
            q.loc[end] = new
    return q, fixes
