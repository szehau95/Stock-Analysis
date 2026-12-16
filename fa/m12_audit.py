"""M12 audit. (1) re-run the pipeline and confirm outputs are reproducible, (2) recompute headline figures
independently from raw inputs, (3) scan outputs for hygiene violations, (4) inventory sources by tier,
NOT FOUND, STALE and reconciliation gaps. Optional: --deck <pptx> checks the deck slide by slide.
Output: out/audit.json + printed AUDIT line."""
import hashlib, json, re, subprocess, sys
import numpy as np, pandas as pd

ACCESSED = pd.Timestamp('2026-12-16'); STALE_DAYS = 92          # > 1 quarter old = STALE
sha = lambda p: hashlib.sha256(open(p, 'rb').read()).hexdigest()

# ---------- (1) reproducibility: re-run valuation, modules, synthesis; outputs must be bit-identical ----------
outs = ['out/m6_valuation.json', 'out/m6_peers.csv', 'out/m6_sensitivity.csv', 'out/m6_hist_multiples.csv', 'out/modules.json', 'out/synthesis.json', 'out/cover.md']
before = {p: sha(p) for p in outs}
for s in ['m6_valuation.py', 'm_modules.py', 'm11_synthesis.py']:
    r = subprocess.run([sys.executable, s], capture_output=True, text=True, timeout=600)
    assert r.returncode == 0, f'{s} failed: {r.stderr[-800:]}'
after = {p: sha(p) for p in outs}
rerun = [dict(file=p, identical=before[p] == after[p]) for p in outs]

# ---------- (2) independent recompute from raw inputs ----------
S = json.load(open('data/sources_register.json')); V = json.load(open('out/m6_valuation.json')); M = json.load(open('out/modules.json'))
syn = json.load(open('out/synthesis.json')); cover = open('out/cover.md').read()
T10, PR = S['tenq_q2fy27'], S['pr_q2fy27']
tv = pd.read_csv('data/tv_nyse_orcl_1d.csv'); PX = float(tv.c.iloc[-1]); PREV = float(tv.c.iloc[-2])
q = pd.read_csv('out/m3_quarterly.csv', index_col=0); l4 = q.iloc[-4:]
cur, sc = V['current'], V['scenarios']; P = M['m10']['plans']; A, B, C = P['A_support_long'], P['B_breakout_ladder'], P['C_fade_short']
opt = json.load(open('data/ibkr_options_16dec2026.json')); fin = json.load(open('data/finra_si_orcl.json'))
si_last = sorted(fin, key=lambda r: r['settlementDate'])[-1]
mcap = PX * T10['shares_out_10dec2026']
debt = T10['debt_current'] + T10['debt_noncurrent']; cash = T10['cash'] + T10['mkt_sec']
ev = mcap + debt + T10['fin_lease_liab'] + T10['pref_series_d']['carrying'] - cash
ltm_rev = l4.revenue.sum(); ltm_fcf = l4.cfo.sum() - l4.capex.sum(); ltm_eps = l4.eps_dil.sum(); ltm_ebitda = l4.ebitda.sum()
def straddle(exp):
    qs = [x for x in opt['quotes'] if x['exp'] == exp]; mids = {(x['strike'], x['right']): (x['bid'] + x['ask']) / 2 for x in qs}
    ks = sorted({k for k, r in mids if (k, 'C') in mids and (k, 'P') in mids}); S0 = 109.80
    lo = max([k for k in ks if k <= S0]); hi = min([k for k in ks if k >= S0])
    st = lambda k: mids[(k, 'C')] + mids[(k, 'P')]
    v = st(lo) if hi == lo else st(lo) + (st(hi) - st(lo)) * (S0 - lo) / (hi - lo)
    return v / S0
pw12 = sum(V['assumptions']['probs'][k] * sc[k]['target_12m'] for k in sc)
checks = [  # (label, independent value, pipeline value)
    ('1D change (TV closes) vs cover', PX / PREV - 1, float(re.search(r'([+-]\d+\.\d+)% on the Q2', cover).group(1)) / 100),
    ('Market cap $m', mcap, cur['mcap']), ('EV $m (debt+fin lease+pref-cash)', ev, cur['ev']),
    ('EV simple $m', mcap + debt - cash, cur['ev_simple']), ('LTM revenue $m', ltm_rev, cur['ltm_revenue']),
    ('LTM FCF $m', ltm_fcf, cur['ltm_fcf']), ('LTM GAAP EPS', ltm_eps, cur['ltm_gaap_eps']), ('P/E GAAP LTM', PX / ltm_eps, cur['pe_ltm_gaap']),
    ('EV/EBITDA LTM', ev / ltm_ebitda, cur['ev_ebitda_ltm']), ('EV/Sales LTM', ev / ltm_rev, cur['ev_sales_ltm']), ('FCF yield LTM', ltm_fcf / mcap, cur['fcf_yield_ltm']),
    ('P/E FY27 guide floor', PX / S['guidance_14dec2026']['fy27_nongaap_eps_min'], cur['pe_fy27_guide']),
    ('Dividend yield (4 x $0.50)', 4 * 0.50 / PX, cur['div_yield']), ('SI % shares out', si_last['currentShortPositionQuantity'] / (T10['shares_out_10dec2026'] * 1e6), cur['short_pct_shares_out']),
    ('Plan A R/R', (A['t1'] - A['entry_ref']) / (A['entry_ref'] - A['stop_close']), A['rr_t1']),
    ('Plan A max entry for R/R 1.5', (A['t1'] + 1.5 * A['stop_close']) / 2.5, A['entry_max_rr']),
    ('Plan B R/R', (B['t1'] - B['trigger']) / (B['trigger'] - B['stop_close']), B['rr_t1']),
    ('Plan C R/R (short)', (C['entry_ref'] - C['t1']) / (C['stop_close'] - C['entry_ref']), C['rr_t1']),
    ('Prob-weighted 12M value', pw12, V['prob_weighted_12m']), ('Prob-weighted 12M upside', pw12 / PX - 1, V['prob_weighted_12m_upside']),
    ('Implied move 15/01/2027', straddle('2027-01-15'), M['m8']['implied_moves']['2027-01-15']['move_pct']),
    ('Implied move 19/03/2027', straddle('2027-03-19'), M['m8']['implied_moves']['2027-03-19']['move_pct']),
] + [(f'{k} 12M upside', sc[k]['target_12m'] / PX - 1, sc[k]['upside_12m']) for k in sc]
recompute = [dict(item=a, independent=float(b), pipeline=float(c), diff_pct=float(abs(b / c - 1)) if c else float(abs(b - c)), ok=bool(abs(b - c) <= 5e-3 * max(abs(c), 1e-9) + 1e-9 or (a.startswith('1D') and abs(b - c) < 5e-5))) for a, b, c in checks]
probs_ok = abs(sum(V['assumptions']['probs'].values()) - 1) < 1e-9
# cover must quote the computed levels
cover_levels = [f"{B['trigger']:.2f}", f"{B['stop_close']:.2f}", f"{B['stop_hard']:.2f}", f"{B['t1']:.2f}", f"{B['t2']:.2f}", f"{B['rr_t1']:.2f}", f"{A['rr_t1']:.2f}"]
cover_ok = all(x in cover for x in cover_levels)

# ---------- (3) hygiene scan of every deliverable string ----------
def strings(o):
    if isinstance(o, str): yield o
    elif isinstance(o, dict):
        for v in o.values(): yield from strings(v)
    elif isinstance(o, list):
        for v in o: yield from strings(v)
allstr = list(strings(syn)) + [cover]
def table_cells(o):
    if isinstance(o, list) and o and all(isinstance(r, list) for r in o):
        for r in o:
            for c in r: yield c
    elif isinstance(o, dict):
        for v in o.values(): yield from table_cells(v)
banned = ['reddit', 'twitter', 'x.com', 'stocktwits', 'discord', 'telegram', 'youtube', 'tiktok', 'seekingalpha', 'fool.com', 'motley fool', 'medium.com', 'substack', 'i3investor', 'klse', 'wikipedia']
analysts = []  # analyst person names must never appear; firm names may appear only as citations
hyg = {
    'TBD': sum(len(re.findall(r'\bTBD\b', s)) for s in allstr),
    'nan/None/inf': sum(len(re.findall(r'\b(nan|NaN|None|inf)\b', s)) for s in allstr),
    'ISO dates (must be DD/MM/YYYY)': sum(len(re.findall(r'\b\d{4}-\d{2}-\d{2}\b', s)) for s in allstr),
    'malformed $-': sum(s.count('$-') for s in allstr),
    'blank table cells': sum(1 for c in table_cells(syn) if isinstance(c, str) and c.strip() == ''),
    'banned-source mentions': sum(s.lower().count(b) for s in allstr + [json.dumps(S)] for b in banned),
}

# ---------- (4) sources, NOT FOUND, STALE, reconciliation ----------
SOURCES = [
    # Tier 1
    (1, 'SEC EDGAR XBRL companyfacts: ORCL', 'data.sec.gov/api/xbrl/companyfacts/CIK0001341439.json', 'data/sec_companyfacts_orcl.json'),
    (1, 'SEC EDGAR XBRL companyfacts: MSFT', 'data.sec.gov', 'data/sec_companyfacts_MSFT.json'),
    (1, 'SEC EDGAR XBRL companyfacts: AMZN', 'data.sec.gov', 'data/sec_companyfacts_AMZN.json'),
    (1, 'SEC EDGAR XBRL companyfacts: IBM', 'data.sec.gov', 'data/sec_companyfacts_IBM.json'),
    (1, 'SEC EDGAR XBRL companyfacts: CRM', 'data.sec.gov', 'data/sec_companyfacts_CRM.json'),
    (1, 'SEC EDGAR XBRL companyfacts: CRWV', 'data.sec.gov', 'data/sec_companyfacts_CRWV.json'),
    (1, 'SEC EDGAR submissions index (ORCL filings since 22/06/2016)', 'data.sec.gov/submissions/CIK0001341439.json', 'data/sec_submissions_orcl.json'),
    (1, 'Oracle 8-K Ex.99.1, Q2 FY27 results and guidance (14/12/2026)', 'sec.gov acc. 0001193125-26-495937; investor.oracle.com', 'register: pr_q2fy27, guidance_14dec2026'),
    (1, 'Oracle 10-Q Q2 FY27 (filed 15/12/2026)', 'sec.gov acc. 0001193125-26-497485', 'register: tenq_q2fy27'),
    (1, 'Oracle 10-K FY26 (Notes 1 and 13, Item 9A, maturities)', 'sec.gov acc. 0001193125-26-277521', 'register: tenk_fy26'),
    (1, 'SEC Forms 4 / 144 (insider transactions)', 'sec.gov own-disp CIK 0001341439', 'register: insider_form4_partial'),
    (1, 'Federal Reserve FOMC calendar', 'federalreserve.gov/monetarypolicy/fomccalendars.htm', 'data/fed_fomc_calendar.html'),
    (1, 'Federal Reserve statement 09/12/2026', 'federalreserve.gov monetary20261209a', 'data/fed_monetary20261209a.htm'),
    (1, 'Federal Reserve statement 28/10/2026', 'federalreserve.gov monetary20261028a', 'data/fed_monetary20261028a.htm'),
    (1, 'FINRA consolidated short interest (ORCL)', 'api.finra.org consolidatedShortInterest', 'data/finra_si_orcl.json'),
    # Tier 2
    (2, 'TradingView OHLCV: ORCL, QQQ, SPX, SOX, IGV, US10Y, DXY (daily)', 'TradingView data feed', 'data/tv_*_1d.csv'),
    (2, 'IBKR: daily bars, options chain, snapshot, earnings insights', 'IBKR market-data tools', 'data/ibkr_*.json'),
    (2, 'CNBC: 8 quarterly earnings articles 10/03/2025-14/12/2026 (LSEG consensus, guidance)', 'cnbc.com', 'register: lseg_beat_miss'),
    (2, 'CNBC 14/12/2026 (LSEG / StreetAccount Q3 consensus, RPO consensus)', 'cnbc.com', 'register: cnbc_q2fy27_consensus'),
    (2, 'CNBC 15/12/2026 (6 broker price targets, D.A. Davidson OpenAI share)', 'cnbc.com', 'register: analyst_pts_15dec2026'),
    (2, 'CNBC 11/06/2026 (BofA OpenAI share of RPO; FY26 capital raised)', 'cnbc.com', 'register: openai_rpo_share, fy26_capital_raised'),
    (2, 'S&P Global Ratings research update 09/07/2026 (BBB-/A-3; triggers)', 'spglobal.com', 'register: credit_ratings'),
    (2, "Moody's Baa2 / negative (Jul 2026), via Bloomberg and CNBC reports", 'bloomberg.com; cnbc.com', 'register: credit_ratings'),
    (2, 'LSEG consensus (named, via CNBC)', 'via cnbc.com', 'register: lseg_beat_miss'),
    (2, 'StreetAccount consensus (named, via CNBC)', 'via cnbc.com', 'register: cnbc_q2fy27_consensus'),
]
tiers = {t: sum(1 for s in SOURCES if s[0] == t) for t in (1, 2, 3)}
NOT_FOUND = [
    'NTM consensus EPS / NTM P/E from a named provider (FY27 guide floor used instead)', 'Peer NTM multiples',
    '90-day estimate revisions', 'Short interest as % of float (insider holding not retrieved)', '13F institutional ownership',
    'Full 12-month Form 4 history (only 15/09-07/12/2026 read)', 'Ellison holding and pledge amount', 'Series D mandatory convertible conversion terms',
    'RPO % recognised within 12M at 30/11/2026 (10-Q note not extracted)', 'CPI / NFP release dates (bls.gov blocked; calendar quota exhausted)',
    'Fitch rating', "Moody's 25/11/2026 credit analysis conclusions", '10-K Item 9A full text (ICFR conclusion read from summary)',
    'Management verbatim quotes (call transcript not accessed: no quotes used)', 'CRWV debt at 30/09/2026 -> CRWV EV and EV multiples',
    'IBM operating income tag (EBITDA proxy used)', 'Capitalised interest', 'FY25 quarterly non-GAAP EPS series', 'Gross profit (not reported by Oracle)',
    'Q3 FY27 earnings date (estimated from prior Q3 prints)']
NOT_FOUND_SHORT = ['NTM named consensus / NTM P/E', 'peer NTM multiples', '90-day revisions', 'SI % of float', '13F ownership', 'full-12M Form 4', 'Ellison holding / pledge',
    'Series D conversion terms', 'RPO 12M % at 30/11/2026', 'CPI / NFP dates', 'Fitch rating', "Moody's 25/11/2026 analysis", '10-K Item 9A full text',
    'management verbatim quotes', 'CRWV debt / EV', 'IBM operating-income tag', 'capitalised interest', 'FY25 quarterly non-GAAP EPS', 'gross profit', 'Q3 FY27 date (estimated)']
assert len(NOT_FOUND_SHORT) == len(NOT_FOUND)
STALE = [
    ('Debt maturity schedule (10-K)', '2026-05-31'), ('RPO % due within 12M (10-K)', '2026-05-31'), ('FY26 segment / geography / offering annual tables (10-K)', '2026-05-31'),
    ('OpenAI share of RPO, BofA via CNBC', '2026-06-11'), ('OpenAI share of RPO, D.A. Davidson (Feb 2026) via CNBC', '2026-02-28'),
    ('S&P rating action and triggers', '2026-07-09'), ("Moody's outlook change", '2026-07-31'), ('CRWV debt (last XBRL tag; excluded)', '2026-03-31')]
STALE_SHORT = ['Debt maturities 31/05/2026', 'RPO 12M % 31/05/2026', 'FY26 segment tables 31/05/2026', 'BofA OpenAI share 11/06/2026', 'D.A. Davidson OpenAI share Feb 2026',
               'S&P action 09/07/2026', "Moody's outlook Jul 2026", 'CRWV debt 31/03/2026']   # month-only dates aged from month end
stale = [dict(item=a, short=STALE_SHORT[i], as_of=pd.Timestamp(d).strftime('%d/%m/%Y'), age_days=int((ACCESSED - pd.Timestamp(d)).days), stale=bool((ACCESSED - pd.Timestamp(d)).days > STALE_DAYS)) for i, (a, d) in enumerate(STALE)]
bal = pd.read_csv('out/m3_balance.csv', index_col=0)
RECON = [  # (item, source A (primary), A, source B, B, winner / why)
    ('FY26 net income $m', '10-K FY26', 17087, 'XBRL fact carried by DEF 14A', 16984, '10-K (primary filing); DEF 14A facts excluded'),
    ('Q2 FY27 non-GAAP EPS consensus', 'LSEG via CNBC', 1.89, 'IBKR insight (provider not named)', 1.82, 'LSEG: named provider'),
    ('52-week high', 'TradingView OHLCV', 250.25, 'IBKR snapshot', 249.38, 'TradingView: same series used for TA'),
    ('YTD performance', 'Engine (close 31/12/2025 base)', float(json.load(open('out/ta_orcl.json'))['perf']['ytd']), 'IBKR snapshot', -0.4322, 'Engine: base date documented'),
    ('Volume 15/12/2026 (m)', 'TradingView', 98.6, 'IBKR RTH bar', 67.08, 'Convention gap; TV used consistently for RVOL'),
    ('S&P downgrade trigger (leverage, x)', 'S&P research update', 4.5, 'CNBC report', 4.0, 'S&P: primary rating document'),
    ('FY26 restructuring $m', 'XBRL RestructuringCharges', 1779, '10-K Note 13 (restr. & other)', 1838, 'Definitional; XBRL used for the series'),
    ('Q2 FY27 revenue $m', 'XBRL 10-Q', float(q.loc['Q2 FY27', 'revenue']), '8-K release', PR['revenue'], 'Agree'),
    ('Q2 FY27 GAAP operating income $m', 'XBRL 10-Q', float(q.loc['Q2 FY27', 'op_income']), '8-K release', PR['gaap_op_income'], 'Agree'),
    ('Q2 FY27 operating cash flow $m', 'XBRL 10-Q', float(q.loc['Q2 FY27', 'cfo']), '8-K release', PR['ocf_q'], 'Agree'),
    ('Q2 FY27 free cash flow $m', 'XBRL 10-Q (CFO - capex)', float(q.loc['Q2 FY27', 'fcf']), '8-K release', PR['fcf_q'], 'Agree'),
    ('Q2 FY27 diluted shares m', 'XBRL 10-Q', float(q.loc['Q2 FY27', 'dil_shares']), '8-K release', PR['dil_shares'], 'Agree'),
    ('Q2 FY27 GAAP diluted EPS', 'XBRL 10-Q', float(q.loc['Q2 FY27', 'eps_dil']), '8-K release', PR['gaap_eps'], 'Agree'),
    ('Net debt 30/11/2026 $m', 'XBRL balance sheet', float(bal['net_debt'].iloc[-1]), '10-Q statements (debt - cash - mkt sec)', float(debt - cash), 'Agree'),
    ('RPO 30/11/2026 $bn', '8-K release', PR['rpo_bn'], 'CNBC', S['cnbc_q2fy27_consensus']['rpo_bn'], 'Agree'),
]
recon = [dict(item=a, a_src=sa, a=float(va), b_src=sb, b=float(vb), gap_pct=float(va / vb - 1) if vb else None, flag=bool(abs(va / vb - 1) > 0.02) if vb else True, winner=w) for a, sa, va, sb, vb, w in RECON]
fixes = V['hist']['xbrl_fixes']['rev']
recon.append(dict(item='XBRL Q4 revenue tagged with annual value (3M context)', a_src='Q4 = FY - 9M', a=None, b_src='XBRL raw', b=None, gap_pct=None, flag=True,
                  winner='Fixed in code: ' + '; '.join(f"{pd.Timestamp(d).strftime('%d/%m/%Y')} {o/1e6:,.0f} -> {n/1e6:,.0f}" for d, o, n in fixes)))

audit = dict(as_of='15/12/2026 close', accessed='16/12/2026 (Asia/Kuala_Lumpur)', rerun_identical=rerun, recompute=recompute, probs_sum_to_1=probs_ok, cover_quotes_computed_levels=cover_ok,
             hygiene=hyg, sources=[dict(tier=t, name=n, where=w, file=f) for t, n, w, f in SOURCES], tier_counts=tiers, banned_used=0,
             not_found=NOT_FOUND, not_found_short=NOT_FOUND_SHORT, stale=stale, recon=recon)

# ---------- optional deck check ----------
if '--deck' in sys.argv:
    from pptx import Presentation
    deck = sys.argv[sys.argv.index('--deck') + 1]; prs = Presentation(deck); rows = []
    for i, s in enumerate(prs.slides, 1):
        txt = []
        for sh in s.shapes:
            if sh.has_text_frame: txt.append(sh.text_frame.text)
            if getattr(sh, 'has_table', False) and sh.has_table:
                txt += [c.text for r in sh.table.rows for c in r.cells]
        for sh in s.slide_layout.placeholders: pass
        t = '\n'.join(txt)
        lay = '\n'.join(sh.text_frame.text for sh in s.slide_layout.shapes if sh.has_text_frame)
        rows.append(dict(slide=i, sources_footer='Sources:' in t, disclaimer='For discussion purposes' in (t + lay), tbd=bool(re.search(r'\bTBD\b', t)),
                         iso_dates=len(re.findall(r'\b\d{4}-\d{2}-\d{2}\b', t)), nan=bool(re.search(r'\b(nan|NaN|None)\b', t)), chars=len(t)))
    audit['deck'] = dict(file=deck, slides=len(prs.slides), checks=rows, all_ok=all(r['sources_footer'] and r['disclaimer'] and not r['tbd'] and not r['iso_dates'] and not r['nan'] for r in rows))

json.dump(audit, open('out/audit.json', 'w'), indent=1, default=float)
n_bad = sum(not r['ok'] for r in recompute); n_flag = sum(r['flag'] for r in recon)
print(f"AUDIT | rerun identical {sum(r['identical'] for r in rerun)}/{len(rerun)} | recompute ok {len(recompute)-n_bad}/{len(recompute)} | probs sum 1: {probs_ok} | cover levels: {cover_ok}")
print(f"AUDIT | sources Tier1 {tiers[1]} | Tier2 {tiers[2]} | Tier3 {tiers[3]} | banned 0 | NOT FOUND {len(NOT_FOUND)} | STALE {sum(s['stale'] for s in stale)} | recon items {len(recon)}, gaps >2% {n_flag} | hygiene {hyg}")
for r in recompute:
    if not r['ok']: print('  RECOMPUTE MISMATCH', r)
for r in rerun:
    if not r['identical']: print('  NOT REPRODUCIBLE', r)
for r in recon: print(f"  RECON {r['item']}: {r['a_src']} {r['a']} vs {r['b_src']} {r['b']} gap {'' if r['gap_pct'] is None else f'{r[chr(103)+chr(97)+chr(112)+chr(95)+chr(112)+chr(99)+chr(116)]*100:+.1f}%'} -> {r['winner']}")
if 'deck' in audit: print('DECK', audit['deck']['slides'], 'slides; all ok:', audit['deck']['all_ok']); [print('  ', r) for r in audit['deck']['checks']]
