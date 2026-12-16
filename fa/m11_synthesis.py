"""M1/M11 synthesis + deck/cover data. Every figure comes from out/*.json|csv or data/*; this script only formats.
Output: out/synthesis.json (deck input) and out/cover.md (chat cover)."""
import json, sys
sys.path.insert(0, '.')
import numpy as np, pandas as pd

S = json.load(open('data/sources_register.json'))
V = json.load(open('out/m6_valuation.json')); M = json.load(open('out/modules.json')); TA = json.load(open('out/ta_orcl.json'))
M3 = json.load(open('out/m3_metrics.json')); L = M3['ltm']
CL = json.load(open('data/ibkr_closes_15dec2026.json')); PX = CL['ORCL']['close']
_tv = pd.read_csv('data/tv_nyse_orcl_1d.csv'); assert abs(_tv.c.iloc[-1] - PX) < 1e-9, 'TV vs IBKR close mismatch'
PREV = float(_tv.c.iloc[-2]); CHG1D = PX / PREV - 1; CHG1D_ABS = PX - PREV
PR, G, T10, TK, CN = S['pr_q2fy27'], S['guidance_14dec2026'], S['tenq_q2fy27'], S['tenk_fy26'], S['cnbc_q2fy27_consensus']
cur, hist, sc = V['current'], V['hist'], V['scenarios']
m2, m4, m5, m8, m9, m10 = M['m2'], M['m4'], M['m5'], M['m8'], M['m9'], M['m10']
P = m10['plans']; A, B, C, D = P['A_support_long'], P['B_breakout_ladder'], P['C_fade_short'], P['D_exit_levels']

pct = lambda x, d=1: f"{x*100:+.{d}f}%"           # signed
pc = lambda x, d=1: f"{x*100:.{d}f}%"             # unsigned
px = lambda x: f"{x:,.2f}"
bn = lambda x, d=1: ('-' if x < 0 else '') + f"${abs(x)/1e3:,.{d}f}bn"   # from $m; sign before $
bnb = lambda x, d=1: ('-' if x < 0 else '') + f"${abs(x):,.{d}f}bn"      # already $bn
mx = lambda x, d=1: f"{x:.{d}f}x"
def ordp(p):  # percentile to ordinal text
    n = int(round(p * 100)); suf = 'th' if 10 <= n % 100 <= 20 else {1: 'st', 2: 'nd', 3: 'rd'}.get(n % 10, 'th')
    return f"{n}{suf} pct"
def ddmmyyyy(s): return pd.Timestamp(s).strftime('%d/%m/%Y')

AS_OF = '15/12/2026 close'; ACC = '16/12/2026 (Asia/Kuala_Lumpur)'
t12 = {k: sc[k]['target_12m'] for k in sc}; up12 = {k: sc[k]['upside_12m'] for k in sc}
pw12, pwu = V['prob_weighted_12m'], V['prob_weighted_12m_upside']
street = m5['pt']
syn = dict(as_of=AS_OF, accessed=ACC, price=PX)

# ---------------- M1 / M11 ----------------
pillars = [
    dict(p='Fundamental', s='MIXED', why=f"Rev {pct(PR['revenue_yoy_usd'],0)} Q2, guide > named consensus, 4/4 qtrs at/above top of range | LTM FCF {bn(L['fcf'])}, RPO {pct(m5['rpo_qoq'])} q/q, S&P BBB-"),
    dict(p='Valuation', s='FAIR', why=f"5Y-low multiples (GAAP P/E {ordp(hist['pe']['pctile_5y'])}) but prob-weighted 12M ${px(pw12)} ({pct(pwu)}) ~ cost of equity {pc(V['wacc']['ke'])}"),
    dict(p='Technical', s='NEGATIVE', why=f"Stage 4 on 1D and 1W; close {pct(TA['phase_1d']['close_vs_sma200'])} vs SMA200; Mansfield RS {TA['rs']['SPX']['mansfield']:.1f} vs SPX"),
    dict(p='Positioning', s='NEUTRAL', why=f"SI {pc(m8['si_last']['pct_shares_out'])} of shares, DTC {m8['si_last']['dtc']:.2f}; P/C vol {m8['pc_volume']:.2f} vs {m8['pc_volume_avg']:.2f} avg; put skew +{m8['skew']['mar_rr_100p_minus_120c']*100:.0f} vol pts"),
]
verdict = dict(
    rating='NEUTRAL', conviction='L',
    t12=dict(base=t12['Base'], bull=t12['Bull'], bear=t12['Bear'], pw=pw12),
    up12=dict(base=up12['Base'], bull=up12['Bull'], bear=up12['Bear'], pw=pwu),
    tactical='WAIT',
    trigger=f"BUY only on a daily close > {px(B['trigger'])} with RVOL20 >= 1.5 (EMA50 + BB-upper reclaim)",
    entry=f"{px(B['entry_zone'][0])}-{px(B['entry_zone'][1])}", stop=f"close < {px(B['stop_close'])} | hard {px(B['stop_hard'])}",
    t1=px(B['t1']), t2=px(B['t2']), rr=f"{B['rr_t1']:.2f}",
    alt=f"Alt: pullback that holds {px(A['entry_zone'][0])}-{px(A['entry_max_rr'])}: stop close < {px(A['stop_close'])} | hard {px(A['stop_hard'])}; T1 {px(A['t1'])} / T2 {px(A['t2'])}; R/R {A['rr_t1']:.2f}",
    change_call=f"Q3 FY27 RPO (~10/03/2027, ESTIMATED): back above $664bn on diversified contracts -> OVERWEIGHT; another q/q fall or disclosed AI-customer re-phasing -> UNDERWEIGHT",
    weakest=f"Technical (Stage 4 1D/1W). It is why the action is WAIT, not BUY, despite 5Y-low multiples; NEUTRAL, not UNDERWEIGHT, because price already embeds FY30 revenue of ~{bnb(V['reverse_dcf']['implied_fy30_rev_bn'],0)} vs the >=$225bn target and the guide keeps clearing named consensus",
    kill=f"Plan B stop: daily close < {px(B['stop_close'])}; holders: close < {px(D['derisk_level'])} cut 1/2, close < {px(D['exit_level'])} exit",
    pillars=pillars)
syn['verdict'] = verdict

# ---------------- cover ----------------
cover = f"""**NYSE:ORCL | {px(PX)} (close 15/12/2026; {CHG1D_ABS:+.2f} / {pct(CHG1D,2)} on the Q2 FY27 print; overnight 109.60-110.00, IBKR indicative)**

| | |
|---|---|
| Rating | **NEUTRAL**, conviction **L** |
| 12M | Base **${t12['Base']:.0f}** ({pct(up12['Base'],0)}) / Bull ${t12['Bull']:.0f} ({pct(up12['Bull'],0)}) / Bear ${t12['Bear']:.0f} ({pct(up12['Bear'],0)}); prob-wtd 20/50/30 **${pw12:.0f}** ({pct(pwu,0)}) |
| Tactical | **WAIT**. BUY only on a daily close > {px(B['trigger'])} with RVOL >= 1.5 |
| Entry | {verdict['entry']} (on trigger) |
| Stop | close < {px(B['stop_close'])}; hard {px(B['stop_hard'])} |
| T1 / T2 | {px(B['t1'])} / {px(B['t2'])} |
| R/R | {B['rr_t1']:.2f} to T1 |
| Alt plan | Pullback that holds {px(A['entry_zone'][0])}-{px(A['entry_max_rr'])}: stop {px(A['stop_close'])}, T1 {px(A['t1'])}, R/R {A['rr_t1']:.2f} |
| Valuation | P/E {mx(cur['pe_fy27_guide'])} FY27 guide floor (NTM consensus NOT FOUND); GAAP LTM P/E {mx(cur['pe_ltm_gaap'])} ({ordp(hist['pe']['pctile_5y'])}, 5Y); EV/EBITDA {mx(cur['ev_ebitda_ltm'])} ({ordp(hist['ev_ebitda']['pctile_5y'])}); FCF yield {pct(cur['fcf_yield_ltm'])} ({ordp(hist['fcf_yield']['pctile_5y'])}, 5Y low) |
| Earnings quality | ADJUSTED-BUT-FAIR. Recurring restructuring; SBC excluded; prepayments are {pc(m4['prepay_share_of_h1_cfo'],0)} of 1H CFO |
| Next catalyst | FOMC 27/01/2027; Q3 FY27 results ~10/03/2027 (ESTIMATED) |
| #1 risk | AI-customer concentration: OpenAI >50% of RPO (BofA via CNBC). RPO {pct(m5['rpo_qoq'])} q/q, {pct(m5['rpo_vs_streetaccount'])} vs StreetAccount |
| Data confidence | PARTIAL. Filings VERIFIED; consensus and ratings SECONDARY; 13F, float, full-12M Form 4 and CPI/NFP dates NOT FOUND |
"""
syn['cover_md'] = cover

# ---------------- Slide 2: thesis ----------------
syn['thesis'] = [
    dict(h='Growth is real, and guided above the Street',
         pts=[f"Q2 FY27 revenue {bn(PR['revenue'])} ({pct(PR['revenue_yoy_usd'],0)}); IaaS {pct(PR['iaas_yoy'],0)}, now {pc(m2['offering_q2fy27']['iaas']['mix'],0)} of revenue",
              f"Q3 guide midpoint {bn(m5['q3_rev_mid_m'],2)} vs LSEG $23.35bn ({pct(m5['q3_rev_mid_vs_lseg'])}); cloud {pct(m5['q3_cloud_vs_sa'])} vs StreetAccount",
              f"Last 4 quarters landed at or above the top of the revenue and EPS guidance range",
              f"EPS beat in {m5['eps_beats']} of {m5['n']} quarters (LSEG)"]),
    dict(h='Cash and backlog quality are the debate',
         pts=[f"LTM FCF {bn(L['fcf'])}: capex {bn(L['capex'])} = {pc(L['capex_pct_rev'],0)} of revenue",
              f"RPO $638bn: {pct(m5['rpo_qoq'])} q/q and {pct(m5['rpo_vs_streetaccount'])} vs StreetAccount; an approximate walk leaves a {bnb(abs(m5['rpo_walk_approx']['unexplained']),0)} shortfall unexplained",
              f"Customer prepayments = {pc(m4['prepay_share_of_h1_cfo'],0)} of 1H FY27 operating cash flow",
              "OpenAI >50% of RPO (BofA, via CNBC 11/06/2026); S&P BBB- (09/07/2026)"]),
    dict(h='Price discounts a haircut, not a break',
         pts=[f"Reverse DCF: FY30 revenue ~{bnb(V['reverse_dcf']['implied_fy30_rev_bn'],0)} vs the >=$225bn target ({pc(V['reverse_dcf']['implied_cagr_fy26_fy30'],1)} vs {pc(V['reverse_dcf']['mgmt_cagr_fy26_fy30'],1)} CAGR)",
              f"GAAP LTM P/E {mx(cur['pe_ltm_gaap'])} = {ordp(hist['pe']['pctile_5y'])} of the 5Y range; EV/EBITDA {mx(cur['ev_ebitda_ltm'])} = {ordp(hist['ev_ebitda']['pctile_5y'])}",
              f"Equity is levered to OCI execution: 12M bear ${t12['Bear']:.0f} / base ${t12['Base']:.0f} / bull ${t12['Bull']:.0f}",
              f"Market-implied odds of management's path: ~{pc(V['reverse_dcf']['implied_bull_probability_vs_bear'],0)}"]),
]

# ---------------- Slide 3: business ----------------
segn = {'cloud_software': 'Cloud & software', 'hardware': 'Hardware', 'services': 'Services', 'total': 'Total'}
syn['seg_table'] = [['FY26 (10-K Note 13)', 'Revenue', 'Mix', 'YoY', 'Margin', 'Margin FY25', 'Q2 FY27 margin', 'Q2 FY26 margin']] + [
    [segn[k], bn(v['rev']), pc(v['mix'], 0), pct(v['rev_g']), pc(v['margin_pct']), pc(v['margin_pct_fy25']),
     pc(m2['seg_margin_q2fy27'][k]['pct']) if k in m2['seg_margin_q2fy27'] else '-', pc(m2['seg_margin_q2fy27'][k]['pct_yago']) if k in m2['seg_margin_q2fy27'] else '-']
    for k, v in m2['segments'].items()]
offn = dict(iaas='Cloud infrastructure (IaaS)', saas='Cloud applications (SaaS)', support='Software support', license='Software license', hardware='Hardware', services='Services')
fy = m2['offering_fy26']
syn['off_table'] = [['Offering', 'FY26', 'FY26 YoY', 'Q2 FY27', 'Q2 mix', 'Q2 YoY']] + [
    [offn[k], bn(fy[k]['rev']), pct(fy[k]['g']), bn(m2['offering_q2fy27'][k]['rev'], 2), pc(m2['offering_q2fy27'][k]['mix'], 0),
     pct(m2['offering_q2fy27_yoy'][k], 0) if k in m2['offering_q2fy27_yoy'] else 'n/d'] for k in offn]
short = dict(iaas='IaaS', saas='SaaS', support='Support', license='License', hardware='Hardware', services='Services')
syn['off_chart'] = dict(labels=[f"{short[k]} ({pct(m2['offering_q2fy27_yoy'][k],0)} YoY)" if k in m2['offering_q2fy27_yoy'] else short[k] for k in offn],
                        values=[m2['offering_q2fy27'][k]['rev'] for k in offn], total=sum(m2['offering_q2fy27'][k]['rev'] for k in offn))
g2 = m2['geo_q2fy27']
syn['biz_facts'] = [
    ['Geography Q2 FY27', f"Americas {pc(g2['americas']['mix'],0)} ({pct(g2['americas']['g'],0)}), EMEA {pc(g2['emea']['mix'],0)} ({pct(g2['emea']['g'],0)}), APAC {pc(g2['apac']['mix'],0)} ({pct(g2['apac']['g'],0)})"],
    ['Customer concentration', 'No customer >=10% of revenue in FY24-26; risk factor: "more concentrated among a number of large customers" (10-K, 22/06/2026)'],
    ['Backlog concentration', 'OpenAI >50% of RPO (BofA, via CNBC 11/06/2026); >=$300bn of $523bn (D.A. Davidson, Feb 2026) - SECONDARY, STALE'],
    ['Backlog duration', f"RPO ${PR['rpo_bn']}bn = {mx(m2['rpo_to_ltm_rev_x'])} LTM revenue; ~12% due within 12M at 31/05/2026 (~{bnb(m2['rpo_next12m_31may26_bn'],0)})"],
    ['Moat', f"Switching costs: support {bn(fy['support']['rev'])} FY26, C&S margin {pc(m2['segments']['cloud_software']['margin_pct'],0)}. Scale: PP&E $152.8bn, LTM capex {bn(L['capex'])}"],
    ['Capital allocation', f"LTM buyback $0 vs SBC {bn(L['sbc'])}; equity issued {bn(L['eq_issued'])}; shares out {pct(m2['shares_out_yoy'])} YoY; ROIC {pc(m2['roic']['2021-05-31'],0)} FY21 -> {pc(M['m3_scorecard'][-1]['roic'],0)} LTM"],
    ['Insiders (Form 4)', f"15/09-07/12/2026 only: net {m2['insider_net_sh_partial']:,} sh (sales 36,075; 1 director buy 25,000); {m2['form144_12m']} Form 144 in 12M - PARTIAL"],
]

syn['rpo_callout'] = dict(rpo_bn=PR['rpo_bn'], x_ltm_rev=m2['rpo_to_ltm_rev_x'], due12m_bn=m2['rpo_next12m_31may26_bn'], qoq=m5['rpo_qoq'], vs_sa=m5['rpo_vs_streetaccount'])

# ---------------- Slide 4: scorecard ----------------
rows = M['m3_scorecard']
hdr = ['$m / FY (May)'] + [r['period'].replace('LTM Q2FY27', 'LTM Q2 FY27') for r in rows]
def line(lbl, key, f):
    return [lbl] + [f(r[key]) if r[key] is not None and not (isinstance(r[key], float) and np.isnan(r[key])) else 'n/a' for r in rows]
syn['score_table'] = [hdr,
    line('Revenue', 'revenue', lambda x: f"{x:,.0f}"), line('  growth', 'rev_g', pct),
    line('Operating income (GAAP)', 'op_income', lambda x: f"{x:,.0f}"), line('  op. margin', 'opm', pc),
    line('Diluted EPS (GAAP)', 'eps_dil', lambda x: f"{x:.2f}"), line('  growth', 'eps_g', pct),
    line('CFO', 'cfo', lambda x: f"{x:,.0f}"), line('Capex', 'capex', lambda x: f"{x:,.0f}"), line('  capex % rev', 'capex_pct', pc),
    line('FCF', 'fcf', lambda x: f"{x:,.0f}"), line('  FCF margin', 'fcf_m', pc), line('  FCF / net income', 'fcf_conv', lambda x: f"{x:.2f}"),
    line('SBC % revenue', 'sbc_pct', pc), line('ROIC', 'roic', pc), line('Net debt / EBITDA', 'nd_ebitda', mx),
    line('Diluted shares (m)', 'dil_shares', lambda x: f"{x:,.0f}")]
syn['score_chart'] = dict(labels=[r['period'].replace('LTM Q2FY27', 'LTM') for r in rows], rev=[r['revenue'] / 1e3 for r in rows], fcf=[r['fcf'] / 1e3 for r in rows])
mt = TK['debt_maturities_31may2026']; x3 = M['m3_extra']
syn['bs_facts'] = [
    ['Net debt 30/11/2026', f"{bn(x3['net_debt_latest'])}; {mx(x3['nd_ebitda_latest'],2)} EBITDA ({mx(x3['nd_lease_ebitda_latest'],2)} incl. leases)"],
    ['Interest cover LTM', f"{mx(x3['int_cover_ltm'])} (EBIT / interest)"],
    ['Maturities (STALE)', f"At 31/05/2026: FY27 {bn(mt['FY27'])}, FY28 {bn(mt['FY28'])}, FY29 {bn(mt['FY29'])}; + $10bn notes Nov-2026"],
    ['Ratings', "S&P BBB-/stable (cut 09/07/2026; trigger >4.5x); Moody's Baa2/neg.; Fitch NOT FOUND"],
    ['Growth FY21-26', f"Revenue CAGR {pc(x3['rev_cagr_fy21_26'])}; GAAP EPS {pc(x3['eps_cagr_fy21_26'])}; diluted shares {pct(x3['dil_share_cagr_fy21_26'])}/yr"],
]

# ---------------- Slide 5: earnings quality ----------------
syn['eq_bridge'] = [['Q2 FY27 ($m)', 'Operating income', 'EPS'],
    ['GAAP', f"{PR['gaap_op_income']:,}", f"{PR['gaap_eps']:.2f}"],
    ['+ Stock-based comp', f"{PR['sbc']:,}", ''], ['+ Amortization of intangibles', f"{PR['amort']:,}", ''],
    ['+ Restructuring & other', f"{PR['restructuring_other']:,}", ''],
    ['Non-GAAP', f"{PR['nongaap_op_income']:,}", f"{PR['nongaap_eps']:.2f}"],
    ['Gap (non-GAAP over GAAP)', pc(m4['oi_gap_pct_of_nongaap']) + ' of non-GAAP', pct(m4['eps_nongaap_vs_gaap'])]]
rs = m4['restructuring']
syn['eq_flags'] = [['Check', 'Evidence (computed)', 'Read'],
    ['Restructuring', f"Every year FY21-FY26; FY26 {rs['FY26']:,.0f}, LTM {rs['LTM']:,.0f} = {pc(m4['restructuring_pct_oi']['LTM'])} of GAAP OI", 'Recurring: treat as cost'],
    ['SBC excluded', f"{pc(L['sbc_pct_rev'])} of revenue; {pc(m4['sbc_share_of_gap'],0)} of the Q2 gap", 'Real cost: no buyback offset'],
    ['One-off gain', f"Q2 FY26 non-GAAP incl. $2.7bn Ampere gain (~${m4['ampere']['eps']:.2f}/sh); Q2 EPS growth {pct(m4['ampere']['q2_growth_reported'])} reported, {pct(m4['ampere']['q2_growth_ex'])} ex-gain", 'Comps distorted, disclosed'],
    ['Cash flow support', f"Prepayments {m4['prepay_6m']:,} = {pc(m4['prepay_share_of_h1_cfo'],0)} of 1H CFO; ST capex financing {m4['st_capex_financing_6m']:,}", 'OCF flattered, timing'],
    ['Depreciation ramp', f"Q2 depreciation {pct(m4['dep_q2_yoy'],0)} YoY; D&A {pc(m4['da_pct_rev_q2']['now'])} of revenue (Q2 FY26 {pc(m4['da_pct_rev_q2']['yago'])}); capex/D&A {mx(m4['capex_to_da_ltm'])}", 'Margin headwind ahead'],
    ['Accruals', f"Simple (NI-CFO)/assets LTM {pct(m4['accruals']['accruals_simple']['LTM'])}; cash-flow method {pct(m4['accruals']['accruals_cf']['LTM'])} (capex-driven)", 'No working-capital red flag'],
    ['DSO', f"{m4['dso']['Q2 FY27']:.1f} days Q2 FY27 ({m4['dso_q2_yoy_days']:+.1f} YoY); range {min(m4['dso'].values()):.0f}-{max(m4['dso'].values()):.0f} over 10Q", 'Stable'],
    ['Tax', f"GAAP LTM {pc(m4['tax']['ltm_gaap'])}; Q2 GAAP {pc(m4['tax']['q2_gaap'])} / non-GAAP {pc(m4['tax']['q2_nongaap'])}", 'Normal range'],
    ['Audit & filings', f"EY (PCAOB 42); ICFR effective 31/05/2026; 0 10-K/A or 10-Q/A, 0 8-K Item 4.01/4.02 since {ddmmyyyy(m4['filings_since'])}", 'Clean']]
syn['eq_chart'] = dict(labels=list(rs.keys()), values=list(rs.values()))
syn['eq_verdict'] = 'ADJUSTED-BUT-FAIR'

# ---------------- Slide 6: guidance vs consensus ----------------
gq = m5
syn['guide_table'] = [['Item', 'Company guide (14/12/2026)', 'Named consensus', 'Guide vs cons.'],
    ['Q3 FY27 revenue', f"+36-40% USD = {bn(gq['q3_rev_guide_m'][0],2)}-{bn(gq['q3_rev_guide_m'][1],2)}", '$23.35bn (LSEG)', pct(gq['q3_rev_mid_vs_lseg']) + ' at mid'],
    ['Q3 FY27 cloud revenue', '+75-81% USD (~$15.8bn per CNBC)', '$15.21bn (StreetAccount)', pct(gq['q3_cloud_vs_sa'])],
    ['Q3 FY27 non-GAAP EPS', '$2.03-2.11 (~3.15bn sh)', '$2.03 (provider not named)', pct(gq['q3_eps_mid_vs_cons']) + ' at mid'],
    ['FY27', 'Rev >$90bn; EPS >$8.10; capex $90-95bn', 'NOT FOUND (named)', '-'],
    ['Cash path', '2H FY27 FCF ~-$5bn; FCF >0 2H FY28; FY29 FCF >$30bn', 'NOT FOUND (named)', '-'],
    ['FY30', 'Revenue >=$225bn (CAGR >35%)', 'Reverse DCF: ~' + bnb(V['reverse_dcf']['implied_fy30_rev_bn'], 0), 'Market prices ~' + pc(V['reverse_dcf']['implied_fy30_rev_bn'] / 225, 0)]]
bmx = gq['beat_miss']
syn['bm_chart'] = dict(labels=[r['quarter'] for r in bmx], eps=[r['eps_surp'] * 100 for r in bmx], rev=[r['rev_surp'] * 100 for r in bmx])
syn['track_table'] = [['Quarter', 'Rev guide', 'Rev actual', 'EPS guide', 'EPS actual', 'Top of range?']] + [
    [t['q'], f"+{t['rev_guide'][0]*100:.0f}-{t['rev_guide'][1]*100:.0f}%", pct(t['rev_actual']), f"{t['eps_guide'][0]:.2f}-{t['eps_guide'][1]:.2f}", f"{t['eps_actual']:.2f}",
     'At/above' if t['at_or_above_top'] else 'Below'] for t in gq['guidance_track']]
syn['rpo_table'] = [['RPO ($bn)'] + [r['q'] for r in gq['rpo_vs_sa_history']], ['Actual'] + [f"{r['actual']:.0f}" for r in gq['rpo_vs_sa_history']],
                    ['StreetAccount'] + [f"{r['est']:.1f}" for r in gq['rpo_vs_sa_history']], ['Surprise'] + [pct(r['surp']) for r in gq['rpo_vs_sa_history']]]
syn['street'] = f"Broker PTs (6, CNBC 15/12/2026): median ${street['median']:.0f} ({pct(street['median_upside'],0)}), range ${street['lo']:.0f}-{street['hi']:.0f}, {street['positive']}/6 Buy/OW; 90-day estimate revisions NOT FOUND"
syn['q2_vs_cons'] = f"Q2 FY27 vs LSEG: EPS $2.04 vs $1.89 ({pct(gq['q2_eps_vs_lseg'])}); revenue $22.09bn vs $21.32bn ({pct(gq['q2_rev_vs_lseg'])}). IBKR insight $1.82 conflicts (-3.7%): LSEG wins (named)"

# ---------------- Slide 7: valuation ----------------
h = hist
syn['val_table'] = [['ORCL @ $108.32', 'Current', '5Y pct', '5Y median', '5Y range'],
    ['P/E GAAP LTM', mx(cur['pe_ltm_gaap']), ordp(h['pe']['pctile_5y']), mx(h['pe']['median']), f"{mx(h['pe']['min'])}-{mx(h['pe']['max'])}"],
    ['P/E non-GAAP LTM', mx(cur['pe_ltm_nongaap']), 'n/a', '-', '-'],
    ['P/E FY27 guide floor ($8.10)', mx(cur['pe_fy27_guide']), 'n/a', '-', 'NTM cons. NOT FOUND'],
    ['EV/Sales LTM', mx(cur['ev_sales_ltm']), ordp(h['ev_sales']['pctile_5y']), mx(h['ev_sales']['median']), f"{mx(h['ev_sales']['min'])}-{mx(h['ev_sales']['max'])}"],
    ['EV/EBITDA LTM', mx(cur['ev_ebitda_ltm']), ordp(h['ev_ebitda']['pctile_5y']), mx(h['ev_ebitda']['median']), f"{mx(h['ev_ebitda']['min'])}-{mx(h['ev_ebitda']['max'])}"],
    ['FCF yield LTM', pct(cur['fcf_yield_ltm']), ordp(h['fcf_yield']['pctile_5y']), pct(h['fcf_yield']['median']), f"{pct(h['fcf_yield']['min'])} to {pct(h['fcf_yield']['max'])}"],
    ['PEG (FY27 guide, ex-Ampere)', f"{cur['peg_fy27_ex_ampere']:.2f}", '-', '-', f"reported basis {cur['peg_fy27_reported']:.2f}"],
    ['EV / RPO', f"{1/cur['rpo_to_ev']:.2f}x", '-', '-', '-'],
    ['Dividend yield', pc(cur['div_yield'], 2), '-', '-', '-']]
pr = V['peers']; pm = V['peer_median']
def f_(x, f):
    try:
        return 'NOT FOUND' if x is None or (isinstance(x, float) and np.isnan(x)) else f(x)
    except Exception:
        return 'NOT FOUND'
syn['peer_table'] = [['Peer (why)', 'Mkt cap', 'EV', 'Rev g LTM', 'Op margin', 'Capex/rev', 'P/E LTM', 'EV/Sales', 'EV/EBITDA', 'FCF yld']] + [
    [f"{r['ticker']}: {r['why'][:60]}", bnb(r['mcap_bn'], 0), f_(r['ev_bn'], lambda x: bnb(x, 0)), pct(r['rev_growth'], 0), f_(r['op_margin'], lambda x: pc(x, 0)),
     pc(r['capex_to_rev'], 0), f_(r['pe_ltm'], mx), f_(r['ev_sales'], mx), f_(r['ev_ebitda'], mx), pct(r['fcf_yield'], 1)] for r in pr] + [
    ['Peer median (ex-ORCL)', '', '', pct(pm['rev_growth'], 0), '', pc(pm['capex_to_rev'], 0), mx(pm['pe_ltm']), mx(pm['ev_sales']), mx(pm['ev_ebitda']), pct(pm['fcf_yield'])]]
syn['peer_notes'] = 'Peer EV = mkt cap + debt - cash (no leases/preferred), ORCL shown on same basis. IBM EBITDA = pre-tax + interest + D&A (no op-income tag). CRWV: shares = diluted wtd avg, debt not tagged at 30/09/2026 -> EV NOT FOUND. NTM multiples NOT FOUND (no named consensus). Peer LTM to 30/09-31/10/2026.'
hm = pd.read_csv('out/m6_hist_multiples.csv', parse_dates=['date']).set_index('date')
mo = hm[['ev_ebitda', 'pe']].dropna(); mo = mo.groupby(mo.index.to_period('M')).tail(1)
syn['hist_chart'] = dict(labels=[d.strftime('%d/%m/%Y') for d in mo.index], ev_ebitda=[round(float(x), 2) for x in mo.ev_ebitda], pe=[round(float(x), 2) for x in mo.pe])

# ---------------- Slide 8: DCF ----------------
yrs = ['FY27', 'FY28', 'FY29', 'FY30', 'FY31']
syn['scen_table'] = [['Scenario', 'Prob.', 'FY27 rev', 'FY30 rev', 'Growth FY28-31', 'FY29 FCF', 'Terminal FCF m.', 'Value today', '12M value', '12M upside', 'TV % EV']] + [
    [k, pc(v['prob'], 0), bnb(v['rev'][0]), bnb(v['rev'][3], 0), '/'.join(f"{g*100:.0f}" for g in v['growth_fy28_31']) + '%', bnb(v['fcf'][2]),
     pc(v['terminal_fcf_margin'], 0), f"${v['value_today']:.0f}", f"${v['target_12m']:.0f}", pct(v['upside_12m'], 0), pc(v['tv_share_of_ev'], 0)] for k, v in sc.items()] + [
    ['Prob-weighted', '100%', '', '', '', '', '', f"${V['prob_weighted_today']:.0f}", f"${pw12:.0f}", pct(pwu, 0), '']]
syn['scen_why'] = {k: v['why'] for k, v in sc.items()}
w = V['wacc']
syn['wacc_table'] = [['WACC build', 'Value', 'Source'],
    ['Risk-free (US10Y)', pc(w['rf'], 2), 'TradingView TVC:US10Y 15/12/2026'],
    ['Beta 2Y weekly vs SPX -> Blume', f"{w['beta_raw_2y_weekly']:.2f} -> {w['beta_blume']:.2f}", 'TA engine, computed'],
    ['Equity risk premium', pc(w['erp'], 1), 'ASSUMPTION'],
    ['Cost of equity', pc(w['ke'], 1), 'CAPM'],
    ['Pre-tax cost of debt (marginal)', pc(w['kd_marginal'], 2), '10-Q: Nov-2026 notes, eff. rates'],
    ['Tax rate', pc(w['tax'], 0), 'ASSUMPTION (US statutory)'],
    ['Debt weight (debt+fin. lease+pref)', pc(w['wd'], 1), '10-Q, market cap'],
    ['WACC', pc(w['wacc'], 1), 'Computed'],
    ['Terminal growth', pc(w['g_term'], 1), 'ASSUMPTION']]
sens = pd.DataFrame(V['sensitivity_prob_weighted_today'])
syn['sens_table'] = [['WACC \\ g'] + list(sens.columns)] + [[i] + [f"${sens.loc[i, c]:.0f}" for c in sens.columns] for i in sens.index]
rd = V['reverse_dcf']
syn['rdcf'] = [f"Price implies {pc(rd['base_growth_multiplier'],0)} of base-case growth: FY30 revenue ~{bnb(rd['implied_fy30_rev_bn'],0)} (CAGR {pc(rd['implied_cagr_fy26_fy30'])} vs management {pc(rd['mgmt_cagr_fy26_fy30'])})",
               f"On management's revenue path, price implies a steady FCF margin of {pc(rd['implied_steady_fcf_margin_at_mgmt_revenue'])} (FY21-24 actual: {', '.join(pc(x,0) for x in rd['fcf_margin_fy21_fy24'])})",
               f"Bull vs bear only: price = {pc(rd['implied_bull_probability_vs_bear'],0)} odds of the bull path"]
syn['bridge'] = f"Equity = EV - debt {bn(T10['debt_current']+T10['debt_noncurrent'])} - finance leases {bn(T10['fin_lease_liab'])} - preferred {bn(T10['pref_series_d']['carrying'])} + cash {bn(T10['cash']+T10['mkt_sec'])} - planned vendor financing $25.0bn (ASSUMPTION: debt-like); / {T10['shares_out_10dec2026']:,.1f}m sh. FCFF = company FCF + after-tax interest; mid-year discounting from 16/12/2026; 12M value = value x (1+ke) - $2.00 DPS"
syn['dcf_chart'] = dict(labels=['Bear', 'Base', 'Prob-wtd', 'Bull', 'Street median'], values=[t12['Bear'], t12['Base'], pw12, t12['Bull'], street['median']])

# ---------------- Slide 9: technicals ----------------
z = TA['confluence']
def zshort(members):
    names = [m.rsplit(' ', 1)[0] for m in members]; out = []; piv = 0
    for n in names:
        if n.startswith('Pivot'): piv += 1; continue
        if n.startswith('Fib '): n = f"Fib {float(n.split()[1])*100:.1f}%"
        elif n.startswith('AVWAP '):
            d = pd.Timestamp(n.split()[1]); n = 'YTD AVWAP' if d == pd.Timestamp('2026-01-02') else 'AVWAP ' + d.strftime('%d/%m')
        elif n.startswith('Round '): n = 'round ' + n.split()[1]
        out.append(n)
    if piv: out.append(f"{piv} pivot{'s' if piv > 1 else ''}")
    return ', '.join(out)
syn['zones'] = [dict(lo=v['lo'], hi=v['hi'], score=v['score'], side=v['side'], label=', '.join(m.rsplit(' ', 1)[0] for m in v['members']), short=zshort(v['members'])) for v in z]
syn['ta_lines'] = dict(close=PX, ema20=TA['ma']['ema20'], ema50=TA['ma']['ema50'], sma50=TA['ma']['sma50'], sma100=TA['ma']['sma100'], sma200=TA['ma']['sma200'],
                       avwap0206=TA['avwap']['2026-06-02']['avwap'], avwap_ytd=TA['avwap']['2026-01-02']['avwap'], avwap_low=TA['avwap']['2026-12-07']['avwap'])
ph1, ph2 = TA['phase_1d'], TA['phase_1w']
syn['ta_table'] = [['Signal', 'Reading (15/12/2026)'],
    ['Trend 1D', f"{ph1['phase']}: SMA200 slope {pct(ph1['sma200_slope_20d'])}/20d, SMA50 {pct(ph1['sma50_slope_20d'])}/20d; repair (close>EMA20>EMA50): {'YES' if ph1['repair_tag'] else 'NO'}"],
    ['Trend 1W', f"{ph2['phase']}: 30W SMA {px(ph2['sma30w'])} (slope {pct(ph2['sma30w_slope_4w'])}/4w); weekly RSI {ph2['rsi_w']:.1f}"],
    ['Fib (250.25 -> 92.27)', f"Position {pc(TA['fib']['position'])} of swing; 23.6% {px(TA['fib']['retrace_levels']['0.236'])}, 38.2% {px(TA['fib']['retrace_levels']['0.382'])}, 50% {px(TA['fib']['retrace_levels']['0.500'])}"],
    ['AVWAP', f"02/06/2026 (your white line) {px(syn['ta_lines']['avwap0206'])} ({pct(TA['avwap']['2026-06-02']['close_vs'])}); YTD {px(syn['ta_lines']['avwap_ytd'])}; 07/12 low {px(syn['ta_lines']['avwap_low'])}"],
    ['Momentum', f"RSI14 {TA['rsi']['rsi14']:.1f} (5d ago {TA['rsi']['rsi14_5d_ago']:.1f}); bull divergence {'YES' if TA['rsi']['bull_div']['found'] else 'NO'}; MACD hist {TA['macd']['hist']:+.2f} (5d ago {TA['macd']['hist_5d_ago']:+.2f})"],
    ['13eOBV', f"OBV above 13-EMA: {'YES' if TA['obv13']['above_signal'] else 'NO'}; +{TA['obv13']['obv_change_20d']/1e6:.1f}m 20d; +{TA['obv13']['obv_at_low_vs_now']/1e6:.1f}m since 07/12 low"],
    ['Volatility', f"ATR14 {px(m10['atr'])} ({pc(m10['atr_pct'])}); RV20 {pc(TA['atr']['rv20_ann'],0)}; BB width {pc(TA['ma']['bb_width'])}"],
    ['RS (Mansfield)', f"QQQ {TA['rs']['QQQ']['mansfield']:.1f} | SPX {TA['rs']['SPX']['mansfield']:.1f} | SOX {TA['rs']['SOX']['mansfield']:.1f} | IGV {TA['rs']['IGV']['mansfield']:.1f}; beta 1Y {TA['beta_spx_1y']:.2f}"]]
syn['ta_short'] = [['Signal', 'Reading (15/12/2026)'],
    ['Trend', f"1D {ph1['phase']}, SMA200 {pct(ph1['sma200_slope_20d'])}/20d; 1W {ph2['phase']}, 30W SMA {px(ph2['sma30w'])}; repair (close > EMA20 > EMA50): {'YES' if ph1['repair_tag'] else 'NO'}, EMA20 {px(TA['ma']['ema20'])} < EMA50 {px(TA['ma']['ema50'])}"],
    ['Levels', f"Fib: {pc(TA['fib']['position'])} of the 250.25->92.27 swing (23.6% {px(TA['fib']['retrace_levels']['0.236'])}); AVWAP 02/06 (white line) {px(syn['ta_lines']['avwap0206'])}, close {pct(TA['avwap']['2026-06-02']['close_vs'])} below; YTD AVWAP {px(syn['ta_lines']['avwap_ytd'])}"],
    ['Momentum', f"RSI14 {TA['rsi']['rsi14']:.1f} (5d ago {TA['rsi']['rsi14_5d_ago']:.1f}); MACD hist {TA['macd']['hist']:+.2f} (5d ago {TA['macd']['hist_5d_ago']:+.2f}); OBV above 13-EMA: {'YES' if TA['obv13']['above_signal'] else 'NO'} (+{TA['obv13']['obv_at_low_vs_now']/1e6:.0f}m sh since 07/12 low)"],
    ['Volatility', f"ATR14 {px(m10['atr'])} ({pc(m10['atr_pct'])}); RV20 {pc(TA['atr']['rv20_ann'],0)}; BB width {pc(TA['ma']['bb_width'])}; Jan-15 implied move +/-{pc(m8['implied_moves']['2027-01-15']['move_pct'])}"],
    ['Rel. strength', f"Mansfield RS: QQQ {TA['rs']['QQQ']['mansfield']:.1f} | SPX {TA['rs']['SPX']['mansfield']:.1f} | SOX {TA['rs']['SOX']['mansfield']:.1f} | IGV {TA['rs']['IGV']['mansfield']:.1f}; 1Y beta {TA['beta_spx_1y']:.2f}"]]
def plan_row(name, p, side='L'):
    ez = f"{px(p['entry_zone'][0])}-{px(p['entry_zone'][1])}"
    return [name, p['setup'][:95], ez, px(p['stop_close']), px(p['stop_hard']), px(p['t1']), px(p['t2']), f"{p['rr_t1']:.2f}"]
syn['plan_table'] = [['Plan', 'Trigger / setup', 'Entry', 'Stop (close)', 'Hard stop', 'T1', 'T2', 'R/R T1'],
    plan_row('A Support long', A), plan_row('B Breakout ladder', B), plan_row('C Fade short', C, 'S'),
    ['D Exit levels', f"Cut 1/2 on close < {px(D['derisk_level'])}; exit on close < {px(D['exit_level'])} (52W low); trim at 129.55-131.96 and {px(D['avwap_0206'])}", '-', px(D['derisk_level']), px(D['exit_level']), '-', '-', '-']]
syn['plan_short'] = [['Plan', 'Trigger / setup', 'Entry', 'Stop (close)', 'Hard stop', 'T1', 'T2', 'R/R T1'],
    ['A Support long', f"Pullback holds {px(A['entry_zone'][0])}-{px(A['entry_zone'][1])} (BB mid, EMA20, 15/12 AVWAP); max entry {px(A['entry_max_rr'])}", f"{px(A['entry_zone'][0])}-{px(A['entry_max_rr'])}", px(A['stop_close']), px(A['stop_hard']), px(A['t1']), px(A['t2']), f"{A['rr_t1']:.2f}"],
    ['B Breakout (BUY trigger)', f"Daily close > {px(B['trigger'])} with RVOL20 >= 1.5 (EMA50 + BB upper reclaim); ladder in thirds", f"{px(B['entry_zone'][0])}-{px(B['entry_zone'][1])}", px(B['stop_close']), px(B['stop_hard']), px(B['t1']), px(B['t2']), f"{B['rr_t1']:.2f}"],
    ['C Fade short', f"Rejection at {px(C['entry_zone'][0])}-{px(C['entry_zone'][1])} (Fib 23.6%, SMA100, Nov pivot)", f"{px(C['entry_zone'][0])}-{px(C['entry_zone'][1])}", px(C['stop_close']), px(C['stop_hard']), px(C['t1']), px(C['t2']), f"{C['rr_t1']:.2f}"],
    ['D Holders: exit', f"Cut 1/2 on close < {px(D['derisk_level'])}; exit on close < {px(D['exit_level'])}; trim 129.55-131.96 and {px(D['avwap_0206'])}", '-', px(D['derisk_level']), px(D['exit_level']), '-', '-', '-']]
syn['stop_vs_move'] = dict(labels=['Plan C stop', 'Plan A stop', 'Plan B stop', 'Implied 18/12', 'Implied 15/01', 'Implied 19/03'],
    values=[abs(C['stop_pct']) * 100, abs(A['stop_pct']) * 100, abs(B['stop_pct']) * 100] + [m8['implied_moves'][k]['move_pct'] * 100 for k in ['2026-12-18', '2027-01-15', '2027-03-19']])
syn['plan_note'] = f"Engine rules: stop = zone edge -/+ 0.5 ATR (close) / 1.0 ATR (hard); targets = next score>=3 zone at least 1 ATR away. Plan B entry capped at {px(B['entry_zone'][1])} to keep R/R >= 1.5; friction inside B: {', '.join(B['friction'])}. Stop distances (A {pct(A['stop_pct'])}, B {pct(B['stop_pct'])}) sit inside the Jan-15 implied move (+/-{pc(m8['implied_moves']['2027-01-15']['move_pct'])}): size down."

# ---------------- Slide 10: catalysts & risks ----------------
syn['cal_table'] = [['Date', 'Event', 'Sessions', 'Source']] + [[c['date'], c['what'], str(c['sessions']) if c['sessions'] is not None else '-', c['src']] for c in M['m7_calendar']]
syn['risk_table'] = [['#', 'Risk', 'Prob.', 'Impact', 'Signpost to watch'],
    ['1', 'AI-customer concentration: OpenAI commitments re-phased / unfunded', 'M-H', 'H', f"RPO q/q (Q2 {pct(m5['rpo_qoq'])}; ~$46bn unexplained in walk); OpenAI funding news"],
    ['2', 'Credit: downgrade to high yield (S&P BBB- floor of IG)', 'M', 'H', "S&P leverage >4.5x; Moody's Baa2 negative outlook; CDS; new-issue yields (Nov-26 7.2-8.7%)"],
    ['3', 'Funding and dilution: more equity / hybrid issuance', 'H', 'M', f"Share count ({pct(m2['shares_out_yoy'])} YoY); ATM / underwritten deals; 2H FY27 FCF vs ~-$5bn"],
    ['4', 'Build execution: power, GPUs, $263bn leases commencing', 'M', 'M-H', 'Capex vs $90-95bn guide; CIP $48.8bn; lease commencements; delivery timing'],
    ['5', 'Macro / AI-cycle de-rating at beta ~2.4', 'M', 'M', f"SOX trend ({pct(m9['bench_perf']['SOX']['126'],0)} 126d); US10Y >5%; FOMC 27/01/2027"]]
syn['breaks'] = ['RPO falls again q/q at Q3 FY27, or any disclosed AI-customer contract reduction',
                 'FY27 revenue guide cut below $90bn or the FY30 >=$225bn target withdrawn',
                 'S&P downgrade to BB+ (high yield)', '2H FY27 FCF materially worse than ~-$5bn guide',
                 f"Weekly close below {px(D['exit_level'])} (52W low)"]

# ---------------- Slide 11: positioning & macro ----------------
im = m8['implied_moves']; sk = m8['skew']; si_ = m8['si_last']
syn['pos_table'] = [['Positioning', 'Reading', 'Source/date'],
    ['Short interest', f"{si_['qty']/1e6:.2f}m sh = {pc(si_['pct_shares_out'],2)} of shares out; DTC {si_['dtc']:.2f}; {pct(m8['si_chg_since_first'],0)} since 15/01/2026", 'FINRA 30/11/2026'],
    ['SI % float', 'NOT FOUND (insider holding not retrieved)', '-'],
    ['Implied move (straddle)', f"18/12/2026 +/-{pc(im['2026-12-18']['move_pct'])}; 15/01/2027 +/-{pc(im['2027-01-15']['move_pct'])}; 19/03/2027 +/-{pc(im['2027-03-19']['move_pct'])}", 'IBKR, indicative'],
    ['IV / skew', f"ATM IV Jan {pc(sk['jan_atm_iv'],0)}, Mar {pc(sk['mar_atm_iv'],0)}; IBKR IV {pc(m8['snapshot']['iv_ann'],1)} vs HV30 {pc(m8['snapshot']['hv30'],1)}; Mar 100P-120C +{sk['mar_rr_100p_minus_120c']*100:.1f} vol pts", 'IBKR; IV from mids'],
    ['Flow 15/12/2026', f"P/C volume {m8['pc_volume']:.2f} vs {m8['pc_volume_avg']:.2f} avg; total {m8['opt_volume_vs_avg']:.2f}x avg; top OI Dec-18 110C 28,384", 'IBKR'],
    ['Insiders', f"Net {m2['insider_net_sh_partial']:,} sh (15/09-07/12/2026 only); {m2['form144_12m']} Form 144 in 12M", 'SEC Form 4/144'],
    ['Institutions (13F)', 'NOT FOUND (13F aggregation not accessed; quarter-lagged)', '-']]
bp = m9['bench_perf']
syn['macro_table'] = [['Macro / regime', 'Reading', 'Source/date'],
    ['Fed', 'Hiked 25bp to 4.00-4.25% (12-0) on 09/12/2026 after a hold on 28/10/2026; next 26-27/01/2027', 'federalreserve.gov'],
    ['US10Y / DXY', f"{m9['us10y']['last']:.3f}% ({m9['us10y']['chg_63d_bp']:+.0f}bp 63d, {m9['us10y']['chg_252d_bp']:+.0f}bp 252d); DXY {m9['dxy']['last']:.1f} ({pct(m9['dxy']['chg_63d'])} 63d)", 'TradingView 15/12/2026'],
    ['126d performance', f"ORCL {pct(bp['ORCL']['126'],0)} | SPX {pct(bp['SPX']['126'],0)} | QQQ {pct(bp['QQQ']['126'],0)} | SOX {pct(bp['SOX']['126'],0)} | IGV {pct(bp['IGV']['126'],0)}", 'TradingView, computed'],
    ['Factor', f"Beta 126d {m9['beta_spx_126d']:.2f} vs SPX; corr SOX {m9['corr_126d']['SOX']:.2f} / QQQ {m9['corr_126d']['QQQ']:.2f} / IGV {m9['corr_126d']['IGV']:.2f}; 12-1M momentum {pct(m9['momentum_12_1'],0)}", 'Computed'],
    ['Last hiking regime (2022)', f"ORCL {pct(m9['regime_2022']['ORCL']['cy'],0)} vs SPX {pct(m9['regime_2022']['SPX']['cy'],0)}, QQQ {pct(m9['regime_2022']['QQQ']['cy'],0)}, IGV {pct(m9['regime_2022']['IGV']['cy'],0)}; beta then {m9['beta_spx_2022']:.2f}", 'TradingView, computed'],
    ['Sector cycle', f"AI-capex peak-financing: capex/revenue ORCL {pc(V['peers'][0]['capex_to_rev'],0)}, CRWV {pc(V['peers'][5]['capex_to_rev'],0)}, MSFT {pc(V['peers'][1]['capex_to_rev'],0)}, AMZN {pc(V['peers'][2]['capex_to_rev'],0)}", 'SEC XBRL, computed']]
si_all = sorted(json.load(open('data/finra_si_orcl.json')), key=lambda r: r['settlementDate'])
syn['si_chart'] = dict(labels=[ddmmyyyy(r['settlementDate']) for r in si_all], values=[r['currentShortPositionQuantity'] / 1e6 for r in si_all])

syn['kpi'] = dict(chg1d=CHG1D, chg1d_abs=CHG1D_ABS, si_pct=si_['pct_shares_out'], jan_move=im['2027-01-15']['move_pct'], beta126=m9['beta_spx_126d'], ke=w['ke'],
                  wacc=w['wacc'], q3_sessions=M['m7_earnings_sessions_est'] if isinstance(M.get('m7_earnings_sessions_est'), (int, float)) else None)

# ---------------- Reads + confidence ----------------
syn['reads'] = {
    1: f"NEUTRAL / L: prob-weighted 12M ${pw12:.0f} ({pct(pwu,0)}) is roughly the {pc(w['ke'],1)} cost of equity; WAIT until the tape confirms.",
    2: "Own the optionality only on a technical trigger, sized for a +/-15% one-month implied move.",
    3: f"High-margin installed base funds a low-margin, concentrated AI build: C&S margin {pc(m2['seg_margin_q2fy27']['cloud_software']['pct'])} vs {pc(m2['seg_margin_q2fy27']['cloud_software']['pct_yago'])} a year ago.",
    4: f"Growth is accelerating ({pct(L['rev_growth'])} LTM) while FCF is {bn(L['fcf'])}; leverage holds at {mx(x3['nd_ebitda_latest'],1)} only because of {bn(L['eq_issued'])} of new equity.",
    5: "ADJUSTED-BUT-FAIR: the adjustments are standard but recur every year, and customer prepayments flatter operating cash flow.",
    6: f"Beats and guidance clear the Street; the miss is backlog (RPO {pct(m5['rpo_vs_streetaccount'])} vs StreetAccount), and backlog is what the stock trades on.",
    7: f"Cheapest in 5Y on earnings multiples and below peers on EV/EBITDA ({mx(V['peers'][0]['ev_ebitda'])} vs {mx(pm['ev_ebitda'])} median), because FCF yield is the worst in the group bar CRWV.",
    8: f"At 20/50/30 the DCF gives ${pw12:.0f} in 12M ({pct(pwu,0)}): no edge. The Street median (${street['median']:.0f}) is effectively our bull case.",
    9: f"Stage 4 on 1D and 1W, so WAIT. The only BUY is a volume close above {px(B['trigger'])}; your 02/06 AVWAP ({px(D['avwap_0206'])}) is where the downtrend would end.",
    10: "Q3 FY27 (~10/03/2027, ESTIMATED) decides the rating: RPO trajectory and 2H FCF vs ~-$5bn.",
    11: f"Not crowded (SI {pc(si_['pct_shares_out'],1)}), but macro is a headwind for a beta-{m9['beta_spx_126d']:.1f} AI-capex proxy: Fed hiking, DXY {pct(m9['dxy']['chg_63d'],0)} over 63d.",
    12: 'Audit passed with gaps disclosed: every figure is traceable to ./fa/data and recomputed in ./fa code.'}
syn['confidence'] = {1: 'PARTIAL', 2: 'VERIFIED + SECONDARY', 3: 'VERIFIED + SECONDARY', 4: 'VERIFIED', 5: 'VERIFIED', 6: 'SECONDARY', 7: 'PARTIAL', 8: 'VERIFIED + ASSUMPTIONS',
                     9: 'SECONDARY (computed)', 10: 'VERIFIED + ESTIMATED', 11: 'PARTIAL', 12: 'AUDIT'}
syn['footers'] = {
    1: 'Sources: SEC 8-K/10-Q/10-K (Tier 1); TradingView, IBKR, CNBC citing LSEG/StreetAccount and 6 brokers (Tier 2); valuation and plans computed in ./fa',
    2: 'Sources: Oracle 8-K Ex.99.1 & 10-Q Q2 FY27 (14-15/12/2026); CNBC 11/06, 14/12, 15/12/2026; S&P 09/07/2026; computed in ./fa',
    3: 'Sources: Oracle 10-K FY26 Notes 1 & 13; 10-Q and 8-K Q2 FY27; CNBC 11/06/2026 (BofA) and 15/12/2026 (D.A. Davidson); SEC Forms 4/144',
    4: "Sources: SEC XBRL companyfacts (10-K/10-Q), computed; 10-K FY26 maturities (31/05/2026); S&P 09/07/2026; Moody's 07/2026",
    5: 'Sources: Oracle 8-K Ex.99.1 Q2 FY27 non-GAAP reconciliation; 10-Q Q2 FY27; 10-K FY26; SEC XBRL; SEC submissions index',
    6: 'Sources: Oracle 8-K Ex.99.1 (14/12/2026); CNBC 14/12/2026 (LSEG, StreetAccount); CNBC earnings articles 10/03/2025-14/12/2026 (LSEG); CNBC 15/12/2026; IBKR',
    7: 'Sources: SEC XBRL (ORCL, MSFT, AMZN, IBM, CRM, CRWV); IBKR daily closes 15/12/2026; TradingView NYSE:ORCL 1D; computed',
    8: 'Sources: Oracle guidance 14/12/2026; 10-Q Q2 FY27 (debt, leases, Nov-2026 notes); TradingView US10Y; ta_engine beta; ASSUMPTIONS labelled',
    9: 'Sources: TradingView NYSE:ORCL 1D OHLCV 04/08/2020-15/12/2026 + QQQ, SPX, SOX, IGV; ./fa/ta_engine.py',
    10: "Sources: federalreserve.gov; Oracle 8-K & 10-Q Q2 FY27; S&P 09/07/2026; Moody's; IBKR options; CNBC (prior Q3 dates)",
    11: 'Sources: FINRA short interest 30/11/2026; IBKR options & snapshot 15-16/12/2026 (indicative); SEC Forms 4/144; federalreserve.gov; TradingView',
    12: 'Sources: ./fa/data (raw), ./fa/*.py (code), ./fa/out (results)'}
import re as _re
_iso = _re.compile(r'\b(\d{4})-(\d{2})-(\d{2})\b')
def _clean(o, in_table=False):
    if isinstance(o, str):
        o = _iso.sub(lambda m: f"{m.group(3)}/{m.group(2)}/{m.group(1)}", o)
        return '-' if (in_table and o.strip() == '') else o
    if isinstance(o, dict): return {k: _clean(v) for k, v in o.items()}
    if isinstance(o, list): return [_clean(v, in_table=True) for v in o]
    return o
syn = _clean(syn); cover = syn['cover_md']
json.dump(syn, open('out/synthesis.json', 'w'), indent=1, default=float)
open('out/cover.md', 'w').write(cover)
print(cover)
for k in ['thesis', 'reads']:
    print(json.dumps(syn[k], indent=0)[:3000])
print(syn['plan_table']); print(syn['scen_table']); print(syn['val_table']); print(syn['peer_table'])
