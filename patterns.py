"""Three chart patterns, each defined by one clear rule.

- Double bottom: two lows at about the same price, 10+ days apart,
  the second one recent. Buyers defended that level twice (bullish).
- Double top: the mirror image, two highs at the same level (bearish).
- Breakout: today's close is above the highest close of the previous
  20 days (bullish), or below the lowest (bearish breakdown).
"""

from config import PATTERNS


def local_extrema(values, window):
    """Indexes of peaks and troughs: a point that is the highest (or
    lowest) of the `window` days on each side of it."""
    peaks, troughs = [], []
    for i in range(window, len(values) - window):
        segment = values[i - window : i + window + 1]
        if values[i] == segment.max():
            peaks.append(i)
        if values[i] == segment.min():
            troughs.append(i)
    return peaks, troughs


def _double(values, points, kind):
    """Double bottom (kind='bottom', points=troughs) or double top
    (kind='top', points=peaks). Returns a pattern dict or None."""
    p = PATTERNS
    if len(points) < 2:
        return None
    first, second = points[-2], points[-1]
    v1, v2 = values[first], values[second]
    gap = second - first
    level_diff_pct = abs(v1 - v2) / min(v1, v2) * 100
    is_recent = second >= len(values) - p["recent_days"]
    if gap < p["min_gap_days"] or level_diff_pct > p["max_level_diff_pct"] or not is_recent:
        return None

    between = values[first : second + 1]
    if kind == "bottom":
        neckline = between.max()
        target = neckline + (neckline - min(v1, v2))
        return {
            "name": "Double bottom",
            "direction": "bullish",
            "description": (
                f"Two lows at about the same price ({v1:.2f} and {v2:.2f}), {gap} days apart: "
                "buyers defended that level twice."
            ),
            "level_name": "Neckline",
            "level": neckline,
            "target": target,
        }
    neckline = between.min()
    target = neckline - (max(v1, v2) - neckline)
    return {
        "name": "Double top",
        "direction": "bearish",
        "description": (
            f"Two highs at about the same price ({v1:.2f} and {v2:.2f}), {gap} days apart: "
            "sellers blocked that level twice."
        ),
        "level_name": "Neckline",
        "level": neckline,
        "target": target,
    }


def _breakout(values):
    lookback = PATTERNS["breakout_lookback_days"]
    if len(values) < lookback + 1:
        return None
    price = values[-1]
    previous = values[-(lookback + 1) : -1]
    if price > previous.max():
        return {
            "name": "Resistance breakout",
            "direction": "bullish",
            "description": f"Closed above the highest close of the previous {lookback} days.",
            "level_name": "Old resistance",
            "level": previous.max(),
            "target": None,
        }
    if price < previous.min():
        return {
            "name": "Support breakdown",
            "direction": "bearish",
            "description": f"Closed below the lowest close of the previous {lookback} days.",
            "level_name": "Old support",
            "level": previous.min(),
            "target": None,
        }
    return None


def detect_patterns(closes):
    """List of patterns found in the recent data (may be empty)."""
    if len(closes) < PATTERNS["min_rows"]:
        return []
    values = closes.to_numpy(dtype=float)
    peaks, troughs = local_extrema(values, PATTERNS["extrema_window"])
    found = [
        _double(values, troughs, "bottom"),
        _double(values, peaks, "top"),
        _breakout(values),
    ]
    return [pattern for pattern in found if pattern]
