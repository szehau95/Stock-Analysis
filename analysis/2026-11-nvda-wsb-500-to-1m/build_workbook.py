#!/usr/bin/env python3
"""
Build pnl_workbook.xlsx - the same replication as pnl_replicate.py, but as live spreadsheet formulas
(Excel / Google Sheets / LibreOffice). Inputs are read from data/*.csv so the CSVs stay the single source.

    python3 build_workbook.py            # writes pnl_workbook.xlsx (formulas have no cached values until
                                         # opened in a spreadsheet app or recalculated with LibreOffice)
Colour code: blue = hard-coded input, black = formula, green = link to another sheet,
yellow fill = key assumption / inferred value you may want to change.
"""
from __future__ import annotations

import csv
from datetime import datetime
from pathlib import Path

from openpyxl import Workbook
from openpyxl.comments import Comment
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

HERE = Path(__file__).resolve().parent
DATA = HERE / "data"
OUT = HERE / "pnl_workbook.xlsx"

F = "Arial"
BLUE = Font(name=F, color="0000FF")
BLACK = Font(name=F, color="000000")
GREEN = Font(name=F, color="008000")
BOLD = Font(name=F, bold=True)
TITLE = Font(name=F, bold=True, size=14)
ITAL = Font(name=F, italic=True, color="555555")
YELLOW = PatternFill("solid", fgColor="FFFF00")
HEAD = PatternFill("solid", fgColor="D9E1F2")
WRAP = Alignment(wrap_text=True, vertical="top")

USD = '$#,##0;($#,##0);"-"'
USD2 = '$#,##0.00;($#,##0.00);"-"'
PCT = '#,##0.0%;(#,##0.0%);"-"'
MULTX = '#,##0.00"x"'
DT = "yyyy-mm-dd hh:mm"
DATE = "yyyy-mm-dd"
PX = "0.00"


def put(ws, ref, value, font=BLACK, fmt=None, fill=None, comment=None):
    c = ws[ref]
    c.value = value
    c.font = font
    if fmt:
        c.number_format = fmt
    if fill:
        c.fill = fill
    if comment:
        c.comment = Comment(comment, "replication")
    return c


def header(ws, row, labels, widths=None):
    for i, lab in enumerate(labels, start=1):
        c = ws.cell(row=row, column=i, value=lab)
        c.font = BOLD
        c.fill = HEAD
        c.alignment = Alignment(wrap_text=True, vertical="center")
    if widths:
        for i, w in enumerate(widths, start=1):
            ws.column_dimensions[get_column_letter(i)].width = w


def read_csv(name):
    with open(DATA / name, newline="") as f:
        return list(csv.DictReader(f))


# ------------------------------------------------------------------------------------------------
wb = Workbook()

# ---------------- README ----------------
ws = wb.active
ws.title = "README"
ws.column_dimensions["A"].width = 120
lines = [
    ("NVDA options run: $500 -> ~$1.04M (r/wallstreetbets post 1y5anxn, u/Outrageous-Voice1459, 25 Nov 2026)", TITLE),
    ("Same calculations as pnl_replicate.py, as live formulas. Change a blue input and everything downstream updates.", ITAL),
    ("", BLACK),
    ("Sheets", BOLD),
    ("Inputs - contract multiplier, risk-free rate, starting capital, fee lever.", BLACK),
    ("Legs - the three itemised trades: cost, proceeds, premium per share, P&L, return, multiple, breakeven, fees.", BLACK),
    ("Account - cash/positions/equity roll-forward over every reported cash flow and balance; P&L attribution; compounding chain.", BLACK),
    ("NVDA_Daily - IBKR daily bars, gaps, daily returns, realised volatility.", BLACK),
    ("Checks - Black-Scholes plausibility checks: implied vol, delta, risk-neutral P(ITM) for each scenario.", BLACK),
    ("IV_Solver - the bisection that solves each implied vol (35 halvings of [0.0001, 10]); one row per Checks row.", BLACK),
    ("", BLACK),
    ("Colour code", BOLD),
    ("Blue text = hard-coded input (from the press reports or IBKR). Black = formula. Green = link to another sheet.", BLACK),
    ("Yellow fill = key assumption or INFERRED value (e.g. the $140 call strike) - change these to test other readings.", BLACK),
    ("", BLACK),
    ("What to edit", BOLD),
    ("If you get the exact fills from the Reddit screenshots: Legs!D:H (strike, expiry, contracts, cost, proceeds) and Account!F (amounts).", BLACK),
    ("Example: if the calls were really the $139 strike, type 139 in Legs!D6 - the Checks sheet re-solves every implied vol.", BLACK),
    ("", BLACK),
    ("Status of the numbers", BOLD),
    ("Reported = printed in press coverage of the post (the Reddit page itself could not be fetched). Derived = arithmetic on reported numbers.", BLACK),
    ("Inferred = not reported; chosen because it is the only value consistent with the reported numbers plus IBKR market data.", BLACK),
    ("The call trade ($19,000 -> +$376,900) is the only leg Bloomberg says matched a real exchange print; all other legs are unverified claims.", BLACK),
    ("", BLACK),
    ("Sources", BOLD),
    ("Lapaas Voice 26-Nov-2026 (trade-by-trade figures); Univest 27-Nov-2026 (Huang dates, NVDA levels); Notebookcheck 25-Nov-2026, "
     "Basic Tutorials 26-Nov-2026, Tyrian Trade 25-Nov-2026, GSMGoTech 28-Nov-2026, CNBC TV18 24-Nov-2026 (call trade, citing Bloomberg "
     "24-Nov-2026); NDTV Profit on X; Finexus 25-Nov-2026 and Bazzly 27-Nov-2026 (post title/date/score). Market data: Interactive Brokers "
     "historical bars. Full links in README.md.", BLACK),
]
for i, (text, font) in enumerate(lines, start=1):
    c = ws.cell(row=i, column=1, value=text)
    c.font = font
    c.alignment = Alignment(wrap_text=True)

# ---------------- Inputs ----------------
wi = wb.create_sheet("Inputs")
wi.column_dimensions["A"].width = 48
wi.column_dimensions["B"].width = 14
wi.column_dimensions["C"].width = 70
put(wi, "A1", "Inputs & assumptions", TITLE)
header(wi, 2, ["Item", "Value", "Note"])
inputs = [
    ("Contract multiplier (shares per contract)", 100, "0", None, "US equity options: 1 contract = 100 shares"),
    ("Risk-free rate (annual, continuous)", 0.04, "0.00%", YELLOW, "Assumption; immaterial for options with days to expiry"),
    ("Days per year (time to expiry)", 365, "0", None, "Calendar-time convention: T = (expiry - valuation) / 365"),
    ("Starting capital ($)", 500, USD, None, "Reported starting stake (Lapaas Voice, Univest, NDTV Profit)"),
    ("Fee per contract, per side ($)", 0, USD2, YELLOW, "Scenario lever: 0 = zero-commission broker, 0.65 = typical full-service commission"),
    ("Trading days per year (vol annualisation)", 252, "0", None, "Realised vol = stdev(daily log returns) x sqrt(252)"),
]
for r, (lab, val, fmt, fill, note) in enumerate(inputs, start=3):
    put(wi, f"A{r}", lab)
    put(wi, f"B{r}", val, BLUE, fmt, fill)
    put(wi, f"C{r}", note, ITAL)
MULT, RATE, DAYS, START, FEE, TDAYS = ("Inputs!$B$3", "Inputs!$B$4", "Inputs!$B$5", "Inputs!$B$6",
                                       "Inputs!$B$7", "Inputs!$B$8")

# ---------------- Legs ----------------
wl = wb.create_sheet("Legs")
put(wl, "A1", "Itemised trades - P&L per leg", TITLE)
put(wl, "A2", "$ amount = contracts x premium per share x 100.  P&L = proceeds - cost.  Return = P&L / cost.  "
               "Multiple = proceeds / cost.  Breakeven at expiry = strike + premium (call) or strike - premium (put).", ITAL)
header(wl, 4, ["Leg", "Trade", "Right", "Strike", "Expiry", "Contracts", "Cost ($)", "Proceeds ($)",
               "Premium paid ($/sh)", "Premium received ($/sh)", "Realised P&L ($)", "Return", "Multiple",
               "Breakeven at expiry", "Fees ($)", "P&L after fees ($)", "Status / source"],
       [6, 30, 7, 9, 12, 11, 13, 13, 12, 12, 14, 11, 10, 12, 11, 14, 70])
legs = [
    ("A", "Opening NVDA puts ($500 stake)", "P", None, None, None, 500, 20000,
     "Reported: $500 -> ~$20,000 (Lapaas). Strike, expiry, size and timing not reported."),
    ("C", "145 NVDA calls, 25-Nov expiry", "C", 140, datetime(2026, 11, 25), 145, 19000, 395900,
     "Cost $19,000 reported (Bloomberg via Notebookcheck/Tyrian); 145 contracts + 25-Nov expiry (Lapaas); "
     "proceeds = cost + $376,900 reported profit. STRIKE $140 IS INFERRED (see Checks)."),
    ("E", "5,000 NVDA $135 puts", "P", 135, None, 5000, 360000, 740000,
     "Reported (Lapaas): ~$360,000 for 5,000 x $135 puts, sold ~$740,000 on 25-Nov. Expiry not reported "
     "(27-Nov fits best, see Checks)."),
]
for i, (leg, desc, right, k, exp, n, cost, proc, note) in enumerate(legs):
    r = 5 + i
    put(wl, f"A{r}", leg, BLUE)
    put(wl, f"B{r}", desc, BLUE)
    put(wl, f"C{r}", right, BLUE)
    if k is not None:
        put(wl, f"D{r}", k, BLUE, "0.00", YELLOW if leg == "C" else None,
            "INFERRED, not reported: the only strike consistent with $27.30 at the $167.04 open" if leg == "C" else None)
    if exp is not None:
        put(wl, f"E{r}", exp, BLUE, DATE)
    if n is not None:
        put(wl, f"F{r}", n, BLUE, "#,##0")
    put(wl, f"G{r}", cost, BLUE, USD)
    put(wl, f"H{r}", proc, BLUE, USD)
    put(wl, f"I{r}", f'=IF(F{r}="","n/a",G{r}/(F{r}*{MULT}))', fmt=USD2)
    put(wl, f"J{r}", f'=IF(F{r}="","n/a",H{r}/(F{r}*{MULT}))', fmt=USD2)
    put(wl, f"K{r}", f"=H{r}-G{r}", fmt=USD)
    put(wl, f"L{r}", f"=K{r}/G{r}", fmt=PCT)
    put(wl, f"M{r}", f"=H{r}/G{r}", fmt=MULTX)
    put(wl, f"N{r}", f'=IF(OR(D{r}="",F{r}=""),"n/a",IF(C{r}="C",D{r}+I{r},D{r}-I{r}))', fmt=USD2)
    put(wl, f"O{r}", f'=IF(F{r}="",0,2*F{r}*{FEE})', fmt=USD)
    put(wl, f"P{r}", f"=K{r}-O{r}", fmt=USD)
    put(wl, f"Q{r}", note, ITAL)
    wl[f"Q{r}"].alignment = WRAP
put(wl, "B8", "Total itemised", BOLD)
for col in "GHKOP":
    put(wl, f"{col}8", f"=SUM({col}5:{col}7)", BOLD, USD)
put(wl, "L8", "=K8/G8", BOLD, PCT)

put(wl, "A11", "Call leg rounded to the $0.01 option tick (shows the headline $19,000 / $376,900 are rounded)", BOLD)
rows = [
    ("Entry premium ($/sh)", "=ROUND(I6,2)", USD2),
    ("Exit premium ($/sh)", "=ROUND(J6,2)", USD2),
    ("Contracts", "=F6", "#,##0"),
    ("Cost ($)", f"=B12*B14*{MULT}", USD),
    ("Proceeds ($)", f"=B13*B14*{MULT}", USD),
    ("P&L ($)", "=B16-B15", USD),
    ("Return", "=B17/B15", "#,##0.00%"),
]
for j, (lab, f, fmt) in enumerate(rows, start=12):
    put(wl, f"A{j}", lab)
    put(wl, f"B{j}", f, fmt=fmt)
wl.column_dimensions["A"].width = 22

# ---------------- Account ----------------
wa = wb.create_sheet("Account")
put(wa, "A1", "Account roll-forward ($500 -> ~$1.04M)", TITLE)
put(wa, "A2", "Cash: START = amount; BUY -amount; SELL +amount; CHECKPOINT adds (reported balance - modelled equity) = "
               "un-itemised P&L.  Open option mark: BUY/MARK set it, SELL clears it (one position open at a time).  "
               "Equity = cash + open option mark.", ITAL)
header(wa, 4, ["Seq", "Date", "Time ET", "Event", "Leg", "Amount ($)", "Cash ($)", "Open option mark ($)",
               "Equity ($)", "Change ($)", "Equity / start", "Status", "Note"],
       [6, 12, 9, 13, 6, 13, 13, 14, 13, 13, 12, 22, 90])
ledger = read_csv("ledger.csv")
first = 5
for i, row in enumerate(ledger):
    r = first + i
    put(wa, f"A{r}", int(row["seq"]), BLUE)
    put(wa, f"B{r}", datetime.strptime(row["date"], "%Y-%m-%d"), BLUE, DATE)
    put(wa, f"C{r}", row["time_et"] or None, BLUE)
    put(wa, f"D{r}", row["event"], BLUE)
    put(wa, f"E{r}", row["leg"] or None, BLUE)
    if row["event"] == "START":
        put(wa, f"F{r}", f"={START}", GREEN, USD)
        put(wa, f"G{r}", f"=F{r}", fmt=USD)
        put(wa, f"H{r}", 0, BLUE, USD)
        put(wa, f"J{r}", None)
    else:
        put(wa, f"F{r}", float(row["amount_usd"]), BLUE, USD)
        p = r - 1
        put(wa, f"G{r}", f'=G{p}+IF(D{r}="SELL",F{r},IF(D{r}="BUY",-F{r},IF(D{r}="CHECKPOINT",F{r}-I{p},0)))', fmt=USD)
        put(wa, f"H{r}", f'=IF(OR(D{r}="BUY",D{r}="MARK"),F{r},IF(D{r}="SELL",0,H{p}))', fmt=USD)
        put(wa, f"J{r}", f"=I{r}-I{p}", fmt=USD)
    put(wa, f"I{r}", f"=G{r}+H{r}", fmt=USD)
    put(wa, f"K{r}", f"=I{r}/$I${first}", fmt='#,##0"x"')
    put(wa, f"L{r}", f"amount {row['amount_status']}; timing {row['timing_status']}", ITAL)
    put(wa, f"M{r}", row["note"], ITAL)
last = first + len(ledger) - 1
row_of = {int(r["seq"]): first + i for i, r in enumerate(ledger)}

a0 = last + 3
put(wa, f"A{a0}", "Where the P&L came from (sum of equity changes per leg)", BOLD)
header(wa, a0 + 1, ["Leg", "Source of P&L", "P&L ($)", "Share of total"])
names = [("A", "Opening NVDA puts ($500 stake)"), ("B", "Un-itemised trading, 12-20 Nov"),
         ("C", "145 NVDA 25-Nov calls"), ("D", "Un-itemised / unexplained, 23-24 Nov"), ("E", "5,000 NVDA $135 puts")]
for j, (leg, desc) in enumerate(names):
    r = a0 + 2 + j
    put(wa, f"A{r}", leg, BLUE)
    put(wa, f"B{r}", desc)
    put(wa, f"C{r}", f"=SUMIFS($J${first}:$J${last},$E${first}:$E${last},A{r})", fmt=USD)
    put(wa, f"D{r}", f"=C{r}/$C${a0 + 7}", fmt=PCT)
tot = a0 + 7
put(wa, f"B{tot}", "Total", BOLD)
put(wa, f"C{tot}", f"=SUM(C{a0 + 2}:C{a0 + 6})", BOLD, USD)
put(wa, f"D{tot}", f"=SUM(D{a0 + 2}:D{a0 + 6})", BOLD, PCT)
put(wa, f"B{tot + 1}", "Check: total - (final equity - start), should be 0")
put(wa, f"C{tot + 1}", f"=C{tot}-(I{last}-I{first})", fmt=USD)

c0 = tot + 4
put(wa, f"A{c0}", "Compounding chain (equity after / equity before)", BOLD)
header(wa, c0 + 1, ["Leg", "From seq", "To seq", "Equity before ($)", "Equity after ($)", "Stage multiple", "Cumulative"])
stages = [("A", 0, 2), ("B", 2, 3), ("B", 3, 4), ("C", 4, 6), ("D", 6, 7), ("E", 7, 10)]
for j, (leg, s0, s1) in enumerate(stages):
    r = c0 + 2 + j
    put(wa, f"A{r}", leg, BLUE)
    put(wa, f"B{r}", s0, BLUE)
    put(wa, f"C{r}", s1, BLUE)
    put(wa, f"D{r}", f"=I{row_of[s0]}", fmt=USD)
    put(wa, f"E{r}", f"=I{row_of[s1]}", fmt=USD)
    put(wa, f"F{r}", f"=E{r}/D{r}", fmt='0.0000"x"')
    put(wa, f"G{r}", f"=F{r}" if j == 0 else f"=G{r - 1}*F{r}", fmt='#,##0.0"x"')

# ---------------- NVDA_Daily ----------------
wd = wb.create_sheet("NVDA_Daily")
put(wd, "A1", "NVDA daily bars (Interactive Brokers, regular session)", TITLE)
header(wd, 3, ["Date", "Open", "High", "Low", "Close", "Volume", "Gap at open", "Close/close", "Log return"],
       [12, 10, 10, 10, 10, 14, 12, 12, 12])
daily = read_csv("nvda_daily_ibkr.csv")
d0 = 4
for i, d in enumerate(daily):
    r = d0 + i
    put(wd, f"A{r}", datetime.strptime(d["date"], "%Y-%m-%d"), BLUE, DATE)
    for col, key in zip("BCDE", ("open", "high", "low", "close")):
        put(wd, f"{col}{r}", float(d[key]), BLUE, PX)
    put(wd, f"F{r}", int(d["volume"]), BLUE, "#,##0")
    if i > 0:
        put(wd, f"G{r}", f"=B{r}/E{r - 1}-1", fmt=PCT)
        put(wd, f"H{r}", f"=E{r}/E{r - 1}-1", fmt=PCT)
        put(wd, f"I{r}", f"=LN(E{r}/E{r - 1})", fmt="0.0000")
row_by_date = {d["date"]: d0 + i for i, d in enumerate(daily)}
n20 = row_by_date["2026-11-20"]
s = d0 + len(daily) + 2
put(wd, f"A{s}", "Month-to-date 30-Oct close -> 20-Nov close", BOLD)
put(wd, f"E{s}", f"=E{n20}/E{row_by_date['2026-10-30']}-1", fmt=PCT)
put(wd, f"A{s + 1}", "Realised vol, 10 sessions to 20-Nov (annualised)", BOLD)
put(wd, f"E{s + 1}", f"=STDEV(I{n20 - 9}:I{n20})*SQRT({TDAYS})", fmt=PCT)
put(wd, f"A{s + 2}", "Realised vol, 15 sessions to 20-Nov (annualised)", BOLD)
put(wd, f"E{s + 2}", f"=STDEV(I{n20 - 14}:I{n20})*SQRT({TDAYS})", fmt=PCT)

# ---------------- Checks + IV_Solver ----------------
wc = wb.create_sheet("Checks")
put(wc, "A1", "Black-Scholes plausibility checks", TITLE)
put(wc, "A2", "Implied vol solved by bisection on IV_Solver. 'no solution' = premium below the option's zero-vol value "
               "(impossible at that NVDA level). T = (expiry - valuation) / 365.", ITAL)
header(wc, 4, ["ID", "Scenario", "Right", "NVDA (S)", "Strike (K)", "Valuation (ET)", "Expiry (ET)", "T (years)",
               "Premium ($/sh)", "Intrinsic", "Time value", "Implied vol", "BS price at IV", "Delta",
               "Risk-neutral P(ITM)", "Premium source / note"],
       [7, 44, 7, 10, 10, 17, 17, 10, 12, 10, 10, 11, 12, 9, 12, 60])
call_exit = "=Legs!J6"
call_entry = "=Legs!I6"
put_entry, put_exit = "=Legs!I7", "=Legs!J7"
put_mark = f"=Account!F{row_of[9]}/(Legs!F7*{MULT})"
CEXP = datetime(2026, 11, 25, 16, 0)
PEXP = {"25-Nov": datetime(2026, 11, 25, 16, 0), "27-Nov": datetime(2026, 11, 27, 13, 0),
        "4-Dec": datetime(2026, 12, 4, 16, 0)}
scen = []
for k in (135, 139, 140, 141, 142):
    lab = f"strike {k}" if k != 140 else "strike = Legs!D6 (inferred 140)"
    scen.append(("5a", f"Call exit at 23-Nov open, {lab}", "C", 167.04, k if k != 140 else "=Legs!D6",
                 datetime(2026, 11, 23, 9, 30), "=Legs!E6+TIME(16,0,0)", call_exit, "Legs exit premium"))
for lab, t, S in (("14:00", datetime(2026, 11, 20, 14, 0), 135.84), ("15:00", datetime(2026, 11, 20, 15, 0), 129.02),
                  ("15:30", datetime(2026, 11, 20, 15, 30), 128.28), ("15:59", datetime(2026, 11, 20, 15, 59), 126.03),
                  ("16:00 close", datetime(2026, 11, 20, 16, 0), 125.53)):
    scen.append(("5b", f"Call entry 20-Nov {lab}", "C", S, "=Legs!D6", t, "=Legs!E6+TIME(16,0,0)", call_entry,
                 "Legs entry premium"))
PUT_POINTS = [  # same 8 valuation points as pnl_replicate.py put_expiry_check (NVDA levels from IBKR bars)
    ("entry? 23-Nov close", datetime(2026, 11, 23, 16, 0), 165.05, put_entry, "Entry time not reported"),
    ("entry? 24-Nov open", datetime(2026, 11, 24, 9, 30), 159.10, put_entry, "Entry time not reported"),
    ("entry? 24-Nov ~11:45 day low", datetime(2026, 11, 24, 11, 45), 150.50, put_entry, "Entry time not reported"),
    ("mark at 24-Nov close", datetime(2026, 11, 24, 16, 0), 155.38, put_mark,
     "Reported ~$180,000 mark / 500,000 shares"),
    ("exit? 25-Nov open", datetime(2026, 11, 25, 9, 30), 144.00, put_exit, "Exit time not reported"),
    ("exit? 25-Nov ~09:45 day low", datetime(2026, 11, 25, 9, 45), 141.17, put_exit, "Exit time not reported"),
    ("exit? 25-Nov ~10:45", datetime(2026, 11, 25, 10, 45), 142.11, put_exit, "Exit time not reported"),
    ("exit? 25-Nov ~11:15", datetime(2026, 11, 25, 11, 15), 141.37, put_exit, "Exit time not reported"),
]
for ename, exp in PEXP.items():
    for plab, t, S, prem, pnote in PUT_POINTS:
        scen.append(("5c", f"$135 put, {ename} expiry: {plab}", "P", S, "=Legs!D7", t, exp, prem, pnote))

ws_iv = wb.create_sheet("IV_Solver")
put(ws_iv, "A1", "Implied-vol bisection: each pair of columns halves [lo, hi]; mid -> BS price -> keep the half that "
                  "brackets the observed premium", TITLE)
N_IT = 35
hdr = ["ID", "lo_0", "hi_0"]
for k in range(1, N_IT + 1):
    hdr += [f"mid_{k}", f"price_{k}", f"lo_{k}", f"hi_{k}"]
hdr += ["Implied vol", "Price at IV", "Valid?"]
header(ws_iv, 4, hdr)


def bs_expr(S, K, T, sig, right):
    d1 = f"((LN({S}/{K})+({RATE}+{sig}^2/2)*{T})/({sig}*SQRT({T})))"
    d2 = f"({d1}-{sig}*SQRT({T}))"
    return (f'IF({right}="C",{S}*NORMSDIST({d1})-{K}*EXP(-{RATE}*{T})*NORMSDIST({d2}),'
            f'{K}*EXP(-{RATE}*{T})*NORMSDIST(-{d2})-{S}*NORMSDIST(-{d1}))')


for i, (sid, name, right, S, K, tval, texp, prem, note) in enumerate(scen):
    r = 5 + i
    put(wc, f"A{r}", sid, BLUE)
    put(wc, f"B{r}", name, BLUE)
    put(wc, f"C{r}", right, BLUE)
    put(wc, f"D{r}", S, BLUE, PX)
    if isinstance(K, str):
        put(wc, f"E{r}", K, GREEN, PX)
    else:
        put(wc, f"E{r}", K, BLUE, PX)
    put(wc, f"F{r}", tval, BLUE, DT)
    if isinstance(texp, str):
        put(wc, f"G{r}", texp, GREEN, DT)
    else:
        put(wc, f"G{r}", texp, BLUE, DT)
    put(wc, f"H{r}", f"=(G{r}-F{r})/{DAYS}", fmt="0.00000")
    put(wc, f"I{r}", prem, GREEN, USD2)
    put(wc, f"J{r}", f'=IF(C{r}="C",MAX(D{r}-E{r},0),MAX(E{r}-D{r},0))', fmt=USD2)
    put(wc, f"K{r}", f"=I{r}-J{r}", fmt=USD2)
    ivcol = get_column_letter(4 + 4 * N_IT)
    okcol = get_column_letter(6 + 4 * N_IT)
    put(wc, f"L{r}", f'=IF(IV_Solver!{okcol}{r},IV_Solver!{ivcol}{r},"no solution")', fmt="0.0%")
    sig = f"L{r}"
    put(wc, f"M{r}", f'=IF(ISNUMBER(L{r}),{bs_expr(f"D{r}", f"E{r}", f"H{r}", sig, f"C{r}")},"n/a")', fmt=USD2)
    d1 = f"((LN(D{r}/E{r})+({RATE}+L{r}^2/2)*H{r})/(L{r}*SQRT(H{r})))"
    put(wc, f"N{r}", f'=IF(ISNUMBER(L{r}),IF(C{r}="C",NORMSDIST({d1}),NORMSDIST({d1})-1),"n/a")', fmt="0.000")
    put(wc, f"O{r}", f'=IF(ISNUMBER(L{r}),IF(C{r}="C",NORMSDIST({d1}-L{r}*SQRT(H{r})),'
                     f'NORMSDIST(-({d1}-L{r}*SQRT(H{r})))),"n/a")', fmt="0.0%")
    put(wc, f"P{r}", note, ITAL)

    # IV_Solver row r
    put(ws_iv, f"A{r}", f"=Checks!A{r}&\" \"&Checks!B{r}", GREEN)
    put(ws_iv, f"B{r}", 0.0001, BLUE)
    put(ws_iv, f"C{r}", 10, BLUE)
    Sx, Kx, Tx, Px, Rx = (f"Checks!$D{r}", f"Checks!$E{r}", f"Checks!$H{r}", f"Checks!$I{r}", f"Checks!$C{r}")
    lo, hi = f"B{r}", f"C{r}"
    for k in range(N_IT):
        base = 4 + 4 * k
        m, p, nlo, nhi = (get_column_letter(base + j) for j in range(4))
        put(ws_iv, f"{m}{r}", f"=({lo}+{hi})/2", fmt="0.000000")
        put(ws_iv, f"{p}{r}", "=" + bs_expr(Sx, Kx, Tx, f"{m}{r}", Rx), fmt="0.0000")
        put(ws_iv, f"{nlo}{r}", f"=IF({p}{r}<{Px},{m}{r},{lo})", fmt="0.000000")
        put(ws_iv, f"{nhi}{r}", f"=IF({p}{r}<{Px},{hi},{m}{r})", fmt="0.000000")
        lo, hi = f"{nlo}{r}", f"{nhi}{r}"
    ivc, pc, okc = (get_column_letter(4 + 4 * N_IT + j) for j in range(3))
    put(ws_iv, f"{ivc}{r}", f"=({lo}+{hi})/2", fmt="0.0000")
    put(ws_iv, f"{pc}{r}", "=" + bs_expr(Sx, Kx, Tx, f"{ivc}{r}", Rx), fmt="0.0000")
    put(ws_iv, f"{okc}{r}", f"=ABS({pc}{r}-{Px})<0.001")
ws_iv.column_dimensions["A"].width = 50

# freeze panes for readability
for sheet, cell in ((wl, "C5"), (wa, "A5"), (wd, "B4"), (wc, "C5"), (ws_iv, "B5")):
    sheet.freeze_panes = cell

wb.save(OUT)
print(f"wrote {OUT} with {len(scen)} check scenarios")
