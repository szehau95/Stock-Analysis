"""Turn the analysis output into the report page's data files.

Reads output/report_data.json (analyze.py), data/index_daily.csv (fetch_data.py)
and data/valuation_snapshot.csv (fetch_valuations.py); writes report/datasets/*.json,
each {rows, meta}: the rows the page draws, and in meta the code that made them.
Units: multiples are "x times the starting price" and rmse is in log points, both
stored as computed (the pages round them to 0-3 dp); *_pct columns are percent (1 dp);
weekly path multiples 4 dp; dates are YYYY-MM-DD. Rounding is half up on the number
as written (136.5 -> 137), as the pages round.
"""
from __future__ import annotations

import json
import math
from decimal import ROUND_HALF_UP, Decimal
from pathlib import Path

import pandas as pd

from fetch_data import AI

HERE = Path(__file__).resolve().parent
OUT = HERE / "report" / "datasets"

DOT_NAMES = {"CSCO": "Cisco", "YHOO": "Yahoo!", "QCOM": "Qualcomm", "SUNW": "Sun Microsystems", "JDSU": "JDS Uniphase"}
DOT_LABEL = {"VIAV": "JDSU"}
IDX = {"^IXIC": ("IXIC", "Nasdaq Composite"), "^GSPC": ("GSPC", "S&P 500"),
       "^SOX": ("SOX", "PHLX Semiconductor (SOX)"), "^NDX": ("NDX", "Nasdaq-100")}
SHORT = {"000660.KS": "SK Hynix", "005930.KS": "Samsung", "285A.T": "Kioxia", "5803.T": "Fujikura",
         "6857.T": "Advantest", "8035.T": "Tokyo Electron", "9984.T": "SoftBank", "2382.TW": "Quanta",
         "6669.TW": "Wiwynn", "2317.TW": "Hon Hai"}
FOCUS = ["NVDA", "MU", "000660.KS", "SNDK", "005930.KS", "WDC", "STX", "285A.T"]

# Typed in by hand from the pages named in each row (fetched Dec 2026).
CONTEXT = [
    {"id": "spx_fwd_pe", "measure": "S&P 500 forward P/E",
     "dotcom": "About 26x at the dot-com peak",
     "dotcom_source": "Marketwise (Alan Gula), Sep 2025",
     "dotcom_url": "https://marketwise.com/investing/five-reasons-the-ai-boom-isnt-in-dot-com-bubble-territory-yet/",
     "now": "17.5x (early Dec 2026); 5-year average 19.7x",
     "now_source": "FactSet Earnings Insight",
     "now_url": "https://www.factset.com/earningsinsight", "note": "", "then_value": 26, "now_value": 17.5},
    {"id": "nasdaq_pe", "measure": "Nasdaq P/E",
     "dotcom": "Nasdaq-100 trailing P/E near 100x (2000)",
     "dotcom_source": "Marketwise (Alan Gula), Sep 2025",
     "dotcom_url": "https://marketwise.com/investing/five-reasons-the-ai-boom-isnt-in-dot-com-bubble-territory-yet/",
     "now": "Nasdaq Composite forward P/E 19.55x (Nov 27, 2026), cheapest since Mar 2020; 10-year average 26x",
     "now_source": "Reuters, LSEG data (via KELO), Nov 30, 2026",
     "now_url": "https://kelo.com/2026/11/30/ai-trades-wild-november-ride-batters-nasdaq/",
     "note": "Not like for like: trailing Nasdaq-100 then, forward Composite now.", "then_value": 100, "now_value": 19.55},
    {"id": "leader_pe", "measure": "The leader's forward P/E",
     "dotcom": "Cisco 137x (Mar 24, 2000)",
     "dotcom_source": "Marketwise (Alan Gula), Sep 2025",
     "dotcom_url": "https://marketwise.com/investing/five-reasons-the-ai-boom-isnt-in-dot-com-bubble-territory-yet/",
     "now": "Nvidia 7.9x (Dec 8, 2026)",
     "now_source": "Yahoo Finance via yfinance, Dec 8, 2026",
     "now_url": "https://finance.yahoo.com/quote/NVDA/key-statistics/", "note": "", "then_value": 137, "now_value": 7.9},
    {"id": "fed", "measure": "Fed funds rate",
     "dotcom": "1998: cut three times, 5.50% to 4.75% (Sep 29 to Nov 17). Jun 1999 to May 2000: raised six times, 4.75% to 6.50%.",
     "dotcom_source": "Federal Reserve, open market operations archive",
     "dotcom_url": "https://www.federalreserve.gov/monetarypolicy/openmarket_archive.htm",
     "now": "3.75-4.00%, with a 25 bp hike to 4.00-4.25% expected on Dec 9, 2026",
     "now_source": "Forbes, Nov 30, 2026",
     "now_url": "https://www.forbes.com/sites/simonmoore/2026/11/30/fed-rate-hike-on-december-9-firmly-expected/",
     "note": "1998 is the analog where the Fed eased; into the 2000 top it tightened, as it is doing now.", "then_value": 6.5, "now_value": 4.25},
]


# Multiples and fits (rmse) are stored as computed and rounded only where shown (0 to 3 decimals): a value
# rounded first can sit on a half (14.55, 1.1545) and flip the last digit shown (14.5474 showed as 14.6).
MX = None


def missing(x):
    return x is None or (isinstance(x, float) and (math.isnan(x) or math.isinf(x)))


def half_up(d, nd):
    return float(d.quantize(Decimal(1).scaleb(-nd), rounding=ROUND_HALF_UP))


def r(x, nd):
    if missing(x):
        return None
    return float(x) if nd is None else half_up(Decimal(repr(float(x))), nd)


def pct(x, nd=1):
    return None if missing(x) else half_up(Decimal(repr(float(x))) * 100, nd)


def day(s):
    return None if s is None else str(s)[:10]


def timing(weeks, whose):
    w = int(round(weeks))
    if w == 0:
        return f"at {whose} peak"
    return f"{abs(w)} week{'s' if abs(w) != 1 else ''} {'before' if w > 0 else 'after'} {whose} peak"


def dlab(t):
    return DOT_LABEL.get(t, t)


def short(t):
    return SHORT.get(t, t)


def value_on(s, when):
    return float(s.loc[:when].dropna().iloc[-1])


def meta_for(*scripts, inputs):
    meta = [{"label": name, "value": (HERE / name).read_text(), "type": "code", "lang": "python"} for name in scripts]
    meta.append({"label": "Input", "value": inputs})
    return meta


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    d = json.loads((HERE / "output" / "report_data.json").read_text())
    idx_d = pd.read_csv(HERE / "data" / "index_daily.csv", index_col=0, parse_dates=True)
    as_of = pd.Timestamp(d["as_of"])
    idx_d = idx_d.loc[:as_of]

    prices = ("Yahoo Finance daily closes via yfinance (split-adjusted, price only, non-US names converted to USD), "
              "plus the CMU stock archive (Pavlo, raw daily prices collected 2007) for Yahoo!, Sun, EMC, Nortel, Lucent, "
              "Broadcom (1998-2003) and Juniper, split-adjusted from the split table in fetch_data.py. "
              f"Analysis as of {d['as_of']} close.")
    core = ("fetch_data.py", "analyze.py", "build_datasets.py")
    files = {}

    # 1. dotcom winners
    rows = []
    for x in d["dotcom_universe"]:
        t = dlab(x["ticker"])
        rows.append({"ticker": t, "company": x["name"], "focus": bool(x["focus"]), "start": day(x["start"]),
                     "peak_date": day(x["peak_date"]), "months_to_peak": r(x["months_to_peak"], 1),
                     "peak_multiple": r(x["multiple_to_peak"], MX), "nasdaq_multiple": r(x["nasdaq_multiple"], MX),
                     "spx_multiple": r(x["spx_multiple"], MX), "vs_nasdaq": r(x["vs_nasdaq"], MX), "vs_spx": r(x["vs_spx"], MX),
                     "trough_date": day(x["trough_date"]), "peak_to_trough_pct": pct(x["peak_to_trough"]),
                     "end2003_multiple": r(x["end2003_vs_start"], MX)})
    files["dotcom_winners"] = rows

    # 2. dotcom benchmarks
    files["dotcom_benchmarks"] = [
        {"index": IDX[k][0], "name": IDX[k][1], "start_level": r(v["start"], 2), "peak_date": v["peak_date"],
         "peak_level": r(v["peak"], 2), "peak_multiple": r(v["multiple_to_peak"], MX), "trough_date": v["trough_date"],
         "trough_level": r(v["trough"], 2), "peak_to_trough_pct": pct(v["peak_to_trough"])}
        for k, v in d["bench_dotcom"].items()]

    # 3. dotcom five + benchmarks, weekly paths
    rows = []
    for k, v in d["dot5_paths"].items():
        series = IDX[k][0] if k in IDX else dlab(k)
        for i, (dt, val) in enumerate(zip(v["dates"], v["v"])):
            rows.append({"series": series, "week": i, "date": dt, "multiple": r(val, 4)})
    files["dotcom_paths"] = rows

    # 4. AI names + their closest analog
    best = {x["ai"]: x for x in d["best_analog"]}
    fits = {(x["ai"], dlab(x["dotcom"])): x["fit_rmse"] for x in d["matches"]}
    rows = []
    for x in d["ai_universe"]:
        t = x["ticker"]
        b = best[t]
        wk = b["weeks_to_dotcom_peak"]
        rows.append({"ticker": t, "name": AI[t][0], "short": short(t), "bucket": x["bucket"], "currency": x["currency"],
                     "start": day(x["start"]), "multiple_now": r(x["multiple_now"], MX), "peak_date": day(x["peak_date"]),
                     "peak_multiple": r(x["multiple_at_peak"], MX), "drawdown_pct": pct(x["drawdown_from_peak"]),
                     "vs_nasdaq": r(x["vs_nasdaq"], MX), "vs_spx": r(x["vs_spx"], MX), "ytd_2026_pct": pct(x["ret_2026_ytd"]),
                     "best_analog": dlab(b["dotcom"]), "best_analog_name": DOT_NAMES[dlab(b["dotcom"])],
                     "fit_rmse": r(b["fit_rmse"], MX), "fit_corr": r(b["fit_corr"], 2), "same_start_rmse": r(b["start_aligned_rmse"], MX),
                     "window_start": day(b["fit_start"]), "you_are_here": day(b["you_are_here"]),
                     "weeks_to_analog_peak": int(round(wk)),
                     "phase": "Before its twin's peak" if wk > 0 else "After its twin's peak",
                     "timing": timing(wk, dlab(b["dotcom"]) + "'s"),
                     **{f"fit_{j.lower()}": r(fits.get((t, j)), MX) for j in DOT_NAMES},
                     "analog_next_26w_pct": pct(b["analog_next_26w"]), "analog_next_52w_pct": pct(b["analog_next_52w"]),
                     "analog_to_low_pct": pct(b["analog_to_2002_low"])})
    files["ai_names"] = rows

    # 5. every AI name against each of the five
    rows = []
    for x in d["matches"]:
        rows.append({"ticker": x["ai"], "short": short(x["ai"]), "dotcom": dlab(x["dotcom"]),
                     "best": best[x["ai"]]["dotcom"] == x["dotcom"],
                     "same_start_rmse": r(x["start_aligned_rmse"], MX), "ai_multiple_now": r(x["ai_multiple_now"], MX),
                     "dotcom_multiple_same_week": r(x["dotcom_multiple_same_week"], MX),
                     "fit_rmse": r(x["fit_rmse"], MX), "fit_corr": r(x["fit_corr"], 2),
                     "window_start": day(x["fit_start"]), "you_are_here": day(x["you_are_here"]),
                     "weeks_to_dotcom_peak": int(round(x["weeks_to_dotcom_peak"])),
                     "timing": timing(x["weeks_to_dotcom_peak"], dlab(x["dotcom"]) + "'s"),
                     "next_13w_pct": pct(x["analog_next_13w"]), "next_26w_pct": pct(x["analog_next_26w"]),
                     "next_52w_pct": pct(x["analog_next_52w"]), "to_low_pct": pct(x["analog_to_2002_low"]),
                     "to_next_high_pct": pct(x["analog_to_next_high"])})
    files["analog_matrix"] = rows

    # 6. weekly paths of NVDA and the memory names
    rows = []
    for t in FOCUS:
        v = d["ai_paths"][t]
        for i, (dt, val) in enumerate(zip(v["dates"], v["v"])):
            rows.append({"ticker": t, "week": i, "date": dt, "multiple": r(val, 4)})
    files["ai_paths"] = rows

    # 7-9. indices: paths, where they are now, best-fit windows
    rows, now_rows, fit_rows = [], [], []
    for k, m in d["market"].items():
        code, name = IDX[k]
        for i, (dt, val) in enumerate(zip(m["dot_dates"], m["dot"])):
            rows.append({"index": code, "era": "dotcom", "week": i, "date": dt, "multiple": r(val, 4)})
        for i, (dt, val) in enumerate(zip(m["ai_dates"], m["ai"])):
            rows.append({"index": code, "era": "ai", "week": i, "date": dt, "multiple": r(val, 4)})
        s = idx_d[k].dropna()
        peak90 = s.loc["1995":"2001"].idxmax()
        ai_s = s.loc["2022-12-30":]
        base = ai_s.iloc[0]
        pk = ai_s.idxmax()
        peak_mult = float(ai_s[pk] / base)
        dot_s = s.loc["1994-12-30":"2001-12-31"]
        hit = dot_s[dot_s / dot_s.iloc[0] >= peak_mult]
        top = m["fits"][0]
        now_rows.append({"index": code, "name": name, "multiple_now": r(ai_s.iloc[-1] / base, MX),
                         "peak_multiple": r(peak_mult, MX), "peak_date": day(pk.date()),
                         "drawdown_pct": pct(ai_s.iloc[-1] / ai_s[pk] - 1),
                         "dotcom_multiple_same_week": r(m["dotcom_multiple_same_week"], MX), "same_week_date": m["same_week_date"],
                         "same_start_rmse": r(m["start_aligned_rmse"], MX),
                         "best_fit_end": top["end"], "best_fit_rmse": r(top["rmse"], MX),
                         "weeks_to_dotcom_peak": int(round((peak90 - pd.Timestamp(top["end"])).days / 7)),
                         "timing": timing((peak90 - pd.Timestamp(top["end"])).days / 7, "the 2000"),
                         "dotcom_peak_date": day(peak90.date()),
                         "dotcom_date_at_ai_peak_multiple": day(hit.index[0].date()) if len(hit) else None})
        for rank, f in enumerate(m["fits"], 1):
            end = pd.Timestamp(f["end"])
            p0 = value_on(s, end)

            def ahead(weeks):
                later = s.loc[end + pd.Timedelta(weeks=weeks):]
                return later.iloc[0] / p0 - 1 if len(later) else None

            fit_rows.append({"index": code, "name": name, "rank": rank, "rmse": r(f["rmse"], MX),
                             "window_start": f["start"], "window_end": f["end"],
                             "weeks_to_dotcom_peak": int(round((peak90 - end).days / 7)),
                             "timing": timing((peak90 - end).days / 7, "the 2000"),
                             "next_26w_pct": pct(ahead(26)), "next_52w_pct": pct(ahead(52)),
                             "to_2002_low_pct": pct(s.loc[end:"2003-06-30"].min() / p0 - 1)})
    files["index_paths"], files["index_now"], files["index_fits"] = rows, now_rows, fit_rows

    # 10. drawdown episodes
    files["episodes"] = [
        {"index": IDX[k][0], "name": IDX[k][1], "y1998_peak": v["y1998_peak"], "y1998_trough": v["y1998_trough"],
         "y1998_drawdown_pct": pct(v["y1998_drawdown"]), "y1998_then_to_2000_peak_pct": pct(v["y1998_then_to_2000_peak"]),
         "y2000_peak": v["y2000_peak"], "y2000_first_2m_drawdown_pct": pct(v["y2000_first_2m_drawdown"]),
         "y2000_to_2002_low_pct": pct(v["y2000_to_2002_low"]), "now_peak": v["now_peak"],
         "now_drawdown_pct": pct(v["now_drawdown"]), "now_max_drawdown_pct": pct(v["now_max_drawdown"])}
        for k, v in d["episodes"].items()]

    # 11. today's multiples
    val = pd.read_csv(HERE / "data" / "valuation_snapshot.csv")
    files["valuation_now"] = [
        {"ticker": x.ticker, "short": short(x.ticker), "name": AI[x.ticker][0] if x.ticker in AI else x.name,
         "price": r(x.price, 2), "currency": x.currency, "market_cap_bn": r(x.market_cap_bn, 0),
         "pe_ttm": r(x.pe_ttm, 1), "pe_fwd": r(x.pe_fwd, 1), "ps_ttm": r(x.ps_ttm, 1),
         "revenue_growth_pct": pct(x.revenue_growth, 0), "fetched_at_utc": x.fetched_at_utc}
        for x in val.itertuples()]

    # 12. context typed in by hand
    files["context"] = CONTEXT

    inputs = {
        "valuation_now": ("Yahoo Finance quote data via yfinance (trailingPE, forwardPE, priceToSalesTrailing12Months, "
                          "revenueGrowth), fetched by fetch_valuations.py; see fetched_at_utc."),
        "context": "Typed in by hand from the pages linked in each row (fetched Dec 2026); see CONTEXT in build_datasets.py.",
    }
    scripts = {"valuation_now": ("fetch_valuations.py", "build_datasets.py"), "context": ("build_datasets.py",)}
    for name, rows in files.items():
        meta = meta_for(*scripts.get(name, core), inputs=inputs.get(name, prices))
        (OUT / f"{name}.json").write_text(json.dumps({"rows": rows, "meta": meta}, allow_nan=False, separators=(",", ":")))
        print(f"{name:18s} {len(rows):6d} rows  {(OUT / f'{name}.json').stat().st_size / 1e3:7.1f} kB")


if __name__ == "__main__":
    main()
