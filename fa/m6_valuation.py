"""M6 valuation for ORCL. All arithmetic in code; inputs from fa/data (Tier 1/2) or explicit ASSUMPTIONS (labelled).
Outputs: out/m6_valuation.json, out/m6_hist_multiples.csv, out/m6_peers.csv, out/m6_sensitivity.csv
"""
import json, sys
sys.path.insert(0, '.')
import numpy as np, pandas as pd
from xbrl import load, flow_series, instant_series, reconcile_q4
from peers import ltm as peer_ltm

SRC = json.load(open('data/sources_register.json'))
M3 = json.load(open('out/m3_metrics.json'))
QM = pd.read_csv('out/m3_quarterly.csv', index_col=0)
AN = pd.read_csv('out/m3_annual.csv', index_col=0)
CL = json.load(open('data/ibkr_closes_15dec2026.json'))
T10 = SRC['tenq_q2fy27']; PR = SRC['pr_q2fy27']; G = SRC['guidance_14dec2026']
PX = CL['ORCL']['close']                          # 108.32 (IBKR daily bar = TradingView close)
SH = T10['shares_out_10dec2026']                  # m shares, 10-Q cover 10/12/2026
DEBT = T10['debt_current'] + T10['debt_noncurrent']
CASH = T10['cash'] + T10['mkt_sec']
FINL = T10['fin_lease_liab']; OPL = T10['op_lease_liab']; PREF = T10['pref_series_d']['carrying']
VENDOR_FIN = G['deferred_upfront_cash_bn']['vendor_financing'] * 1e3   # planned supplier financing -> treated as debt-like (ASSUMPTION)
FY26_REV = AN.loc['FY26', 'revenue'] / 1e3
L = M3['ltm']
mcap = PX * SH
ev = mcap + DEBT + FINL + PREF - CASH
ev_simple = mcap + DEBT - CASH                    # like-for-like with peers (no leases / preferred)
rows = SRC['lseg_beat_miss']['rows']
ltm_ng = sum(r[2] for r in rows[-4:])             # Q3 FY26..Q2 FY27 company non-GAAP EPS (Q2 FY27 = release; others CNBC/LSEG)
fy26_ng = sum(r[2] for r in rows[2:6])            # Q1..Q4 FY26
TAX_NG = PR['nongaap_tax_rate']                   # ASSUMPTION: Q2 FY27 non-GAAP rate applied to the Q2 FY26 Ampere gain
ampere_eps = PR['ampere_gain_q2fy26_bn'] * 1e3 * (1 - TAX_NG) / QM.loc['Q2 FY26', 'dil_shares']
q2fy26_ng_ex = PR['nongaap_eps_yago'] - ampere_eps
cur = dict(price=PX, shares_m=SH, mcap=mcap, debt=DEBT, cash=CASH, fin_lease=FINL, op_lease=OPL, pref=PREF, ev=ev, ev_simple=ev_simple,
           ev_incl_oplease=ev + OPL, ltm_revenue=L['revenue'], ltm_ebitda=L['ebitda'], ltm_ebitda_adj=L['ebitda_adj'], ltm_fcf=L['fcf'],
           ltm_gaap_eps=L['eps_dil'], ltm_nongaap_eps=ltm_ng, fy26_nongaap_eps=fy26_ng, ampere_eps=ampere_eps, fy26_nongaap_ex_ampere=fy26_ng - ampere_eps,
           q2fy27_ng_growth_reported=PR['nongaap_eps'] / PR['nongaap_eps_yago'] - 1, q2fy27_ng_growth_ex_ampere=PR['nongaap_eps'] / q2fy26_ng_ex - 1)
cur.update(pe_ltm_gaap=PX / L['eps_dil'], pe_ltm_nongaap=PX / ltm_ng, pe_fy27_guide=PX / G['fy27_nongaap_eps_min'],
           ev_sales_ltm=ev / L['revenue'], ev_sales_fy27_guide=ev / (G['fy27_revenue_min_bn'] * 1e3), ev_ebitda_ltm=ev / L['ebitda'],
           ev_ebitda_adj_ltm=ev / L['ebitda_adj'], fcf_yield_ltm=L['fcf'] / mcap, div_yield=4 * G['dividend']['dps_q'] / PX,
           eps_g_fy27_vs_fy26=G['fy27_nongaap_eps_min'] / fy26_ng - 1, eps_g_fy27_vs_fy26_ex_ampere=G['fy27_nongaap_eps_min'] / (fy26_ng - ampere_eps) - 1,
           rpo_to_ev=PR['rpo_bn'] * 1e3 / ev, nd_ebitda=(DEBT - CASH) / L['ebitda'], short_pct_shares_out=None)
cur['peg_fy27_ex_ampere'] = cur['pe_fy27_guide'] / (100 * cur['eps_g_fy27_vs_fy26_ex_ampere'])
cur['peg_fy27_reported'] = cur['pe_fy27_guide'] / (100 * cur['eps_g_fy27_vs_fy26'])
si = json.load(open('data/finra_si_orcl.json'))
si_last = sorted(si, key=lambda r: r.get('settlementDate', ''))[-1] if isinstance(si, list) else None
if si_last:
    cur['short_pct_shares_out'] = si_last['currentShortPositionQuantity'] / (SH * 1e6)
    cur['short_settlement'] = si_last['settlementDate']; cur['short_qty'] = si_last['currentShortPositionQuantity']
    cur['days_to_cover'] = si_last.get('daysToCoverQuantity')

# ---------------- 5Y history of GAAP LTM multiples, point-in-time by SEC filing date ----------------
d = load('data/sec_companyfacts_orcl.json')
sub = json.load(open('data/sec_submissions_orcl.json'))['filings']['recent']
fil = pd.DataFrame({k: sub[k] for k in ['form', 'filingDate', 'reportDate']})
fil = fil[fil.form.isin(['10-Q', '10-K'])].copy()
fil['reportDate'] = pd.to_datetime(fil.reportDate); fil['filingDate'] = pd.to_datetime(fil.filingDate)
fil = fil.sort_values('filingDate').drop_duplicates('reportDate', keep='first').set_index('reportDate')['filingDate']
fixes = {}
def qser(name, tags, unit='USD', tol=0.01):
    q, a = flow_series(d, tags, unit)
    q, fx = reconcile_q4(q.loc['2019-06-01':], a, tol)
    fixes[name] = fx
    return q
Q = pd.DataFrame(dict(rev=qser('rev', ['RevenueFromContractWithCustomerExcludingAssessedTax', 'Revenues']),
                      oi=qser('oi', ['OperatingIncomeLoss']), dep=qser('dep', ['Depreciation']),
                      am=qser('am', ['AmortizationOfIntangibleAssets']), eps=qser('eps', ['EarningsPerShareDiluted'], 'USD/shares', 0.03),
                      cfo=qser('cfo', ['NetCashProvidedByUsedInOperatingActivities']),
                      cap=qser('cap', ['PaymentsToAcquirePropertyPlantAndEquipment']))).sort_index()
Q['ebitda'] = Q.oi + Q.dep + Q.am.fillna(0)
Q['fcf'] = Q.cfo - Q.cap
LTMH = Q[['rev', 'ebitda', 'eps', 'fcf']].rolling(4).sum() / np.array([1e6, 1e6, 1, 1e6])
idx = Q.index
bs = pd.DataFrame(dict(
    debt=instant_series(d, ['NotesPayableCurrent', 'DebtCurrent']).reindex(idx).fillna(0) + instant_series(d, ['LongTermNotesAndLoans', 'LongTermDebtNoncurrent']).reindex(idx),
    cash=instant_series(d, ['CashAndCashEquivalentsAtCarryingValue']).reindex(idx) + instant_series(d, ['AvailableForSaleSecuritiesDebtSecuritiesCurrent', 'MarketableSecuritiesCurrent']).reindex(idx).fillna(0),
    finl=instant_series(d, ['FinanceLeaseLiability']).reindex(idx).fillna(0),
    pref=instant_series(d, ['PreferredStockValue']).reindex(idx).fillna(0),
    shares=instant_series(d, ['CommonStockSharesOutstanding'], 'shares').reindex(idx))) / 1e6
H = LTMH.join(bs)
H['filed'] = [fil.get(i, pd.NaT) for i in H.index]
H = H.dropna(subset=['filed', 'rev', 'shares'])
H.index.name = 'period_end'
H = H.reset_index().sort_values('filed')
px = pd.read_csv('data/tv_nyse_orcl_1d.csv', parse_dates=['date'])[['date', 'c']]
px = px[px.date > px.date.max() - pd.DateOffset(years=5)]
m = pd.merge_asof(px.sort_values('date'), H, left_on='date', right_on='filed', direction='backward').dropna(subset=['rev'])
m['mcap'] = m.c * m.shares; m['ev'] = m.mcap + m.debt + m.finl + m.pref - m.cash
m['pe'] = m.c / m.eps; m['ev_sales'] = m.ev / m.rev; m['ev_ebitda'] = m.ev / m.ebitda; m['fcf_yield'] = m.fcf / m.mcap
m.to_csv('out/m6_hist_multiples.csv', index=False)
last = m.iloc[-1]
hist = {}
for k in ['pe', 'ev_sales', 'ev_ebitda', 'fcf_yield']:
    s = m[k].replace([np.inf, -np.inf], np.nan).dropna()
    hist[k] = dict(current=float(last[k]), pctile_5y=float((s < last[k]).mean()), min=float(s.min()), p25=float(s.quantile(.25)),
                   median=float(s.median()), p75=float(s.quantile(.75)), max=float(s.max()),
                   date_min=str(m.loc[s.idxmin(), 'date'].date()), date_max=str(m.loc[s.idxmax(), 'date'].date()))
hist['window'] = f"{m.date.iloc[0].date()} to {m.date.iloc[-1].date()} ({len(m)} sessions)"
hist['basis'] = 'GAAP LTM, point-in-time (fundamentals switch on SEC filing date); EV = mcap + notes + finance leases + preferred - cash & marketable securities'
hist['xbrl_fixes'] = fixes

# ---------------- Peers: SEC XBRL LTM (Tier 1); price = IBKR daily close 15/12/2026 (Tier 2) ----------------
raw = pd.read_csv('out/peers_raw.csv', index_col=0)
DA_TAGS = {'MSFT': [['Depreciation'], ['AmortizationOfIntangibleAssets']], 'AMZN': [['DepreciationDepletionAndAmortization']],
           'IBM': [['Depreciation'], ['AmortizationOfIntangibleAssets']], 'CRM': [['DepreciationAndAmortization']],
           'CRWV': [['DepreciationDepletionAndAmortization']]}
WHY = {'ORCL': 'Subject',
       'MSFT': 'Azure IaaS/AI capacity + SQL Server + Dynamics ERP: overlaps OCI, Database and Fusion/NetSuite',
       'AMZN': 'AWS is the largest IaaS competitor for AI training/inference capacity; heavy debt-funded capex cycle',
       'IBM': 'Closest legacy mix: software licence/support, hardware and services on an enterprise installed base',
       'CRM': 'SaaS applications vs Fusion Cloud apps and NetSuite',
       'CRWV': 'Pure-play GPU cloud; concentrated, debt-funded AI backlog (OpenAI exposure) - OCI analogue'}
num = lambda x: float(x) if pd.notna(pd.to_numeric(x, errors='coerce')) else np.nan
prow = {}
for t in ['ORCL', 'MSFT', 'AMZN', 'IBM', 'CRM', 'CRWV']:
    r = raw.loc[t]; p = CL[t]['close']; notes = []
    rev, oi, ni, cfo, cap = (num(r[k]) for k in ['revenue', 'op_income', 'net_income', 'cfo', 'capex'])
    if t == 'ORCL':
        sh, debt, cash, da = SH, DEBT, CASH, L['d_and_a']
    else:
        dd = load(f'data/sec_companyfacts_{t}.json')
        da = sum(peer_ltm(dd, tg)[0] for tg in DA_TAGS[t])
        sh = num(r.shares_out)
        if not np.isfinite(sh):
            qsh, _ = flow_series(dd, ['WeightedAverageNumberOfDilutedSharesOutstanding'], 'shares', derive=False)
            qsh = qsh.sort_index()
            sh = float(qsh.iloc[-1]) / 1e6; notes.append(f'shares = Q diluted wtd avg to {qsh.index[-1].date()} (class A+B cover count not in XBRL) - PARTIAL')
        fresh = lambda k: str(r[k + '_asof'])[:7] >= str(r.revenue_end)[:7]
        debt = (num(r.ltd_nc) if fresh('ltd_nc') else np.nan) + (num(r.ltd_cur) if fresh('ltd_cur') else 0.0)
        if not np.isfinite(debt): notes.append(f"debt NOT FOUND at {r.revenue_end} (last tagged {r.ltd_nc_asof}) -> EV NOT FOUND")
        cash = num(r.cash) + (num(r.sti) if fresh('sti') else 0.0)
        if not fresh('sti'): notes.append(f'ST investments stale ({r.sti_asof}) -> excluded')
    eb = oi + da if np.isfinite(oi) else np.nan
    if t == 'IBM':
        pt = peer_ltm(dd, ['IncomeLossFromContinuingOperationsBeforeIncomeTaxesExtraordinaryItemsNoncontrollingInterest'])[0]
        ie = peer_ltm(dd, ['InterestExpense'])[0]
        eb = pt + ie + da; notes.append('no OperatingIncomeLoss tag: EBITDA proxy = pre-tax + interest + D&A')
    mc = p * sh; evp = mc + debt - cash
    eps = num(r.eps_ltm)
    prow[t] = dict(why=WHY[t], period_end=r.revenue_end, price=p, mcap_bn=mc / 1e3, ev_bn=evp / 1e3 if np.isfinite(evp) else np.nan,
                   rev_ltm_bn=rev / 1e3, rev_growth=rev / num(r.revenue_prior4) - 1, op_margin=oi / rev if np.isfinite(oi) else np.nan,
                   ebitda_ltm_bn=eb / 1e3, ebitda_margin=eb / rev, capex_to_rev=cap / rev, pe_ltm=p / eps if eps > 0 else np.nan,
                   ev_sales=evp / rev if np.isfinite(evp) else np.nan, mcap_sales=mc / rev,
                   ev_ebitda=evp / eb if np.isfinite(evp) and eb > 0 else np.nan, fcf_yield=(cfo - cap) / mc, notes='; '.join(notes))
P = pd.DataFrame(prow).T
P.to_csv('out/m6_peers.csv')
pm = P.drop('ORCL')[['pe_ltm', 'ev_sales', 'ev_ebitda', 'fcf_yield', 'rev_growth', 'capex_to_rev']].apply(pd.to_numeric).median()

# ---------------- WACC (inputs printed; ERP / tax / g are ASSUMPTIONS) ----------------
ta = json.load(open('out/ta_orcl.json'))
rf = float(pd.read_csv('data/tv_tvc_us10y_1d.csv').c.iloc[-1]) / 100
beta_raw = ta['beta_spx_2y_weekly']; beta_adj = 0.67 * beta_raw + 0.33          # Blume
ERP, TAX, G_TERM = 0.05, 0.21, 0.03                                                # ASSUMPTIONS
notes26 = T10['nov2026_notes']
kd = sum(n['par'] * n['eff_rate'] for n in notes26) / sum(n['par'] for n in notes26)  # marginal pre-tax cost of debt
r_exist = QM.loc['Q2 FY27', 'interest'] * 4 / (DEBT + FINL)                      # run-rate cost on existing stack
ke = rf + beta_adj * ERP
Dv = DEBT + FINL + PREF; wd = Dv / (Dv + mcap)
wacc = (1 - wd) * ke + wd * kd * (1 - TAX)
waccd = dict(rf=rf, beta_raw_2y_weekly=beta_raw, beta_blume=beta_adj, erp=ERP, ke=ke, kd_marginal=kd, kd_post_tax=kd * (1 - TAX),
             r_existing_runrate=r_exist, wd=wd, wacc=wacc, tax=TAX, g_term=G_TERM)

# ---------------- 3-scenario DCF (company-defined FCF = OCF - capex, converted to FCFF; $bn; FY ends May) ----------------
H1_REV = QM.loc[['Q1 FY27', 'Q2 FY27'], 'revenue'].sum() / 1e3
H1_FCF = QM.loc[['Q1 FY27', 'Q2 FY27'], 'fcf'].sum() / 1e3
Q3Y, Q4Y = QM.loc['Q3 FY26', 'revenue'] / 1e3, QM.loc['Q4 FY26', 'revenue'] / 1e3
qg = G['q3fy27_rev_growth_usd']
SCEN = {
 'Bull': dict(prob=0.20, fy27_rev=H1_REV + Q3Y * (1 + qg[1]) + Q4Y * (1 + qg[1] + 0.02), g=[0.40, 0.35, 0.29, 0.17],
              m=[-0.02, 0.18, 0.21, 0.23], tm=0.24, h2_fcf=G['h2fy27_fcf_bn'],
              why='Management path: Q3 top of range, FY30 revenue ~$225bn, FCF positive 2H FY28, FY29 FCF >$30bn; RPO converts on schedule'),
 'Base': dict(prob=0.50, fy27_rev=H1_REV + Q3Y * (1 + np.mean(qg)) + Q4Y * (1 + np.mean(qg)), g=[0.27, 0.24, 0.18, 0.13],
              m=[-0.10, 0.05, 0.12, 0.16], tm=0.19, h2_fcf=G['h2fy27_fcf_bn'],
              why='FY27 guide met (mid-range); capacity/power slippage + partial OpenAI re-phasing: FY30 revenue ~3/4 of target, FCF breakeven ~1 yr late'),
 'Bear': dict(prob=0.30, fy27_rev=H1_REV + Q3Y * (1 + qg[0]) + Q4Y * (1 + 0.30), g=[0.12, 0.09, 0.07, 0.05],
              m=[-0.20, -0.06, 0.04, 0.09], tm=0.13, h2_fcf=G['h2fy27_fcf_bn'] - 3.0,
              why='Largest AI customer cuts/re-phases commitments; RPO conversion stalls, idle capacity, more dilution / HY-cost funding'),
}
T0 = 5.5 / 12 / 2                                   # stub 16/12/2026-31/05/2027 mid-point (yrs)
TT = [T0] + [5.5 / 12 + 0.5 + k for k in range(8)]  # FY28..FY35 mid-year
def run(s, w=None, gt=None, gmult=1.0, m_override=None):
    w = wacc if w is None else w; gt = G_TERM if gt is None else gt
    rev = [s['fy27_rev']]
    for gr in s['g']: rev.append(rev[-1] * (1 + gr * gmult))
    g31 = rev[-1] / rev[-2] - 1
    for k in range(4): rev.append(rev[-1] * (1 + g31 + (gt - g31) * (k + 1) / 5))
    mm = list(s['m']) if m_override is None else m_override[0]; tm = s['tm'] if m_override is None else m_override[1]
    fcf = [rev[i + 1] * mm[i] for i in range(4)]
    for i in range(4):
        prev = fcf[-1] / rev[4 + i]
        fcf.append(rev[5 + i] * (prev + (tm - prev) / (4 - i)))
    # FCFF = FCF + after-tax interest (existing stack at run-rate, incremental debt at marginal kd)
    base = (DEBT + FINL) / 1e3; incr = 0.0
    stub_fcff = s['h2_fcf'] + 0.5 * base * r_exist * (1 - TAX); incr += max(-s['h2_fcf'], 0)
    fcff = []
    for f in fcf:
        fcff.append(f + (base * r_exist + incr * kd) * (1 - TAX)); incr += max(-f, 0)
    flows = [stub_fcff] + fcff
    pv = sum(f / (1 + w) ** t for f, t in zip(flows, TT))
    tv = fcff[-1] * (1 + gt) / (w - gt); pv_tv = tv / (1 + w) ** TT[-1]
    evv = pv + pv_tv
    eq = evv * 1e3 - DEBT - FINL - PREF + CASH - VENDOR_FIN
    return dict(rev=rev, fcf=[H1_FCF + s['h2_fcf']] + fcf, fcff=flows, ev=evv, equity=eq, ps=eq / SH, tv_share=pv_tv / evv)
res = {k: run(v) for k, v in SCEN.items()}
pw = sum(SCEN[k]['prob'] * res[k]['ps'] for k in SCEN)
DPS12 = 4 * G['dividend']['dps_q']
tgt12 = {k: res[k]['ps'] * (1 + ke) - DPS12 for k in SCEN}            # 12M roll-forward at cost of equity, less dividends
pw12 = sum(SCEN[k]['prob'] * tgt12[k] for k in SCEN)
waccs = [wacc + x for x in (-0.02, -0.01, 0, 0.01, 0.02)]; gs = [0.02, 0.025, 0.03, 0.035, 0.04]
sens = pd.DataFrame([[sum(SCEN[k]['prob'] * run(SCEN[k], w, gg)['ps'] for k in SCEN) for gg in gs] for w in waccs],
                    index=[f'{w*100:.1f}%' for w in waccs], columns=[f'{gg*100:.1f}%' for gg in gs])
sens.to_csv('out/m6_sensitivity.csv')
def solve(f, lo, hi):
    for _ in range(80):
        mid = (lo + hi) / 2
        lo, hi = (mid, hi) if f(mid) < PX else (lo, mid)
    return mid
gm = solve(lambda x: run(SCEN['Base'], gmult=x)['ps'], 0.0, 3.0)
rv = run(SCEN['Base'], gmult=gm)['rev']
mm = solve(lambda x: run(SCEN['Bull'], m_override=([SCEN['Bull']['m'][0], x, x, x], x))['ps'], -0.2, 0.5)
rdcf = dict(base_growth_multiplier=gm, implied_fy30_rev_bn=rv[3], implied_cagr_fy26_fy30=(rv[3] / FY26_REV) ** 0.25 - 1,
            mgmt_fy30_rev_bn=G['fy30_revenue_min_bn'], mgmt_cagr_fy26_fy30=(G['fy30_revenue_min_bn'] / FY26_REV) ** 0.25 - 1,
            implied_steady_fcf_margin_at_mgmt_revenue=mm,
            implied_bull_probability_vs_bear=(PX - res['Bear']['ps']) / (res['Bull']['ps'] - res['Bear']['ps']),
            fcf_margin_fy21_fy24=AN.loc[['FY21', 'FY22', 'FY23', 'FY24'], 'fcf_margin'].round(3).tolist())
out = dict(as_of='15/12/2026 close (valuation date 16/12/2026)', current=cur, hist=hist,
           peers=P.reset_index().rename(columns={'index': 'ticker'}).to_dict(orient='records'),
           peer_median=pm.to_dict(), wacc=waccd, h1fy27=dict(rev_bn=H1_REV, fcf_bn=H1_FCF), vendor_fin_deducted_m=VENDOR_FIN,
           scenarios={k: dict(prob=SCEN[k]['prob'], why=SCEN[k]['why'], fy27_rev=SCEN[k]['fy27_rev'], growth_fy28_31=SCEN[k]['g'], fcf_margin_fy28_31=SCEN[k]['m'],
                              terminal_fcf_margin=SCEN[k]['tm'], h2fy27_fcf=SCEN[k]['h2_fcf'], rev=[round(x, 1) for x in res[k]['rev']],
                              fcf=[round(x, 1) for x in res[k]['fcf']], fcff=[round(x, 1) for x in res[k]['fcff']], ev_bn=res[k]['ev'],
                              value_today=res[k]['ps'], target_12m=tgt12[k], upside_12m=tgt12[k] / PX - 1, tv_share_of_ev=res[k]['tv_share']) for k in SCEN},
           prob_weighted_today=pw, prob_weighted_12m=pw12, prob_weighted_12m_upside=pw12 / PX - 1, sensitivity_prob_weighted_today=sens.round(1).to_dict(),
           reverse_dcf=rdcf, assumptions=dict(ERP=ERP, TAX=TAX, G_TERM=G_TERM, probs={k: SCEN[k]['prob'] for k in SCEN},
           ampere_tax=TAX_NG, beta='Blume-adjusted 2Y weekly vs SPX (TA engine)', vendor_financing='$25bn planned supplier financing deducted as debt-like',
           scenario_paths='revenue growth, FCF margins, probabilities = analyst ASSUMPTIONS anchored to company guidance 14/12/2026'))
json.dump(out, open('out/m6_valuation.json', 'w'), indent=1, default=float)
pd.set_option('display.width', 250); pd.set_option('display.max_colwidth', 70)
f4 = lambda x: round(float(x), 4) if isinstance(x, (int, float, np.floating)) else str(x)
print('CURRENT', json.dumps(cur, default=f4))
print('HIST', json.dumps(hist, default=str))
print(P.drop(columns=['why']).to_string())
print('PEER MEDIAN', pm.round(3).to_dict())
print('WACC', json.dumps(waccd, default=f4))
print('H1 FY27', H1_REV, H1_FCF)
for k in SCEN:
    print(k, 'fy27rev', round(SCEN[k]['fy27_rev'], 1), 'today', round(res[k]['ps'], 2), '12m', round(tgt12[k], 2), 'EV', round(res[k]['ev'], 1), 'TV%', round(res[k]['tv_share'], 2),
          'rev', [round(x) for x in res[k]['rev']], 'fcff', [round(x, 1) for x in res[k]['fcff']])
print('prob-weighted today', round(pw, 2), '12m', round(pw12, 2), 'upside12m', round(pw12 / PX - 1, 3))
print(sens.round(1).to_string())
print('RDCF', json.dumps(rdcf, default=f4))
