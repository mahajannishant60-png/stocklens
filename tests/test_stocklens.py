"""Tests for StockLens. Run from the project folder:

    python -m unittest discover tests
"""

import sys
import unittest
from pathlib import Path

import numpy as np
import pandas as pd

PROJECT_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_DIR))

from backtest import (  # noqa: E402
    backtest_crossover,
    best_timeframe,
    kelly_fraction,
    overall_verdict,
    trade_stats,
    verdict,
)
from data_loader import CSVError, make_demo_csv, parse_csv  # noqa: E402
from indicators import analyse_signals, rsi  # noqa: E402
from patterns import detect_patterns  # noqa: E402
from price_range import cross_check, historical_range, volatility_range  # noqa: E402


def growing(days, daily=0.01, start=100.0):
    """Prices that grow by exactly `daily` every day."""
    return pd.Series(start * (1 + daily) ** np.arange(days))


def csv_lines(*lines):
    return "\n".join(lines)


class ParseCsvTests(unittest.TestCase):
    def test_yahoo_format(self):
        text = csv_lines(
            "Date,Open,High,Low,Close,Adj Close,Volume",
            *[f"2025-01-{d:02d},1,1,1,{100 + d},{90 + d},1000" for d in range(1, 13)],
        )
        table, skipped = parse_csv(text)
        self.assertEqual(len(table), 12)
        self.assertEqual(skipped, 0)
        self.assertEqual(table["close"].iloc[0], 101)  # Close, not Adj Close
        self.assertEqual(table["date"].iloc[0], pd.Timestamp("2025-01-01"))

    def test_nse_style_quotes_commas_and_currency(self):
        text = csv_lines(
            "Date;Close",
            *[f'{d:02d}-Jan-2025;"₹2,3{d:02d}.50"' for d in range(1, 12)],
        )
        table, _ = parse_csv(text)
        self.assertEqual(table["close"].iloc[0], 2301.5)
        self.assertEqual(table["date"].iloc[-1], pd.Timestamp("2025-01-11"))

    def test_day_first_dates_without_header(self):
        text = csv_lines(*[f"{d:02d}/02/2025,{50 + d}" for d in range(1, 13)])
        table, _ = parse_csv(text)
        self.assertEqual(table["date"].iloc[0], pd.Timestamp("2025-02-01"))  # 1 Feb, not 2 Jan

    def test_sorts_drops_bad_rows_and_duplicates(self):
        rows = [f"2025-03-{d:02d},{100 + d}" for d in range(12, 0, -1)]  # newest first
        text = csv_lines("Date,Close", *rows, "2025-03-05,999", "not a date,5", "2025-03-20,abc")
        table, skipped = parse_csv(text)
        self.assertTrue(table["date"].is_monotonic_increasing)
        self.assertEqual(len(table), 12)
        self.assertEqual(skipped, 3)
        self.assertEqual(table.loc[table["date"] == "2025-03-05", "close"].item(), 999)  # last one wins

    def test_errors(self):
        with self.assertRaises(CSVError):
            parse_csv("   ")
        with self.assertRaises(CSVError):
            parse_csv(csv_lines("Date,Close", "2025-01-01,10", "2025-01-02,11"))

    def test_demo_data_parses(self):
        table, skipped = parse_csv(make_demo_csv())
        self.assertEqual(len(table), 500)
        self.assertEqual(skipped, 0)


class IndicatorTests(unittest.TestCase):
    def test_rsi_extremes(self):
        self.assertEqual(rsi(pd.Series(range(1, 30))), 100.0)
        self.assertEqual(rsi(pd.Series(range(30, 1, -1))), 0.0)
        self.assertEqual(rsi(pd.Series([5.0] * 20)), 50.0)
        self.assertIsNone(rsi(pd.Series(range(10))))

    def test_signal_score_for_steady_rise(self):
        sig = analyse_signals(growing(300))
        votes = {f["factor"]: f["vote"] for f in sig["factors"]}
        # Trend: above both averages (+2) but RSI overbought (-1) -> +1
        self.assertEqual(votes, {"Trend": 1, "Momentum": 1, "Last day": 1, "Range position": -1})
        self.assertEqual(sig["total"], 2)
        self.assertEqual(sig["label"], "Mildly bullish signals")
        self.assertAlmostEqual(sig["range_position"], 100.0)


class PriceRangeTests(unittest.TestCase):
    def test_historical_range_for_constant_growth(self):
        closes = growing(60)
        table = historical_range(closes)
        expected = closes.iloc[-1] * 1.01**10
        last = table.iloc[-1]
        self.assertEqual(list(table["day"]), list(range(1, 11)))
        for column in ("low", "mid", "high"):
            self.assertAlmostEqual(last[column], expected)

    def test_too_short_history(self):
        self.assertIsNone(historical_range(growing(30)))

    def test_formula_and_cross_check(self):
        closes = parse_csv(make_demo_csv())[0]["close"]
        formula = volatility_range(closes)
        self.assertTrue((formula["low"] < closes.iloc[-1]).all())
        self.assertTrue((formula["high"].diff().dropna() > 0).all())  # widens every day
        ratio, message = cross_check(historical_range(closes), formula)
        self.assertGreater(ratio, 0)
        self.assertTrue(message)

    def test_cross_check_with_no_movement(self):
        closes = growing(60)
        ratio, _ = cross_check(historical_range(closes), volatility_range(closes))
        self.assertIsNone(ratio)  # constant growth: zero volatility


class PatternTests(unittest.TestCase):
    def test_double_bottom(self):
        values = np.concatenate(
            [
                np.linspace(100, 90, 11),  # first low at day 10
                np.linspace(91, 100, 10),  # neckline 100 at day 20
                np.linspace(99, 90.5, 10),  # second low at day 30
                np.linspace(91.5, 95, 6),
            ]
        )
        found = detect_patterns(pd.Series(values))
        self.assertEqual([p["name"] for p in found], ["Double bottom"])
        self.assertAlmostEqual(found[0]["level"], 100)
        self.assertAlmostEqual(found[0]["target"], 110)

    def test_resistance_breakout(self):
        values = [100.0, 101.0] * 20 + [110.0]
        found = detect_patterns(pd.Series(values))
        self.assertEqual([p["name"] for p in found], ["Resistance breakout"])

    def test_too_short(self):
        self.assertEqual(detect_patterns(pd.Series(range(10))), [])


class BacktestTests(unittest.TestCase):
    def test_crossover_trades_follow_the_rules(self):
        closes = pd.Series(100 + 10 * np.sin(np.arange(400) / 8))
        trades = backtest_crossover(closes, fast=5, slow=20, hold=5)
        self.assertGreaterEqual(len(trades), 5)
        for trade in trades:
            held = trade["exit_day"] - trade["entry_day"]
            self.assertTrue(1 <= held <= 5)
            expected = (closes[trade["exit_day"]] / closes[trade["entry_day"]] - 1) * 100
            self.assertAlmostEqual(trade["pnl_pct"], expected)

    def test_stats_and_kelly(self):
        trades = [{"pnl_pct": p} for p in (2, -1, 3, -1, 1)]
        stats = trade_stats(trades)
        self.assertAlmostEqual(stats["win_rate"], 0.6)
        self.assertAlmostEqual(stats["avg_win"], 2.0)
        self.assertAlmostEqual(stats["avg_loss"], 1.0)
        self.assertAlmostEqual(stats["expectancy"], 0.8)
        self.assertAlmostEqual(stats["kelly"], 0.6 - 0.4 / 2)
        self.assertAlmostEqual(stats["position_fraction"], 0.2)
        self.assertEqual(verdict(stats), ("profitable", "Historically profitable"))

    def test_too_few_trades(self):
        self.assertIsNone(trade_stats([{"pnl_pct": 1}] * 4))
        self.assertEqual(verdict(None)[0], "no_data")

    def test_verdict_thresholds(self):
        self.assertEqual(verdict({"expectancy": 0.3})[0], "borderline")
        self.assertEqual(verdict({"expectancy": -0.1})[0], "not_profitable")

    def test_kelly_edges(self):
        self.assertEqual(kelly_fraction(0.5, 0.0, 1.0), 0.0)  # never wins
        self.assertEqual(kelly_fraction(0.2, 1.0, 1.0), 0.0)  # negative edge -> don't bet
        self.assertEqual(kelly_fraction(1.0, 2.0, 0.0), 1.0)  # never loses

    def test_overall_and_best(self):
        def result(status, expectancy=None):
            return {"status": status, "stats": {"expectancy": expectancy}}

        results = [result("profitable", 1.0), result("profitable", 2.0), result("not_profitable", -1)]
        self.assertEqual(overall_verdict(results)[0], "profitable")
        self.assertEqual(best_timeframe(results)["stats"]["expectancy"], 2.0)
        self.assertEqual(overall_verdict([result("no_data")] * 3)[0], "no_data")
        self.assertEqual(overall_verdict([result("borderline", 0.2)] * 3)[0], "mixed")
        self.assertEqual(overall_verdict([result("not_profitable", -1)] * 3)[0], "not_profitable")
        self.assertIsNone(best_timeframe([result("borderline", 0.2)]))


class DashboardTests(unittest.TestCase):
    """Runs the Streamlit page without a browser."""

    def setUp(self):
        from streamlit.testing.v1 import AppTest

        self.page = AppTest.from_file(str(PROJECT_DIR / "dashboard.py"), default_timeout=60)

    def test_empty_page_asks_for_data(self):
        self.page.run()
        self.assertFalse(self.page.exception)
        self.assertIn("Paste a CSV", self.page.info[0].value)

    def test_demo_data_renders_both_tabs(self):
        self.page.run()
        self.page.button[0].click().run()
        self.assertFalse(self.page.exception)
        self.assertIn("Read 500 days", self.page.success[0].value)
        self.assertEqual(len(self.page.tabs), 2)

    def test_bad_csv_shows_error(self):
        self.page.run()
        self.page.text_area(key="csv_text").input("hello\nworld").run()
        self.assertFalse(self.page.exception)
        self.assertTrue(self.page.error)


if __name__ == "__main__":
    unittest.main()
