"""The strategies compared in the report, defined once so every script uses the same rules."""
from __future__ import annotations

from dataclasses import replace

from engine import Params

# The plain benchmarks (the guide's "2-close" idea: same entries and exits, nothing else)
ONE_X_200 = Params(use_lev=False, use_bank=False, use_bounce=False, use_hedge=False, name="1x 2-close (200-day)")
ONE_X_140 = replace(ONE_X_200, ma_len=140, name="1x 2-close (140-day)")

# The v3 rules copied to Bitcoin as literally as possible (200-day, 2x calm/stretched, banking,
# bounce trades, hedge) - what you get if you change nothing but the asset.
LITERAL = Params(name="v3 copied literally")

# BTC-v3: the v3 trend core on Cowen's 20-week line, plus the four-year-cycle rules.
BTC_V3 = Params(
    ma_len=140,                 # 20 weeks: the SMA half of Cowen's bull market support band
    use_lev=False, use_bank=False, use_bounce=False, use_hedge=False,
    cycle_entry_block=True,     # no trend entries from 1 Oct of the post-halving year to 31 Dec of the midterm year (accumulation still runs)
    trim_metric="mayer", trim_levels=(2.4, 3.0), trim_frac=1 / 3, trim_post_only=False,  # stretched: sell a third
    accum="mature", accum_days=365, accum_weeks=26,   # mature bear: weekly buys over 26 weeks
    name="BTC-v3",
)

# Optional leverage tier: 2x only when calm and not stretched, and only in the pre-halving year
# (not Q3) and the halving year; never inside the risk-off window.
BTC_V3_2X = replace(BTC_V3, use_lev=True, cycle_lev_block=True, lev_years=(0, 3), pre_q3_lev_block=True,
                    name="BTC-v3 + 2x")

BTC_V3_200 = replace(BTC_V3, ma_len=200, name="BTC-v3 on the 200-day")

TWO_X_200 = Params(ma_len=200, use_lev=True, vol_hi=9e9, vol_lo=9e9, stretch_hi=9e9, stretch_lo=9e9,
                   use_bank=False, use_bounce=False, use_hedge=False, name="2x 2-close (200-day)")
