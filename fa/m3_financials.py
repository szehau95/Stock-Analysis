"""M3/M4: Financial deep dive + earnings-quality metrics for ORCL from SEC XBRL companyfacts (Tier 1).
Outputs: out/m3_annual.csv, out/m3_quarterly.csv, out/m3_balance.csv, out/m3_metrics.json
"""
import json, sys
sys.path.insert(0, '.')
import pandas as pd, numpy as np
from xbrl import load, flow_series, instant_series, fiscal_label

d = load('data/sec_companyfacts_orcl.json')
F = {
 'revenue': ['RevenueFromContractWithCustomerExcludingAssessedTax', 'Revenues'],
 'op_income': ['OperatingIncomeLoss'],
 'net_income': ['NetIncomeLoss'],
 'ni_common': ['NetIncomeLossAvailableToCommonStockholdersDiluted'],
 'rnd': ['ResearchAndDevelopmentExpense'],
 'snm': ['SellingAndMarketingExpense'],
 'gna': ['GeneralAndAdministrativeExpense'],
 'amort': ['AmortizationOfIntangibleAssets'],
 'restructuring': ['RestructuringCharges'],
 'interest': ['InterestExpense'],
 'tax': ['IncomeTaxExpenseBenefit'],
 'pretax': ['IncomeLossFromContinuingOperationsBeforeIncomeTaxesExtraordinaryItemsNoncontrollingInterest', 'IncomeLossFromContinuingOperationsBeforeIncomeTaxesMinorityInterestAndIncomeLossFromEquityMethodInvestments'],
 'nonop_other': ['OtherNonoperatingIncomeExpense', 'NonoperatingIncomeExpense'],
 'cfo': ['NetCashProvidedByUsedInOperatingActivities'],
 'cfi': ['NetCashProvidedByUsedInInvestingActivities'],
 'capex': ['PaymentsToAcquirePropertyPlantAndEquipment'],
 'sbc': ['ShareBasedCompensation'],
 'dep': ['Depreciation'],
 'buyback': ['PaymentsForRepurchaseOfCommonStock'],
 'dividends': ['PaymentsOfDividendsCommonStock', 'PaymentsOfDividends'],
 'eq_issued': ['ProceedsFromIssuanceOfCommonStock'],
 'debt_issued': ['ProceedsFromIssuanceOfSeniorLongTermDebt', 'ProceedsFromIssuanceOfLongTermDebt'],
 'debt_repaid': ['RepaymentsOfDebt', 'RepaymentsOfSeniorDebt', 'RepaymentsOfLongTermDebt'],
 'cust_deposits': ['ProceedsFromDepositsFromCustomers'],
 'd_ar': ['IncreaseDecreaseInAccountsReceivable'],
 'gain_inv': ['GainLossOnInvestments'],
}
PS = {'eps_dil': ['EarningsPerShareDiluted'], 'dps': ['CommonStockDividendsPerShareCashPaid', 'CommonStockDividendsPerShareDeclared']}
SH = {'dil_shares': ['WeightedAverageNumberOfDilutedSharesOutstanding']}
I = {
 'cash': ['CashAndCashEquivalentsAtCarryingValue'],
 'mkt_sec': ['AvailableForSaleSecuritiesDebtSecuritiesCurrent', 'MarketableSecuritiesCurrent'],
 'ar': ['AccountsReceivableNetCurrent'],
 'inventory': ['InventoryNet'],
 'assets': ['Assets'],
 'equity': ['StockholdersEquity'],
 'debt_cur': ['NotesPayableCurrent', 'DebtCurrent'],
 'debt_nc': ['LongTermNotesAndLoans', 'LongTermDebtNoncurrent'],
 'op_lease': ['OperatingLeaseLiability'],
 'fin_lease': ['FinanceLeaseLiability'],
 'ppe': ['PropertyPlantAndEquipmentNet'],
 'cip': ['ConstructionInProgressGross'],
 'def_rev_cur': ['ContractWithCustomerLiabilityCurrent'],
 'def_rev_nc': ['ContractWithCustomerLiabilityNoncurrent'],
 'rpo': ['RevenueRemainingPerformanceObligation'],
 'goodwill': ['Goodwill'],
 'intang': ['IntangibleAssetsNetExcludingGoodwill', 'FiniteLivedIntangibleAssetsNet'],
 'pref': ['PreferredStockValue'],
 'purch_oblig': ['UnrecordedUnconditionalPurchaseObligationBalanceSheetAmount'],
 'ap': ['AccountsPayableCurrent'],
}
qd, ad = {}, {}
for k, tags in F.items():
    q, a = flow_series(d, tags, 'USD'); qd[k] = q / 1e6; ad[k] = a / 1e6
for k, tags in PS.items():
    q, a = flow_series(d, tags, 'USD/shares', derive=(k=='eps_dil')); qd[k] = q; ad[k] = a
for k, tags in SH.items():
    q, a = flow_series(d, tags, 'shares', derive=False); qd[k] = q / 1e6; ad[k] = a / 1e6
Q = pd.DataFrame(qd).sort_index(); A = pd.DataFrame(ad).sort_index()
B = pd.DataFrame({k: instant_series(d, t, 'USD') / 1e6 for k, t in I.items()})
B['shares_out'] = instant_series(d, ['CommonStockSharesOutstanding'], 'shares') / 1e6
B = B.sort_index()
# EPS & shares: quarters derived by differencing are invalid for per-share/weighted items -> keep only reported 3M values
for k, tags in {**PS, **SH}.items():
    pass
Q.index = [x for x in Q.index]
# Restrict windows
Aw = A.loc['2021-05-31':].copy()
Qw = Q.loc['2024-08-31':].copy()
def enrich(T):
    T = T.copy()
    T['amort'] = T['amort'].fillna(0)
    T['d_and_a'] = T['dep'] + T['amort']
    T['ebitda'] = T['op_income'] + T['d_and_a']
    T['ebitda_adj'] = T['ebitda'] + T['sbc'] + T['restructuring'].fillna(0)
    T['opm'] = T['op_income'] / T['revenue']
    T['fcf'] = T['cfo'] - T['capex']
    T['fcf_margin'] = T['fcf'] / T['revenue']
    T['fcf_conv'] = T['fcf'] / T['net_income']
    T['capex_pct_rev'] = T['capex'] / T['revenue']
    T['sbc_pct_rev'] = T['sbc'] / T['revenue']
    T['int_cover'] = T['op_income'] / T['interest']
    T['tax_rate'] = T['tax'] / (T['net_income'] + T['tax'])
    return T
Aw = enrich(Aw); Qw = enrich(Qw)
Aw['rev_growth'] = Aw['revenue'].pct_change()
Aw['op_growth'] = Aw['op_income'].pct_change()
Aw['eps_growth'] = Aw['eps_dil'].pct_change()
Qw['rev_yoy'] = Qw['revenue'] / Qw['revenue'].shift(4) - 1
Qw['op_yoy'] = Qw['op_income'] / Qw['op_income'].shift(4) - 1
# LTM = last 4 reported quarters
last4 = Qw.iloc[-4:]
flow_cols = ['revenue','op_income','net_income','rnd','snm','gna','amort','restructuring','interest','tax','cfo','cfi','capex','sbc','dep','buyback','dividends','eq_issued','debt_issued','cust_deposits','d_and_a','ebitda','ebitda_adj','fcf']
ltm = last4[flow_cols].sum(min_count=1)
prior4 = Qw.iloc[-8:-4][flow_cols].sum(min_count=1)
ltm['eps_dil'] = last4['eps_dil'].sum()
ltm['dil_shares'] = last4['dil_shares'].dropna().iloc[-1]  # latest reported quarter diluted WASO
ltm['opm'] = ltm['op_income']/ltm['revenue']; ltm['fcf_margin']=ltm['fcf']/ltm['revenue']; ltm['fcf_conv']=ltm['fcf']/ltm['net_income']
ltm['capex_pct_rev']=ltm['capex']/ltm['revenue']; ltm['sbc_pct_rev']=ltm['sbc']/ltm['revenue']; ltm['int_cover']=ltm['op_income']/ltm['interest']
ltm['tax_rate']=ltm['tax']/(ltm['net_income']+ltm['tax'])
ltm['rev_growth'] = ltm['revenue']/prior4['revenue']-1
ltm['op_growth'] = ltm['op_income']/prior4['op_income']-1
ltm['eps_growth'] = ltm['eps_dil']/Qw.iloc[-8:-4]['eps_dil'].sum()-1
# Balance sheet at FY ends + latest
bs_dates = [x for x in B.index if (x.month==5 and x.year>=2022)] + [B.index[-1]]
Bw = B.loc[bs_dates].copy()
Bw['mkt_sec'] = Bw['mkt_sec'].fillna(0)
Bw['cash_total'] = Bw['cash'] + Bw['mkt_sec']
Bw['debt'] = Bw['debt_cur'].fillna(0) + Bw['debt_nc'].fillna(0)
Bw['net_debt'] = Bw['debt'] - Bw['cash_total']
Bw['net_debt_incl_leases'] = Bw['net_debt'] + Bw['op_lease'].fillna(0) + Bw['fin_lease'].fillna(0)
# Net debt / EBITDA using matching period EBITDA (FY for FY ends, LTM for latest)
eb = {}
for dt in Bw.index:
    if dt in Aw.index: eb[dt] = Aw.loc[dt,'ebitda']
    else: eb[dt] = ltm['ebitda']
Bw['ebitda_period'] = pd.Series(eb)
Bw['nd_ebitda'] = Bw['net_debt']/Bw['ebitda_period']
Bw['nd_lease_ebitda'] = Bw['net_debt_incl_leases']/Bw['ebitda_period']
# Returns: ROE DuPont and ROIC (NOPAT / avg invested capital)
def roic_row(ni, rev, opi, taxr, dt, prev_dt):
    ic = lambda x: B.loc[x,'equity'] + (B.loc[x,'debt_cur'] if not np.isnan(B.loc[x,'debt_cur']) else 0) + B.loc[x,'debt_nc'] - B.loc[x,'cash'] - (B.loc[x,'mkt_sec'] if not np.isnan(B.loc[x,'mkt_sec']) else 0)
    avg_ic = (ic(dt)+ic(prev_dt))/2
    nopat = opi*(1-taxr)
    avg_eq = (B.loc[dt,'equity']+B.loc[prev_dt,'equity'])/2
    avg_assets = (B.loc[dt,'assets']+B.loc[prev_dt,'assets'])/2
    return dict(roic=nopat/avg_ic, roe=ni/avg_eq, npm=ni/rev, asset_turn=rev/avg_assets, lev=avg_assets/avg_eq, avg_eq=avg_eq, avg_ic=avg_ic, nopat=nopat)
ret = {}
fy_ends = [x for x in Aw.index]
for dt in fy_ends:
    prev = pd.Timestamp(year=dt.year-1, month=5, day=31)
    if prev in B.index and dt in B.index:
        r = Aw.loc[dt]; ret[dt.date().isoformat()] = roic_row(r.net_income, r.revenue, r.op_income, 0.21 if not (0<r.tax_rate<0.4) else r.tax_rate, dt, prev)
latest = B.index[-1]; prev_ltm = B.index[-5]
ret['LTM'] = roic_row(ltm.net_income, ltm.revenue, ltm.op_income, ltm.tax_rate, latest, prev_ltm)
R = pd.DataFrame(ret).T
# Earnings-quality: accruals ratio (cash-flow method) = (NI - CFO - CFI)/avg NOA approx; simple (NI-CFO)/avg assets
eq = {}
for dt in fy_ends:
    prev = pd.Timestamp(year=dt.year-1, month=5, day=31)
    if prev in B.index:
        r = Aw.loc[dt]; avgA=(B.loc[dt,'assets']+B.loc[prev,'assets'])/2
        eq[dt.date().isoformat()] = dict(accruals_simple=(r.net_income-r.cfo)/avgA, accruals_cf=(r.net_income-r.cfo-r.cfi)/avgA)
avgA=(B.loc[latest,'assets']+B.loc[prev_ltm,'assets'])/2
eq['LTM'] = dict(accruals_simple=(ltm.net_income-ltm.cfo)/avgA, accruals_cf=(ltm.net_income-ltm.cfo-ltm.cfi)/avgA)
EQ = pd.DataFrame(eq).T
# DSO by quarter: AR / quarterly revenue * 91
dso = (B['ar'].reindex(Qw.index) / Qw['revenue'] * 91).rename('dso')
# Dilution: diluted share CAGR FY21->FY26, and YoY share count
sh = Aw['dil_shares']
shares_cagr_5y = (sh.iloc[-1]/sh.iloc[0])**(1/(len(sh)-1))-1
os_yoy = B['shares_out'].iloc[-1]/B['shares_out'].iloc[-5]-1
out = dict(
  as_of_quarter=fiscal_label(Qw.index[-1]), latest_bs=str(latest.date()),
  ltm=ltm.round(4).to_dict(), shares_cagr_fy21_fy26=shares_cagr_5y, shares_out_yoy=os_yoy,
  shares_out_latest=B['shares_out'].iloc[-1],
)
Aw.index=[f"FY{str(x.year)[2:]}" for x in Aw.index]
Qw.index=[fiscal_label(x) for x in Qw.index]
Bw.index=[(f"FY{str(x.year)[2:]}" if x.month==5 else fiscal_label(x)) for x in Bw.index]
Aw.to_csv('out/m3_annual.csv'); Qw.to_csv('out/m3_quarterly.csv'); Bw.to_csv('out/m3_balance.csv'); R.to_csv('out/m3_returns.csv'); EQ.to_csv('out/m4_accruals.csv')
dso.index=[fiscal_label(x) for x in dso.index]; dso.to_csv('out/m4_dso.csv')
json.dump(out, open('out/m3_metrics.json','w'), indent=1, default=float)
pd.set_option('display.width', 250); pd.set_option('display.max_columns', 40)
cols=['revenue','rev_growth','op_income','opm','net_income','eps_dil','eps_growth','dil_shares','d_and_a','ebitda','sbc','sbc_pct_rev','cfo','capex','capex_pct_rev','fcf','fcf_margin','fcf_conv','interest','int_cover','tax_rate','restructuring','buyback','dividends','eq_issued']
print(Aw[[c for c in cols if c in Aw]].T.round(3).to_string())
print('\nLTM'); print(ltm[[c for c in cols if c in ltm]].round(3).to_string())
qc=['revenue','rev_yoy','op_income','opm','op_yoy','net_income','eps_dil','dil_shares','dep','ebitda','cfo','capex','fcf','sbc','interest','tax_rate','restructuring','cust_deposits','eq_issued','debt_issued','gain_inv']
print(Qw[[c for c in qc if c in Qw]].T.round(3).to_string())
print(Bw.T.round(2).to_string()); print(R.round(3).to_string()); print(EQ.round(4).to_string()); print(dso.round(1).to_string()); print(json.dumps(out, default=float)[:600])
