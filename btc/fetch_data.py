#!/usr/bin/env python3
"""
btc/fetch_data.py — M0 DATA layer for the Bitcoin 360° engine.

Pulls every source that is reachable from code into btc/data/ and writes
btc/data/manifest.json, which feeds the DATA HEALTH table
(metric | source | tier | as-of | status).

MCP-sourced data (TradingView bars, IBKR quotes, TV economic calendar) are saved by the
operator as btc/data/tv_*.json / ibkr_*.json / calendar_*.json; the engine validates them
(TradingView checksums: count, high, low, last_close against the response summary block).

Rules: nothing is fabricated. A failed endpoint is logged as FAIL and every metric that
depends on it becomes N/A downstream (its pillar weight is re-normalised by the engine).

Tiers (master prompt §5): P = primary, S = verified secondary, L = lead only.
"""
from __future__ import annotations

import datetime as dt
import json
import re
import sys
import time
from pathlib import Path

import requests

HERE = Path(__file__).resolve().parent
DATA = HERE / "data"
DATA.mkdir(parents=True, exist_ok=True)
UA = {"User-Agent": "btc-engine/1.0 (research script)"}
S = requests.Session()
S.headers.update(UA)
MANIFEST: list[dict] = []
NOW = dt.datetime.now(dt.timezone.utc)


# ----------------------------------------------------------------------------------- helpers
def log(name, source, tier, status, asof=None, note=""):
    MANIFEST.append(dict(name=name, source=source, tier=tier, status=status,
                         asof=asof, note=note, fetched_utc=NOW.strftime("%Y-%m-%d %H:%M")))
    print(f"[{status:4}] {name:30} {source:38} {str(asof or ''):12} {note}")


def get(url, params=None, timeout=60, method="GET", **kw):
    err = None
    for i in range(3):
        try:
            r = S.request(method, url, params=params, timeout=timeout, **kw)
            if r.status_code in (429, 502, 503, 504):
                time.sleep(4 * (i + 1))
                err = RuntimeError(f"HTTP {r.status_code}")
                continue
            return r
        except requests.RequestException as e:  # network hiccup → back off and retry
            err = e
            time.sleep(2 * (i + 1))
    raise err


def save(name, obj):
    (DATA / name).write_text(json.dumps(obj, separators=(",", ":")))


def run(name, fn):
    try:
        fn()
    except Exception as e:  # never let one source kill the run
        log(name, "-", "-", "FAIL", note=f"{type(e).__name__}: {str(e)[:120]}")


def ts_date(ms=None, s=None):
    t = (ms / 1000) if ms is not None else s
    return dt.datetime.fromtimestamp(float(t), dt.timezone.utc).strftime("%Y-%m-%d")


# ----------------------------------------------------------------------------- Coin Metrics
CM_METRICS = ["PriceUSD", "CapMrktCurUSD", "CapMVRVCur", "SplyCur", "HashRate", "AdrActCnt",
              "AdrBalCnt", "TxCnt", "TxTfrCnt", "FeeTotNtv", "IssTotNtv", "IssTotUSD", "BlkCnt",
              "SplyExNtv", "FlowInExNtv", "FlowOutExNtv"]


def coinmetrics():
    # catalog first (rule M0.3): only request metrics the community catalog returns
    cat = get("https://community-api.coinmetrics.io/v4/catalog-v2/asset-metrics",
              {"assets": "btc", "page_size": 1000}).json()
    avail = {m["metric"] for m in cat["data"][0]["metrics"]
             if any(f["frequency"] == "1d" for f in m["frequencies"])}
    save("cm_catalog_btc.json", sorted(avail))
    metrics = [m for m in CM_METRICS if m in avail]
    missing = [m for m in CM_METRICS if m not in avail]
    url = "https://community-api.coinmetrics.io/v4/timeseries/asset-metrics"
    params = dict(assets="btc", metrics=",".join(metrics), frequency="1d",
                  page_size=10000, start_time="2010-01-01")
    rows = []
    r = get(url, params, timeout=120).json()
    rows += r.get("data", [])
    while r.get("next_page_url"):
        r = get(r["next_page_url"], timeout=120).json()
        rows += r.get("data", [])
    if not rows:
        raise RuntimeError(str(r)[:200])
    save("cm_btc_daily.json", rows)
    log("coinmetrics_daily", "community-api.coinmetrics.io", "P", "OK", rows[-1]["time"][:10],
        f"{len(rows)} rows, {len(metrics)} metrics; not in catalog: {','.join(missing) or 'none'}")


# ---------------------------------------------------------------------------- mempool.space
def mempool():
    b = "https://mempool.space/api"
    out = {"tip_height": int(get(b + "/blocks/tip/height").text)}
    out["difficulty_adjustment"] = get(b + "/v1/difficulty-adjustment").json()
    out["fees_recommended"] = get(b + "/v1/fees/recommended").json()
    mp = get(b + "/mempool").json()
    mp.pop("fee_histogram", None)
    out["mempool"] = mp
    out["hashrate_3y"] = get(b + "/v1/mining/hashrate/3y").json()
    out["pools_1w"] = get(b + "/v1/mining/pools/1w").json()
    out["pools_1m"] = get(b + "/v1/mining/pools/1m").json()
    tip = out["tip_height"]
    for h in (tip, tip - 2016):
        hsh = get(f"{b}/block-height/{h}").text.strip()
        blk = get(f"{b}/block/{hsh}").json()
        out[f"block_{'tip' if h == tip else 'tip_minus_2016'}"] = {
            "height": h, "timestamp": blk["timestamp"], "hash": hsh}
    save("mempool.json", out)
    log("mempool_space", "mempool.space/api", "P", "OK", ts_date(s=out["block_tip"]["timestamp"]),
        f"tip {tip}")


# --------------------------------------------------------------------------------------- FRED
FRED_IDS = ["DGS2", "DFF", "WALCL", "WTREGEN", "RRPONTSYD", "DGS10", "DFII10", "DTWEXBGS", "M2SL", "T10YIE",
            "DEXUSEU", "DEXCHUS", "DEXJPUS", "DEXUSUK", "DEXKOUS", "DEXMAUS"]


def fred():
    for sid in FRED_IDS:
        try:
            # FRED tarpits custom User-Agents; the plain python-requests UA is served instantly
            r = get("https://fred.stlouisfed.org/graph/fredgraph.csv", {"id": sid}, timeout=45,
                    headers={"User-Agent": requests.utils.default_user_agent()})
            txt = r.text
            if r.status_code != 200 or not txt.startswith("observation_date"):
                raise RuntimeError(f"HTTP {r.status_code}")
            (DATA / f"fred_{sid}.csv").write_text(txt)
            last = [ln for ln in txt.strip().splitlines() if not ln.endswith(",")][-1]
            log(f"fred_{sid}", "fred.stlouisfed.org", "P", "OK", last.split(",")[0])
        except Exception as e:
            log(f"fred_{sid}", "fred.stlouisfed.org", "P", "FAIL", note=str(e)[:100])


# ----------------------------------------------------------------------------- ECB (EZ M2)
def ecb_m2():
    r = get("https://data-api.ecb.europa.eu/service/data/BSI/M.U2.Y.V.M20.X.1.U2.2300.Z01.E",
            {"format": "csvdata", "startPeriod": "2012-01"}, timeout=90)
    if r.status_code != 200:
        raise RuntimeError(f"HTTP {r.status_code}")
    import csv, io
    rows = [(x["TIME_PERIOD"], float(x["OBS_VALUE"])) for x in csv.DictReader(io.StringIO(r.text))
            if x.get("OBS_VALUE")]
    save("ecb_ez_m2.json", rows)
    log("ecb_ez_m2", "data-api.ecb.europa.eu (BSI M2)", "P", "OK", rows[-1][0], "EUR mn, month-end")


# ---------------------------------------------------------------------------------------- OKX
def okx():
    b = "https://www.okx.com/api/v5"
    out = {}
    for inst in ("BTC-USDT-SWAP", "BTC-USD-SWAP"):
        out[f"funding_now_{inst}"] = get(b + "/public/funding-rate", {"instId": inst}).json()
        hist, after = [], None
        for _ in range(4):  # 4 × 100 × 8h ≈ 133 days
            p = {"instId": inst, "limit": "100"}
            if after:
                p["after"] = after
            d = get(b + "/public/funding-rate-history", p).json().get("data", [])
            if not d:
                break
            hist += d
            after = d[-1]["fundingTime"]
        out[f"funding_hist_{inst}"] = hist
    out["oi_swap_usdt"] = get(b + "/public/open-interest", {"instType": "SWAP", "instFamily": "BTC-USDT"}).json()
    out["oi_swap_usd"] = get(b + "/public/open-interest", {"instType": "SWAP", "instFamily": "BTC-USD"}).json()
    out["oi_fut_usd"] = get(b + "/public/open-interest", {"instType": "FUTURES", "instFamily": "BTC-USD"}).json()
    out["oi_fut_usdt"] = get(b + "/public/open-interest", {"instType": "FUTURES", "instFamily": "BTC-USDT"}).json()
    out["rubik_oi_vol_1d"] = get(b + "/rubik/stat/contracts/open-interest-volume", {"ccy": "BTC", "period": "1D"}).json()
    out["rubik_ls_ratio_1d"] = get(b + "/rubik/stat/contracts/long-short-account-ratio", {"ccy": "BTC", "period": "1D"}).json()
    out["rubik_taker_1d"] = get(b + "/rubik/stat/taker-volume", {"ccy": "BTC", "instType": "CONTRACTS", "period": "1D"}).json()
    out["spot_BTC-USDT"] = get(b + "/market/ticker", {"instId": "BTC-USDT"}).json()
    out["spot_BTC-USDC"] = get(b + "/market/ticker", {"instId": "BTC-USDC"}).json()
    out["candles_BTC-USDT_1Dutc"] = get(b + "/market/history-candles", {"instId": "BTC-USDT", "bar": "1Dutc", "limit": "100"}).json()
    out["liq_swap_usdt"] = get(b + "/public/liquidation-orders",
                               {"instType": "SWAP", "instFamily": "BTC-USDT", "state": "filled", "limit": "100"}).json()
    save("okx.json", out)
    n = len(out["funding_hist_BTC-USDT-SWAP"])
    last = out["funding_hist_BTC-USDT-SWAP"][0]["fundingTime"] if n else None
    log("okx_derivs", "okx.com/api/v5", "P", "OK", ts_date(ms=int(last)) if last else None,
        f"{n} funding prints (USDT swap)")


# ------------------------------------------------------------------------------------ Deribit
def deribit():
    b = "https://www.deribit.com/api/v2/public"
    now = int(time.time() * 1000)
    out = {}
    dv, end = [], now
    start = now - 1200 * 86400 * 1000
    for _ in range(4):
        r = get(b + "/get_volatility_index_data", {"currency": "BTC", "start_timestamp": start,
                                                   "end_timestamp": end, "resolution": "1D"}).json()["result"]
        dv = r["data"] + dv
        if not r.get("continuation"):
            break
        end = r["continuation"]
    out["dvol_1d"] = sorted({x[0]: x for x in dv}.values())
    out["options"] = get(b + "/get_book_summary_by_currency", {"currency": "BTC", "kind": "option"}, timeout=120).json()["result"]
    out["futures"] = get(b + "/get_book_summary_by_currency", {"currency": "BTC", "kind": "future"}).json()["result"]
    out["index"] = get(b + "/get_index_price", {"index_name": "btc_usd"}).json()["result"]
    fh = []
    for k in range(2):  # 2 × 20 days of hourly funding prints
        e = now - k * 20 * 86400 * 1000
        fh += get(b + "/get_funding_rate_history", {"instrument_name": "BTC-PERPETUAL",
                                                    "start_timestamp": e - 20 * 86400 * 1000, "end_timestamp": e}).json()["result"]
    out["perp_funding_hist"] = sorted({x["timestamp"]: x for x in fh}.values(), key=lambda x: x["timestamp"])
    save("deribit.json", out)
    log("deribit", "deribit.com/api/v2/public", "P", "OK", ts_date(ms=out["dvol_1d"][-1][0]),
        f"DVOL {len(out['dvol_1d'])}d, {len(out['options'])} options, {len(out['futures'])} futures")


# ------------------------------------------------------------------------------------- BitMEX
def bitmex():
    b = "https://www.bitmex.com/api/v1"
    out = {"instrument": get(b + "/instrument", {"symbol": "XBTUSD"}).json(),
           "funding": get(b + "/funding", {"symbol": "XBTUSD", "count": 100, "reverse": "true"}).json()}
    save("bitmex.json", out)
    log("bitmex", "bitmex.com/api/v1", "P", "OK", out["funding"][0]["timestamp"][:10] if out["funding"] else None)


# ------------------------------------------------------------------------------ Kraken Futures
def kraken_futures():
    t = get("https://futures.kraken.com/derivatives/api/v3/tickers").json()
    tick = [x for x in t.get("tickers", []) if x.get("symbol") in ("PF_XBTUSD", "PI_XBTUSD")]
    h = get("https://futures.kraken.com/derivatives/api/v4/historicalfundingrates", {"symbol": "PF_XBTUSD"}).json()
    rates = h.get("rates", [])[-24 * 60:]
    save("kraken_futures.json", {"tickers": tick, "funding_hist": rates})
    log("kraken_futures", "futures.kraken.com", "P", "OK", rates[-1]["timestamp"][:10] if rates else None,
        f"{len(rates)} hourly funding prints")


# --------------------------------------------------------------------------------- Hyperliquid
def hyperliquid():
    r = get("https://api.hyperliquid.xyz/info", method="POST", json={"type": "metaAndAssetCtxs"}).json()
    names = [u["name"] for u in r[0]["universe"]]
    i = names.index("BTC")
    save("hyperliquid.json", {"btc_ctx": r[1][i], "asof_utc": NOW.isoformat()})
    log("hyperliquid", "api.hyperliquid.xyz", "P", "OK", NOW.strftime("%Y-%m-%d"))


# --------------------------------------------------------------------- CoinGecko derivatives (lead)
def coingecko_derivs():
    d = get("https://api.coingecko.com/api/v3/derivatives", {"include_tickers": "unexpired"}, timeout=120).json()
    keep = [x for x in d if str(x.get("index_id", "")).upper() == "BTC"
            and x.get("contract_type") == "perpetual"]
    save("coingecko_btc_perps.json", keep)
    log("coingecko_derivs", "api.coingecko.com (aggregator)", "L", "OK", NOW.strftime("%Y-%m-%d"),
        f"{len(keep)} BTC perp tickers across venues")


# ---------------------------------------------------------------------------------------- CFTC
def cftc():
    rows = []
    for mkt in ("BITCOIN - CHICAGO MERCANTILE EXCHANGE", "MICRO BITCOIN - CHICAGO MERCANTILE EXCHANGE"):
        rows += get("https://publicreporting.cftc.gov/resource/gpe5-46if.json",
                    {"$where": f"market_and_exchange_names='{mkt}'",
                     "$order": "report_date_as_yyyy_mm_dd DESC", "$limit": "400"}).json()
    save("cftc_tff_btc.json", rows)
    log("cftc_cot_tff", "publicreporting.cftc.gov (TFF fut-only)", "P", "OK",
        max(r["report_date_as_yyyy_mm_dd"][:10] for r in rows), f"{len(rows)} weekly rows")


# ---------------------------------------------------------------------------------- DefiLlama
def stablecoins():
    out = {}
    for sid, nm in ((1, "USDT"), (2, "USDC")):
        d = get("https://stablecoins.llama.fi/stablecoincharts/all", {"stablecoin": sid}, timeout=90).json()
        out[nm] = [(int(x["date"]), x.get("totalCirculatingUSD", {}).get("peggedUSD")) for x in d]
    save("stablecoins.json", out)
    log("stablecoins_usdt_usdc", "stablecoins.llama.fi", "S", "OK", ts_date(s=out["USDT"][-1][0]),
        "issuer attestation pages = answer; DefiLlama on-chain supply used")


# ------------------------------------------------------------------- spot venues for premia
def premia():
    out = {"coinbase": get("https://api.exchange.coinbase.com/products/BTC-USD/ticker").json(),
           "kraken_usdt": get("https://api.kraken.com/0/public/Ticker", {"pair": "USDTZUSD"}).json(),
           "kraken_btc": get("https://api.kraken.com/0/public/Ticker", {"pair": "XBTUSD"}).json(),
           "upbit": get("https://api.upbit.com/v1/ticker", {"markets": "KRW-BTC,KRW-USDT"}).json(),
           "asof_utc": NOW.isoformat()}
    save("spot_premia.json", out)
    log("spot_premia", "coinbase/kraken/upbit/okx APIs", "P", "OK", NOW.strftime("%Y-%m-%d"))


# ------------------------------------------------------------------------------ SEC (Strategy)
def sec_strategy():
    sub = get("https://data.sec.gov/submissions/CIK0001050446.json").json()
    rec = sub["filings"]["recent"]
    filings = [dict(form=rec["form"][i], date=rec["filingDate"][i], acc=rec["accessionNumber"][i],
                    doc=rec["primaryDocument"][i], items=rec.get("items", [""] * len(rec["form"]))[i])
               for i in range(len(rec["form"]))][:120]
    cf = get("https://data.sec.gov/api/xbrl/companyfacts/CIK0001050446.json", timeout=120).json()
    keep = {}
    want = ["CryptoAssetNumberOfUnits", "CryptoAssetCost", "CryptoAssetFairValue", "LongTermDebt",
            "ConvertibleNotesPayable", "LongTermDebtNoncurrent", "PreferredStockValue",
            "CommonStockSharesOutstanding", "PreferredStockSharesOutstanding",
            "CashAndCashEquivalentsAtCarryingValue", "PreferredStockLiquidationPreferenceValue",
            "DebtInstrumentCarryingAmount", "DebtInstrumentFaceAmount"]
    for ns in ("us-gaap", "dei"):
        for k, v in cf["facts"].get(ns, {}).items():
            if k in want or k.startswith("EntityCommonStockSharesOutstanding"):
                keep[f"{ns}:{k}"] = v
    save("sec_strategy.json", {"filings": filings, "facts": keep, "name": sub.get("name")})
    units = keep.get("us-gaap:CryptoAssetNumberOfUnits", {}).get("units", {})
    last = None
    for u in units.values():
        last = max((x["end"] for x in u), default=last)
    log("sec_strategy", "data.sec.gov (submissions + XBRL)", "P", "OK", last,
        f"latest 8-K {next((f['date'] for f in filings if f['form'] == '8-K'), 'n/a')}; 8-K bodies 403 on www.sec.gov")


# ------------------------------------------------------------------------- FOMC calendar
def fomc():
    html = get("https://www.federalreserve.gov/monetarypolicy/fomccalendars.htm").text
    out = []
    for yb in re.split(r'<h4><a id="[^"]*">', html)[1:]:
        m = re.match(r"(\d{4}) FOMC Meetings", yb)
        if not m:
            continue
        yr = int(m.group(1))
        for mon, days in re.findall(r'fomc-meeting__month[^>]*><strong>([A-Za-z/]+)</strong>.*?'
                                    r'fomc-meeting__date[^>]*>([^<]+)<', yb, flags=re.S):
            out.append({"year": yr, "month": mon.strip(), "days": days.strip()})
    if not out:
        raise RuntimeError("parse failed")
    save("fomc_calendar.json", out)
    log("fomc_calendar", "federalreserve.gov", "P", "OK", NOW.strftime("%Y-%m-%d"), f"{len(out)} meetings parsed")


# --------------------------------------------------------------------- Fear & Greed (lead)
def fng():
    d = get("https://api.alternative.me/fng/", {"limit": 800, "format": "json"}).json()["data"]
    save("fng.json", d)
    log("fear_greed", "api.alternative.me", "L", "OK", ts_date(s=int(d[0]["timestamp"])))


# ------------------------------------------------------------------ BGeometrics (secondary)
BGEO = ["sth-realized-price", "lth-realized-price", "sth-sopr", "asopr", "long-term-hodler-supply-btc",
        "etf-balance-btc", "etf-flow-btc", "supply-in-profit-pct", "reserve-risk", "hodl-five-year", "cdd",
        "mining-cost", "hashprice", "m2-bank", "strategy", "treasury-companies", "lth-sopr"]


def bgeometrics():
    today = NOW.strftime("%Y-%m-%d")
    for ep in BGEO:
        f = DATA / f"bgeo_{ep}.json"
        meta = DATA / f"bgeo_{ep}.meta.json"
        if f.exists() and meta.exists() and json.loads(meta.read_text()).get("fetched") == today:
            d = json.loads(f.read_text())
            log(f"bgeo_{ep}", "bitcoin-data.com (BGeometrics)", "S", "OK", _bg_last(d), "cached today")
            continue
        try:
            r = get(f"https://bitcoin-data.com/v1/{ep}", timeout=90)
            rem_h = r.headers.get("X-RateLimit-Remaining-Hour")
            if r.status_code != 200:
                raise RuntimeError(f"HTTP {r.status_code} {r.text[:80]}")
            d = r.json()
            f.write_text(json.dumps(d, separators=(",", ":")))
            meta.write_text(json.dumps({"fetched": today, "remaining_hour": rem_h}))
            log(f"bgeo_{ep}", "bitcoin-data.com (BGeometrics)", "S", "OK", _bg_last(d),
                f"{len(d) if isinstance(d, list) else 1} rows; free tier ≈4y history, 7d delay on some")
            time.sleep(1.0)
        except Exception as e:
            log(f"bgeo_{ep}", "bitcoin-data.com (BGeometrics)", "S", "FAIL", note=str(e)[:100])


# whale / coin-age / miner-reserve cohorts (M3 whale block, M4 miner reserves). Free tier: 10 req/h, 15 req/day,
# so this list is fetched as its own source ("bgeo_whales") and each endpoint at most once a day.
BGEO_WHALES = ["address-cohorts", "coins-addr-10K-BTC", "coins-addr-10K-1K-BTC", "coins-addr-1K-100-BTC",
               "lth-sopr", "miner-reserve", "exchange-inflow-mean-btc"]


def bgeo_whales():
    _bgeo_fetch(BGEO_WHALES)


def _bgeo_fetch(eps):
    today = NOW.strftime("%Y-%m-%d")
    for ep in eps:
        f = DATA / f"bgeo_{ep}.json"
        meta = DATA / f"bgeo_{ep}.meta.json"
        if f.exists() and meta.exists() and json.loads(meta.read_text()).get("fetched") == today:
            log(f"bgeo_{ep}", "bitcoin-data.com (BGeometrics)", "S", "OK", _bg_last(json.loads(f.read_text())), "cached today")
            continue
        try:
            r = get(f"https://bitcoin-data.com/v1/{ep}", timeout=90)
            rem_h, rem_d = r.headers.get("X-RateLimit-Remaining-Hour"), r.headers.get("X-RateLimit-Remaining-Day")
            if r.status_code != 200:
                raise RuntimeError(f"HTTP {r.status_code} {r.text[:80]}")
            d = r.json()
            f.write_text(json.dumps(d, separators=(",", ":")))
            meta.write_text(json.dumps({"fetched": today, "remaining_hour": rem_h, "remaining_day": rem_d}))
            log(f"bgeo_{ep}", "bitcoin-data.com (BGeometrics)", "S", "OK", _bg_last(d),
                f"{len(d) if isinstance(d, list) else 1} rows; quota left h/d {rem_h}/{rem_d}")
            if rem_h == "0" or rem_d == "0":
                break
            time.sleep(1.0)
        except Exception as e:
            log(f"bgeo_{ep}", "bitcoin-data.com (BGeometrics)", "S", "FAIL", note=str(e)[:100])
            if "429" in str(e):
                break


def _bg_last(d):
    if isinstance(d, list) and d:
        return d[-1].get("d") or d[-1].get("theDay")
    if isinstance(d, dict):
        return d.get("d") or d.get("theDay")
    return None


# ------------------------------------------------------------------------------------- main
SOURCES = [("coinmetrics", coinmetrics), ("mempool", mempool), ("fred", fred), ("ecb_m2", ecb_m2),
           ("okx", okx), ("deribit", deribit), ("bitmex", bitmex), ("kraken_futures", kraken_futures),
           ("hyperliquid", hyperliquid), ("coingecko_derivs", coingecko_derivs), ("cftc", cftc),
           ("stablecoins", stablecoins), ("premia", premia), ("sec_strategy", sec_strategy),
           ("fomc", fomc), ("fng", fng), ("bgeometrics", bgeometrics), ("bgeo_whales", bgeo_whales)]

if __name__ == "__main__":
    only = set(sys.argv[1:])
    for name, fn in SOURCES:
        if only and name not in only:
            continue
        run(name, fn)
    mf = DATA / "manifest.json"
    old = json.loads(mf.read_text()) if mf.exists() and only else []
    names = {m["name"] for m in MANIFEST}
    merged = [m for m in old if m["name"] not in names] + MANIFEST
    mf.write_text(json.dumps(merged, indent=1))
    bad = [m for m in MANIFEST if m["status"] != "OK"]
    print(f"\n{len(MANIFEST) - len(bad)} OK / {len(bad)} FAIL → {mf}")
