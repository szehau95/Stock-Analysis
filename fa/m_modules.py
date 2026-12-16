"""M2, M4, M5, M7, M8, M9 and M10 trade plans. All arithmetic in code from fa/data + out/ files. Output: out/modules.json"""
import json, sys, math
sys.path.insert(0, '.')
import numpy as np, pandas as pd
from pandas.tseries.holiday import USFederalHolidayCalendar

S = json.load(open('data/sources_register.json'))
PR, G, T10, TK, CN = S['pr_q2fy27'], S['guidance_14dec2026'], S['tenq_q2fy27'], S['tenk_fy26'], S['cnbc_q2fy27_consensus']
QM = pd.read_csv('out/m3_quarterly.csv', index_col=0)
AN = pd.read_csv('out/m3_annual.csv', index_col=0)
RET = pd.read_csv('out/m3_returns.csv', index_col=0)
BAL = pd.read_csv('out/m3_balance.csv', index_col=0)
M3 = json.load(open('out/m3_metrics.json')); L = M3['ltm']
V = json.load(open('out/m6_valuation.json'))
TA = json.load(open('out/ta_orcl.json'))
OPT = json.load(open('data/ibkr_options_16dec2026.json'))
CL = json.load(open('data/ibkr_closes_15dec2026.json'))
PX = CL['ORCL']['close']
O = {}

# ================= M2 BUSINESS & MOAT =================
seg26, seg25 = TK['segments_fy26'], TK['segments_fy25']; tot26 = seg26['total'][0]
m2 = dict(segments={k: dict(rev=v[0], margin=v[1], margin_pct=v[1] / v[0], mix=v[0] / tot26, rev_g=v[0] / seg25[k][0] - 1,
                            margin_pct_fy25=seg25[k][1] / seg25[k][0]) for k, v in seg26.items()})
off26, off25 = TK['offering_fy26'], TK['offering_fy25']
m2['offering_fy26'] = {k: dict(rev=off26[k], mix=off26[k] / tot26, g=off26[k] / off25[k] - 1) for k in off26}
q2 = dict(iaas=PR['iaas'], saas=PR['saas'], support=PR['software_support'], license=PR['software_license'], hardware=PR['hardware'], services=PR['services'])
m2['offering_q2fy27'] = {k: dict(rev=v, mix=v / PR['revenue']) for k, v in q2.items()}
m2['offering_q2fy27_yoy'] = dict(cloud=PR['cloud_yoy'], iaas=PR['iaas_yoy'], saas=PR['saas_yoy'])
sq, sqy = T10['segments_q'], T10['segments_q_yago']
m2['seg_margin_q2fy27'] = {k: dict(rev=sq[k][0], margin=sq[k][1], pct=sq[k][1] / sq[k][0], pct_yago=sqy[k][1] / sqy[k][0], rev_g=sq[k][0] / sqy[k][0] - 1) for k in sq}
geo26, geo25, gq, gqy = TK['geo_fy26'], TK['geo_fy25'], T10['geo_q'], T10['geo_q_yago']
m2['geo_fy26'] = {k: dict(rev=v, mix=v / tot26, g=v / geo25[k] - 1) for k, v in geo26.items()}
m2['geo_q2fy27'] = {k: dict(rev=v, mix=v / PR['revenue'], g=v / gqy[k] - 1) for k, v in gq.items()}
m2['rpo_bn'] = PR['rpo_bn']; m2['rpo_to_ltm_rev_x'] = PR['rpo_bn'] * 1e3 / L['revenue']
m2['rpo_next12m_31may26_bn'] = TK['rpo_31may2026_bn'] * TK['rpo_next12m_pct_31may2026']
m2['customer_10pct'] = TK['customer_10pct_text']
m2['openai_rpo'] = S['openai_rpo_share']
m2['cap_alloc_ltm'] = dict(buyback=L['buyback'], sbc=L['sbc'], eq_issued=L['eq_issued'], dividends=L['dividends'], debt_issued=L['debt_issued'],
                           capex=L['capex'], sbc_pct_rev=L['sbc_pct_rev'])
m2['shares_out_yoy'] = M3['shares_out_yoy']
m2['roic'] = {k: v for k, v in RET['roic'].items()}
m2['roic_ltm_minus_wacc'] = RET['roic'].iloc[-1] - V['wacc']['wacc'] if 'LTM' in RET.index else None
sub = json.load(open('data/sec_submissions_orcl.json'))['filings']['recent']
F = pd.DataFrame({k: sub[k] for k in ['form', 'filingDate', 'items']}); F['filingDate'] = pd.to_datetime(F.filingDate)
last12 = F[F.filingDate > pd.Timestamp('2025-12-16')]
m2['form144_12m'] = int((last12.form == '144').sum()); m2['form4_12m'] = int((last12.form == '4').sum())
m2['insider_partial'] = S['insider_form4_partial']
m2['insider_net_sh_partial'] = S['insider_form4_partial']['open_market_buys_sh'] - S['insider_form4_partial']['open_market_sales_sh']
O['m2'] = m2

# ================= M3 SCORECARD (5Y + LTM) =================
sc = pd.DataFrame(index=['FY22', 'FY23', 'FY24', 'FY25', 'FY26'])
for c in ['revenue', 'op_income', 'net_income', 'eps_dil', 'cfo', 'capex', 'fcf', 'sbc', 'interest', 'dil_shares']:
    sc[c] = AN.loc[sc.index, c]
sc['rev_g'] = AN['revenue'].pct_change().loc[sc.index]
sc['eps_g'] = AN['eps_dil'].pct_change().loc[sc.index]
sc['opm'] = sc.op_income / sc.revenue; sc['fcf_m'] = sc.fcf / sc.revenue; sc['fcf_conv'] = sc.fcf / sc.net_income
sc['sbc_pct'] = sc.sbc / sc.revenue; sc['capex_pct'] = sc.capex / sc.revenue
ri = {str(i)[:4]: v for i, v in RET['roic'].items()}
sc['roic'] = [ri.get(str(2000 + int(i[2:])), np.nan) for i in sc.index]
sc['nd_ebitda'] = BAL.loc[sc.index, 'nd_ebitda'] if set(sc.index) <= set(BAL.index) else np.nan
ltm = dict(revenue=L['revenue'], op_income=L['op_income'], net_income=L['net_income'], eps_dil=L['eps_dil'], cfo=L['cfo'], capex=L['capex'], fcf=L['fcf'],
           sbc=L['sbc'], interest=L['interest'], dil_shares=L['dil_shares'], rev_g=L['rev_growth'], eps_g=L['eps_growth'], opm=L['opm'],
           fcf_m=L['fcf_margin'], fcf_conv=L['fcf_conv'], sbc_pct=L['sbc_pct_rev'], capex_pct=L['capex_pct_rev'],
           roic=RET['roic'].iloc[-1] if str(RET.index[-1]) == 'LTM' else np.nan, nd_ebitda=BAL['nd_ebitda'].iloc[-1])
sc.loc['LTM Q2FY27'] = pd.Series(ltm)
sc.to_csv('out/m3_scorecard.csv')
O['m3_scorecard'] = sc.reset_index().rename(columns={'index': 'period'}).to_dict(orient='records')
O['m3_extra'] = dict(eps_cagr_fy21_26=(AN.loc['FY26', 'eps_dil'] / AN.loc['FY21', 'eps_dil']) ** 0.2 - 1,
                     rev_cagr_fy21_26=(AN.loc['FY26', 'revenue'] / AN.loc['FY21', 'revenue']) ** 0.2 - 1,
                     dil_share_cagr_fy21_26=M3['shares_cagr_fy21_fy26'], int_cover_ltm=L['int_cover'],
                     nd_ebitda_latest=BAL['nd_ebitda'].iloc[-1], nd_lease_ebitda_latest=BAL['nd_lease_ebitda'].iloc[-1],
                     net_debt_latest=BAL['net_debt'].iloc[-1], maturities_31may26=TK['debt_maturities_31may2026'],
                     ratings=S['credit_ratings'], gross_profit='NOT REPORTED (Oracle presents expenses by function; segment margin used)')

# ================= M4 EARNINGS QUALITY =================
gap = PR['nongaap_op_income'] - PR['gaap_op_income']
comp = dict(sbc=PR['sbc'], amortization=PR['amort'], restructuring=PR['restructuring_other'])
m4 = dict(oi_gap=gap, oi_gap_pct_of_nongaap=gap / PR['nongaap_op_income'], components=comp, components_minus_gap=sum(comp.values()) - gap,
          sbc_share_of_gap=PR['sbc'] / gap, eps_nongaap_vs_gaap=PR['nongaap_eps'] / PR['gaap_eps'] - 1,
          ltm_nongaap_vs_gaap_eps=V['current']['ltm_nongaap_eps'] / L['eps_dil'] - 1)
m4['restructuring'] = {**{k: float(AN.loc[k, 'restructuring']) for k in AN.index}, 'LTM': L['restructuring']}
m4['restructuring_pct_oi'] = {**{k: float(AN.loc[k, 'restructuring'] / AN.loc[k, 'op_income']) for k in AN.index}, 'LTM': L['restructuring'] / L['op_income']}
m4['restructuring_10k_fy26_and_other'] = -TK['segment_recon_fy26']['restructuring_and_other']
m4['restructuring_xbrl_vs_note13_gap'] = m4['restructuring']['FY26'] / m4['restructuring_10k_fy26_and_other'] - 1
h1_cfo = QM.loc[['Q1 FY27', 'Q2 FY27'], 'cfo'].sum()
m4['h1fy27_cfo'] = h1_cfo; m4['prepay_6m'] = T10['customer_prepayments_6m']; m4['prepay_share_of_h1_cfo'] = T10['customer_prepayments_6m'] / h1_cfo
m4['st_capex_financing_6m'] = T10['st_financing_capex_6m']
m4['dep_q2_yoy'] = QM.loc['Q2 FY27', 'dep'] / QM.loc['Q2 FY26', 'dep'] - 1
m4['da_pct_rev_q2'] = dict(now=QM.loc['Q2 FY27', 'd_and_a'] / QM.loc['Q2 FY27', 'revenue'], yago=QM.loc['Q2 FY26', 'd_and_a'] / QM.loc['Q2 FY26', 'revenue'])
m4['capex_to_da_ltm'] = L['capex'] / L['d_and_a']
acc = pd.read_csv('out/m4_accruals.csv', index_col=0); dso = pd.read_csv('out/m4_dso.csv', index_col=0)
m4['accruals'] = {k: acc[k].to_dict() for k in acc.columns}
m4['dso'] = dso['dso'].to_dict(); m4['dso_q2_yoy_days'] = dso.loc['Q2 FY27', 'dso'] - dso.loc['Q2 FY26', 'dso']
m4['tax'] = dict(ltm_gaap=L['tax_rate'], q2_gaap=PR['gaap_tax_rate'], q2_nongaap=PR['nongaap_tax_rate'])
m4['ampere'] = dict(gain_bn=PR['ampere_gain_q2fy26_bn'], eps=V['current']['ampere_eps'], q2_growth_reported=V['current']['q2fy27_ng_growth_reported'],
                    q2_growth_ex=V['current']['q2fy27_ng_growth_ex_ampere'])
m4['gain_on_investments'] = {k: float(QM.loc[k, 'gain_inv']) for k in QM.index}
m4['filings_since'] = str(F.filingDate.min().date())
m4['amended_10k_10q'] = int(F.form.isin(['10-K/A', '10-Q/A']).sum())
m4['8k_item_4_02'] = int(F['items'].astype(str).str.contains(r'4\.02').sum())
m4['8k_item_4_01'] = int(F['items'].astype(str).str.contains(r'4\.01').sum())
m4['auditor'] = TK['auditor']; m4['icfr'] = TK['icfr_effective_31may2026']
m4['verdict'] = 'ADJUSTED-BUT-FAIR'
O['m4'] = m4

# ================= M5 GUIDANCE & ESTIMATES =================
bm = pd.DataFrame(S['lseg_beat_miss']['rows'], columns=S['lseg_beat_miss']['cols'])
bm['eps_surp'] = bm.eps_act / bm.eps_est - 1; bm['rev_surp'] = bm.rev_act_bn / bm.rev_est_bn - 1
m5 = dict(beat_miss=bm.to_dict(orient='records'), n=len(bm), eps_beats=int((bm.eps_surp > 0).sum()), rev_beats=int((bm.rev_surp > 0).sum()),
          avg_eps_surp=bm.eps_surp.mean(), avg_rev_surp=bm.rev_surp.mean())
gh = []
for q, rv, ep in S['lseg_beat_miss']['guidance_history']:
    lo, hi = [float(x) / 100 for x in rv.split('+')[1].rstrip('%').split('-')]
    elo, ehi = [float(x) for x in ep.split(' ')[1].split('-')]
    fy, qn = int(q.split('FY')[1]), int(q[1])
    prior = f"Q{qn} FY{fy - 1}"
    ag = QM.loc[q, 'revenue'] / QM.loc[prior, 'revenue'] - 1
    ea = float(bm.loc[bm.quarter == q, 'eps_act'].iloc[0])
    gh.append(dict(q=q, rev_guide=[lo, hi], rev_actual=ag, rev_vs_top=ag - hi, eps_guide=[elo, ehi], eps_actual=ea, eps_vs_top=ea - ehi,
                   at_or_above_top=bool(ag >= hi - 1e-9 and ea >= ehi - 1e-9)))
m5['guidance_track'] = gh
q3y = QM.loc['Q3 FY26', 'revenue']; rg = G['q3fy27_rev_growth_usd']
m5['q3_rev_guide_m'] = [q3y * (1 + rg[0]), q3y * (1 + rg[1])]
m5['q3_rev_mid_m'] = float(np.mean(m5['q3_rev_guide_m']))
m5['q3_rev_mid_vs_lseg'] = m5['q3_rev_mid_m'] / (CN['q3_rev_consensus_bn'] * 1e3) - 1
m5['q3_rev_low_vs_lseg'] = m5['q3_rev_guide_m'][0] / (CN['q3_rev_consensus_bn'] * 1e3) - 1
m5['q3_cloud_vs_sa'] = CN['q3_cloud_guide_bn_cnbc'] / CN['q3_cloud_consensus_bn'] - 1
m5['q3_eps_mid_vs_cons'] = float(np.mean(G['q3fy27_nongaap_eps_usd'])) / CN['q3_eps_consensus'] - 1
m5['q2_eps_vs_lseg'] = float(bm.eps_surp.iloc[-1]); m5['q2_rev_vs_lseg'] = float(bm.rev_surp.iloc[-1])
m5['q2_eps_vs_ibkr'] = PR['nongaap_eps'] / S['ibkr_consensus_q2fy27']['eps_est'] - 1
m5['consensus_conflict_q2_eps'] = dict(lseg=float(bm.eps_est.iloc[-1]), ibkr=S['ibkr_consensus_q2fy27']['eps_est'],
                                       gap=S['ibkr_consensus_q2fy27']['eps_est'] / float(bm.eps_est.iloc[-1]) - 1, wins='LSEG (named provider)')
m5['rpo_vs_streetaccount'] = CN['rpo_bn'] / CN['rpo_consensus_bn'] - 1
m5['rpo_qoq'] = CN['rpo_bn'] / CN['rpo_prev_bn'] - 1
m5['rpo_walk_approx'] = dict(prev=CN['rpo_prev_bn'], plus_new_oci=PR['new_oci_contracts_bn'], less_q2_revenue=PR['revenue'] / 1e3,
                             implied=CN['rpo_prev_bn'] + PR['new_oci_contracts_bn'] - PR['revenue'] / 1e3, reported=CN['rpo_bn'])
m5['rpo_walk_approx']['unexplained'] = m5['rpo_walk_approx']['reported'] - m5['rpo_walk_approx']['implied']
rsa = S['lseg_beat_miss']['rpo_vs_streetaccount']
m5['rpo_vs_sa_history'] = [dict(q=r[0], actual=r[1], est=r[2], surp=r[1] / r[2] - 1) for r in rsa]
pts = pd.DataFrame(S['analyst_pts_15dec2026']['rows'], columns=['firm', 'rating', 'pt'])
m5['pt'] = dict(n=len(pts), median=float(pts.pt.median()), mean=float(pts.pt.mean()), lo=float(pts.pt.min()), hi=float(pts.pt.max()),
                median_upside=float(pts.pt.median() / PX - 1), positive=int(pts.rating.isin(['Overweight', 'Buy']).sum()), rows=pts.to_dict(orient='records'))
m5['revisions_90d'] = 'NOT FOUND - no named-provider estimate-revision series accessed; 1 PT cut on 15/12/2026 (250->215) per CNBC'
m5['market_pricing'] = V['reverse_dcf']
O['m5'] = m5

# ================= M7 CATALYST CALENDAR =================
hol = USFederalHolidayCalendar().holidays('2026-12-01', '2027-04-30')
bday = pd.offsets.CustomBusinessDay(holidays=hol)
t0 = pd.Timestamp('2026-12-16')
def sessions(d): return len(pd.date_range(t0, pd.Timestamp(d), freq=bday)) if d else None
cal = [('2026-12-18', '18/12/2026', 'Monthly opex; largest OI Dec 110C', 'IBKR option data'),
       ('2026-12-18', '18/12/2026', 'OCI securities class action: motion-to-dismiss briefing deadline', '10-Q Q2 FY27'),
       ('2027-01-08', '08/01/2027', 'Dividend record date ($0.50/sh)', 'Q2 FY27 release'),
       ('2027-01-15', '15/01/2027', 'Jan opex; heavy OI 110P / 100P / 110C', 'IBKR option data'),
       ('2027-01-25', '25/01/2027', 'Dividend payable', 'Q2 FY27 release'),
       ('2027-01-27', '26-27/01/2027', 'FOMC decision', 'federalreserve.gov calendar'),
       ('2027-03-10', '~10/03/2027 (ESTIMATED)', 'Q3 FY27 results: RPO, capex, FCF vs -$5bn 2H guide', 'Prior Q3 prints 10/03/2025 & 10/03/2026 (CNBC)'),
       ('2027-03-17', '16-17/03/2027', 'FOMC + SEP', 'federalreserve.gov calendar'),
       ('2027-03-19', '19/03/2027', 'Mar opex (spans Q3 print if dated as estimated)', 'IBKR option data'),
       (None, 'Q3 FY27-FY29', '$263bn of signed operating leases commence (15-19y terms)', '10-Q Q2 FY27'),
       (None, 'Rolling', 'Rating actions: S&P BBB- (stable), Moody\'s Baa2 (negative)', 'S&P 09/07/2026; Moody\'s Jul 2026'),
       (None, 'NOT FOUND', 'CPI / NFP release dates (bls.gov blocked; TradingView calendar quota exhausted)', '-')]
m7 = [dict(date=d, what=w, src=s, sessions=sessions(k)) for k, d, w, s in cal]
O['m7_calendar'] = m7
O['m7_earnings_sessions_est'] = sessions('2027-03-10')

# ================= M8 POSITIONING =================
si = sorted(json.load(open('data/finra_si_orcl.json')), key=lambda r: r['settlementDate'])
SH = T10['shares_out_10dec2026']
m8 = dict(si_last=dict(date=si[-1]['settlementDate'], qty=si[-1]['currentShortPositionQuantity'], dtc=si[-1]['daysToCoverQuantity'],
                       pct_shares_out=si[-1]['currentShortPositionQuantity'] / (SH * 1e6), prev=si[-1]['previousShortPositionQuantity'],
                       chg_prev=si[-1]['currentShortPositionQuantity'] / si[-1]['previousShortPositionQuantity'] - 1),
          si_first=dict(date=si[0]['settlementDate'], qty=si[0]['currentShortPositionQuantity']),
          si_chg_since_first=si[-1]['currentShortPositionQuantity'] / si[0]['currentShortPositionQuantity'] - 1,
          si_pct_float='NOT FOUND - insider (Ellison) holding not retrieved, float unknown', inst_13f='NOT FOUND - 13F aggregation not accessed (quarter-lagged)')
q = pd.DataFrame(OPT['quotes']); q['mid'] = (q.bid + q.ask) / 2; q['spread_pct'] = (q.ask - q.bid) / q['mid']
S0_iv = 109.80        # overnight indicative underlying mid (109.60-110.00, IBKR) used for IV inversion; ASSUMPTION documented
r_ = (4.00 + 4.25) / 2 / 100   # fed funds target midpoint after 09/12/2026 FOMC (Tier 1) as short-rate proxy
qy = V['current']['div_yield']
def bs(S_, K, T, r, qd, sig, right):
    d1 = (math.log(S_ / K) + (r - qd + 0.5 * sig * sig) * T) / (sig * math.sqrt(T)); d2 = d1 - sig * math.sqrt(T)
    N = lambda x: 0.5 * (1 + math.erf(x / math.sqrt(2)))
    if right == 'C': return S_ * math.exp(-qd * T) * N(d1) - K * math.exp(-r * T) * N(d2)
    return K * math.exp(-r * T) * N(-d2) - S_ * math.exp(-qd * T) * N(-d1)
def iv(price, S_, K, T, right):
    lo, hi = 0.01, 5.0
    if price <= max(0.0, (S_ - K) if right == 'C' else (K - S_)) * 0.999: return np.nan
    for _ in range(100):
        m = (lo + hi) / 2
        lo, hi = (m, hi) if bs(S_, K, T, r_, qy, m, right) < price else (lo, m)
    return m
q['T'] = (pd.to_datetime(q.exp) - pd.Timestamp('2026-12-15')).dt.days / 365
q['iv_mid'] = [iv(r.mid, S0_iv, r.strike, r.T, r.right) for r in q.itertuples()]
q.to_csv('out/m8_options.csv', index=False)
def straddle(exp, K):
    c = q[(q.exp == exp) & (q.strike == K) & (q.right == 'C')].mid; p = q[(q.exp == exp) & (q.strike == K) & (q.right == 'P')].mid
    return float(c.iloc[0] + p.iloc[0]) if len(c) and len(p) else np.nan
im = {}
for exp in sorted(q.exp.unique()):
    ks = sorted(set(q[(q.exp == exp) & (q.right == 'C')].strike) & set(q[(q.exp == exp) & (q.right == 'P')].strike))
    below = [k for k in ks if k <= S0_iv]; above = [k for k in ks if k >= S0_iv]
    if below and above and below[-1] != above[0]:
        k1, k2 = below[-1], above[0]; s1, s2 = straddle(exp, k1), straddle(exp, k2)
        st = s1 + (s2 - s1) * (S0_iv - k1) / (k2 - k1)
    else:
        k = min(ks, key=lambda x: abs(x - S0_iv)); st = straddle(exp, k)
    im[exp] = dict(straddle=st, move_pct=st / S0_iv, lo=S0_iv - st, hi=S0_iv + st, days=int((pd.Timestamp(exp) - pd.Timestamp('2026-12-15')).days))
m8['implied_moves'] = im
gi = lambda e, k, rt: float(q[(q.exp == e) & (q.strike == k) & (q.right == rt)].iv_mid.iloc[0])
m8['skew'] = dict(mar_rr_100p_minus_120c=gi('2027-03-19', 100, 'P') - gi('2027-03-19', 120, 'C'),
                  jan_100p_minus_115c=gi('2027-01-15', 100, 'P') - gi('2027-01-15', 115, 'C'),
                  jan_atm_iv=(gi('2027-01-15', 110, 'C') + gi('2027-01-15', 110, 'P')) / 2,
                  mar_atm_iv=(gi('2027-03-19', 110, 'C') + gi('2027-03-19', 110, 'P')) / 2,
                  median_spread_pct=float(q.spread_pct.median()))
vol = OPT['volume_15dec2026']
m8['pc_volume'] = vol['puts'] / vol['calls']; m8['pc_volume_avg'] = vol['avg_puts'] / vol['avg_calls']
m8['opt_volume_vs_avg'] = (vol['puts'] + vol['calls']) / (vol['avg_puts'] + vol['avg_calls'])
m8['oi'] = OPT['open_interest']; m8['snapshot'] = OPT['snapshot_15dec2026']
m8['iv_hv_ratio'] = OPT['snapshot_15dec2026']['iv_ann'] / OPT['snapshot_15dec2026']['hv30']
m8['insider'] = S['insider_form4_partial']; m8['form144_12m'] = m2['form144_12m']
O['m8'] = m8

# ================= M9 MACRO & REGIME =================
ld = lambda p: pd.read_csv(p, parse_dates=['date']).set_index('date')['c']
ser = dict(ORCL=ld('data/tv_nyse_orcl_1d.csv'), SPX=ld('data/tv_sp_spx_1d.csv'), QQQ=ld('data/tv_nasdaq_qqq_1d.csv'),
           SOX=ld('data/tv_nasdaq_sox_1d.csv'), IGV=ld('data/tv_cboe_igv_1d.csv'))
tnx, dxy = ld('data/tv_tvc_us10y_1d.csv'), ld('data/tv_tvc_dxy_1d.csv')
def cy(s, y): return float(s[s.index.year == y].iloc[-1] / s[s.index.year == y - 1].iloc[-1] - 1)
def mdd(s): return float((s / s.cummax() - 1).min())
R = pd.DataFrame({k: v.pct_change() for k, v in ser.items()}).dropna()
def beta_(a, b, df): x = df[[a, b]].dropna(); return float(np.cov(x[a], x[b])[0, 1] / np.var(x[b], ddof=1))
r22 = R[R.index.year == 2022]; r126 = R.iloc[-126:]
m9 = dict(regime_2022={k: dict(cy=cy(v, 2022), mdd=mdd(v[v.index.year == 2022])) for k, v in ser.items()},
          beta_spx_2022=beta_('ORCL', 'SPX', r22), beta_spx_126d=beta_('ORCL', 'SPX', r126),
          corr_126d={k: float(r126['ORCL'].corr(r126[k])) for k in ['SPX', 'QQQ', 'SOX', 'IGV']},
          beta_126d={k: beta_('ORCL', k, r126) for k in ['SPX', 'QQQ', 'SOX', 'IGV']},
          corr_2022={k: float(r22['ORCL'].corr(r22[k])) for k in ['SPX', 'QQQ', 'SOX', 'IGV']},
          us10y=dict(last=float(tnx.iloc[-1]), chg_63d_bp=float((tnx.iloc[-1] - tnx.iloc[-64]) * 100), chg_252d_bp=float((tnx.iloc[-1] - tnx.iloc[-253]) * 100),
                     cy2022_bp=float((tnx[tnx.index.year == 2022].iloc[-1] - tnx[tnx.index.year == 2021].iloc[-1]) * 100), date=str(tnx.index[-1].date())),
          dxy=dict(last=float(dxy.iloc[-1]), chg_63d=float(dxy.iloc[-1] / dxy.iloc[-64] - 1), chg_252d=float(dxy.iloc[-1] / dxy.iloc[-253] - 1)),
          bench_perf={k: {n: float(v.iloc[-1] / v.iloc[-1 - n] - 1) for n in (21, 63, 126, 252)} for k, v in ser.items()},
          momentum_12_1=float(ser['ORCL'].iloc[-22] / ser['ORCL'].iloc[-253] - 1),
          fomc=dict(last='09/12/2026: +25bp to 4.00-4.25% (12-0)', prior='28/10/2026: hold 3.75-4.00%', next='26-27/01/2027', src='federalreserve.gov statements'),
          capex_intensity_peers={k: r['capex_to_rev'] for r in V['peers'] for k in [r['ticker']]})
m9['factor'] = dict(beta_1y_daily=TA['beta_spx_1y'], beta_2y_weekly=TA['beta_spx_2y_weekly'], momentum_12_1=m9['momentum_12_1'],
                    value_pe_pctile=V['hist']['pe']['pctile_5y'], quality_roic_ltm=ltm['roic'], growth_rev_ltm=L['rev_growth'])
O['m9'] = m9

# ================= M10 TRADE PLANS (from engine zones) =================
atr = TA['atr']['atr14']; Z = pd.DataFrame(TA['confluence'])
sup = Z[Z.side == 'support'].sort_values('mid', ascending=False); res = Z[Z.side == 'resistance'].sort_values('mid')
RRMIN = 1.5
def targets_up(entry, k=2):
    out, ref = [], entry
    for _, z in res[(res.score >= 3)].iterrows():
        if z.lo >= ref + atr:
            out.append(float(z.lo)); ref = z.lo
            if len(out) == k: break
    return out
def targets_dn(entry, k=2):
    out, ref = [], entry
    for _, z in Z[(Z.score >= 3)].sort_values('mid', ascending=False).iterrows():
        if z.hi <= ref - atr:
            out.append(float(z.hi)); ref = z.hi
            if len(out) == k: break
    return out
def friction(a, b):
    lo, hi = min(a, b), max(a, b)
    return [f"{z.lo:.2f}-{z.hi:.2f} (score {z.score})" for _, z in Z.iterrows() if z.hi > lo and z.lo < hi]
plans = {}
zA = sup[sup.score >= 3].iloc[0]; eA = float((zA.lo + zA.hi) / 2)
sA, hA = float(zA.lo - 0.5 * atr), float(zA.lo - atr); tA = targets_up(eA)
plans['A_support_long'] = dict(setup=f"Pullback into {zA.lo:.2f}-{zA.hi:.2f} ({', '.join(zA.members)}) that holds on a closing basis; RSI>45 and OBV>13EMA on the hold",
    entry_zone=[float(zA.lo), float(zA.hi)], entry_ref=eA, stop_close=sA, stop_hard=hA, t1=tA[0], t2=tA[1], rr_t1=(tA[0] - eA) / (eA - sA), rr_t2=(tA[1] - eA) / (eA - sA),
    entry_max_rr=(tA[0] + RRMIN * sA) / (1 + RRMIN), friction=friction(eA, tA[0]), stop_pct=sA / eA - 1)
zB = res[res.score >= 3].iloc[0]; eB = float(zB.hi); sB, hB = float(zB.lo - 0.5 * atr), float(zB.lo - atr); tB = targets_up(eB)
plans['B_breakout_ladder'] = dict(setup=f"Daily close > {zB.hi:.2f} (top of {zB.lo:.2f}-{zB.hi:.2f}: {', '.join(zB.members)}) on RVOL20 >= 1.5",
    trigger=eB, entry_zone=[eB, (tB[0] + RRMIN * sB) / (1 + RRMIN)], stop_close=sB, stop_hard=hB, t1=tB[0], t2=tB[1],
    rr_t1=(tB[0] - eB) / (eB - sB), rr_t2=(tB[1] - eB) / (eB - sB), friction=friction(eB, tB[0]), stop_pct=sB / eB - 1,
    ladder=[f"1/3 on close > {zB.hi:.2f} with RVOL>=1.5", "1/3 on close > top of next zone (SMA50 band) - engine Stage-1 test",
            f"1/3 on first pullback that holds {zB.hi:.2f} on a closing basis"])
zC = res[res.score >= 4].iloc[0]; eC = float((zC.lo + zC.hi) / 2); sC, hC = float(zC.hi + 0.5 * atr), float(zC.hi + atr); tC = targets_dn(eC)
plans['C_fade_short'] = dict(setup=f"Rejection at {zC.lo:.2f}-{zC.hi:.2f} ({', '.join(zC.members)}): intraday tag, close back below {zC.lo:.2f}; Stage 4 rally-fade",
    entry_zone=[float(zC.lo), float(zC.hi)], entry_ref=eC, stop_close=sC, stop_hard=hC, t1=tC[0], t2=tC[1], rr_t1=(eC - tC[0]) / (sC - eC),
    rr_t2=(eC - tC[1]) / (sC - eC), friction=friction(eC, tC[0]), stop_pct=sC / eC - 1)
zD1 = sup[sup.score >= 3].iloc[1]; zD2 = sup[sup.score >= 4].iloc[0]
av = TA['avwap']['2026-06-02']['avwap']
plans['D_exit_levels'] = dict(derisk=f"Daily close < {zD1.lo:.2f} (failed higher low; {', '.join(zD1.members)}) -> cut 1/2",
    exit=f"Daily close < {zD2.hi:.2f} (52W low zone {zD2.lo:.2f}-{zD2.hi:.2f}) -> exit; Stage 4 continuation",
    trim=f"Trim into {zC.lo:.2f}-{zC.hi:.2f} and the 02/06 AVWAP {av:.2f} (your white line)",
    derisk_level=float(zD1.lo), exit_level=float(zD2.hi), avwap_0206=av,
    fib_ext_1272_down=TA['fib']['ext_down_1272'])
for k, p in plans.items():
    if 'rr_t1' in p: p['qualifies_rr'] = bool(p['rr_t1'] >= RRMIN)
O['m10'] = dict(atr=atr, atr_pct=TA['atr']['atr_pct'], phase_1d=TA['phase_1d'], phase_1w=TA['phase_1w'], plans=plans,
                repair_rule='engine: Stage 4/1 repair = close > EMA20 > EMA50; Stage 1 = close > SMA50 with SMA50 slope >= 0',
                repair_now=TA['phase_1d']['repair_tag'], ema20=TA['ma']['ema20'], ema50=TA['ma']['ema50'], sma50=TA['ma']['sma50'],
                stop_vs_implied_jan=dict(planB_stop_pct=plans['B_breakout_ladder']['stop_pct'], planA_stop_pct=plans['A_support_long']['stop_pct'],
                                         jan_move=im['2027-01-15']['move_pct'], dec_move=im['2026-12-18']['move_pct']))
json.dump(O, open('out/modules.json', 'w'), indent=1, default=lambda x: float(x) if isinstance(x, (np.floating, np.integer)) else str(x))
pd.set_option('display.width', 220)
f = lambda x: round(float(x), 4) if isinstance(x, (float, np.floating, int, np.integer)) else str(x)
print('M2', json.dumps({k: m2[k] for k in ['segments', 'seg_margin_q2fy27', 'geo_q2fy27', 'rpo_to_ltm_rev_x', 'rpo_next12m_31may26_bn', 'shares_out_yoy', 'form144_12m', 'form4_12m', 'insider_net_sh_partial']}, default=f))
print(sc.round(3).to_string())
print('M3x', json.dumps(O['m3_extra'], default=f)[:800])
print('M4', json.dumps({k: v for k, v in m4.items() if k not in ('dso', 'accruals', 'gain_on_investments')}, default=f))
print('M5', json.dumps({k: v for k, v in m5.items() if k not in ('beat_miss',)}, default=f))
print('M7', json.dumps(m7, default=f))
print('M8', json.dumps({k: v for k, v in m8.items() if k not in ('insider', 'snapshot')}, default=f))
print(q[['exp', 'strike', 'right', 'mid', 'spread_pct', 'iv_mid']].round(3).to_string())
print('M9', json.dumps({k: v for k, v in m9.items() if k != 'capex_intensity_peers'}, default=f))
print('M10', json.dumps(O['m10'], default=f))
