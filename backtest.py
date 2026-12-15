"""Would a simple trading rule have made money on this stock in the past?

The rule (moving-average crossover), tested on 3 timeframes:
- Buy when the fast moving average crosses above the slow one.
- Sell after `hold` days, or earlier if the fast average crosses back
  below the slow one. A trade still open at the end is closed at the
  last price.

Limits: no brokerage, taxes or slippage are subtracted, and past
results don't guarantee future ones.
"""

import numpy as np

from config import BACKTEST


def backtest_crossover(closes, fast, slow, hold):
    """Simulate the rule. Returns a list of trades:
    {"entry_day", "exit_day", "pnl_pct"} (profit/loss in %)."""
    values = closes.to_numpy(dtype=float)
    fast_ma = closes.rolling(fast).mean().to_numpy()
    slow_ma = closes.rolling(slow).mean().to_numpy()

    trades = []
    in_trade = False
    entry_day = 0
    last_day = len(values) - 1

    for i in range(1, len(values)):
        if np.isnan(fast_ma[i - 1]) or np.isnan(slow_ma[i - 1]):
            continue  # averages not ready yet
        crossed_up = fast_ma[i] > slow_ma[i] and fast_ma[i - 1] <= slow_ma[i - 1]
        crossed_down = fast_ma[i] < slow_ma[i] and fast_ma[i - 1] >= slow_ma[i - 1]

        if not in_trade:
            if crossed_up:
                in_trade, entry_day = True, i
            continue

        held = i - entry_day
        if held >= hold or crossed_down or i == last_day:
            pnl_pct = (values[i] / values[entry_day] - 1) * 100
            trades.append({"entry_day": entry_day, "exit_day": i, "pnl_pct": pnl_pct})
            in_trade = False
    return trades


def kelly_fraction(win_rate, avg_win, avg_loss):
    """Kelly criterion: the share of capital that maximises long-run
    growth, f = W - (1 - W) / R, where R = average win / average loss.
    Clamped to 0..1 (0 = the rule has no edge, don't bet)."""
    if avg_win <= 0:
        return 0.0
    if avg_loss <= 0:
        return win_rate  # no real losses: bounded by the win rate
    reward_risk = avg_win / avg_loss
    return float(min(1.0, max(0.0, win_rate - (1 - win_rate) / reward_risk)))


def trade_stats(trades):
    """Summary numbers for a list of trades, or None if there are too
    few trades to judge."""
    if len(trades) < BACKTEST["min_trades"]:
        return None
    pnl = np.array([t["pnl_pct"] for t in trades])
    wins = pnl[pnl > 0]
    losses = -pnl[pnl <= 0]  # stored as positive numbers

    win_rate = len(wins) / len(pnl)
    avg_win = float(wins.mean()) if len(wins) else 0.0
    avg_loss = float(losses.mean()) if len(losses) else 0.0
    kelly = kelly_fraction(win_rate, avg_win, avg_loss)
    half_kelly = kelly / 2  # common practice: half Kelly is less risky
    position_fraction = min(half_kelly, BACKTEST["max_position_fraction"])

    return {
        "trades": len(pnl),
        "wins": len(wins),
        "losses": len(losses),
        "win_rate": win_rate,
        "avg_win": avg_win,
        "avg_loss": avg_loss,
        "expectancy": float(pnl.mean()),  # average profit per trade, %
        "kelly": kelly,
        "half_kelly": half_kelly,
        "position_fraction": position_fraction,
    }


def verdict(stats):
    """(status, label) for one timeframe."""
    if stats is None:
        return "no_data", "Not enough data"
    if stats["expectancy"] > BACKTEST["profitable_min_expectancy_pct"]:
        return "profitable", "Historically profitable"
    if stats["expectancy"] > BACKTEST["borderline_min_expectancy_pct"]:
        return "borderline", "Borderline"
    return "not_profitable", "Not profitable historically"


def run_backtests(closes):
    """Backtest every timeframe in the config."""
    results = []
    for timeframe in BACKTEST["timeframes"]:
        trades = backtest_crossover(closes, timeframe["fast"], timeframe["slow"], timeframe["hold"])
        stats = trade_stats(trades)
        status, label = verdict(stats)
        results.append(
            {"timeframe": timeframe, "trades": trades, "stats": stats, "status": status, "label": label}
        )
    return results


def overall_verdict(results):
    """(status, heading, explanation) across all timeframes."""
    count = {status: sum(r["status"] == status for r in results) for status in
             ("profitable", "borderline", "not_profitable", "no_data")}
    total = len(results)

    if count["profitable"] >= 2:
        return ("profitable", f"Historically profitable on {count['profitable']} of {total} timeframes",
                "The crossover rule made money on average in most timeframes tested.")
    if count["profitable"] == 1:
        return ("mixed", "Historically profitable on only 1 timeframe",
                "Only one timeframe showed an edge. Results this narrow can easily be luck.")
    if count["no_data"] >= 2:
        return ("no_data", "Not enough data to judge",
                "Most timeframes had too few simulated trades. Paste 1-2 years of daily prices.")
    if count["borderline"] >= 1:
        return ("mixed", "Borderline at best",
                "No timeframe cleared the profit margin needed to cover trading costs.")
    return ("not_profitable", "Not profitable historically on any timeframe",
            "The crossover rule lost money on average in the timeframes tested.")


def best_timeframe(results):
    """The profitable timeframe with the highest average profit per trade, or None."""
    profitable = [r for r in results if r["status"] == "profitable"]
    return max(profitable, key=lambda r: r["stats"]["expectancy"], default=None)
