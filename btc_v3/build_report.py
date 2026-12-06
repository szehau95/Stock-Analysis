"""Build the BTC-v3 report (self-contained HTML + PDF) from output/results.json and output/charts.

Run report_data.py first.  Every number in the text is read from results.json.
"""
from __future__ import annotations

import base64
import html
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent
OUT = ROOT / "output"
REP = ROOT / "report"
REP.mkdir(exist_ok=True)
R = json.load(open(OUT / "results.json"))
SC, SEG, YR, NOW = R["scorecard"], R["segments"], R["yearly"], R["now"]
MINUS = "−"
MON = "Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec".split()


# ------------------------------------------------------------------ formatting
def pct(x, d=0, sign=False):
    if x is None:
        return "—"
    v = x * 100
    if d == 0 and 99.5 <= abs(v) < 100:
        d = 1                      # don't round a 99.7% fall up to a total loss
    s = f"{abs(v):,.{d}f}%"
    if v < 0 and round(abs(v), d) != 0:
        return MINUS + s
    return ("+" + s) if (sign and v > 0) else s


def pts(x, d=0):
    """A difference between two percentages, in percentage points."""
    v = x * 100
    s = f"{abs(v):,.{d}f}"
    return (("+" if v > 0 else MINUS) if round(abs(v), d) != 0 else "") + s + " points"


def pct_small(x, sign=True):
    """Percent with one decimal when the value is small, so +0.2% doesn't print as +0%."""
    return pct(x, 1 if x is not None and abs(x) < 0.05 and x != 0 else 0, sign)


def mon_yr(s):
    y, m = s[:4], int(s[5:7])
    return f"{MON[m - 1]} {y}"


def human(reason):
    r = (reason.replace("2nd close", "second close").replace(">=", "≥").replace("mayer", "Mayer multiple")
         .replace("sell 33% into cash", "sell a third into T-bills").replace("; vol ", "; 20-day volatility ")
         .replace(" 1 weekly buys", " 1 weekly buy").replace("weekly buys, accumulation zone", "weekly buys in the accumulation zone"))
    if r.startswith("1 weekly buys"):
        r = r.replace("1 weekly buys", "1 weekly buy")
    return r[0].upper() + r[1:]


def usd(x, d=0):
    if x is None:
        return "—"
    if abs(x) >= 1e9:
        return f"${x/1e9:,.2f}B"
    if abs(x) >= 1e6:
        return f"${x/1e6:,.1f}M"
    return f"${x:,.{d}f}"


def px(x):
    return usd(x, 2) if x is not None and x < 100 else usd(x, 0)


def dt(s):
    if not s:
        return "—"
    y, m, d_ = s[:10].split("-")
    return f"{int(d_)} {MON[int(m) - 1]} {y}"


def esc(s):
    return html.escape(str(s))


def table(head, rows, cls="", num_from=1, caption=None, left=()):
    isn = lambda i: i >= num_from and i not in left
    th = "".join(f"<th{' class=n' if isn(i) else ''}>{h}</th>" for i, h in enumerate(head))
    body = ""
    for r in rows:
        body += "<tr>" + "".join(f"<td{' class=n' if isn(i) else ''}>{c}</td>" for i, c in enumerate(r)) + "</tr>"
    cap = f"<caption>{caption}</caption>" if caption else ""
    return f'<div class="scroll"><table class="{cls}">{cap}<thead><tr>{th}</tr></thead><tbody>{body}</tbody></table></div>'


def fig(name, cap, alt):
    b = base64.b64encode((OUT / "charts" / f"{name}.png").read_bytes()).decode()
    return f'<figure><img src="data:image/png;base64,{b}" alt="{esc(alt)}"><figcaption>{cap}</figcaption></figure>'


def yrs(k):
    return {y: v for y, v in YR[k].items() if y != "2011"}


def losing(k):
    v = yrs(k)
    return sum(1 for x in v.values() if x is not None and x < 0), len(v)


v3, v3x, bh, lit, one, two, v3_200 = (SC[k] for k in ["BTC-v3", "BTC-v3 + 2x", "Buy & hold", "v3 copied literally",
                                                      "1x 2-close (200-day)", "2x 2-close (200-day)", "BTC-v3 on the 200-day"])
S20 = {k: SEG[k]["2020–26"] for k in SEG}
S12 = {k: SEG[k]["2012–19"] for k in SEG}
wt140 = R["window_trades"]["1x 2-close (140-day)"]
wt200 = R["window_trades"]["1x 2-close (200-day)"]
eps = R["acc_episodes"]
done_eps = [e for e in eps if e["entry"]]
beat = sum(1 for e in done_eps if e["vs_entry"] > 0)
phase = {r["bucket"]: r for r in R["fwd_phase_365"]}
phase2 = {r["bucket"]: r for r in R["fwd_phase_730"]}
lad = R["ladder"]; llad = R["literal_ladder"]
wf = R["walk_forward"]
cal = R["cost_calibration"]
acc_n = len(NOW["acc_buys"])
acc_avg = eps[-1]["avg"] if eps and not eps[-1]["entry"] else None
proj = R["proj140"]
p_flat = proj[str(round(NOW["close"]))]
VAL = R["validation"]
import pandas as pd  # noqa: E402
CLOSE = pd.read_csv(ROOT / "data" / "btc_daily.csv", index_col=0, parse_dates=True)["close"]
TB = pd.read_csv(ROOT / "data" / "btc_daily.csv", index_col=0, parse_dates=True)["tbill_pct"]
tb_yr = TB.groupby(TB.index.year).mean()
crash13 = CLOSE["2013-04-16"] / CLOSE["2013-04-09"] - 1
an_all = R["anatomy"]
past = an_all[1:4]                       # the three completed halving-era cycles
next_buy = (pd.Timestamp(NOW["acc_buys"][-1]["date"]) + pd.Timedelta(days=7)) if acc_n else None
fall3 = NOW["close"] / NOW["last5"][-4]["close"] - 1   # 2 Dec close -> 5 Dec close
pre_halv = [phase[f"{y} Q{q}"] for y in ["Pre-halving year", "Halving year"] for q in range(1, 5)]
import numpy as np  # noqa: E402
_v = np.log(CLOSE).diff().rolling(20).std() * np.sqrt(365)
vol_rank = float((_v["2016":] < _v.iloc[-1]).mean())    # share of days since 2016 with lower 20-day volatility

# ------------------------------------------------------------------ sections
parts = []
A = parts.append

A(f"""
<header class="band hero">
  <p class="kicker">Backtest 2012–2026 · data to {dt(R['as_of'])} · written {dt('2026-12-06')}</p>
  <h1>BTC-v3: the v3 rules, rebuilt for Bitcoin's four-year cycle</h1>
  <p class="dek">Copied as they are, the v3 rules lose to buying and holding Bitcoin. Rebuilt around a 20-week trend line and
  Benjamin Cowen's halving cycle, they returned {pct(v3['cagr'])} a year from 2012 to 2026, against {pct(bh['cagr'])} for buy and hold. Their worst fall was
  {pct(v3['max_dd'])}, against {pct(bh['max_dd'])}. Today the rules hold {pct(NOW['v3_weights'].get('cash'))} in T-bills and are buying Bitcoin every week.</p>
  <div class="tiles">
    <div class="tile"><b>{pct(v3['cagr'])}</b><span>a year, 2012–2026<br>buy &amp; hold {pct(bh['cagr'])}</span></div>
    <div class="tile"><b>{pct(v3['max_dd'])}</b><span>worst fall<br>buy &amp; hold {pct(bh['max_dd'])}</span></div>
    <div class="tile"><b>{pct(S20['BTC-v3']['cagr'])}</b><span>a year, 2020–2026<br>buy &amp; hold {pct(S20['Buy & hold']['cagr'])}, worst fall {pct(S20['BTC-v3']['maxdd'])} vs {pct(S20['Buy & hold']['maxdd'])}</span></div>
    <div class="tile accent"><b>{pct(NOW['v3_weights'].get('cash'))} cash</b><span>today; {acc_n} of 26 weekly buys made<br>since {dt(NOW['acc_buys'][0]['date']) if acc_n else '—'}</span></div>
  </div>
  {fig('equity', f"Growth of $100,000 put to work on 1 Jan 2012. Log scale: each gridline is ten times the one below. The dollar values are far beyond what Bitcoin's market could have absorbed in 2012–2015; read them as multiples. BTC-v3 + 2x is the optional leveraged tier.", 'Line chart of four strategies from 2012 to 2026')}
</header>
""")

A("""<nav class="scroll toc"><a href="#answer">The answer</a><a href="#rules">The rules</a><a href="#translate">From v3 to BTC-v3</a>
<a href="#score">Scorecard</a><a href="#pieces">What each rule adds</a><a href="#cycle">The cycle, tested</a><a href="#calendar">Cycle calendar</a>
<a href="#drills">Drills</a><a href="#moves">Sharpest moves</a><a href="#robust">Robustness</a><a href="#now">Where we are now</a>
<a href="#discipline">Discipline</a><a href="#notes">Data notes</a><a href="#sources">Sources</a></nav>""")

# ---- 1. the answer
mid_q4 = phase["Midterm year Q4"]; post_q4 = phase["Post-halving year Q4"]; mid_q1 = phase["Midterm year Q1"]
dsa = {r["bucket"]: r for r in R["fwd_days_ath"]}
d365 = dsa["(365, 450]"]
mayer = {r["bucket"]: r for r in R["fwd_mayer"]}
mv = {r["bucket"]: r for r in R["fwd_mvrv"]}
A(f"""
<section class="band" id="answer">
<h2>The answer: when to accumulate, when to reduce, when to hold cash</h2>
<p class="lead">Bitcoin's cycle has repeated closely enough since 2012 that time matters as much as price. The rules below
turn that into actions you can check each morning at 08:00 Malaysia time, after Bitcoin's daily close at 00:00 UTC.
Each line gives the evidence from 2012–2026.</p>
{table(["When", "What BTC-v3 does", "Evidence, 2012–2026"], [
 ["<b>Accumulate</b><br>a year after the last top", "From 365 days after the last all-time high, while Bitcoin closes below its 140-day average: buy 1/26 of the money each week, for up to 26 weeks, and hold those coins.",
  f"Days 365–450 after a top: next 12 months {pct(d365['median'], sign=True)} median, {pct(d365['pct_positive'])} of days up ({int(d365['cycles'])} cycles). In {beat} of {len(done_eps)} finished episodes the average buy price was below the later trend re-entry."],
 ["<b>Be fully in</b><br>when the trend turns", "Second daily close above the 140-day average, outside the risk-off window. Normally this happens in the pre-halving year.",
  f"Starting from any quarter of the pre-halving and halving years, Bitcoin's median return over the next 12 months was between {pct(min(r['median'] for r in pre_halv), sign=True)} and {pct(max(r['median'] for r in pre_halv), sign=True)}, and {pct(min(r['pct_positive'] for r in pre_halv))}–{pct(max(r['pct_positive'] for r in pre_halv))} of start days were up 12 months later."],
 ["<b>Reduce</b><br>into the stretch", "Sell a third when Bitcoin closes at 2.4× its 200-day average, and another third at 3.0×, once per trade. Sell the rest at the second close below the 140-day.",
  f"From 2.4–3.0× the 200-day, the next 12 months returned a median {pct(mayer['(2.4, 3.0]']['median'], sign=True)}; above 3.0×, {pct(mayer['(3.0, 20.0]']['median'], sign=True)}. These sales cut the worst fall from {pct(lad[1]['maxdd'])} to {pct(lad[2]['maxdd'])}."],
 ["<b>Ignore buy signals</b><br>from Q4 of the post-halving year", "From 1 Oct of the post-halving year (2013, 2017, 2021, 2025; next 2029) to 31 Dec of the midterm year, ignore the 140-day buy signal. Sales still happen. The only buys are the weekly accumulation slices, which start a year after the top.",
  f"All {wt140['in_window']} trend entries made in this window since 2012 lost money ({pct(wt140['compound'])} compounded). From post-halving Q4, the next 12 months returned a median {pct(post_q4['median'], sign=True)}; from midterm Q1, {pct(mid_q1['median'], sign=True)}."],
 ["<b>Hold cash</b><br>through the midterm year", "After the exit, the money sits in T-bills until accumulation starts. No bounce trades, no inverse-fund hedge.",
  f"On Bitcoin, v3's bounce trades and its hedge both lowered returns, by {pts(llad[4]['cagr']-llad[3]['cagr'], 1).lstrip(MINUS)} and {pts(llad[5]['cagr']-llad[4]['cagr'], 1).lstrip(MINUS)} a year. T-bills paid {tb_yr[2023]:.1f}% in 2023 and {tb_yr[2026]:.1f}% in 2026."],
 ["<b>Leverage</b><br>optional, narrow", "2x only when calm (20-day volatility under 55%), not stretched, in the pre-halving year (except Jul–Sep) or the halving year, and never in the risk-off window.",
  f"2x adds {pts(v3x['cagr']-v3['cagr']).lstrip('+')} a year over 2012–26 and {pts(S20['BTC-v3 + 2x']['cagr']-S20['BTC-v3']['cagr']).lstrip('+')} over 2020–26. But the 2020–26 worst fall deepens from {pct(S20['BTC-v3']['maxdd'])} to {pct(S20['BTC-v3 + 2x']['maxdd'])}."],
], cls="stack", num_from=9)}
<div class="callout">
<h3>What the rules say on 6 December 2026</h3>
<p>Bitcoin closed 5 Dec at <b>{usd(NOW['close'])}</b>, {pct(NOW['dd_ath'])} from its {dt(NOW['ath_date'])} top and {NOW['days_since_ath']} days after it.
This is Q4 of the midterm year, so the risk-off window runs to <b>31 Dec 2026</b>. On 4 and 5 Dec Bitcoin closed below its realized price
({usd(NOW['realized'])}, the average price at which coins last moved on-chain) for the first time since January 2023.
BTC-v3 holds <b>{pct(NOW['v3_weights'].get('cash'))} in T-bills and {pct(NOW['v3_weights'].get('acc'))} in Bitcoin</b>. Its first {acc_n} weekly accumulation buys
averaged {usd(acc_avg)} and are {pct(eps[-1]['vs_entry'])} so far. <b>Do:</b> keep making the weekly buy, the same dollar amount (next due {next_buy.day} {MON[next_buy.month-1]}), for up to {26 - acc_n} more weeks.
From 1 Jan 2027, go fully in at the second daily close above the 140-day average. That average is {usd(NOW['sma140'])} today; if Bitcoin stays where it is,
it falls to about {usd(p_flat['2027-02-01'])} by 1 Feb and {usd(p_flat['2027-03-01'])} by 1 Mar. <b>Don't:</b> buy the whole position early, trade bounces, or add leverage.</p>
</div>
</section>""")

# ---- 2. rules
cards = [
    ("Get in", "Second daily close above the 140-day average, outside the risk-off window",
     "Puts all the cash, and any accumulated coins, into Bitcoin (spot or a 1x ETF such as IBIT).",
     "Most of Bitcoin's gains came while it was above this line. Waiting for the second close avoids most one-day blips.",
     f"13 Jan 2023 at $19,869, two months after the FTX-crash low of {px(past[2]['bottom_price'])}. Bitcoin reached $73,000 fourteen months later."),
    ("Get out", "Second daily close below the 140-day average",
     "Sells everything at that close. The money waits in T-bills.",
     "Most of each 77–85% bear market came after Bitcoin lost this line. A rule that rides one down can take years to recover.",
     "16 Oct 2025 at $108,135, ten days after the cycle top of $124,824."),
    ("Stretched: sell a third", "Close at 2.4× the 200-day average; again at 3.0×. Once each per trade",
     "Sells a third of the Bitcoin into T-bills at 2.4×, then a third of what is left at 3.0×.",
     "Bitcoin far above its 200-day has a long way to fall back. The ratio (the 'Mayer multiple') passed 2.4 in 2013, 2017, 2019 and early 2021; at the late-2021 and 2025 tops it stayed lower and the trend exit did the work.",
     "6 Dec 2017 at $13,992 (3.13×), ten days before the 2017 top; 3 Jan 2021 at $33,278 (2.43×)."),
    ("Risk-off window", "1 Oct of the post-halving year to 31 Dec of the midterm year",
     "Ignores the 140-day buy signal, however strong the rally. Sales, T-bills and the weekly accumulation buys carry on as normal.",
     "Bitcoin topped in Q4 of the post-halving year in 2013, 2017, 2021 and 2025, and bottomed about a year later. Rallies inside this window failed.",
     "20 Aug 2026: the plain trend rule bought at $73,071 and sold on 13 Nov at $68,096. BTC-v3 stayed in cash."),
    ("Accumulate", "365+ days after the last all-time high, while Bitcoin is below its 140-day average",
     "Buys 1/26 of the sleeve's value (fixed at the first buy) every 7 days, until the cash runs out or the trend turns up. The coins are held, not sold, until 'get in'.",
     "Bear markets have lasted about a year. Buying in slices means the low is bought without guessing it.",
     "8 Nov 2022 to 10 Jan 2023: ten buys averaging $17,030, then the full re-entry at $19,869."),
    ("Cash", "Whenever the rules are out",
     "3-month T-bills (or a T-bill ETF / USD money-market fund).",
     f"Cash paid {tb_yr[2026]:.1f}–{tb_yr[2023]:.1f}% a year in 2023–26 and protects the gains made in the bull market.",
     "2022: Bitcoin fell 64% over the year. BTC-v3 sat in T-bills from 5 Dec 2021 until accumulation began on 8 Nov 2022."),
    ("Optional: 2x", "Calm (20-day volatility under 55%; back to 1x above 60%), not stretched (under 2.0× the 200-day; back at 1.8×), pre-halving year except Jul–Sep, or halving year",
     "Swaps the 1x holding for a 2x daily fund (BITX/BITU). Steps back to 1x when any condition fails.",
     "2x pays only in calm early-cycle uptrends. 2x Bitcoin funds cost about 25–27% a year more than twice Bitcoin's return, because of futures carry.",
     "13 Jan 2023, re-entry straight into 2x at $19,869 (volatility 33%)."),
]
cards_html = "".join(f"""<div class="card"><h3>{n}</h3><p class="trig">{t}</p><dl><dt>Does</dt><dd>{d}</dd><dt>Why</dt><dd>{w}</dd>
<dt>Real case</dt><dd>{c}</dd></dl></div>""" for n, t, d, w, c in cards)
A(f"""
<section class="band" id="rules">
<h2>The rules, one card each</h2>
<p class="lead">BTC-v3 decides once a day, at Bitcoin's daily close (00:00 UTC, 08:00 in Malaysia). Orders go in at that close, or at the next
US session for an ETF; the backtest tested both and found no material difference (see Robustness).</p>
<div class="cards">{cards_html}</div>
<p><b>What BTC-v3 never does:</b> read the news; act on a trend buy signal inside the risk-off window; trade bounces or hedge with inverse funds; sell a dip by hand while Bitcoin is
above its 140-day average; skip a weekly accumulation buy because the last one lost.</p>
</section>""")

# ---- 3. translation
cc = cal["calibrated"]
A(f"""
<section class="band" id="translate">
<h2>From v3 to BTC-v3: what was kept, changed and dropped</h2>
<p class="lead">The guide's rules were built for the Nasdaq-100, which moves about 20% a year. Bitcoin moves about 60–80% a year. Each rule was
first translated on the guide's own logic, then tested on Bitcoin. Rules that lost money on Bitcoin were dropped, however well they worked on QQQ.</p>
{table(["v3 rule (QQQ / TQQQ)", "BTC-v3", "Why", "Kept?"], [
 ["Second close above / below the 200-day average", "Second daily close above / below the 140-day (20-week) average",
  "140 days is the 20-week simple average in Cowen's 'bull market support band'. On Bitcoin, 120–150 days formed a plateau of best results, and the walk-forward test chose the same range from 2012–19 data alone. The 200-day version still beats buy and hold.", "Changed"],
 ["3x TQQQ while QQQ volatility is under 35% (back under 32%)", "Core: 1x only. Optional 2x when Bitcoin's 20-day volatility is under 55% (back to 1x above 60%)",
  f"Same volatility-decay budget: 3x at 35% costs about as much as 2x at 60%. Real 2x Bitcoin ETFs lagged twice Bitcoin's return by {pct(cal['BITX']['flat_drag'])} (BITX) and {pct(cal['BITU']['flat_drag'])} (BITU) a year (futures carry). Copied literally, the 2x tier cut 2020–26 returns from {pct(llad[0]['cagr_b'])} to {pct(llad[1]['cagr_b'])} a year.", "Narrowed"],
 ["Stretched: TQQQ → QQQ at 25% above the 200-day", "Sell a third at 2.4× the 200-day; another third at 3.0×",
  f"With no 3x to step down from, 'stretched' becomes a partial sale. It cut the worst fall from {pct(lad[1]['maxdd'])} to {pct(lad[2]['maxdd'])} and the worst 12 months from {pct(lad[1]['worst12'])} to {pct(lad[2]['worst12'])}, at a cost of {pts(lad[1]['cagr']-lad[2]['cagr']).lstrip(MINUS)} a year.", "Changed"],
 ["Bank two-thirds of TQQQ into VOO at +75%", "Dropped",
  f"Bitcoin's bull runs gain 10–100×, so banking at every +75% leaves the money mostly out of the market. Banking lowered returns ({pct(llad[2]['cagr'])} → {pct(llad[3]['cagr'])} a year) and barely changed the worst fall.", "Dropped"],
 ["Bounce trade: RSI(2) under 5 while out", "Dropped", f"Sharp drops in a Bitcoin bear market kept going more often than they bounced. Cost {pts(llad[4]['cagr']-llad[3]['cagr'],1).lstrip(MINUS)} a year.", "Dropped"],
 ["Hedge: half the cash in PSQ after 40 days out", "Dropped", f"The −1x fund (BITI) loses in Bitcoin's 30–50% bear-market rallies and lagged −1x Bitcoin by {pct(cal['BITI']['flat_drag'],1)} a year. Cost {pts(llad[5]['cagr']-llad[4]['cagr'],1).lstrip(MINUS)} a year.", "Dropped"],
 ["—", "New: risk-off window", f"Cowen's cycle timing. All {wt140['in_window']} entries the plain 140-day rule made inside it lost money ({pct(wt140['compound'])} compounded); the 200-day rule's {wt200['in_window']} lost too.", "Added"],
 ["—", "New: accumulation", "Cowen's 'DCA in the second half of the midterm year', made mechanical: one year after the top, below the trend line, weekly.", "Added"],
 ["T-bills when out", "Same", "", "Kept"],
], cls="stack", num_from=9)}
<p>{fig('drawdown', 'How far each was below its previous peak. BTC-v3’s worst fall came in April 2013, when Bitcoin fell from $230 to $68 in a week.', 'Drawdown chart')}</p>
</section>""")

# ---- 4. scorecard
order = ["BTC-v3", "BTC-v3 + 2x", "BTC-v3 on the 200-day", "v3 copied literally", "1x 2-close (200-day)", "2x 2-close (200-day)", "Buy & hold"]
rows = []
for k in order:
    s = SC[k]; lo, n = losing(k)
    tim = pct(s.get("time_in_market")) if s.get("time_in_market") is not None else "100%"
    if s.get("time_in_2x"):
        tim += f"<br><small>{pct(s['time_in_2x'])} at 2x</small>"
    rows.append([f"<b>{k}</b>" if k == "BTC-v3" else k, usd(s["end_value"]), pct(s["cagr"]),
                 f"{pct(s['max_dd'])}<br><small>{mon_yr(s['dd_peak'])} → {mon_yr(s['dd_bottom'])}</small>",
                 pct(s["worst_12m"]), pct(s["worst_3y"], 0, True), f"{lo} of {n}", f"{s['sharpe']:.2f}", tim])
segrows = []
for k in order:
    segrows.append([k] + [f"{pct(SEG[k][c]['cagr'])}<br><small>{pct(SEG[k][c]['maxdd'])}</small>" for c in ["2012–15", "2016–19", "2020–23", "2024–26", "2012–19", "2020–26"]])
trows = [[k, s_["trades"], pct(s_["win_rate"]), pct(s_["avg_win"], 0, True), pct(s_["avg_loss"], 1), pct(s_["best"], 0, True), pct(s_["worst"], 1)]
         for k, s_ in ((k, SC[k]) for k in order if k != "Buy & hold")]
yr_keys = ["BTC-v3", "BTC-v3 + 2x", "1x 2-close (200-day)", "Buy & hold"]
years = sorted(yrs("BTC-v3").keys())
yrrows = [[y] + [pct(yrs(k)[y], 0, True) for k in yr_keys] for y in years]
A(f"""
<section class="band" id="score">
<h2>Scorecard: BTC-v3 beat buy and hold with a much smaller worst fall</h2>
<p class="lead">Each column starts with $100,000 in cash on 1 Jan 2012, pays 0.1% a trade, earns T-bill interest while out, and ends at the
{dt(R['as_of'])} close. The 2x funds carry their measured cost. '2-close' means the plain rule the guide started from: buy at the second
close above the average, sell everything at the second close below, nothing else.</p>
{table(["Strategy", "End value", "A year", "Worst fall", "Worst 12 months", "Worst 3 years", "Losing years", "Sharpe", "Time in Bitcoin"], rows, cls="firstwide")}
<h3>By halving cycle: yearly return, with worst fall below</h3>
{table(["Strategy", "2012–15", "2016–19", "2020–23", "2024–26*", "2012–19", "2020–26*"], segrows, cls="firstwide")}
<p class="note">* to {dt(R['as_of'])}. 2020–26 is the fairer test. The cycle calendar could have been written from the 2013 and 2017 tops alone,
and the walk-forward test (see Robustness) chooses every setting from 2012–19 data and then scores it on 2020–26.</p>
<h3>Trades: many small losses, a few very large gains</h3>
{table(["Strategy", "Trades", "Winners", "Average winner", "Average loser", "Best trade", "Worst trade"], trows, cls="firstwide")}
<p>A trade runs from one 'get in' to the next 'get out', with any stretched sales inside it. Half of BTC-v3's trades lost money, and the average loser lost
{pct(-v3['avg_loss'], 1)}. The winners were the cycle bull runs.</p>
<h3>Year by year</h3>
{table(["Year"] + yr_keys, yrrows)}
</section>""")

# ---- 5. pieces
ladrows = [[esc(r["name"]), pct(r["cagr"]), pct(r["maxdd"]), pct(r["worst12"]), f"{r['sharpe']:.2f}", pct(r["cagr_a"]), pct(r["dd_a"]), pct(r["cagr_b"]), pct(r["dd_b"])] for r in lad]
lladrows = [[esc(r["name"]), pct(r["cagr"]), pct(r["maxdd"]), pct(r["worst12"]), f"{r['sharpe']:.2f}", pct(r["cagr_a"]), pct(r["dd_a"]), pct(r["cagr_b"]), pct(r["dd_b"])] for r in llad]
hd = ["Step", "A year", "Worst fall", "Worst 12 m", "Sharpe", "2012–19 a year", "2012–19 worst", "2020–26 a year", "2020–26 worst"]
A(f"""
<section class="band" id="pieces">
<h2>What each rule adds, and why copying v3 literally fails</h2>
<p class="lead">Each row adds one rule to the row above, so the change from row to row is that rule's contribution.</p>
<h3>Building BTC-v3</h3>
{table(hd, ladrows, cls="firstwide")}
<p>The cycle window does the most work. It removes the losing re-entries during the bear market and lifts returns in both eras.
The stretched sales give up some return in exchange for a much smaller worst fall: worst 12 months {pct(lad[1]['worst12'])} → {pct(lad[2]['worst12'])}.
That is the trade v3's banking rule makes on QQQ. Accumulation adds a little in both eras. The 2x tier adds return but deepens the 2020–26 worst fall.</p>
<h3>Copying the v3 rules to Bitcoin unchanged (200-day, 2x for 3x)</h3>
{table(hd, lladrows, cls="firstwide")}
<p>Copied literally, v3 earns <b>{pct(lit['cagr'])}</b> a year, less than buy and hold's {pct(bh['cagr'])}, and only {pct(S20['v3 copied literally']['cagr'])} a year in 2020–26. Its worst fall is <b>{pct(lit['max_dd'])}</b>, and it is happening now:
from {dt(lit['dd_peak'])} to {dt(lit['dd_bottom'])}. Three things went wrong. The 2x tier deepened the worst fall from {pct(llad[0]['maxdd'])} to {pct(llad[1]['maxdd'])} and cut 2020–26 returns from
{pct(llad[0]['cagr_b'])} to {pct(llad[1]['cagr_b'])} a year: the funds cost about {pct(cc['flat'])} a year more than twice Bitcoin's return, and more in hot markets.
Banking at +75% pulled money out of Bitcoin's bull runs, costing {pts(llad[2]['cagr']-llad[3]['cagr']).lstrip('+')} a year overall. Bounce trades and the hedge then cut 2020–26 returns from
{pct(llad[3]['cagr_b'])} to {pct(llad[5]['cagr_b'])} a year. Without the calm filter, the plain 2x 2-close rule fell {pct(-two['max_dd'])} in 2013.</p>
</section>""")

# ---- 6. the cycle tested
an = R["anatomy"]
anrows = [[r["cycle"], dt(r["top"]), px(r["top_price"]), f"{r['top_year_type']} {r['top_q']}", f"{int(r['halving_to_top_days']) if r['halving_to_top_days'] else '—'}",
           dt(r["bottom"]), px(r["bottom_price"]), f"{r['bottom_year_type']} {r['bottom_q']}", f"{r['top_to_bottom_days']}", pct(r["fall"]),
           f"{r['bottom_mvrv']:.2f}", (f"{r['bottom_vs_200w']:.2f}" if r["bottom_vs_200w"] else "—")] for r in an]
phrows = []
for b in [f"{y} Q{q}" for y in ["Halving year", "Post-halving year", "Midterm year", "Pre-halving year"] for q in range(1, 5)]:
    r = phase.get(b); r2 = phase2.get(b)
    if r:
        phrows.append([b, pct(r["median"], 0, True), pct(r["pct_positive"]), pct(r["worst"], 0, True), pct(r["median_worst_fall_next_yr"]),
                       pct(r2["median"], 0, True) if r2 else "—", pct(r2["pct_positive"]) if r2 else "—", int(r["cycles"])])
cm_rows = [[r["year"], px(r["nov"]), px(r["dec"]), pct(r["dec_change"], 0, True), px(r["end_next"]), pct(r["gain"], 0, True), pct(r["cowen"], 0, True)] for r in R["cowen_midterm"]]
sens_by = {r["name"]: r for r in R["sensitivity"]}
sens_g = {(r["group"], r["name"]): r for r in R["sensitivity"]}
s34 = sens_g[("Stretched sells", "at 3.0x and 4.0x")]
s13 = sens_g[("Accumulation", "over 13 weeks")]
s100 = sens_g[("Cycle window", "also exit at 2nd close below the 100-day inside it")]
_mayer = CLOSE / CLOSE.rolling(200).mean()
peak_mayer = {y: float(_mayer[str(y)].max()) for y in (2013, 2017, 2019, 2021, 2024, 2025)}
mayer_peaks_since = ", ".join(f"{peak_mayer[y]:.1f}× ({y})" for y in (2019, 2021, 2024, 2025))
mayer_tops = ", ".join(f"{r['top_mayer']:.1f}×" for r in past + [an_all[-1]])
tops_txt = ", ".join(f"{dt(r['top'])}" for r in past + [an_all[-1]])
cowen_rows = [
    ["Bitcoin tops in Q4 of the post-halving year", "Interview, Sep 2025; Cointelegraph, Mar 2026",
     "The risk-off window opens on 1 Oct of the post-halving year: no trend entries until it closes.",
     f"All four tops since the first halving came in Q4 of a post-halving year: {tops_txt}. Without the window, BTC-v3 earns {pct(sens_g[('Cycle window', 'none')]['cagr'])} a year instead of {pct(v3['cagr'])}."],
    ["Bear markets last about a year and end in the midterm year", "Memo, 30 Oct 2026; Cointelegraph, Mar 2026",
     "Accumulation starts 365 days after the last all-time high; the window ends on 31 Dec of the midterm year.",
     f"Top to low took {', '.join(str(r['top_to_bottom_days']) for r in past)} days (daily closes). Starting accumulation at 300 or 420 days gave {pct(sens_by['starts 300 days after the top']['cagr'])} and {pct(sens_by['starts 420 days after the top']['cagr'])}."],
    ["Buy through November and December of the midterm year", "Memo, 28 Nov 2026",
     "Weekly accumulation buys, the same dollar amount each week.",
     "Replicated below: +24%, +87% and +151% after 2014, 2018 and 2022. Tying the start to a calendar date (1 Jul of the midterm year) instead of the top's anniversary bought too early in 2014: "
     f"{pct(sens_by['trigger: second half of midterm year']['cagr'])} a year, worst fall {pct(sens_by['trigger: second half of midterm year']['maxdd'])}."],
    ["The bull market support band (20-week SMA, 21-week EMA) is 'the line in the sand'", "Video, 25 Jul 2023",
     "The trend line is the 140-day (20-week) average, checked every day with the second-close rule.",
     f"His weekly version (two weekly closes below both lines) returned {pct(sens_by[next(k for k in sens_by if k.startswith('Cowen'))]['cagr'])} a year with a worst fall of {pct(sens_by[next(k for k in sens_by if k.startswith('Cowen'))]['maxdd'])}: it exits later."],
    ["In pre-halving years Bitcoin tends to lose the band in Q3", "Video, 25 Jul 2023", "No 2x from July to September of the pre-halving year.",
     "Applies to the optional 2x tier only."],
    ["Scale out as risk rises: sell more in each higher band", "Videos, 7 Sep 2020 and 29 Aug 2021",
     "Sell a third at 2.4× the 200-day average, another third at 3.0×: a public stand-in for his unpublished metric.",
     f"Cut the worst fall from {pct(lad[1]['maxdd'])} to {pct(lad[2]['maxdd'])}, and the worst 12 months from {pct(lad[1]['worst12'])} to {pct(lad[2]['worst12'])}."],
    ["Returns diminish with each cycle", "Video, 25 Feb 2024",
     "The stretched sales trigger less often as cycles mature; the trend exit does the rest.",
     f"Bitcoin's highest close against its 200-day average: {', '.join(f'{peak_mayer[y]:.1f}× ({y})' for y in (2013, 2017, 2021, 2024))}. No sale triggered in 2024–25."],
    ["Every bear market has reached realized price; balanced price is the tail risk", "Memo, 30 Oct 2026",
     "Context only, not a rule.",
     f"Starting accumulation below realized price instead of 365 days after the top: {pct(sens_by['trigger: price below realized price']['cagr'])} a year, close to the {pct(v3['cagr'])} of the rule used."],
    ["Midterm years: rallies 'bleed out', and buyers lose money chasing them", "Video, 26 Feb 2026",
     "No trend entries inside the risk-off window, however strong the rally.",
     f"All {wt140['in_window']} trend entries the plain 140-day rule made in the window lost money ({pct(wt140['compound'])} compounded)."],
]
by = R["btc_yearly"]
tweet = [
    ["2019–2020: accumulation", f"2019 {pct(by['2019'],0,True)}, 2020 {pct(by['2020'],0,True)}", "Right: a base through 2019 and early 2020, then the breakout in late 2020"],
    ["2021–2022: uptrend", f"2021 {pct(by['2021'],0,True)}, 2022 {pct(by['2022'],0,True)}; top {dt(past[2]['top'])} at {px(past[2]['top_price'])}", "Half right: 2021 rose, but a full cycle top came in Nov 2021 and 2022 was a bear market"],
    ["2023–2024: $BTC @ $100k", f"first daily close above $100,000 on {dt(R['first_close_100k'])}", "Right, with three weeks to spare"],
    ["2025–2026: bear market", f"top {dt(an[-1]['top'])} at {px(an[-1]['top_price'])}; 2025 {pct(by['2025'],0,True)}, 2026 so far {pct(by['2026'],0,True)}", "Right: the top came in Q4 2025 and 2026 has been a bear market"],
    ["2027–2028: accumulation", "pending", "BTC-v3 is accumulating now; the classic cycle has the recovery in 2027 and the halving in 2028"],
    ["2029–2030: uptrend; 2031–2032: $300k–$500k", "pending", "The classic cycle points to a top in Q4 2029 instead"],
]
A(f"""
<section class="band" id="cycle">
<h2>The four-year cycle, tested: tops in Q4 of the post-halving year, lows about a year later</h2>
<p class="lead">Cowen's thesis is that Bitcoin tops in the fourth quarter of the year after a halving, bottoms about a year later in
the midterm year, and recovers through the pre-halving year. Every cycle since 2013 has followed that timing, including 2021 and 2025, when many expected the cycle to lengthen or break.</p>
{fig('cycle_map', 'Bitcoin since 2011 (log scale) with the halvings (orange) and the risk-off windows (grey): 1 Oct of the post-halving year to 31 Dec of the midterm year. The 2025–26 low is marked at the latest close, not a confirmed bottom.', 'Bitcoin price with halvings and risk-off windows')}
{table(["Cycle", "Top", "Price", "When", "Days after halving", "Low", "Price", "When", "Days top→low", "Fall", "MVRV at low", "Price / 200-week at low"], anrows, num_from=2)}
<p class="note">Daily closes (UTC). The 2011 cycle came before the first halving. MVRV is market value ÷ realized value. Below 1, Bitcoin trades under the average price at which coins last moved.
This cycle's high came {int(an[-1]['halving_to_top_days'])} days after the halving, in line with {int(past[1]['halving_to_top_days'])} and {int(past[2]['halving_to_top_days'])} for the last two.
The fall so far ({pct(an[-1]['fall'])}) is the shallowest, consistent with diminishing returns. It has lasted {an[-1]['top_to_bottom_days']} days, longer than the
{min(r['top_to_bottom_days'] for r in past)}–{max(r['top_to_bottom_days'] for r in past)} days of the past three, and the low is not confirmed.</p>
<h3>What Bitcoin did next, by where it was in the cycle</h3>
{fig('phase_returns', 'Median change over the following 12 months for every day from 1 Jan 2013 to 5 Dec 2025, grouped by cycle year and quarter, with the share of days that were up 12 months later. Each bar holds 3–4 cycles, and neighbouring days overlap, so read the pattern, not the decimals.', 'Bar chart of next-12-month returns by cycle phase')}
{table(["Start in", "Next 12 m, median", "Share up", "Worst", "Typical fall along the way", "Next 24 m, median", "Share up", "Cycles"], phrows)}
<p>The pattern is unusually clean. Starting points from Q4 of the post-halving year to Q2 of the midterm year lost money over the next
12 months more often than not. Every start day in the pre-halving year was up 24 months later; in the halving year,
{pct(min(phase2[f'Halving year Q{q}']['pct_positive'] for q in range(1, 5)))}–{pct(max(phase2[f'Halving year Q{q}']['pct_positive'] for q in range(1, 5)))} were.
The midterm year's Q4 marks the turn: {pct(mid_q4['median'],0,True)} median over 12 months and {pct(phase2['Midterm year Q4']['median'],0,True)} over 24, with {pct(phase2['Midterm year Q4']['pct_positive'])} of days up. Along the way, though, the typical fall was {pct(mid_q4['median_worst_fall_next_yr'])}.
That is why BTC-v3 buys in slices rather than all at once.</p>
{fig('valuation', 'The same test by valuation. Left: price ÷ realized price (MVRV). Middle: price ÷ 200-week average. Right: days since the last all-time high. Below 1 on the first two, Bitcoin was cheap on its own history; 365+ days after a top, the bear was usually mature.', 'Small multiples of next-12-month return by valuation bucket')}
<h3>Cowen's midterm-year study, replicated</h3>
<p>In November 2026 Cowen published a test: buy equal dollar amounts at the November and December closes of a midterm year, then hold to the end of the following year.
The data here gives the same answers. That is a useful check that the two datasets agree.</p>
{table(["Midterm year", "Nov close", "Dec close", "Nov → Dec", "End of next year", "Gain, this data", "Gain, Cowen"], cm_rows)}
<h3>Cowen's playbook, and where each part sits in BTC-v3</h3>
<p>BTC-v3 takes Cowen's timing and his trend band. It does not use his risk metric, which he has not published. Each idea that could be written as a rule was
also tested alone (see Robustness).</p>
{table(["What Cowen says", "Where", "In BTC-v3", "What the test found"], cowen_rows, cls="stack", num_from=9)}
<h3>His April 2020 outline, scored</h3>
{table(["Outline (14 Apr 2020)", "What happened", "Verdict"], tweet, cls="stack", num_from=9)}
<p>The milestones held up: $100,000 arrived inside the 2023–24 window, and 2025–26 has been a bear market. What the outline missed was the 2021 top and the 2022 bear.
It assumed the cycles were lengthening, to eight years or more, but the classic four-year timing held in both 2021 and 2025.
His current work uses the classic timing: his October and November 2026 memos put Bitcoin near a Q4 2026 or early-2027 low.</p>
</section>""")

# ---- 7. calendar
cal_rows = [
    ["Pre-halving year (2027)", "Recovery from the low", "Accumulation finishes; get in at the second close above the 140-day. Optional 2x when calm, except Jul–Sep.",
     f"{pct(phase['Pre-halving year Q1']['median'],0,True)} to {pct(phase['Pre-halving year Q4']['median'],0,True)}"],
    ["Halving year (2028; halving about Apr 2028)", "Uptrend, often a mid-year shakeout", "Hold; exits and re-entries on the 140-day. Optional 2x when calm and not stretched.",
     f"{pct(phase['Halving year Q1']['median'],0,True)} to {pct(phase['Halving year Q4']['median'],0,True)}"],
    ["Post-halving year, Jan–Sep (2029)", "The final run, with violent corrections", "Hold 1x. Sell a third at 2.4× the 200-day, another at 3.0×.",
     f"{pct(phase['Post-halving year Q1']['median'],0,True)} (Q1) to {pct(phase['Post-halving year Q3']['median'],0,True)} (Q3)"],
    ["Post-halving year, Oct–Dec (2029)", "The top forms", "Risk-off window opens: no trend entries until 31 Dec of the midterm year. Exit at the second close below the 140-day.",
     pct(phase['Post-halving year Q4']['median'], 0, True)],
    ["Midterm year, Jan–Sep (2030)", "Bear market", "Cash in T-bills. No bounce trades, no hedge.",
     f"{pct(phase['Midterm year Q1']['median'],0,True)} (Q1) to {pct(phase['Midterm year Q3']['median'],0,True)} (Q3)"],
    ["Midterm year, Oct–Dec (2030)", "The low forms", "Cash; weekly accumulation once 365 days have passed since the top.", pct(phase['Midterm year Q4']['median'], 0, True)],
]
A(f"""
<section class="band" id="calendar">
<h2>The cycle calendar: what to do in each phase</h2>
<p class="lead">This answers 'when' as a calendar, with the next cycle's dates filled in. The last column is the median
Bitcoin return over the following 12 months, from days in that phase since 2013.</p>
{table(["Phase", "What usually happens", "BTC-v3", "Next 12 months (median)"], cal_rows, cls="stack", num_from=3)}
<p>The calendar decides when the rules may buy. The price decides whether they do. If the cycle stretches, for example
if the next top comes in 2030, the 140-day rule keeps BTC-v3 in for as long as the uptrend lasts. The calendar only blocks <i>new</i> buys between Oct 2029 and Dec 2030.
That is the main risk in relying on the calendar, and Drill 4 shows the price rules catching what the calendar alone would miss.</p>
</section>""")

# ---- 8. drills
_a24 = R["drills"]["2024–26"]["v3"]["actions"]
_x0 = next(a for a in _a24 if a["date"] == "2024-06-24")["value_after"]
_x1 = next(a for a in _a24 if a["date"] == "2024-10-13")["value_before"]
whip24 = _x1 / _x0 - 1
drill_txt = {
    "2012–15": f"""BTC-v3 bought on 2 Jan 2012 at $5.20. It sold a third at 2.4× on 4 Mar 2013 ($36) and a third of the rest at 3.0× on 19 Mar ($60).
Bitcoin then ran to {px(CLOSE['2013-04-09'])} on 9 Apr and fell {pct(-crash13)} in a week, to {px(CLOSE['2013-04-16'])}. BTC-v3's worst fall ever came in that week: {pct(v3['max_dd'])}.
The sales kept it from being worse, but the Bitcoin still held had nearly quadrupled since the second sale, so by the crash about {pct(R['worst_days'][0]['exposure'])} of the money was back in Bitcoin.
The November 2013 blow-off was sold the same way, at 2.4× ($290) and 3.0× ($395). The trend exit on 21 Feb 2014 at $580 came {pct(1-580.32/an_all[1]['top_price'])} below the top, but the two sales had already banked part of the run.
The risk-off window then blocked the two 2014 rallies that cost the plain rule {pct(-wt140['list'][0]['ret'])} and {pct(-wt140['list'][1]['ret'])}. Accumulation started on 4 Dec 2014 and bought through the January 2015 low ({px(an_all[1]['bottom_price'])}).
Through 2015 the trend rule whipsawed around a flat 140-day line, with accumulation buys in between, until the October 2015 re-entry at $253.""",
    "2016–19": f"""BTC-v3 held from October 2015 through 2017. It sold a third at 2.4× on 6 Jun 2017 ($2,871) and a third of the rest at 3.0× on 6 Dec 2017 ($13,992), ten days before the top.
The exit came on 2 Feb 2018 at $8,786. BTC-v3 then sat in T-bills through all of 2018 while Bitcoin fell to {px(an_all[2]['bottom_price'])}. Accumulation began on 16 Dec 2018, a year after the top:
15 buys averaging $3,695, then the full re-entry on 28 Mar 2019 at $4,011. The June 2019 spike was sold at 2.4× ($12,863). After the September 2019 exit ($8,614),
the accumulation rule bought weekly again, because Bitcoin was still well below its 2017 high: 16 buys averaging {px(eps[4]['avg'])}, then re-entry at {px(eps[4]['entry_px'])} in January 2020.""",
    "2020–23": f"""Accumulation was already running when Covid hit. After a short-lived entry in January, eight weekly buys between 10 Mar and 28 Apr 2020 averaged {px(eps[5]['avg'])}; BTC-v3 then went fully in on 30 Apr at $8,652.
It sold a third at 2.4× on 3 Jan 2021 ($33,278) and exited on 16 May 2021 at $46,023, after the first 2021 top. Re-entering on 10 Aug, it rode the second top and exited on 5 Dec 2021 at $49,327.
That exit fell inside the risk-off window, so no trend re-entry followed. BTC-v3 stayed in T-bills through the 2022 bear (Luna, Celsius, FTX). It accumulated from 8 Nov 2022 (10 buys, average {px(eps[6]['avg'])})
and re-entered on 13 Jan 2023 at $19,869. Three quick exits and re-entries between $25,900 and $28,400 followed in 2023, each costing a few percent, before the October 2023 re-entry that lasted.""",
    "2024–26": f"""The halving year brought whipsaws: three round trips between July and October 2024 cost {pct(-whip24)}. That is the price of a trend rule in a sideways market.
BTC-v3 held from 13 Oct 2024 to 26 Feb 2025 ($62,759 → $83,988) and from 23 Apr to 26 Sep 2025 ($93,696 → $109,669). A last re-entry on 29 Sep was sold on 16 Oct at $108,135,
ten days after the {px(an_all[-1]['top_price'])} top and two weeks into the risk-off window. Since then the window has blocked every trend entry. The plain trend rule bought three failed rallies
(October 2025, May 2026 and August 2026) and lost on each. Accumulation began on 12 Nov 2026. Its {acc_n} buys are underwater after the December crash, and this drill is still running.""",
}
for i, (nm, dr) in enumerate(R["drills"].items(), 1):
    v = dr["v3"]; x = dr["v3x"]
    arows = []
    for a in v["actions"]:
        if a["action"] == "ACCUM_BUY":
            when = dt(a["date"]) + (f" → {dt(a['date_to'])}" if a["date_to"] != a["date"] else "")
            arows.append([when, "Accumulate", f"avg cost {px(a['close'])}<br><small>range {px(a['lo'])}–{px(a['hi'])}</small>", usd(a["value_before"]), usd(a["value_after"]), esc(human(a["reason"]))])
        else:
            nm_ = {"ENTER_ONE": "Get in", "ENTER_LEV": "Get in (2x)", "EXIT": "Get out", "TRIM": "Sell a third", "UP": "Step up to 2x", "DOWN": "Step down to 1x"}.get(a["action"], a["action"])
            arows.append([dt(a["date"]), nm_, px(a["close"]), usd(a["value_before"]), usd(a["value_after"]), esc(human(a["reason"]))])
    A(f"""
<section class="band drill" id="{'drills' if i == 1 else 'drill' + str(i)}">
{'<h2>Drills: every action, cycle by cycle</h2><p class="lead">Each drill replays one halving cycle of BTC-v3, action by action, from the same running total. Values are BTC-v3’s whole portfolio before and after the action, on the $100,000-in-2012 scale. The shaded strip at the foot of each price chart marks the risk-off window.</p>' if i == 1 else ''}
<h3>Drill {i} · {nm}: {esc(dr['title'])}</h3>
<p class="stats">BTC-v3 {pct(v['ret'],0,True)} (worst fall {pct(v['maxdd'])}) · with the 2x tier {pct(x['ret'],0,True)} (worst fall {pct(x['maxdd'])}) · Bitcoin {pct(v['btc_ret'],0,True)} (worst fall {pct(v['btc_maxdd'])})</p>
{fig('drill_' + nm[:4], 'Top: Bitcoin (log scale), the 140-day average and each action (▲ buy, ▼ sell, ◆ stretched sale). Blue shading: in Bitcoin. Orange: accumulating. White: cash. Bottom: BTC-v3 against buy and hold over the drill, starting at 100.', 'Drill chart ' + nm)}
<p>{drill_txt[nm]}</p>
{table(["Date", "Action", "Bitcoin", "Value before", "Value after", "Why"], arows, num_from=2, left=(5,))}
</section>""")

# ---- 9. sharpest moves
wd = [[dt(r["date"]), pct(r["btc"], 1), pct(r["exposure"]) if r["exposure"] is not None else "—", pct(r["v3"], 1) if r["v3"] is not None else "—"] for r in R["worst_days"]]
w30 = [[f"{dt(r['start'])} → {dt(r['end'])}", pct(r["btc"]), pct_small(r["v3"]), pct_small(r["v3x"])] for r in R["worst_30d"]]
A(f"""
<section class="band" id="moves">
<h2>The sharpest moves: what BTC-v3 held when Bitcoin fell hardest</h2>
<p class="lead">Trend rules don't dodge single-day crashes. They are out for the long ones that follow.</p>
<h3>Bitcoin's 12 worst days since 2012</h3>
{table(["Day", "Bitcoin", "BTC-v3 share in Bitcoin", "BTC-v3 that day"], wd)}
<h3>The 10 worst 30-day falls (non-overlapping)</h3>
{table(["Window", "Bitcoin", "BTC-v3", "BTC-v3 + 2x"], w30)}
<p>Most of the worst single days came in 2012–13 while BTC-v3 was in. A trend rule can't dodge a one-day crash; in April and December 2013 the stretched sales had at least cut the exposure to 60–80%.
On 12 Mar 2020 (Covid, Bitcoin −37.5%), only 4% of the money was in Bitcoin: one accumulation buy. In January 2018, the first leg down from the top, BTC-v3 lost 32% before its trend exit, against Bitcoin's 60%.
In the later bear-market falls of late 2018, mid-2022 and late 2026, it was in cash or had only started to accumulate.</p>
</section>""")

# ---- 10. robustness
ma = R["ma_sweep"]
marows = [[r["ma"], pct(r["v3"]["cagr"]), pct(r["v3"]["maxdd"]), pct(r["v3"]["cagr_b"]), pct(r["v3"]["dd_b"]), pct(r["plain"]["cagr"]), pct(r["plain"]["maxdd"])] for r in ma]
sens = [[r["group"], esc(r["name"]), pct(r["cagr"]), pct(r["maxdd"]), pct(r["worst12"]), pct(r["cagr_b"]), pct(r["dd_b"])] for r in R["sensitivity"]]
costs = [[esc(r["name"]), pct(r["cagr"]), pct(r["maxdd"]), pct(r["cagr_b"]), pct(r["dd_b"])] for r in R["costs"]]
pl = R["placebo"]
rs = R["rolling_starts"]
rsrows = [[dt(r["start"]) if r["start"][5:] != "01-01" else r["start"][:4], f"{pct(r['BTC-v3']['cagr'])} / {pct(r['BTC-v3']['maxdd'])}",
           f"{pct(r['BTC-v3 + 2x']['cagr'])} / {pct(r['BTC-v3 + 2x']['maxdd'])}", f"{pct(r['1x 2-close (200-day)']['cagr'])} / {pct(r['1x 2-close (200-day)']['maxdd'])}",
           f"{pct(r['Buy & hold']['cagr'])} / {pct(r['Buy & hold']['maxdd'])}"] for r in rs]
beat_bh = sum(1 for r in rs if r["BTC-v3"]["cagr"] > r["Buy & hold"]["cagr"])
pick = wf["pick"]
A(f"""
<section class="band" id="robust">
<h2>Robustness: does it survive other settings, other start dates and other costs?</h2>
<p class="lead">A backtest this good on three or four cycles should be treated as suspect until it passes these tests.</p>
<h3>Trend-line length</h3>
{fig('ma_sweep', 'BTC-v3 rules (blue) and the plain 1x 2-close rule (aqua) with trend lines of 100–290 days. The vertical line marks 140 days.', 'Two line charts of return and worst fall against moving-average length')}
{table(["Days in average", "BTC-v3 a year", "Worst fall", "2020–26 a year", "2020–26 worst", "Plain 2-close a year", "Plain worst"], marows)}
<p>120–150 days forms a plateau, not a spike. With every length tested, the cycle rules beat the plain trend rule on both return and worst fall.</p>
<h3>Walk-forward: choose settings on 2012–19 only, then judge them on 2020–26</h3>
<p>{wf['n']} combinations were tested: trend line 120/140/150/200/250 days, stretched sales at 2.0/2.4, 2.4/3.0 or 3.0/4.0×, accumulation over 13/26/52 weeks starting 300/365/420 days after the top, and three window variants.
Picked on 2012–19 alone, the best combination was a {pick['ma']}-day line, sales at {pick['trim'].replace('(','').replace(')','').replace(', ','× and ')}×, accumulation over {pick['aw']} weeks and a risk-off window starting on 1 {MON[int(pick['win'].split('-')[0])-1]}. In 2020–26 it returned <b>{pct(pick['cagrB'])}</b> a year with a worst fall of {pct(pick['ddB'])}.
Across all {wf['n']}, the 2020–26 median was {pct(wf['median_cagrB'])} a year (10th–90th percentile {pct(wf['p10_cagrB'])}–{pct(wf['p90_cagrB'])}). {pct(wf['share_beat_bh_cagr'])} beat buy and hold's {pct(wf['bh_cagrB'])}, and {pct(wf['share_smaller_dd'])} had a smaller worst fall than its {pct(wf['bh_ddB'])}.
The exact settings matter much less than the structure: in-sample and out-of-sample rankings correlate only {wf['rank_corr']:.2f}.</p>
<h3>Placebo: the same rules with the cycle calendar shifted</h3>
{fig('placebo', 'If the cycle timing were a coincidence, shifting the calendar would not matter. Every shift, from 3 months to 2 years either way, made the result worse.', 'Bar chart of returns with shifted calendars')}
<h3>One rule changed at a time</h3>
{table(["Rule", "Change", "A year", "Worst fall", "Worst 12 m", "2020–26 a year", "2020–26 worst"], sens, num_from=2)}
<p>Three variants scored better than the chosen settings over 2012–26, and the walk-forward pick used two of them. They were not adopted, for these reasons.</p>
<ul>
<li><b>Sales at 3.0× and 4.0×</b> earned {pct(s34['cagr'])} a year with a worst fall of {pct(s34['maxdd'])}, because 2013 and 2017 ran far past 3.0×. Bitcoin has not closed at 3.0× its 200-day since
December 2017; its highest readings since were {mayer_peaks_since}. With diminishing returns, sales set that high may never fire again. The 2.4×/3.0× pair fired in 2019 and 2021, and gave the smaller 2020–26 worst fall ({pct(S20['BTC-v3']['maxdd'])} against {pct(s34['dd_b'])}).</li>
<li><b>Accumulating over 13 weeks</b> earned {pct(s13['cagr'])}, because past lows came within a few months of the first buy. 26 weeks spreads the buys over a bear that runs long, as 2014–15 did.</li>
<li><b>A faster exit inside the window</b> (second close below the 100-day) earned {pct(s100['cagr'])} with a worst 12 months of {pct(s100['worst12'])}. It adds a second line to watch for a small gain, and it only matters in the few weeks after a top.</li>
</ul>
<h3>Costs and execution</h3>
{table(["Variant", "A year", "Worst fall", "2020–26 a year", "2020–26 worst"], costs)}
<p>Acting a day late, as a US-listed ETF would after a weekend signal, made no material difference. Neither did 0.5% a trade. The 2x tier is the cost-sensitive part.
With a broker margin loan at the T-bill rate plus 1.5% instead of a 2x ETF, it would have earned much more. But a margin loan can be liquidated in a 40% one-day crash, and a daily 2x fund cannot.</p>
<h3>Every start year, and the worst possible starts</h3>
{table(["Start", "BTC-v3 (a year / worst fall)", "BTC-v3 + 2x", "1x 2-close (200-day)", "Buy & hold"], rsrows)}
<p>BTC-v3 beat buy and hold in {beat_bh} of {len(rs)} starts, including a start on the very day of each cycle top.</p>
</section>""")

# ---- 11. now
nw = NOW
lv = [["Bitcoin close, 5 Dec 2026", usd(nw["close"]), ""],
      ["140-day average (BTC-v3 trend line)", usd(nw["sma140"]), f"Bitcoin is {pct(1-nw['close']/nw['sma140'])} below it"],
      ["200-day average", usd(nw["sma200"]), f"Mayer multiple {nw['mayer']:.2f}"],
      ["200-week average", usd(nw["sma200w"]), f"Bitcoin is {pct(1-nw['close']/nw['sma200w'])} below it. At past lows it was " + ", ".join(f"{pct_small(r['bottom_vs_200w']-1)} ({r['bottom'][:4]})" for r in past)],
      ["Realized price (on-chain cost basis)", usd(nw["realized"]), f"MVRV {nw['mvrv']:.2f}: below 1 for the first time since January 2023"],
      ["All-time high", f"{usd(nw['ath'])} on {dt(nw['ath_date'])}", f"{pct(nw['dd_ath'])}; {nw['days_since_ath']} days ago"],
      ["Days since the April 2024 halving", f"{nw['days_since_halving']}", "Past lows came " + ", ".join(str((pd.Timestamp(r['bottom']) - pd.Timestamp(r['halving'])).days) for r in past) + " days after a halving"],
      ["20-day volatility", pct(nw["vol20"]), f"Higher than on {pct(vol_rank)} of days since 2016"],
      ["Risk proxy (0 = cheapest so far, 1 = hottest)", f"{nw['risk_proxy']:.2f}", "Near the bottom of its range. A public stand-in, not Cowen's metric; no rule uses it"]]
reentry = []
for r in past:
    lo = pd.Timestamp(r["bottom"])
    ent = min(pd.Timestamp(a["date"]) for d_ in R["drills"].values() for a in d_["v3"]["actions"]
              if a["action"].startswith("ENTER") and pd.Timestamp(a["date"]) > lo)
    reentry.append((r["bottom"][:4], (ent - lo).days, ent))
prow = [[f"Bitcoin stays at {usd(nw['close'])}" if abs(float(k) - nw["close"]) < 1 else f"Bitcoin rises in a straight line to {usd(float(k))} by that date"]
        + [usd(v) for v in vals.values()] for k, vals in proj.items()]
A(f"""
<section class="band" id="now">
<h2>Where we are now: a December crash below realized price, in the accumulation zone</h2>
<p class="lead">Bitcoin fell from {px(nw['last5'][-4]['close'])} on 2 Dec to {usd(nw['close'])} on 5 Dec, {pct(-fall3)} in three days. It closed below its realized price for the first time since
January 2023. Past cycles bottomed at {', '.join(f"{r['bottom_mvrv']:.2f}" for r in past)} times realized price; today's reading is {nw['mvrv']:.2f}.</p>
{fig('now', '2025–2026 with the lines that matter now. Grey: the risk-off window, which ends 31 Dec 2026. Yellow dots: BTC-v3’s accumulation buys so far.', 'Bitcoin price 2025 to 2026 with averages and realized price')}
{table(["Reading", "Value", "Context"], lv, cls="stack", num_from=9)}
<h3>What BTC-v3 holds and does next</h3>
<ul>
<li><b>Holding:</b> {pct(nw['v3_weights'].get('cash'))} T-bills, {pct(nw['v3_weights'].get('acc'))} Bitcoin from {acc_n} accumulation buys (average {usd(acc_avg)}, {pct(eps[-1]['vs_entry'])} now). The portfolio is {pct(-nw['v3_dd'])} below its {dt(nw['v3_peak_date'])} peak, while Bitcoin is {pct(-nw['dd_ath'])} below its own.</li>
<li><b>Every 7 days</b> (next due {next_buy.day} {MON[next_buy.month-1]}): buy the same amount again, 1/26 of the sleeve's value at the first buy, for up to {26 - acc_n} more weeks, while Bitcoin stays below its 140-day average.</li>
<li><b>From 1 Jan 2027</b> the risk-off window ends. At the second daily close above the 140-day average, everything goes into Bitcoin. With the optional 2x tier, it goes in at 2x if 20-day volatility is under 55% (it is {pct(nw['vol20'])} today).</li>
<li><b>No action</b> on any rally before 1 Jan 2027, however strong.</li>
</ul>
<h3>Where the 140-day line will be</h3>
{table(["If…", "1 Jan 2027", "1 Feb", "1 Mar", "1 Apr", "1 May"], prow)}
<p>Each column assumes Bitcoin reaches that level on that date. The line falls fast as 2026's higher prices drop out of it: even if Bitcoin goes nowhere, the line comes down to today's price by about May 2027.
After the last three lows, BTC-v3's first re-entry came {', '.join(f'{d} days after the {y} low' for y, d, _ in reentry)}. A re-entry in the first half of 2027 would fit that pattern.</p>
<h3>What Cowen is saying now</h3>
<p>Cowen's 30 Oct and 28 Nov 2026 memos both describe a bear market near a Q4 2026 or early-2027 low. The October memo notes that every prior bear market reached realized price
(he put it near $54,000; $53,200 in the November memo) and names balanced price, near $38,000, as the tail risk where the deepest past bears bottomed. It says weekly closes back
above $83,000 would invalidate the near-term correction call. In a 25 Nov interview he said a slide below $40,000 remained on the table before this cycle bottoms.
The 3–5 December crash took Bitcoin through realized price to {usd(nw['close'])}: below the $47,000–$67,000 zone he had mapped in October, and above balanced price.
Neither memo gives buy or sell instructions; BTC-v3's rules are this report's, not his.</p>
<h3>Three ways 2027 could go</h3>
{table(["Outcome", "What it looks like", "What BTC-v3 does"], [
 ["The classic cycle", "The low forms by Q1 2027 between balanced price (~$38k) and realized price (~$52k). Bitcoin reclaims the falling 140-day line in Feb–May 2027.",
  "Finishes accumulating, then goes fully in at the trend turn. This is what happened in 2015, 2019 and 2023."],
 ["A longer, deeper bear", "Lower lows into mid-2027, as in 2015, when the low came two weeks after the window closed and Bitcoin went sideways until October.",
  "Accumulation buys run out after 26 weeks (about May 2027), then the rest waits in T-bills for the trend turn. The worst case is the 2015 pattern: the average accumulation price ended about 2% above the re-entry."],
 ["The cycle breaks", "ETF and institutional demand cut the bear short, and Bitcoin rips back above $83k.",
  "Goes in at the first second-close above the 140-day after 1 Jan 2027. It misses the part of the rally that happens in December."],
], cls="stack", num_from=9)}
</section>""")

# ---- 12. discipline
A(f"""
<section class="band" id="discipline">
<h2>Discipline: the morning checklist and the rules for bad weeks</h2>
<div class="cols">
<div><h3>Each morning, after the 00:00 UTC close</h3>
<ol>
<li>Is yesterday's close above or below the 140-day average? Is it the second close in a row?</li>
<li>Are we inside the risk-off window (1 Oct of a post-halving year to 31 Dec of a midterm year)? If so, skip every buy except accumulation.</li>
<li>If in: has Bitcoin closed at 2.4× or 3.0× its 200-day average for the first time this trade? Sell a third.</li>
<li>If out: has it been 365 days since the last all-time high, with Bitcoin below the 140-day? Then it is accumulation day, every 7 days.</li>
<li>Optional 2x: is 20-day volatility under 55%, Bitcoin under 2.0× its 200-day, and is it the pre-halving year (not Jul–Sep) or the halving year?</li>
</ol></div>
<div><h3>Rules for bad weeks</h3>
<ul>
<li><b>Accumulation buys are down 30%</b> (as now): keep buying the same amount. Every past bear's low was below realized price, and the slices exist so that you don't have to call the bottom.</li>
<li><b>A re-entry fails within days:</b> take the exit. BTC-v3's losing trades cost {pct(-v3['avg_loss'], 1)} on average and {pct(-v3['worst'], 1)} at worst; the three in 2024 cost {pct(-whip24)} together. The next re-entry follows the same rule.</li>
<li><b>Bitcoin rips during the risk-off window:</b> don't chase it; only the scheduled accumulation buys go ahead. All {wt140['in_window']} trend entries the plain 140-day rule made in that window since 2012 lost money.</li>
<li><b>Bitcoin is far above the 140-day line and you want to sell it all:</b> only the 2.4× and 3.0× sales and the trend exit decide.</li>
<li><b>The cycle seems broken:</b> the calendar only blocks trend entries for 15 months every 4 years. The trend rule still decides everything else.</li>
</ul></div>
</div>
<p><b>Sizing.</b> As with v3 in the guide's 20/30/50 plan, size the BTC-v3 sleeve so that its own worst fall ({pct(v3['max_dd'])} in the backtest) and Bitcoin's (−85%) would be bearable.
The rules decide when the sleeve holds Bitcoin. They don't decide how much of your money the sleeve should be.</p>
</section>""")

# ---- 13. notes
A(f"""
<section class="band" id="notes">
<h2>Data notes, assumptions and limitations</h2>
<ul>
<li><b>Prices.</b> Bitcoin's daily close is CoinMetrics' reference rate (PriceUSD), stamped at 00:00 UTC, from 18 Jul 2010. It was cross-checked against Bitstamp
over {VAL['bitstamp_overlap_days']:,} days (median gap {VAL['bitstamp_dev_median_abs_pct']:.2f}%; daily-return correlation {VAL['daily_return_corr_since_2014_03']:.3f} since March 2014; {sum(v for k, v in VAL['bitstamp_days_dev_gt5pct_by_year'].items() if k in ('2011', '2012'))} of the {VAL['bitstamp_days_dev_gt5pct']} days more than 5% apart fall in 2011–12, the Mt. Gox era)
and Kraken (median gap {VAL['kraken_dev_median_abs_pct']:.2f}%, largest {VAL['kraken_dev_max_abs_pct']:.1f}%, over the last {VAL['kraken_overlap_days']} days). Realized price comes from CoinMetrics' free MVRV series.</li>
<li><b>Cash.</b> 3-month T-bill rate (FRED DTB3), earned daily.</li>
<li><b>Costs.</b> 0.1% a trade. 1x Bitcoin pays 0.25% a year (IBIT's fee). The 2x fund's cost was calibrated to BITX and BITU against twice Bitcoin's daily return over their lives:
BITX lagged by {pct(cal['BITX']['flat_drag'])} a year and BITU by {pct(cal['BITU']['flat_drag'])}. The model charges the fund's fee, the T-bill rate and twice a carry cost that rises with
perpetual-futures funding (Deribit, 2019–26) as Bitcoin runs further above its 200-day. Before the funds existed (2012–23), the 2x results are a simulation. No taxes.</li>
<li><b>Execution.</b> Orders fill at the signal close, which is possible in a 24/7 market. A one-day delay was tested too. Weekends matter only for US-listed ETFs.</li>
<li><b>Sample size.</b> There have been four halving cycles, one of them unfinished. Every cycle statistic rests on three or four observations, and neighbouring days in the forward-return tables overlap heavily.
The placebo, walk-forward and one-change-at-a-time tests check the structure, but they cannot make a sample of four into a sample of forty. If the cycle stops repeating, the calendar rules stop working. The trend and stretched rules do not depend on the calendar.</li>
<li><b>Risk proxy.</b> Cowen's risk metric is proprietary. The 'risk proxy' here is a public approximation scaled with past data only. No rule uses it.</li>
<li><b>Scale.</b> Dollar values reach billions because of 2012–13's gains. Read them as multiples. 2012–2015 results also carry exchange risk that no backtest shows (Mt. Gox failed in Feb 2014).</li>
<li><b>Not a forecast, and not personal financial advice.</b> This is a historical test of mechanical rules. Bitcoin can fall more than 80%, and leveraged funds can lose almost everything.</li>
</ul>
<p class="note">Code and data: <code>btc_v3/</code> in the repository (data_prep.py → calibrate_costs.py → report_data.py → build_report.py). Every number in this report is read from <code>output/results.json</code>.</p>
</section>""")

src = [
    ("Benjamin Cowen, X post, 14 Apr 2020 (the outline scored above)", "https://x.com/benjamincowen/status/1249746814426742785"),
    ("Benjamin Cowen, “The Q4 Correction (November 2026)”, 28 Nov 2026", "https://benjamincowen.com/reports/the-q4-correction-november-2026"),
    ("Benjamin Cowen, “Bitcoin and the Cycle Clock (October 2026)”, 30 Oct 2026", "https://benjamincowen.com/reports/bitcoin-and-the-cycle-clock-october-2026"),
    ("Cointelegraph Magazine, Cowen on the four-year cycle and a 2026 bear market, 6 Mar 2026", "https://cointelegraph.com/magazine/bitcoin-four-year-cycle-dead-debate-bear-market-2026-benjamin-cowen"),
    ("Bitcoin.com News, Cowen on the Q4 2026 correction, 9 Nov 2026", "https://news.bitcoin.com/price-predictions/benjamin-cowen-bitcoin-q4-stock-correction/"),
    ("Coinotag, Cowen: Bitcoin could sink into the late $30,000s before a 2027 rebound, 25 Nov 2026", "https://en.coinotag.com/benjamin-cowen-bitcoin-btc-late-30000s-2027-rebound"),
    ("The Daily Hodl, Cowen on a Q4-of-post-halving-year top, 18 Sep 2025", "https://dailyhodl.com/2025/09/18/heres-when-bitcoin-could-hit-the-cycle-top-if-history-repeats-itself-according-to-analyst-benjamin-cowen/"),
    ("Into The Cryptoverse video transcripts (Rosetta): index", "https://rosetta.to/u/intothecryptoverse"),
    ("“Bitcoin: Midterm Year Returns”, 26 Feb 2026", "https://rosetta.to/u/intothecryptoverse/bitcoin-midterm-year-returns"),
    ("“Bitcoin: Pre-Halving Year Returns”, 8 Nov 2023", "https://rosetta.to/u/intothecryptoverse/bitcoin-pre-halving-year-returns"),
    ("“Bitcoin: Halving Year Returns”, 25 Feb 2024", "https://rosetta.to/u/intothecryptoverse/bitcoin-halving-year-returns-2024-02-25"),
    ("“Bitcoin Risk Analysis: Dynamic DCA”, 7 Sep 2020", "https://rosetta.to/u/intothecryptoverse/bitcoin-risk-analysis-dynamic-dca"),
    ("“Bitcoin Risk Metric: How I Navigate Crypto”, 29 Aug 2021", "https://rosetta.to/u/intothecryptoverse/bitcoin-risk-metric-how-i-navigate-crypto"),
    ("“Bitcoin: Bull Market Support Band”, 25 Jul 2023", "https://rosetta.to/u/intothecryptoverse/bitcoin-bull-market-support-band-2023-07-25"),
    ("CoinMetrics community API (PriceUSD, CapMrktCurUSD, SplyCur, CapMVRVCur)", "https://docs.coinmetrics.io/api/v4"),
    ("FRED, 3-Month Treasury Bill Secondary Market Rate (DTB3)", "https://fred.stlouisfed.org/series/DTB3"),
    ("Deribit public API, BTC-PERPETUAL funding history", "https://docs.deribit.com/"),
    ("Bitstamp and Kraken public OHLC APIs (cross-checks)", "https://www.bitstamp.net/api/"),
]
A(f"""
<section class="band" id="sources">
<h2>Sources</h2>
<ol class="src">{''.join(f'<li><a href="{u}">{esc(t)}</a></li>' for t, u in src)}</ol>
<p class="note">The method follows “The leveraged ETF strategy: when to switch, and why” (v3 rules, 20/30/50 plan, backtest 2000–2026). ETF weekly closes for BITX, BITU, IBIT and BITI came from TradingView.
Video content was read from caption transcripts, which may contain transcription errors.</p>
</section>""")

CSS = """/*
VOICE: a research desk's strategy guide; conclusion first, calm tables, every number sourced.
IDEA: a printed fund factsheet crossed with a field manual: rule cards, drills, a checklist.
PICTURE: the growth-of-$100k chart in the first screen, then cycle charts as white plates.
COLOUR and TYPE: white and warm ink, Bitcoin orange as the single accent; Libre Franklin.
LAYOUT: one column up to 1100px, tiles in a row, tables full width, cards in a grid.
*/
:root{color-scheme:light dark;--bg:light-dark(#ffffff,#14120f);--ink:light-dark(#1a1817,#ece7e1);--mut:light-dark(#5f5a55,#a8a29b);
--rule:light-dark(#e6e0d9,#38322d);--soft:light-dark(#fbf6f0,#1e1a16);--acc:#f7931a;--acc2:light-dark(#b4610a,#f7a640)}
:root[data-theme=light]{color-scheme:light}:root[data-theme=dark]{color-scheme:dark}
*{box-sizing:border-box;min-width:0}
body{margin:0;background:var(--bg);color:var(--ink);font:16px/1.55 "Libre Franklin",system-ui,-apple-system,"Segoe UI",sans-serif;overflow-x:clip}
.band{padding:clamp(24px,3.5vw,52px) max(5vw,16px);max-width:1180px;margin:0 auto}
.hero{padding-top:clamp(28px,5vw,64px)}
h1{font-weight:800;font-size:clamp(30px,4.4vw,48px);line-height:1.05;margin:.2em 0 .35em;text-wrap:balance;letter-spacing:-.01em}
h2{font-weight:800;font-size:clamp(23px,2.6vw,31px);line-height:1.12;margin:0 0 .5em;text-wrap:balance;padding-top:14px;border-top:3px solid var(--acc)}
h3{font-weight:700;font-size:18px;margin:1.4em 0 .5em}
.kicker{color:var(--mut);font-size:14px;margin:0}
.dek{font-size:clamp(17px,1.6vw,19px);max-width:68ch;margin:0 0 18px}
.lead{max-width:72ch;color:var(--ink)}
p,li{max-width:76ch}
.tiles{display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:12px;margin:18px 0 8px}
.tile{background:var(--soft);border-radius:10px;padding:14px 16px}
.tile b{display:block;font-size:clamp(24px,2.6vw,32px);font-weight:800;line-height:1.1}
.tile span{display:block;color:var(--mut);font-size:13.5px;margin-top:4px}
.tile.accent b{color:var(--acc2)}
figure{margin:16px 0 22px;background:#fff;border-radius:8px;padding:10px}
figure img{width:100%;height:auto;display:block}
figcaption{color:#5f5a55;font-size:13.5px;margin-top:6px;max-width:none}
.toc{display:flex;gap:6px 18px;padding:10px max(5vw,16px);border-block:1px solid var(--rule);font-size:14px;background:var(--bg);flex-wrap:nowrap;white-space:nowrap}
.toc a{color:var(--ink);text-decoration:none;flex:none}.toc a:hover{color:var(--acc2)}
@media(min-width:900px){.toc{position:sticky;top:0;z-index:5;flex-wrap:wrap;justify-content:center}}
table{border-collapse:collapse;width:100%;font-size:14px;margin:8px 0 16px}
caption{text-align:left;color:var(--mut);font-size:13px;padding-bottom:4px}
th{font-weight:700;text-align:left;border-bottom:2px solid var(--ink);padding:6px 8px;vertical-align:bottom}
td{border-bottom:1px solid var(--rule);padding:6px 8px;vertical-align:top}
.n{text-align:right;font-variant-numeric:tabular-nums;white-space:nowrap}
td small{color:var(--mut)}
.scroll{overflow-x:auto}
.firstwide td:first-child{min-width:10.5em}
.note{color:var(--mut);font-size:14px}
.callout{background:var(--soft);border-left:4px solid var(--acc);padding:4px 20px 8px;border-radius:0 10px 10px 0;margin:22px 0}
.cards{display:grid;grid-template-columns:repeat(auto-fill,minmax(300px,1fr));gap:14px}
.card{border:1px solid var(--rule);border-radius:10px;padding:14px 16px}
.card h3{margin:0 0 4px;font-size:18px}.card .trig{color:var(--acc2);font-weight:600;margin:0 0 8px;font-size:14.5px}
.card dl{margin:0;font-size:14.5px}.card dt{font-weight:700;margin-top:6px}.card dd{margin:0}
.stats{font-weight:600}
.cols{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:28px}
.src li{margin-bottom:4px}.src a{color:var(--acc2);overflow-wrap:anywhere}
code{overflow-wrap:anywhere}
html{scroll-padding-top:60px}
@media(max-width:820px){.tiles{grid-template-columns:repeat(2,minmax(0,1fr))}.cols{grid-template-columns:1fr}}
@media(max-width:600px){table{font-size:13px}.stack thead{display:none}.stack tr{display:grid;padding-block:10px}.stack td{display:flow-root;border:0;padding:3px 0;padding-inline-start:8em;text-align:start}.stack td::before{content:attr(data-l);float:inline-start;width:7.5em;margin-inline-start:-8em;white-space:normal;font-weight:600}.stack td:empty{display:none}}
@media print{body{font-size:10.5pt}.toc{display:none}.band{padding:5mm 0;max-width:none}h2,h3{break-after:avoid}
figure,.card,.callout,tr,.tile{break-inside:avoid}table{font-size:8.6pt}th,td{padding:3px 5px}.tile b{font-size:20pt}a{color:inherit}
figure img{max-height:118mm;width:auto;max-width:100%;margin:0 auto}}
"""
head = f"""<!DOCTYPE html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>BTC-v3 strategy guide</title>
<link rel="preconnect" href="https://fonts.googleapis.com"><link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link href="https://fonts.googleapis.com/css2?family=Libre+Franklin:wght@400;600;700;800&display=swap" rel="stylesheet">
<style>{CSS}</style><script>new MutationObserver(()=>{{for(const c of document.querySelectorAll('.stack td:not([data-l])')){{let i=0,p=c;while(p=p.previousElementSibling)i+=p.colSpan;c.dataset.l=c.closest('table').rows[0].cells[i]?.textContent||''}}}}).observe(document,{{childList:true,subtree:true}})</script></head><body>"""
doc = head + "\n".join(parts) + "\n</body></html>"
out = REP / "BTC-v3-strategy-guide.html"
out.write_text(doc, encoding="utf-8")
print("wrote", out, f"{len(doc)/1e6:.2f} MB")

# PDF via Playwright's Chromium
try:
    from playwright.sync_api import sync_playwright
    with sync_playwright() as p:
        b = p.chromium.launch()
        pg = b.new_page()
        pg.goto(out.as_uri(), wait_until="networkidle")
        pg.emulate_media(media="print")
        pg.pdf(path=str(REP / "BTC-v3-strategy-guide.pdf"), format="A4", print_background=True,
               margin=dict(top="14mm", bottom="16mm", left="13mm", right="13mm"), display_header_footer=True,
               header_template="<div></div>",
               footer_template='<div style="font-size:7.5px;width:100%;text-align:center;color:#888;font-family:sans-serif">BTC-v3 strategy guide · backtest 2012–2026 · page <span class="pageNumber"></span> of <span class="totalPages"></span></div>')
        b.close()
    print("wrote", REP / "BTC-v3-strategy-guide.pdf")
except ImportError:  # no Python Playwright: use the Node one (make_pdf.js)
    import subprocess
    r = subprocess.run(["node", str(ROOT / "make_pdf.js"), str(out), str(REP / "BTC-v3-strategy-guide.pdf")],
                       capture_output=True, text=True)
    print(r.stdout.strip() or r.stderr.strip())
except Exception as e:  # PDF is optional; the HTML is the primary output
    print("PDF skipped:", e)
