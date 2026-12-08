"""Dotcom (1995-2003) vs AI era (2023-2026): winners, analog matching, "where are we now".

Reads data/*.csv written by fetch_data.py and writes output/*.csv plus
output/report_data.json (everything the report page needs).

Method (all prices split-adjusted, price return, USD):
* Weekly closes (last trading day of each week); a weekly path begins at the
  first weekly close on or after the start.
* Each stock is measured from its own start: the last close of 1994 (dotcom) or
  of 2022 (AI), or, if its prices start later, its first close (for the spin-offs
  SanDisk and GE Vernova, the first regular-way close after when-issued trading).
* Start-aligned comparison: same number of weeks elapsed since each start.
* Best-fit analog: slide the AI name's whole weekly path (to now) across the
  dotcom name's 1995-2003 history; the window with the lowest RMSE between the
  two log-return paths is the closest analog, and its end date is "you are
  here" in dotcom time.  RMSE is in log points (0.25 ~ paths typically within
  ~28% of each other).
"""
from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pandas as pd

from fetch_data import AI, DOTCOM_CMU, DOTCOM_YF, INDICES

HERE = Path(__file__).resolve().parent
DATA, OUT = HERE / "data", HERE / "output"

AS_OF = pd.Timestamp("2026-12-04")          # last close common to all US names
DOT_T0, AI_T0 = pd.Timestamp("1994-12-30"), pd.Timestamp("2022-12-30")
NASDAQ_PEAK_2000 = pd.Timestamp("2000-03-10")
NETSCAPE_IPO, CHATGPT = pd.Timestamp("1995-08-09"), pd.Timestamp("2022-11-30")
# spin-offs: skip the when-issued trading before the first regular-way close
BASE_OVERRIDE = {"SNDK": pd.Timestamp("2025-02-24"), "GEV": pd.Timestamp("2024-04-02")}

DOTCOM5 = ["CSCO", "YHOO", "QCOM", "SUNW", "VIAV"]
LABEL = {"VIAV": "JDSU", "^IXIC": "Nasdaq", "^GSPC": "S&P 500", "^NDX": "Nasdaq-100", "^SOX": "SOX"}
DOT_NAMES = {**DOTCOM_YF, **DOTCOM_CMU}
FOCUS_AI = ["NVDA", "MU", "000660.KS", "SNDK", "005930.KS", "WDC", "STX", "285A.T"]


def lab(t: str) -> str:
    return LABEL.get(t, t.replace(".KS", "").replace(".T", "").replace(".TW", ""))


def weekly(df: pd.DataFrame) -> pd.DataFrame:
    w = df.resample("W-FRI").last()
    return w.dropna(how="all")


def start_of(s: pd.Series, t0: pd.Timestamp, ticker: str = "") -> pd.Timestamp:
    if ticker in BASE_OVERRIDE:
        return s.loc[BASE_OVERRIDE[ticker]:].index[0]
    pre = s.loc[:t0].dropna()
    return pre.index[-1] if len(pre) else s.dropna().index[0]


def value_on(s: pd.Series, when: pd.Timestamp) -> float:
    return float(s.loc[:when].dropna().iloc[-1])


def log_path(s: pd.Series, start: pd.Timestamp, end: pd.Timestamp | None = None) -> pd.Series:
    s = s.loc[start:end].dropna()
    return np.log(s / s.iloc[0])


def best_fit(ai: np.ndarray, dot: pd.Series) -> dict:
    """Slide ai (log path, starts at 0) along dot (log price levels); lowest RMSE window."""
    L, d = len(ai), dot.values
    if len(d) < L + 1:
        return {}
    best = (np.inf, 0)
    for s in range(0, len(d) - L + 1):
        seg = d[s:s + L] - d[s]
        r = float(np.sqrt(np.mean((ai - seg) ** 2)))
        if r < best[0]:
            best = (r, s)
    r, s = best
    seg = d[s:s + L] - d[s]
    return {"rmse": r, "start": dot.index[s], "end": dot.index[s + L - 1],
            "corr": float(np.corrcoef(ai, seg)[0, 1]) if np.std(seg) > 0 else np.nan,
            "seg": seg}


def fwd(dot_daily: pd.Series, when: pd.Timestamp, weeks: int) -> float:
    s = dot_daily.dropna()
    p0 = value_on(s, when)
    later = s.loc[when + pd.Timedelta(weeks=weeks):]
    return float(later.iloc[0] / p0 - 1) if len(later) else np.nan


def main() -> None:
    OUT.mkdir(exist_ok=True)
    idx_d = pd.read_csv(DATA / "index_daily.csv", index_col=0, parse_dates=True).loc[:AS_OF]
    dot_d = pd.read_csv(DATA / "dotcom_daily.csv", index_col=0, parse_dates=True)
    ai_d = pd.read_csv(DATA / "ai_daily_usd.csv", index_col=0, parse_dates=True).loc[:AS_OF]
    idx_w, dot_w, ai_w = weekly(idx_d), weekly(dot_d), weekly(ai_d)
    nq_d, sp_d = idx_d["^IXIC"], idx_d["^GSPC"]

    # ------------------------------------------------ 1. dotcom universe vs benchmarks
    rows = []
    for t in dot_d.columns:
        s = dot_d[t].dropna().loc[:"2003-12-31"]
        b = start_of(s, DOT_T0, t)
        run = s.loc[b:"2001-12-31"]
        pk = run.idxmax()
        tr = s.loc[pk:].idxmin()
        mult = s[pk] / s[b]
        nq = value_on(nq_d, pk) / value_on(nq_d, b)
        sp = value_on(sp_d, pk) / value_on(sp_d, b)
        rows.append({"ticker": t, "label": lab(t), "name": DOT_NAMES.get(t, t), "focus": t in DOTCOM5,
                     "start": b.date(), "peak_date": pk.date(), "months_to_peak": (pk - b).days / 30.44,
                     "multiple_to_peak": mult, "nasdaq_multiple": nq, "spx_multiple": sp,
                     "vs_nasdaq": mult / nq, "vs_spx": mult / sp,
                     "cagr_to_peak": mult ** (365.25 / max((pk - b).days, 1)) - 1,
                     "trough_date": tr.date(), "peak_to_trough": s[tr] / s[pk] - 1,
                     "nasdaq_at_mar2000_vs_peak": value_on(s, NASDAQ_PEAK_2000) / s[pk] - 1 if b <= NASDAQ_PEAK_2000 else np.nan,
                     "end2003_vs_start": s.iloc[-1] / s[b]})
    dot_tbl = pd.DataFrame(rows).sort_values("multiple_to_peak", ascending=False)
    dot_tbl.to_csv(OUT / "dotcom_universe.csv", index=False, float_format="%.4f")

    bench = {}
    for t in ["^IXIC", "^GSPC", "^SOX"]:
        s = idx_d[t].dropna()
        p0 = value_on(s, DOT_T0)
        pk = s.loc["1995":"2001"].idxmax()
        tr = s.loc[pk:"2003"].idxmin()
        bench[t] = {"label": lab(t), "start": float(p0), "peak_date": str(pk.date()), "peak": float(s[pk]),
                    "multiple_to_peak": float(s[pk] / p0), "trough_date": str(tr.date()), "trough": float(s[tr]),
                    "peak_to_trough": float(s[tr] / s[pk] - 1)}

    # ------------------------------------------------ 2. AI universe vs benchmarks
    rows = []
    for t in ai_d.columns:
        s = ai_d[t].dropna()
        b = start_of(s, AI_T0, t)
        s = s.loc[b:]
        pk = s.idxmax()
        nq_now = value_on(nq_d, AS_OF) / value_on(nq_d, b)
        sp_now = value_on(sp_d, AS_OF) / value_on(sp_d, b)
        name, bucket, ccy = AI[t]
        rows.append({"ticker": t, "label": lab(t), "name": name, "bucket": bucket, "currency": ccy,
                     "start": b.date(), "multiple_now": s.iloc[-1] / s.iloc[0], "peak_date": pk.date(),
                     "multiple_at_peak": s[pk] / s.iloc[0], "drawdown_from_peak": s.iloc[-1] / s[pk] - 1,
                     "nasdaq_multiple": nq_now, "spx_multiple": sp_now,
                     "vs_nasdaq": (s.iloc[-1] / s.iloc[0]) / nq_now, "vs_spx": (s.iloc[-1] / s.iloc[0]) / sp_now,
                     "ret_2026_ytd": s.iloc[-1] / value_on(s, pd.Timestamp("2025-12-31")) - 1 if b < pd.Timestamp("2025-12-31") else np.nan})
    ai_tbl = pd.DataFrame(rows).sort_values("multiple_at_peak", ascending=False)
    ai_tbl.to_csv(OUT / "ai_universe.csv", index=False, float_format="%.4f")

    # ------------------------------------------------ 3. matching: every AI name vs the dotcom five
    dot_log = {t: np.log(dot_w[t].dropna().loc[start_of(dot_w[t], DOT_T0, t):"2003-12-31"]) for t in DOTCOM5}
    match_rows, overlays = [], {}
    for t in ai_d.columns:
        s = ai_w[t].dropna()
        b = start_of(s, AI_T0, t)
        ap = log_path(s, b)
        a = ap.values
        for j in DOTCOM5:
            dl = dot_log[j]
            # start-aligned (same weeks since each start)
            n = min(len(a), len(dl))
            dpath = dl.values[:n] - dl.values[0]
            sa_rmse = float(np.sqrt(np.mean((a[:n] - dpath) ** 2)))
            dot_mult_same_week = float(np.exp(dpath[-1]))
            bf = best_fit(a, dl)
            if not bf:
                continue
            jd = dot_d[j]
            jpk = pd.Timestamp(dot_tbl.set_index("ticker").loc[j, "peak_date"])
            here = bf["end"]
            match_rows.append({
                "ai": t, "ai_label": lab(t), "dotcom": j, "dotcom_label": lab(j),
                "weeks": len(a), "ai_multiple_now": float(np.exp(a[-1])), "ai_multiple_peak": float(np.exp(a.max())),
                "start_aligned_rmse": sa_rmse, "dotcom_multiple_same_week": dot_mult_same_week,
                "fit_rmse": bf["rmse"], "fit_corr": bf["corr"], "fit_start": bf["start"].date(), "you_are_here": here.date(),
                "weeks_to_dotcom_peak": (jpk - here).days / 7,
                "analog_next_13w": fwd(jd, here, 13), "analog_next_26w": fwd(jd, here, 26), "analog_next_52w": fwd(jd, here, 52),
                "analog_to_2002_low": float(jd.loc[here:"2003-06-30"].min() / value_on(jd, here) - 1),
                "analog_to_next_high": float(jd.loc[here:"2001-12-31"].max() / value_on(jd, here) - 1),
            })
            if t in FOCUS_AI or t in ("PLTR", "LITE", "CLS", "VRT", "AVGO", "AMD", "TSM", "ORCL", "APP", "CRDO"):
                overlays[f"{t}|{j}"] = {
                    "ai_dates": [d.strftime("%Y-%m-%d") for d in ap.index],
                    "ai": np.round(np.exp(a), 4).tolist(),
                    "fit_dates": [d.strftime("%Y-%m-%d") for d in dl.loc[bf["start"]:bf["end"]].index],
                    "fit": np.round(np.exp(bf["seg"]), 4).tolist(),
                    "sa_dates": [d.strftime("%Y-%m-%d") for d in dl.index[:n]],
                    "sa": np.round(np.exp(dpath), 4).tolist(),
                }
    match = pd.DataFrame(match_rows)
    match.to_csv(OUT / "ai_vs_dotcom5_matches.csv", index=False, float_format="%.4f")
    best = match.loc[match.groupby("ai")["fit_rmse"].idxmin()].sort_values("fit_rmse")
    best.to_csv(OUT / "ai_best_analog.csv", index=False, float_format="%.4f")

    # ------------------------------------------------ 4. market level: where is the index in dotcom time?
    market = {}
    for t in ["^IXIC", "^GSPC", "^SOX", "^NDX"]:
        aw = log_path(idx_w[t], start_of(idx_w[t], AI_T0))
        dw = np.log(idx_w[t].dropna().loc[start_of(idx_w[t], DOT_T0):"2003-12-31"])
        L = len(aw)
        scores = []
        for s0 in range(0, len(dw) - L + 1):
            seg = dw.values[s0:s0 + L] - dw.values[s0]
            scores.append((float(np.sqrt(np.mean((aw.values - seg) ** 2))), s0))
        scores.sort()
        picks = []
        for r, s0 in scores:  # distinct local optima at least 26 weeks apart
            if all(abs(s0 - p[1]) >= 26 for p in picks):
                picks.append((r, s0))
            if len(picks) == 3:
                break
        same = dw.values[:L] - dw.values[0]
        peak_w = int(np.argmax(aw.values))
        market[t] = {
            "label": lab(t),
            "ai_multiple_now": float(np.exp(aw.values[-1])), "ai_multiple_peak": float(np.exp(aw.values.max())),
            "ai_peak_date": str(aw.index[peak_w].date()), "ai_drawdown_now": float(np.exp(aw.values[-1] - aw.values.max()) - 1),
            "dotcom_multiple_same_week": float(np.exp(same[-1])),
            "same_week_date": str(dw.index[L - 1].date()),
            "start_aligned_rmse": float(np.sqrt(np.mean((aw.values - same) ** 2))),
            "fits": [{"rmse": r, "start": str(dw.index[s0].date()), "end": str(dw.index[s0 + L - 1].date())} for r, s0 in picks],
            "ai_dates": [d.strftime("%Y-%m-%d") for d in aw.index], "ai": np.round(np.exp(aw.values), 4).tolist(),
            "dot_dates": [d.strftime("%Y-%m-%d") for d in dw.index],
            "dot": np.round(np.exp(dw.values - dw.values[0]), 4).tolist(),
        }

    # first date each index/stock reached the AI-era peak multiple in the 1990s
    def first_reach(series: pd.Series, start: pd.Timestamp, mult: float) -> str | None:
        s = series.dropna().loc[start:"2001-12-31"]
        hit = s[s / s.iloc[0] >= mult]
        return str(hit.index[0].date()) if len(hit) else None

    for t in market:
        market[t]["dotcom_date_at_ai_peak_multiple"] = first_reach(idx_d[t], start_of(idx_d[t], DOT_T0), market[t]["ai_multiple_peak"])
    # drawdowns: 1998 correction vs 2000 top
    episodes = {}
    for t in ["^IXIC", "^GSPC", "^SOX"]:
        s = idx_d[t]
        p98 = s.loc["1998-06-01":"1998-08-31"].idxmax(); t98 = s.loc[p98:"1998-12-31"].idxmin()
        p00 = s.loc["2000-01-01":"2000-12-31"].idxmax()
        two_m = s.loc[p00:p00 + pd.Timedelta(days=61)]
        ai_s = s.loc["2022-12-30":]
        p26 = ai_s.idxmax()
        episodes[t] = {"label": lab(t),
                       "y1998_peak": str(p98.date()), "y1998_trough": str(t98.date()), "y1998_drawdown": float(s[t98] / s[p98] - 1),
                       "y1998_then_to_2000_peak": float(s.loc["1999":"2000"].max() / s[t98] - 1),
                       "y2000_peak": str(p00.date()), "y2000_first_2m_drawdown": float(two_m.min() / s[p00] - 1),
                       "y2000_to_2002_low": float(s.loc[p00:"2003-06-30"].min() / s[p00] - 1),
                       "now_peak": str(p26.date()), "now_drawdown": float(ai_s.iloc[-1] / ai_s[p26] - 1),
                       "now_max_drawdown": float(ai_s.loc[p26:].min() / ai_s[p26] - 1)}

    # ------------------------------------------------ 5. chart series for the dotcom five + benchmarks
    dot5 = {}
    for t in DOTCOM5 + ["^IXIC", "^GSPC"]:
        src = idx_w[t] if t.startswith("^") else dot_w[t]
        s = src.dropna().loc[:"2003-12-31"]
        b = start_of(s, DOT_T0, t)
        p = s.loc[b:] / s.loc[b]
        dot5[t] = {"label": lab(t), "dates": [d.strftime("%Y-%m-%d") for d in p.index], "v": np.round(p.values, 4).tolist()}
    ai_paths = {}
    for t in ai_d.columns:
        s = ai_w[t].dropna()
        b = start_of(s, AI_T0, t)
        p = s.loc[b:] / s.loc[b]
        ai_paths[t] = {"label": lab(t), "dates": [d.strftime("%Y-%m-%d") for d in p.index], "v": np.round(p.values, 4).tolist()}

    payload = {
        "as_of": str(AS_OF.date()), "dot_t0": str(DOT_T0.date()), "ai_t0": str(AI_T0.date()),
        "dotcom5": DOTCOM5, "focus_ai": FOCUS_AI, "bench_dotcom": bench,
        "dotcom_universe": json.loads(dot_tbl.to_json(orient="records", date_format="iso")),
        "ai_universe": json.loads(ai_tbl.to_json(orient="records", date_format="iso")),
        "matches": json.loads(match.to_json(orient="records", date_format="iso")),
        "best_analog": json.loads(best.to_json(orient="records", date_format="iso")),
        "market": market, "episodes": episodes, "dot5_paths": dot5, "ai_paths": ai_paths, "overlays": overlays,
        "anchors": {"calendar": {"ai": str(AI_T0.date()), "dot": str(DOT_T0.date()),
                                 "now_maps_to": str((DOT_T0 + (AS_OF - AI_T0)).date())},
                    "netscape": {"ai": str(CHATGPT.date()), "dot": str(NETSCAPE_IPO.date()),
                                 "now_maps_to": str((NETSCAPE_IPO + (AS_OF - CHATGPT)).date())}},
    }
    (OUT / "report_data.json").write_text(json.dumps(payload, default=str))
    print(f"wrote {OUT/'report_data.json'} ({(OUT/'report_data.json').stat().st_size/1e3:.0f} kB)")


if __name__ == "__main__":
    main()
