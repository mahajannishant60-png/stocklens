"""Every tunable number in StockLens, in one place.

Change a value here and the whole tool follows; no other file has
hard-coded thresholds.
"""

# Reading the pasted CSV
DATA = {
    "min_rows": 10,  # fewer valid rows than this is an error
    "recommended_rows": 60,  # fewer than this shows a warning
}

# Date formats tried in order; the first one that reads at least 90% of
# the dates wins. DD/MM is assumed before MM/DD (Indian/European style).
DATE_FORMATS = [
    "%Y-%m-%d",  # 2025-01-31  (Yahoo Finance download)
    "%d-%b-%Y",  # 31-Jan-2025 (NSE)
    "%d-%m-%Y",  # 31-01-2025
    "%d/%m/%Y",  # 31/01/2025
    "%b %d, %Y",  # Jan 31, 2025 (copied from a website table)
    "%d %b %Y",  # 31 Jan 2025
    "%Y/%m/%d",  # 2025/01/31
]

# Signal score (tab 1)
SIGNALS = {
    "ma_short": 20,  # days in the short moving average
    "ma_long": 50,  # days in the long moving average
    "rsi_period": 14,
    "rsi_oversold": 35,  # RSI below this = oversold (sellers tiring)
    "rsi_overbought": 68,  # RSI above this = overbought (buyers tiring)
    "momentum_short_days": 5,
    "momentum_short_pct": 2.0,  # 5-day move bigger than ±2% counts
    "momentum_long_days": 20,
    "momentum_long_pct": 6.0,  # 20-day move bigger than ±6% counts
    "daily_move_pct": 0.7,  # last day's move bigger than ±0.7% counts
    "range_lookback_days": 252,  # about 1 trading year
    "range_value_below_pct": 28,  # bottom 28% of the range = value zone
    "range_stretched_above_pct": 72,  # top 28% of the range = stretched
    "levels_lookback_days": 20,  # support/resistance = 20-day low/high
}

# Total score (-4 to +4) -> label. Checked top to bottom; first match wins.
SIGNAL_LABELS = [
    (3, "Strongly bullish signals"),
    (1, "Mildly bullish signals"),
    (0, "Neutral / mixed signals"),
    (-2, "Mildly bearish signals"),
    (-4, "Strongly bearish signals"),
]

# 10-day price range (tab 1)
PRICE_RANGE = {
    "horizon_days": 10,
    "low_percentile": 10,  # "bad but realistic" case
    "mid_percentile": 50,  # typical case (median)
    "high_percentile": 90,  # "good but realistic" case
    "z_80": 1.2816,  # 80% of a normal distribution lies within ±1.2816 sd
    "min_windows": 30,  # need at least this many past windows per day
    "fat_tail_ratio": 1.2,  # historical range this much wider = fat tails
}

# Chart patterns (tab 1)
PATTERNS = {
    "min_rows": 30,
    "extrema_window": 5,  # a peak/trough is the max/min of ±5 days
    "max_level_diff_pct": 3.0,  # two bottoms/tops within 3% = "same level"
    "min_gap_days": 10,  # the two bottoms/tops must be 10+ days apart
    "recent_days": 15,  # the second one must be in the last 15 days
    "breakout_lookback_days": 20,
}

# Backtest (tab 2)
BACKTEST = {
    "timeframes": [
        {"name": "Short-term", "fast": 5, "slow": 20, "hold": 5, "hold_desc": "about 1 week"},
        {"name": "Medium-term", "fast": 20, "slow": 50, "hold": 20, "hold_desc": "about 1 month"},
        {"name": "Long-term", "fast": 50, "slow": 200, "hold": 60, "hold_desc": "about 3 months"},
    ],
    "min_trades": 5,  # fewer simulated trades = not enough data
    # Average profit per trade (%) needed for each verdict. No fees are
    # subtracted, so "profitable" needs a margin above zero to cover
    # brokerage, taxes and slippage (roughly 0.1-0.3% per round trip).
    "profitable_min_expectancy_pct": 0.5,
    "borderline_min_expectancy_pct": 0.0,
    "max_position_fraction": 0.20,  # never suggest more than 20% of capital
}
