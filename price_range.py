"""Realistic price range for the next 1-10 trading days.

Two independent methods, so each checks the other:

1. Historical windows (main): look at every past N-day % change and take
   the 10th, 50th and 90th percentiles. Uses only what really happened.
2. Volatility formula (cross-check): daily volatility x sqrt(N), and
   +/-1.2816 of that covers 80% of outcomes if moves follow a normal
   (bell-curve) distribution.

Neither predicts direction. They show how far the price could
realistically move: a measure of risk.
"""

import math

import pandas as pd

from config import PRICE_RANGE


def historical_range(closes, horizon=None):
    """Table with one row per future day: low / typical / high price,
    from past N-day moves. None if the history is too short."""
    p = PRICE_RANGE
    horizon = horizon or p["horizon_days"]
    price = float(closes.iloc[-1])
    quantiles = [p["low_percentile"] / 100, p["mid_percentile"] / 100, p["high_percentile"] / 100]

    rows = []
    for day in range(1, horizon + 1):
        moves = closes.pct_change(periods=day).dropna()  # every past `day`-day move
        if len(moves) < p["min_windows"]:
            return None
        low, mid, high = moves.quantile(quantiles)
        rows.append(
            {
                "day": day,
                "windows": len(moves),
                "low": price * (1 + low),
                "mid": price * (1 + mid),
                "high": price * (1 + high),
            }
        )
    return pd.DataFrame(rows)


def daily_volatility(closes):
    """Standard deviation of daily % changes (e.g. 0.018 = 1.8% a day)."""
    return float(closes.pct_change().dropna().std())


def volatility_range(closes, horizon=None):
    """Same idea from the formula: today's price +/- 1.2816 x daily
    volatility x sqrt(days). None if there are fewer than 3 prices."""
    p = PRICE_RANGE
    horizon = horizon or p["horizon_days"]
    if len(closes) < 3:
        return None
    price = float(closes.iloc[-1])
    volatility = daily_volatility(closes)

    rows = []
    for day in range(1, horizon + 1):
        spread = p["z_80"] * volatility * math.sqrt(day)
        rows.append({"day": day, "low": price * (1 - spread), "high": price * (1 + spread)})
    return pd.DataFrame(rows)


def cross_check(historical, formula):
    """Compare the two methods on the last day. Returns (ratio, message),
    where ratio = historical width / formula width."""
    last_hist, last_formula = historical.iloc[-1], formula.iloc[-1]
    hist_width = last_hist["high"] - last_hist["low"]
    formula_width = last_formula["high"] - last_formula["low"]
    # Compare against a tiny fraction of the price: floating-point rounding
    # can leave a width of ~1e-15 when the price never really moved.
    if formula_width <= 1e-9 * last_formula["high"]:
        return None, "The price hasn't moved, so there is no range to compare."

    ratio = hist_width / formula_width
    limit = PRICE_RANGE["fat_tail_ratio"]
    if ratio > limit:
        message = (
            "The historical range is wider than the formula. This stock has had more "
            "big moves than a normal (bell-curve) distribution expects, so the formula "
            "underestimates its risk."
        )
    elif ratio < 1 / limit:
        message = (
            "The historical range is narrower than the formula. Past multi-day moves "
            "tended to partly reverse instead of adding up."
        )
    else:
        message = "Both methods agree, which makes the range estimate more trustworthy."
    return ratio, message
