"""Peer LTM fundamentals from SEC XBRL companyfacts (Tier 1). Prices: IBKR prior close 15/12/2026 (Tier 2)."""
import sys, json
sys.path.insert(0, '.')
import pandas as pd, numpy as np
from xbrl import load, flow_series, instant_series, facts

TAGS = {
 'revenue': ['RevenueFromContractWithCustomerExcludingAssessedTax', 'Revenues', 'SalesRevenueNet'],
 'op_income': ['OperatingIncomeLoss'],
 'net_income': ['NetIncomeLoss'],
 'da': ['DepreciationDepletionAndAmortization', 'DepreciationAmortizationAndOther', 'DepreciationAndAmortization', 'DepreciationAmortizationAndAccretionNet'],
 'cfo': ['NetCashProvidedByUsedInOperatingActivities'],
 'capex': ['PaymentsToAcquirePropertyPlantAndEquipment', 'PaymentsToAcquireProductiveAssets'],
 'sbc': ['ShareBasedCompensation', 'AllocatedShareBasedCompensationExpense'],
}
def ltm(d, tags):
    q, a = flow_series(d, tags, 'USD')
    q = q.sort_index()
    if len(q) < 4: return np.nan, None, None
    last4 = q.iloc[-4:]
    # require contiguous quarters
    span = (last4.index[-1] - last4.index[0]).days
    if span > 290: return np.nan, None, None
    return float(last4.sum()) / 1e6, last4.index[-1].date().isoformat(), float(q.iloc[-8:-4].sum()) / 1e6 if len(q) >= 8 else np.nan

def latest_instant(d, tags, unit='USD', tax='us-gaap'):
    s = instant_series(d, tags, unit, tax)
    if s.empty: return np.nan, None
    return float(s.iloc[-1]) / 1e6, s.index[-1].date().isoformat()

def debt_cash(d):
    # total debt: prefer explicit current+noncurrent pairs, else LongTermDebt (incl. current)
    parts = {}
    for k, tags in {
        'ltd_total': ['LongTermDebt'],
        'ltd_nc': ['LongTermDebtNoncurrent', 'LongTermNotesAndLoans', 'LongTermDebtAndCapitalLeaseObligations'],
        'ltd_cur': ['LongTermDebtCurrent', 'DebtCurrent', 'NotesPayableCurrent', 'LongTermDebtAndCapitalLeaseObligationsCurrent'],
        'st_borrow': ['ShortTermBorrowings', 'CommercialPaper'],
        'cash': ['CashAndCashEquivalentsAtCarryingValue', 'CashCashEquivalentsRestrictedCashAndRestrictedCashEquivalents'],
        'sti': ['ShortTermInvestments', 'MarketableSecuritiesCurrent', 'AvailableForSaleSecuritiesDebtSecuritiesCurrent'],
    }.items():
        parts[k] = latest_instant(d, tags)
    return parts

def shares_out(d):
    s = instant_series(d, ['EntityCommonStockSharesOutstanding'], 'shares', 'dei')
    if s.empty: return np.nan, None
    # dei cover value may be split across classes on same date -> sum same-date values
    f = facts(d, 'EntityCommonStockSharesOutstanding', 'shares', 'dei')
    f = f[f.end == f.end.max()]
    f = f.sort_values('filed').drop_duplicates(subset=['frame'] if 'frame' in f else None, keep='last')
    return float(f[f.filed == f.filed.max()].val.sum()) / 1e6, f.end.max().date().isoformat()

if __name__ == '__main__':
    out = {}
    for t in ['ORCL', 'MSFT', 'AMZN', 'IBM', 'CRM', 'CRWV']:
        d = load(f'data/sec_companyfacts_{t.lower() if t=="ORCL" else t}.json')
        row = {}
        for k, tags in TAGS.items():
            v, end, prior = ltm(d, tags)
            row[k] = v; row[k + '_end'] = end; row[k + '_prior4'] = prior
        q, a = flow_series(d, ['EarningsPerShareDiluted'], 'USD/shares')
        q = q.sort_index(); row['eps_ltm'] = float(q.iloc[-4:].sum()) if len(q) >= 4 else np.nan
        dc = debt_cash(d)
        for k, (v, e) in dc.items(): row[k] = v; row[k + '_asof'] = e
        so, soe = shares_out(d); row['shares_out'] = so; row['shares_asof'] = soe
        out[t] = row
    df = pd.DataFrame(out).T
    df.to_csv('out/peers_raw.csv')
    pd.set_option('display.width', 250); pd.set_option('display.max_columns', 50)
    print(df[['revenue','revenue_end','revenue_prior4','op_income','net_income','da','cfo','capex','eps_ltm','shares_out','shares_asof']].to_string())
    print(df[['ltd_total','ltd_total_asof','ltd_nc','ltd_nc_asof','ltd_cur','ltd_cur_asof','st_borrow','st_borrow_asof','cash','cash_asof','sti','sti_asof']].to_string())
