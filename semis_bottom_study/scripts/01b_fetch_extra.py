"""
01b_fetch_extra.py
Extra series: VIX term structure (VIX3M, VIX9D) and a breadth basket of long-history semiconductor stocks
(current survivors with data back to the mid-1990s or listing; survivorship-biased, used only as a breadth proxy).
"""
import pathlib
import pandas as pd
import yfinance as yf
ROOT = pathlib.Path(__file__).resolve().parents[1]; DATA = ROOT / "data"
for t in ["^VIX3M", "^VIX9D", "NVDA"]:
    df = yf.Ticker(t).history(period="max", auto_adjust=False, actions=True)
    df.index = df.index.tz_localize(None).normalize()
    df.to_csv(DATA / f"raw_{t.replace('^','idx_')}.csv")
    print(t, df.index[0].date(), df.index[-1].date(), len(df))
BASKET = ["INTC","TXN","AMAT","LRCX","KLAC","MU","ADI","AMD","MCHP","TER","QCOM","ASML","TSM","SWKS","NVDA",
          "MRVL","ON","ENTG","MPWR","AVGO","NXPI","QRVO","ARM","GFS","COHR","MKSI","AMKR","SLAB","POWI","LSCC"]
px = yf.download(BASKET, period="max", auto_adjust=True, progress=False)["Close"]
px.index = px.index.tz_localize(None).normalize() if px.index.tz is not None else px.index.normalize()
px.to_csv(DATA / "basket_close.csv")
first = {t: str(px[t].first_valid_index().date()) for t in BASKET if px[t].first_valid_index() is not None}
print(first)
# Unadjusted closes and share volume for the dollar-volume gauge (29 names: QRVO has no usable history in this pull).
# 01c_fill_last.py fills a missing last close and then writes basket_dollar_volume.csv = close x volume.
DV = [t for t in BASKET if t != "QRVO"]
raw = yf.download(DV, period="max", auto_adjust=False, progress=False)
for name, fn in (("Close", "basket_close_raw.csv"), ("Volume", "basket_volume.csv")):
    x = raw[name]
    x.index = x.index.tz_localize(None).normalize() if x.index.tz is not None else x.index.normalize()
    x.to_csv(DATA / fn)
print("raw close / volume:", raw["Close"].index[-1].date(), raw["Close"].shape)
