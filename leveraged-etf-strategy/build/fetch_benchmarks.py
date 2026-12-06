"""Download the benchmark funds' daily prices: QLD (2x Nasdaq-100), TQQQ (3x Nasdaq-100)
and the 13-week T-bill yield (^IRX), used to model the leveraged funds before they existed.

Output: data/bench_raw.json  {symbol: [[date, close, adjclose], ...]}
Usage:  python3 fetch_benchmarks.py [out.json]
The prices are not stored in the repository; run this once before build_v3.py.
"""
import datetime as dt
import json
import os
import sys
import urllib.parse
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
START = dt.datetime(1999, 1, 1, tzinfo=dt.timezone.utc)
END = dt.datetime(2026, 11, 18, tzinfo=dt.timezone.utc)   # the original document's last trading day is 17 Nov 2026
SYMBOLS = ['QQQ', 'QLD', 'TQQQ', '^IRX']


def download(sym):
    url = (f'https://query1.finance.yahoo.com/v8/finance/chart/{urllib.parse.quote(sym)}'
           f'?period1={int(START.timestamp())}&period2={int(END.timestamp())}'
           '&interval=1d&events=div%2Csplit&includeAdjustedClose=true')
    req = urllib.request.Request(url, headers={'User-Agent': 'Mozilla/5.0 (compatible; chart-builder)'})
    with urllib.request.urlopen(req, timeout=60) as r:
        res = json.load(r)['chart']['result'][0]
    close = res['indicators']['quote'][0]['close']
    adj = (res['indicators'].get('adjclose') or [{}])[0].get('adjclose') or close
    rows = []
    for t, c, a in zip(res['timestamp'], close, adj):
        if c is None or a is None:
            continue
        rows.append([dt.datetime.fromtimestamp(t, dt.timezone.utc).date().isoformat(), c, a])
    return rows


def main():
    out = sys.argv[1] if len(sys.argv) > 1 else os.path.join(HERE, 'data', 'bench_raw.json')
    data = {s: download(s) for s in SYMBOLS}
    os.makedirs(os.path.dirname(os.path.abspath(out)), exist_ok=True)
    json.dump(data, open(out, 'w'))
    for s, rows in data.items():
        print(f'{s}: {len(rows)} days, {rows[0][0]} to {rows[-1][0]}')


if __name__ == '__main__':
    main()
