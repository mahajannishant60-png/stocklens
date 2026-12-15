"""Technical indicators and the 4-factor signal score.

Each factor votes +1 (points up), 0 (neutral) or -1 (points down).
The total (-4 to +4) becomes a label such as "Mildly bullish signals".
The labels describe the data; they are not buy or sell advice.
"""

from config import SIGNAL_LABELS, SIGNALS


def moving_average(closes, days):
    """Average of the last `days` closing prices, for every day
    (NaN until there are enough days)."""
    return closes.rolling(days).mean()


def rsi(closes, period=14):
    """Relative Strength Index (0-100) using simple averages of the last
    `period` daily gains and losses. None if there isn't enough data."""
    if len(closes) < period + 1:
        return None
    changes = closes.diff().iloc[-period:]
    gains = changes.clip(lower=0).sum()
    losses = -changes.clip(upper=0).sum()
    if gains == 0 and losses == 0:
        return 50.0  # price didn't move at all
    if losses == 0:
        return 100.0
    relative_strength = gains / losses
    return round(100 - 100 / (1 + relative_strength), 1)


def rsi_status(value):
    if value is None:
        return "not enough data"
    if value < SIGNALS["rsi_oversold"]:
        return "oversold"
    if value > SIGNALS["rsi_overbought"]:
        return "overbought"
    return "normal"


def percent_change(closes, days):
    """% change over the last `days` days, or None if the data is shorter."""
    if len(closes) <= days:
        return None
    return (closes.iloc[-1] / closes.iloc[-1 - days] - 1) * 100


def _sign(value):
    return (value > 0) - (value < 0)


def _vote_beyond(value, limit):
    """+1 if value > limit, -1 if value < -limit, else 0."""
    if value is None:
        return 0
    if value > limit:
        return 1
    if value < -limit:
        return -1
    return 0


def signal_label(total):
    for minimum, label in SIGNAL_LABELS:
        if total >= minimum:
            return label
    return SIGNAL_LABELS[-1][1]


def _pct_text(value):
    return "n/a" if value is None else f"{value:+.1f}%"


def analyse_signals(closes):
    """All tab-1 numbers for a closing-price Series (oldest first)."""
    s = SIGNALS
    price = float(closes.iloc[-1])
    previous = float(closes.iloc[-2])
    change_pct = (price / previous - 1) * 100

    last_year = closes.iloc[-s["range_lookback_days"]:]
    high, low = float(last_year.max()), float(last_year.min())
    range_position = (price - low) / (high - low) * 100 if high > low else 50.0

    # With fewer rows than the window, these average all available rows.
    ma_short = float(closes.iloc[-s["ma_short"]:].mean())
    ma_long = float(closes.iloc[-s["ma_long"]:].mean())
    rsi_value = rsi(closes, s["rsi_period"])
    momentum_short = percent_change(closes, s["momentum_short_days"])
    momentum_long = percent_change(closes, s["momentum_long_days"])

    recent = closes.iloc[-s["levels_lookback_days"]:]
    support, resistance = float(recent.min()), float(recent.max())

    # Factor 1 - trend: price vs both averages, adjusted by RSI
    trend_points = (1 if price > ma_short else -1) + (1 if price > ma_long else -1)
    status = rsi_status(rsi_value)
    if status == "oversold":
        trend_points += 1
    elif status == "overbought":
        trend_points -= 1

    # Factor 2 - momentum: 5-day and 20-day moves
    momentum_points = _vote_beyond(momentum_short, s["momentum_short_pct"]) + _vote_beyond(
        momentum_long, s["momentum_long_pct"]
    )

    # Factor 3 - last day's move
    daily_vote = _vote_beyond(change_pct, s["daily_move_pct"])

    # Factor 4 - position in the 1-year range (low = value zone)
    if range_position < s["range_value_below_pct"]:
        range_vote, zone = 1, "value zone"
    elif range_position > s["range_stretched_above_pct"]:
        range_vote, zone = -1, "stretched"
    else:
        range_vote, zone = 0, "mid-range"

    factors = [
        {
            "factor": "Trend",
            "reading": (
                f"Price {'above' if price > ma_short else 'below'} {s['ma_short']}-day average, "
                f"{'above' if price > ma_long else 'below'} {s['ma_long']}-day average; RSI {status}"
            ),
            "vote": _sign(trend_points),
        },
        {
            "factor": "Momentum",
            "reading": (
                f"{s['momentum_short_days']}-day {_pct_text(momentum_short)}, "
                f"{s['momentum_long_days']}-day {_pct_text(momentum_long)}"
            ),
            "vote": _sign(momentum_points),
        },
        {
            "factor": "Last day",
            "reading": f"{change_pct:+.2f}%",
            "vote": daily_vote,
        },
        {
            "factor": "Range position",
            "reading": f"{range_position:.0f}% of the 1-year range ({zone})",
            "vote": range_vote,
        },
    ]
    total = sum(f["vote"] for f in factors)

    return {
        "price": price,
        "change_pct": change_pct,
        "high": high,
        "low": low,
        "range_position": range_position,
        "zone": zone,
        "ma_short": ma_short,
        "ma_long": ma_long,
        "rsi": rsi_value,
        "rsi_status": status,
        "momentum_short": momentum_short,
        "momentum_long": momentum_long,
        "support": support,
        "resistance": resistance,
        "factors": factors,
        "total": total,
        "label": signal_label(total),
    }
