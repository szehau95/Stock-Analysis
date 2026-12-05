# NVDA options: the "$500 → $1 million in 2 weeks" P&L, reconstructed

This folder reconstructs the options P&L in the r/wallstreetbets post **"I MADE GENERATIONAL MONEY. $1 million in 2 weeks."** (post `1y5anxn`, u/Outrageous-Voice1459, 25 Nov 2026). The trader played Jensen Huang's exit as Nvidia CEO (announced 12 Nov) and his reinstatement (23 Nov).

The folder contains a dated timeline, the formula behind every number, and two ways to rerun the numbers: a Python script and a spreadsheet with live formulas.

> **Data status.** The Reddit post and its screenshots could not be read for this analysis, because Reddit blocks automated access. The trade figures come from press coverage that quoted the post. NVDA prices are Interactive Brokers historical bars. Every figure is tagged with one of three labels:
>
> - **reported**: printed in coverage.
> - **derived**: arithmetic on reported figures.
> - **inferred**: not reported, but the only value consistent with the reported figures and the market data.

## Summary

| | |
|---|---|
| Start → end | **$500 → ~$1,040,000 = 2,080x (+207,900%)** in 10 trading sessions, 11 → 25 Nov 2026 |
| Itemised trades | Three trades are itemised. The opening puts made +$19,500 (40x), the 145 calls +$376,900 (20.8x) and the 5,000 puts +$380,000 (2.06x) |
| Not itemised | **$263,100 (25% of the gain) has no trade behind it**: +$20,000 between 12 and 20 Nov, and +$243,100 on 23–24 Nov |
| Independently supported | **Only the call trade.** Bloomberg reportedly matched it to a real block trade on an options exchange. Everything else rests on the poster's own account |
| Inferred here | The calls were most likely the **$140 strike**, bought in the **last hour of 20 Nov**. The puts most likely expired **27 Nov** and were bought on **24 Nov** |

The "$1 million" headline is the reported balances chained together: $660,000 − $360,000 + $740,000 = **$1,040,000**.

## Files

| File | What it is |
|---|---|
| `README.md` | This write-up: timeline, method, caveats and sources |
| `results.md` | Full output of `pnl_replicate.py` (every table, regenerated from the data) |
| `pnl_replicate.py` | The calculator. Python 3.9+, standard library only |
| `pnl_workbook.xlsx` | The same calculations as live formulas for Excel, Google Sheets or LibreOffice |
| `build_workbook.py` | Rebuilds the workbook from the CSVs (needs `openpyxl`) |
| `data/ledger.csv` | Every reported cash flow and balance, each tagged with its status and source |
| `data/nvda_daily_ibkr.csv` | NVDA daily bars, 30 Oct – 4 Dec 2026 (IBKR) |
| `data/nvda_30m_key_sessions_ibkr.csv` | NVDA 30-minute bars for each trade session, including pre-market and after-hours (IBKR) |

## Timeline

All times are US Eastern. NVDA prices are IBKR regular-session bars unless marked PRE (pre-market) or AH (after-hours).

| Date | NVDA | Event | Trader (claimed) | Account |
|---|---|---|---|---|
| **Wed 11 Nov** | Closed at 173.73. AH: fell from 174.10 to a 156.20 low between 16:30 and 17:30 | The after-hours drop of about 10% fits the resignation news breaking that evening. Outlets date the announcement 12 Nov, with CFO Colette Kress as interim CEO | Buys **$500 of NVDA puts**; strike and expiry not reported. Single-stock options stop trading at 16:00, so the puts must have been bought *before* the news and held through it | $500 |
| **Thu 12 Nov** | Opened at 150.99 (a −13.1% gap), low 148.80. Back to 162.66 by 10:00; closed at 166.19 | — | Sells the puts for **~$20,000 (40x)**. *Inferred:* the sale was near the open, because half an hour later NVDA was back above 162 | $20,000 |
| 13–19 Nov | Closes slid from 162.85 to 145.98 | 18 Nov: Huang says he would return if the board agreed | Trading that no coverage itemises. Peak of about $80,000 | ~$80,000 |
| **Fri 20 Nov** | Fell 14.0% to 125.53, low 124.51 in the last half hour. Down 38.7% since 30 Oct | — | Account down to ~$40,000. Buys **145 NVDA calls expiring 25 Nov for $19,000** ($1.31/share). *Inferred:* the **$140 strike**, 11% out of the money, bought **in the last hour** | $40,000 ($21,000 cash + $19,000 calls) |
| **Mon 23 Nov** | PRE: the 08:30 bar ran from 136.00 to 159.97. Opened at **167.04 (+33.1% gap)**, high 171.50, closed at 165.05 | The board reinstates Huang. The pre-market jump suggests the news broke around 08:30–09:00 | "SOLD AT OPEN. THANK YOU JENSEN." Sells the calls for **~$395,900** ($27.30/share), a gain of **+$376,900 (+1,984%)** | $416,900 modelled vs **~$660,000 reported** |
| **Tue 24 Nov** | Opened at 159.10, low 150.50 around 11:30–12:00, closed at 155.38 (−5.9%) | Bloomberg reports the call trade | Buys **5,000 NVDA $135 puts for ~$360,000** ($0.72/share). Date not reported; *inferred* 24 Nov. Marked at ~$180,000 at the close, an unrealised loss of $180,000 | ~$480,000 marked |
| **Wed 25 Nov** | Opened at 144.00 (−7.3% gap), low 141.17 in the first half hour, closed at 149.30 | The "$1 million" post goes up | Sells the puts for **~$740,000** ($1.48/share), a gain of **+$380,000** | **~$1,040,000** |
| Thu 26 Nov | Market closed (Thanksgiving) | | | |
| Fri 27 Nov | Closed at 150.49 (13:00 early close) | *Inferred* expiry of the puts | Held to expiry, the puts would have expired worthless (−$360,000) | |

## How the calculations work

Every number below is printed by `python3 pnl_replicate.py`; the full output is in `results.md`. The spreadsheet computes the same numbers with formulas.

### 1. Contracts, premiums and dollars

One US equity option contract covers 100 shares, and premiums are quoted per share:

```
$ amount          = contracts × premium per share × 100
premium per share = $ amount / (contracts × 100)
```

| Leg | Calculation | Premium per share |
|---|---|---|
| Calls bought | $19,000 / (145 × 100) | $1.3103, so $1.31 |
| Calls sold | $395,900 / (145 × 100) | $27.3034, so $27.30 |
| Puts bought | $360,000 / (5,000 × 100) | $0.72 |
| Puts marked, 24 Nov close | $180,000 / (5,000 × 100) | $0.36 |
| Puts sold | $740,000 / (5,000 × 100) | $1.48 |

The call proceeds are not reported directly: $395,900 = $19,000 cost + $376,900 reported profit. Tyrian Trade and GSMGoTech give the same ~$395,900.

### 2. Realised P&L of each trade

```
P&L       = proceeds − cost
Return    = P&L / cost
Multiple  = proceeds / cost   (= 1 + return)
Breakeven at expiry: call = strike + premium paid;  put = strike − premium paid
```

| Leg | Trade | Cost | Proceeds | P&L | Return | Multiple | Breakeven |
|---|---|---|---|---|---|---|---|
| A | Opening NVDA puts | $500 | $20,000 | +$19,500 | +3,900% | 40.00x | n/a (strike unknown) |
| C | 145 × $140 calls, 25-Nov expiry | $19,000 | $395,900 | +$376,900 | +1,983.7% | 20.84x | $141.31 |
| E | 5,000 × $135 puts | $360,000 | $740,000 | +$380,000 | +105.6% | 2.06x | $134.28 |

### 3. Penny-tick check on the call trade

Option premiums move in $0.01 steps, so the headline figures must come from whole-cent fills. 145 contracts are 14,500 shares.

1. A profit that rounds to $376,900 needs (exit − entry) × 14,500 between $376,850 and $376,950. The only whole-cent difference that fits is **$25.99**, which gives $376,855.
2. With a $25.99 difference, only a **$1.31** entry gives the reported 1,984%, because 25.99 / 1.31 = 1,983.97%. An entry of $1.30 would give 1,999% and $1.32 would give 1,969%.
3. So the fills were **$1.31 → $27.30**: an exact cost of $18,995, proceeds of $395,850 and a profit of $376,855. The press figures are rounded.

This check relies on the reported 145 contracts. Other contract counts, such as 100 or 161, also reproduce all three headline figures, but at different premiums.

### 4. Account roll-forward

Each reported event is one row of `data/ledger.csv`. The model applies these rules:

```
START       cash  = amount
BUY         cash −= amount;   open option mark = amount
SELL        cash += amount;   open option mark = 0
MARK        open option mark = amount              (cash unchanged)
CHECKPOINT  cash += reported balance − modelled equity   (books the un-itemised P&L)
equity      = cash + open option mark
```

| # | Date | Event | Leg | Amount | Cash | Option mark | Equity | Change | vs $500 |
|---|---|---|---|---|---|---|---|---|---|
| 0 | 11 Nov | START | | $500 | $500 | $0 | $500 | | 1x |
| 1 | 11 Nov | BUY puts | A | $500 | $0 | $500 | $500 | $0 | 1x |
| 2 | 12 Nov | SELL puts | A | $20,000 | $20,000 | $0 | $20,000 | +$19,500 | 40x |
| 3 | ~19 Nov | CHECKPOINT (peak) | B | $80,000 | $80,000 | $0 | $80,000 | +$60,000 | 160x |
| 4 | 20 Nov | CHECKPOINT (drawdown) | B | $40,000 | $40,000 | $0 | $40,000 | −$40,000 | 80x |
| 5 | 20 Nov | BUY calls | C | $19,000 | $21,000 | $19,000 | $40,000 | $0 | 80x |
| 6 | 23 Nov | SELL calls | C | $395,900 | $416,900 | $0 | $416,900 | +$376,900 | 834x |
| 7 | 23 Nov | CHECKPOINT | D | $660,000 | $660,000 | $0 | $660,000 | **+$243,100** | 1,320x |
| 8 | 24 Nov | BUY puts | E | $360,000 | $300,000 | $360,000 | $660,000 | $0 | 1,320x |
| 9 | 24 Nov | MARK at close | E | $180,000 | $300,000 | $180,000 | $480,000 | −$180,000 | 960x |
| 10 | 25 Nov | SELL puts | E | $740,000 | $1,040,000 | $0 | $1,040,000 | +$560,000 | 2,080x |

### 5. Where the money came from, and how it compounded

Attribution is the sum of each leg's equity changes from the table above:

| Leg | Source | P&L | Share |
|---|---|---|---|
| A | Opening NVDA puts ($500 stake) | +$19,500 | 1.9% |
| B | Trading 12–20 Nov, not itemised (+$60,000, then −$40,000) | +$20,000 | 1.9% |
| C | 145 calls | +$376,900 | 36.3% |
| D | **Unexplained**, 23–24 Nov | +$243,100 | 23.4% |
| E | 5,000 puts | +$380,000 | 36.6% |
| | **Total = $1,040,000 − $500** | **+$1,039,500** | 100% |

The overall multiple is the product of the stage multiples (equity after ÷ equity before):

```
40 (A) × 4 (B, to the peak) × 0.5 (B, drawdown) × 10.4225 (C) × 1.5831 (D) × 1.5758 (E) = 2,080x
```

### 6. The unexplained $243,100

After the call sale the account should hold $21,000 cash + $395,900 proceeds = **$416,900**. The reported balance is **~$660,000**. Coverage does not explain the gap, so it may come from any of these:

- **More calls than the Bloomberg-matched block.** If the other ~$21,000 had also been in calls, it would have needed to return 12.6x to close the gap ($264,100 ÷ $21,000). That is plausible after a 33% gap up: the matched block returned 20.8x. Lapaas Voice also gives the call outlay as ~$20,000 rather than $19,000.
- **Other trades on 23–24 Nov** that coverage does not mention.
- **Deposits**, or a balance taken at a different moment, for example the intraday peak.

The screenshots would settle it. Until then, the model books the gap to leg D.

### 7. Black-Scholes, implied volatility, delta and P(ITM)

The model uses European Black-Scholes with no dividends and r = 4%. Over a few days, the rate assumption barely moves anything.

```
T  = (expiry − valuation time) / 365         calendar time; expiry is 16:00 ET (13:00 on the 27 Nov early close)
d1 = [ ln(S/K) + (r + σ²/2)·T ] / (σ·√T)
d2 = d1 − σ·√T
Call = S·N(d1) − K·e^(−rT)·N(d2)             Put = K·e^(−rT)·N(−d2) − S·N(−d1)
Delta: call N(d1), put N(d1) − 1             Risk-neutral P(finish in the money): call N(d2), put N(−d2)
```

**Implied volatility (IV)** is the σ that makes the model price equal the observed premium. It is found by **bisection**:

1. Start with the bracket σ ∈ [0.0001, 20] (the spreadsheet uses [0.0001, 10] and 35 halvings).
2. Price the option at the midpoint.
3. Keep the half of the bracket that still contains the premium, and repeat.

If the premium is below the option's zero-volatility value (roughly its intrinsic value), no σ works, and the check reports **"impossible"** (the spreadsheet shows "no solution"). This is how the strike and timing inferences below rule options out.

**Realised volatility** = stdev of daily ln(closeₜ / closeₜ₋₁) × √252. For the sessions ending 20 Nov it was **73.1% over 10 sessions** and **74.4% over 15**. Implied vol in a stock this jumpy, with a CEO saga underway, should be at least that high.

**Worked example: the call entry at 15:59 on 20 Nov.** S = 126.03, K = 140, premium = $1.31.

- T = 5.0007 days / 365 = 0.013701.
- Bisection gives **σ = 93.4%**.
- d1 = −0.9023 and d2 = −1.0116.
- **Delta = N(d1) = 0.183** and **P(ITM) = N(d2) = 15.6%**.
- Check: 126.03 × 0.1835 − 140·e^(−0.04×0.0137) × 0.1559 = $1.31.

The market priced roughly a 1-in-6 chance that these calls would finish in the money.

### 8. What the market data says about the unreported details

**8a. The call strike (inferred $140).** At the reported sale, $27.30 a share at "the open" of 23 Nov (official open 167.04, with 2.27 days left), a call cannot sell for less than its intrinsic value S − K:

| Strike | Intrinsic at 167.04 | Time value implied by $27.30 | Implied vol at 167.04 | NVDA level that fits at 100% vol |
|---|---|---|---|---|
| $130–$139 | $37.04 … $28.04 | negative | **impossible** | 157.24 … 166.22 |
| **$140** | $27.04 | $0.26 | **126%** | 167.22 |
| $141 | $26.04 | $1.26 | 180% | 168.22 |
| $142 | $25.04 | $2.26 | 211% | 169.21 |
| $145 | $22.04 | $5.26 | 276% | 172.20 |

At the 167.04 opening print, **$140 is the lowest strike that is possible at all**. Its 126% IV is in line with the ~100% the puts imply a day later. The $141–$145 strikes need 180–276% IV, which is hard to believe for a stock that had already repriced.

The caveat: the first 30-minute bar traded between 156.93 and 168.75. A fill at another NVDA level in that window would allow strikes from $130 to $141. So the strike stays **inferred**. It is the yellow input `Legs!D6` in the spreadsheet and the `strike` column of `ledger.csv`.

**8b. When the calls were bought (inferred: the last hour of 20 Nov).** IV implied by a $1.31 premium on the $140 call:

| 20 Nov (ET) | NVDA | Moneyness | IV | Delta | P(ITM) |
|---|---|---|---|---|---|
| 13:30–14:00 | ~135.8 | −3.0% | **45%** | 0.30 | 28% |
| 14:30 | 130.55 | −6.7% | 71% | 0.22 | 19% |
| 15:00 | 129.02 | −7.8% | 79% | 0.20 | 18% |
| 15:30 | 128.28 | −8.4% | 83% | 0.20 | 17% |
| 15:59 | 126.03 | −10.0% | **93%** | 0.18 | 16% |
| 16:00 close | 125.53 | −10.3% | 96% | 0.18 | 15% |

Before the 14:00 breakdown, $1.31 would have meant buying at 45% IV, far below the 73% realised vol, so that option cost more then. The fill fits the 14:30–16:00 slide, when NVDA was between 124.5 and 130, and fits best in the last hour. That also matches CNBC TV18's description of the calls as "way out of the money".

**8c. The put expiry (inferred: 27 Nov).** IV implied by the put premiums under each candidate expiry:

| Point | NVDA | Premium | IV if 25-Nov expiry | IV if **27-Nov** expiry | IV if 4-Dec expiry |
|---|---|---|---|---|---|
| Entry? 23 Nov close | 165.05 | $0.72 | 190% | 137% | 81% |
| Entry? 24 Nov open | 159.10 | $0.72 | 206% | 131% | 73% |
| Entry? 24 Nov ~11:45 (day low) | 150.50 | $0.72 | 159% | 99% | 55% |
| Mark, 24 Nov close | 155.38 | $0.36 | 175% | **103%** | 56% |
| Exit? 25 Nov open | 144.00 | $1.48 | 308% | 110% | 53% |
| Exit? 25 Nov ~09:45 (day low) | 141.17 | $1.48 | 258% | 90% | 44% |
| Exit? 25 Nov ~10:45 | 142.11 | $1.48 | 302% | 98% | 47% |
| Exit? 25 Nov ~11:15 | 141.37 | $1.48 | 301% | 93% | 45% |

- **25 Nov** needs 160–310% IV. That is not credible for a stock moving 6–7% a day.
- **4 Dec** needs 44–56% at the mark and exit, well below the 73% realised vol.
- **27 Nov** gives one consistent level, about **90–110%**, across the entry (if bought near the 24-Nov low), the mark and every exit point.

Under all three hypotheses, holding to expiry would have lost the full $360,000: NVDA closed at 149.30, 150.49 and 138.81 on those days, all above $135.

**8d. The put purchase day (inferred: 24 Nov, near the lows).** The reported loss of half the value by the 24-Nov close only works if NVDA rose after the purchase. A put bought at the 23-Nov close (165.05) or the 24-Nov open (159.10) would have been worth *more* at the 155.38 close at unchanged IV: $1.07 or $0.92, not $0.36. Only a large drop in IV would explain the reported loss. A purchase near the 24-Nov low (~150.5, 99% IV) moves to about $0.30 at unchanged IV, close to the $0.36 mark. So 24 Nov, in the midday dip, is the simplest fit.

### 9. How big the bets were

| Position | NVDA at entry | Notional (contracts × 100 × S) | Delta | Delta-dollars | P(ITM) | Premium at risk |
|---|---|---|---|---|---|---|
| 145 × $140 calls, 25 Nov (entry ~15:59, 20 Nov) | 126.03 | $1,827,435 | 0.183 | +$335,249 | 15.6% | $19,000 of $40,000 = **47.5%** |
| 5,000 × $135 puts, 27 Nov (if bought at the 24-Nov low) | 150.50 | $75,250,000 | −0.106 | −$7,975,591 | 12.4% | $360,000 of $660,000 = **54.5%** |

Both trades put about half the account on outcomes the options market priced at roughly 1-in-6 to 1-in-8.

### 10. What-if exits

| Calls, $140 strike | NVDA | Value of 145 calls | P&L on $19,000 |
|---|---|---|---|
| Sold at the 23-Nov open (reported) | 167.04 | $395,900 | +$376,900 |
| At the 23-Nov high (intrinsic) | 171.50 | $456,750 | +$437,750 |
| At the 23-Nov close (intrinsic) | 165.05 | $363,225 | +$344,225 |
| Held to the 25-Nov expiry | 149.30 | $134,850 | +$115,850 |
| Huang not reinstated (NVDA ≤ 140 at expiry) | ≤ 140 | $0 | −$19,000 |

The puts were just as sensitive to timing. Selling into the 25-Nov morning dip brought in $740,000. At the 25-Nov close (149.30), at ~100% IV, the same puts would have been worth about $0.37 a share, roughly $183,000. Two days later they expired worthless.

### 11. Fees and taxes

The trades in legs C and E, counted on both sides, total 10,290 contracts:

| Per-contract cost | Total fees | Final equity |
|---|---|---|
| $0.00 (zero-commission broker) | $0 | $1,040,000 |
| $0.03 (illustrative exchange/regulatory pass-through) | $309 | $1,039,691 |
| $0.65 (typical full-service commission) | $6,688 | $1,033,312 (−0.64%) |

The fee per contract is the yellow `Inputs!B7` in the spreadsheet.

**Taxes** (US, illustrative, not tax advice):

- Gains on stock options held for a year or less are **short-term** and taxed at ordinary income rates.
- Single-stock options are not Section 1256 contracts, so the 60/40 long/short-term split does not apply.
- At this size the marginal federal rate is 37% plus the 3.8% net investment income tax, 40.8% in all before any state tax. A large share of the ~$1.04M would go to tax.

## Replicate it yourself

### Python (no installs)

```bash
cd analysis/2026-11-nvda-wsb-500-to-1m
python3 pnl_replicate.py                  # prints every table as Markdown
python3 pnl_replicate.py --out results.md # also writes them to a file
```

The script splits its inputs into data and code constants:

- **From `data/ledger.csv`:** per-leg P&L, the penny check, the roll-forward, attribution, compounding, and the call strike used in sections 8b, 9 and 10.
- **Constants in the script:** the candidate expiries (`CALL_EXPIRY`, `PUT_EXPIRIES`), the NVDA level and time at each check point, and `RATE`.

`data/ledger.csv` has these columns:

| Column | Meaning |
|---|---|
| `seq`, `date`, `time_et` | Order and US-Eastern timestamp (blank = not reported) |
| `event` | `START`, `BUY`, `SELL`, `MARK` (an unrealised valuation) or `CHECKPOINT` (a reported balance) |
| `leg` | Groups rows into trades: A, C and E are itemised, B and D are balance-only |
| `right`, `strike`, `expiry`, `contracts` | Contract details, where known |
| `amount_usd` | Premium paid or received, mark value, or reported balance |
| `nvda_ref` | NVDA level at the time, from IBKR |
| `amount_status`, `timing_status`, `contract_status` | reported / derived / inferred / unknown |
| `sources`, `note` | Where each figure came from |

### Spreadsheet

Open `pnl_workbook.xlsx` in Excel, Google Sheets or LibreOffice. It has seven sheets:

| Sheet | Contents |
|---|---|
| README | What each sheet does, the colour code, what to edit, and the sources |
| Inputs | Contract multiplier, risk-free rate, starting capital, fee per contract |
| Legs | The three itemised trades, the penny-tick check and the totals |
| Account | The roll-forward, attribution (with a zero check) and the compounding chain |
| NVDA_Daily | Gaps, returns and realised volatility |
| Checks | 34 Black-Scholes checks: implied vol, delta and P(ITM) for sections 8a–8c |
| IV_Solver | The bisection, laid out as columns: 35 halvings per scenario |

The colour code: **blue** = input, **black** = formula, **green** = link to another sheet, **yellow** = assumption or inferred value.

For example, type `141` in `Legs!D6` and the Checks sheet re-solves every call IV. To rebuild the file after editing the CSVs, run `pip install openpyxl && python3 build_workbook.py`, then open it in a spreadsheet app to calculate.

### If you get the screenshots

1. Put the real strikes, expiries, contract counts and fills into `ledger.csv` and the `Legs` sheet.
2. Add the fill times to `time_et`, then look up NVDA at those times in the 30-minute bars.
3. Replace the `CHECKPOINT` rows for legs B and D with the actual trades, so nothing is left unexplained.
4. Leave any deposits out of P&L.

### Market data

The NVDA bars come from Interactive Brokers (NASDAQ: NVDA): daily bars, plus 30-minute bars with extended hours for 11, 12, 20, 23, 24 and 25 Nov. For the four full sessions loaded (20, 23, 24 and 25 Nov), the 13 regular-hours bars add up to the daily volume to within 10 shares. Any vendor's US-Eastern bars will do.

## Caveats

- **The numbers are second-hand.** They come from press reports of the post, not from the screenshots, and the reports differ in places:
  - The call outlay is $19,000 in the Bloomberg-sourced reports and ~$20,000 in Lapaas Voice.
  - The call profit is $376,900 versus ~$370,000.
  - The put profit is reported as ~$381,000, against $380,000 by arithmetic.
- **Only the call trade has outside support.** Notebookcheck, Tyrian Trade, Basic Tutorials and CNBC TV18 relay Bloomberg's finding that the entry matched a real block trade at the same time and price. That shows such a trade happened, not that the Reddit account made it. One search-engine summary claimed Bloomberg found no matching print, but none of the pages read for this analysis say so.
- **25% of the gain is not itemised:** +$20,000 from 12 to 20 Nov and +$243,100 from 23 to 24 Nov.
- **Several details are inferred:** the call strike, the call entry time, the put expiry and the put purchase day. Each depends on stated assumptions: the sale at the 167.04 official open, the 145 contracts, and Black-Scholes in calendar time.
- **Black-Scholes is a model.** Real quotes have bid-ask spreads and volatility skew, so the IVs here are approximate. The model also ignores early exercise of these American-style options.
- Nothing here is investment or tax advice.

## Sources

**Trade figures** (all quote or summarise the Reddit post; dates are 2026):

- [Lapaas Voice](https://lapaasvoice.com/reddit-user-claims-he-turned-500-into-1-million-in-two-weeks-by-trading-nvidia-options) (26 Nov): the only trade-by-trade account. It gives the $500 → $20,000 puts, the $80,000 peak and $40,000 drawdown, the 145 calls expiring 25 Nov, the $660,000 balance, the 5,000 $135 puts with the −$180,000 mark and $740,000 sale, and the username.
- [Notebookcheck](https://www.notebookcheck.net/Thank-you-Jensen-Nvidia-options-trader-makes-1-984-profit-after-Huang-s-return.1459983.0.html) (25 Nov): the $19,000 → +$376,900 (1,984%) call trade, "SOLD AT OPEN. THANK YOU JENSEN.", and the Bloomberg block-trade match.
- [Tyrian Trade](https://tyriantrade.com/social/home/post/d0e49f38-ed20-4512-bdb3-d33e3aee000e) (25 Nov): the call trade and ~$395,900 total value.
- [CNBC TV18 via TradingView](https://www.tradingview.com/news/cnbctv:42ab8c1d5094b:0/) (24 Nov): the "way out of the money" calls and the matching block trade.
- [Basic Tutorials](https://basic-tutorials.com/news/nvidia-stock-trader-posts-1984-gain-following-huangs-return/) (26 Nov): the call trade, plus the Huang dates (12, 18 and 23 Nov).
- [GSMGoTech](https://www.gsmgotech.com/2026/11/nvidia-options-trader-makes-1984-gain.html), [GizNewsDaily](https://giznewsdaily.com/nvidia-options-trader-nets-1-984-profit-after-huang-s-return), [Handheld Guru](https://handheld.guru/nvidia-options-trader-1984-percent-profit-ceo-reinstatement/) and [hn.today](https://hn.today/s/nvidia-option-trader-scores-1-984-gain-after-ceo-huangs-return): the call trade.
- [Univest](https://univest.in/blogs/nvidia-options-trader-500-dollars-to-1-million-claim-jensen-huang-resignation-reinstatement-risks-indian-investors) (27 Nov): the Huang resignation (12 Nov, Colette Kress interim) and reinstatement (23 Nov), with NVDA levels.
- [Inshorts](https://inshorts.com/en/news/turned--500-into--1-million-in-2-weeks-by-trading-nvidia-options--claims-reddit-user-1795689197388), [1News](https://1news.me/article/f65ff8d7-997d-455e-bf52-0f4a322991c0) and [NDTV Profit on X](https://x.com/NDTVProfit/status/2125982690117910540): the claim summary, the $80,000 → $40,000 drawdown, and the prior $9,000 losses.
- [Finexus](https://api.finexus.net/api/news/earnings/129628/html) and [Bazzly](https://www.bazzly.ai/case-studies/jensen-huang-reddit): the post's title and date.

**Not accessible from here** (cited through the pages above):

- [Bloomberg, 24 Nov](https://www.bloomberg.com/news/articles/2026-11-24/nvidia-option-trader-scores-1-984-gain-after-ceo-huang-s-return)
- [Moneycontrol](https://www.moneycontrol.com/news/business/markets/reddit-user-claims-he-turned-500-into-1-million-in-two-weeks-by-trading-nvidia-options-14089615.html)
- [the Reddit post](https://www.reddit.com/r/wallstreetbets/comments/1y5anxn/i_made_generational_money_1_million_in_2_weeks/)

**Market data:** Interactive Brokers historical bars for NVDA (daily, and 30-minute bars including extended hours).
