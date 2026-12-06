"""Download QQQ daily prices and compute the indicators the charts use.

Output: data/qqq_ind.json (one row per trading day) with the dividend-adjusted close
and, computed from it:
  sma200 : 200-day simple moving average
  dist   : how far the close is above (+) or below (-) the 200-day average
  vol20  : 20-day volatility, sample st.dev. of daily returns x sqrt(252)
  rsi2   : 2-day RSI (Wilder smoothing)
  sma5   : 5-day simple moving average

Usage: python3 fetch_qqq.py [out.json]
The prices are not stored in the repository; run this once before build.py.
"""
import datetime as dt
import json
import math
import os
import sys
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
START = dt.datetime(1999, 3, 10, tzinfo=dt.timezone.utc)
END = dt.datetime(2026, 11, 18, tzinfo=dt.timezone.utc)   # the original document's last trading day is 17 Nov 2026


def download():
    url = ('https://query1.finance.yahoo.com/v8/finance/chart/QQQ'
           f'?period1={int(START.timestamp())}&period2={int(END.timestamp())}'
           '&interval=1d&events=div%2Csplit&includeAdjustedClose=true')
    req = urllib.request.Request(url, headers={'User-Agent': 'Mozilla/5.0 (compatible; chart-builder)'})
    with urllib.request.urlopen(req, timeout=60) as r:
        return json.load(r)


def indicators(raw):
    r = raw['chart']['result'][0]
    q = r['indicators']['quote'][0]
    adj = r['indicators']['adjclose'][0]['adjclose']
    rows = []
    for i, t in enumerate(r['timestamp']):
        if q['close'][i] is None or adj[i] is None:
            continue
        rows.append({'date': dt.datetime.fromtimestamp(t, dt.timezone.utc).date().isoformat(),
                     'open': q['open'][i], 'high': q['high'][i], 'low': q['low'][i], 'close': q['close'][i], 'adj': adj[i]})
    A = [x['adj'] for x in rows]
    ag = al = None
    for i, x in enumerate(rows):
        x['sma200'] = sum(A[i - 199:i + 1]) / 200 if i >= 199 else None
        x['sma5'] = sum(A[i - 4:i + 1]) / 5 if i >= 4 else None
        if i >= 20:
            rets = [A[k] / A[k - 1] - 1 for k in range(i - 19, i + 1)]
            m = sum(rets) / 20
            x['vol20'] = math.sqrt(sum((v - m) ** 2 for v in rets) / 19) * math.sqrt(252)
        else:
            x['vol20'] = None
        if i == 0:
            x['rsi2'] = None
            continue
        ch = A[i] - A[i - 1]
        g, l = max(ch, 0), max(-ch, 0)
        if i <= 2:
            ag = (ag or 0) + g / 2
            al = (al or 0) + l / 2
            x['rsi2'] = None if i < 2 else (100 if al == 0 else 100 - 100 / (1 + ag / al))
        else:
            ag = (ag + g) / 2
            al = (al + l) / 2
            x['rsi2'] = 100 if al == 0 else 100 - 100 / (1 + ag / al)
    for x in rows:
        x['dist'] = x['adj'] / x['sma200'] - 1 if x['sma200'] else None
    return rows


def main():
    out = sys.argv[1] if len(sys.argv) > 1 else os.path.join(HERE, 'data', 'qqq_ind.json')
    rows = indicators(download())
    os.makedirs(os.path.dirname(os.path.abspath(out)), exist_ok=True)
    json.dump(rows, open(out, 'w'))
    print(f'saved {len(rows)} days, {rows[0]["date"]} to {rows[-1]["date"]}, to {out}')


if __name__ == '__main__':
    main()
