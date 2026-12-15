"""StockLens - Streamlit dashboard.

Run with:  streamlit run dashboard.py

Paste a stock's price CSV once; both tabs use it:
- Stock analyser: indicators, signal score, 10-day price range, patterns.
- Trade edge: backtest of a moving-average crossover on 3 timeframes.

All calculations live in the other modules; this file only shows them.
"""

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from backtest import best_timeframe, overall_verdict, run_backtests
from config import BACKTEST, DATA, PRICE_RANGE, SIGNALS
from data_loader import CSVError, make_demo_csv, parse_csv
from indicators import analyse_signals, moving_average
from patterns import detect_patterns
from price_range import cross_check, daily_volatility, historical_range, volatility_range

DISCLAIMER = (
    "Educational tool based only on past prices. Not financial advice. "
    "Past results do not guarantee future returns."
)

st.set_page_config(page_title="StockLens", layout="wide")


def load_demo():
    st.session_state.csv_text = make_demo_csv()
    st.session_state.stock_name = "SYNTHETIC-DEMO"


def money(value, currency):
    return f"{currency}{value:,.2f}"


# ── Input ───────────────────────────────────────────────────────────────────
st.title("StockLens")
st.caption(DISCLAIMER)

with st.expander("How to get the data"):
    st.markdown(
        "1. Go to **finance.yahoo.com**, search the ticker (e.g. `TATASTEEL.NS`) "
        "→ **Historical Data** → **Download**.\n"
        "2. Open the downloaded file in Notepad, select all, copy, and paste it below.\n"
        "3. StockLens reads the **Date** and **Close** columns; other columns are ignored. "
        "1-2 years of daily data works best."
    )

name_col, currency_col = st.columns([2, 1])
stock_name = name_col.text_input("Stock name / ticker", key="stock_name", placeholder="e.g. TATASTEEL")
stock_name = stock_name.strip().upper() or "STOCK"
currency = currency_col.selectbox("Currency", ["₹", "$", "£", "€"])

csv_text = st.text_area(
    "Paste CSV data",
    key="csv_text",
    height=180,
    placeholder="Date,Open,High,Low,Close,Volume\n2025-01-02,148.30,152.10,146.80,150.40,4823000\n...",
)
st.button("Load synthetic demo data", on_click=load_demo, help="Random-walk prices, not a real stock.")

if not csv_text.strip():
    st.info("Paste a CSV above, or load the synthetic demo data.")
    st.stop()

try:
    prices, skipped = parse_csv(csv_text)
except CSVError as error:
    st.error(str(error))
    st.stop()

closes = prices["close"]
read_message = f"Read {len(prices)} days of prices ({prices['date'].iloc[0]:%d %b %Y} to {prices['date'].iloc[-1]:%d %b %Y})."
if skipped:
    read_message += f" Skipped {skipped} rows that had no valid date or price."
st.success(read_message)
if len(prices) < DATA["recommended_rows"]:
    st.warning(
        f"Only {len(prices)} days of data. Some sections need more; "
        "1-2 years of daily prices gives the most reliable results."
    )

analyser_tab, edge_tab = st.tabs(["Stock analyser", "Trade edge (backtest)"])

# ── Tab 1: Stock analyser ───────────────────────────────────────────────────
with analyser_tab:
    sig = analyse_signals(closes)

    cols = st.columns(5)
    cols[0].metric(stock_name, money(sig["price"], currency), f"{sig['change_pct']:+.2f}% last day")
    cols[1].metric("High (last year)", money(sig["high"], currency))
    cols[2].metric("Low (last year)", money(sig["low"], currency))
    cols[3].metric(
        f"RSI ({SIGNALS['rsi_period']})",
        "n/a" if sig["rsi"] is None else f"{sig['rsi']:.1f}",
        sig["rsi_status"],
        delta_color="off",
    )
    cols[4].metric(f"{SIGNALS['ma_short']}-day average", money(sig["ma_short"], currency))

    st.subheader("Price history and moving averages")
    price_chart = go.Figure()
    price_chart.add_scatter(x=prices["date"], y=closes, name="Close", line={"width": 2})
    for days in (SIGNALS["ma_short"], SIGNALS["ma_long"]):
        price_chart.add_scatter(
            x=prices["date"], y=moving_average(closes, days), name=f"{days}-day average", line={"width": 1}
        )
    price_chart.update_layout(height=380, margin={"t": 10, "b": 10}, legend={"orientation": "h"})
    st.plotly_chart(price_chart, width="stretch")

    st.subheader("Signal score")
    factor_table = pd.DataFrame(sig["factors"])
    factor_table["vote"] = factor_table["vote"].map({1: "+1 (up)", 0: "0", -1: "−1 (down)"})
    factor_table.columns = ["Factor", "Reading", "Vote"]
    st.dataframe(factor_table, hide_index=True, width="stretch")
    st.markdown(f"**{sig['label']}** (total {sig['total']:+d} of ±4)")
    st.caption("Each factor votes +1, 0 or −1. The label describes the data; it is not a buy or sell recommendation.")

    st.subheader("Where the price sits in its 1-year range")
    st.progress(int(round(sig["range_position"])))
    st.caption(
        f"{sig['range_position']:.0f}% of the way from the low ({money(sig['low'], currency)}) "
        f"to the high ({money(sig['high'], currency)}): {sig['zone']}."
    )

    st.subheader(f"Realistic price range for the next {PRICE_RANGE['horizon_days']} trading days")
    historical = historical_range(closes)
    formula = volatility_range(closes)
    if historical is None:
        st.info(
            f"Needs at least {PRICE_RANGE['min_windows'] + PRICE_RANGE['horizon_days']} days of prices "
            "to measure past 10-day moves."
        )
    else:
        low_p, high_p = PRICE_RANGE["low_percentile"], PRICE_RANGE["high_percentile"]
        range_table = pd.DataFrame(
            {
                "Day": historical["day"],
                f"Low ({low_p}%)": historical["low"].map(lambda v: money(v, currency)),
                "Typical (median)": historical["mid"].map(lambda v: money(v, currency)),
                f"High ({high_p}%)": historical["high"].map(lambda v: money(v, currency)),
                "Formula low": formula["low"].map(lambda v: money(v, currency)),
                "Formula high": formula["high"].map(lambda v: money(v, currency)),
            }
        )
        st.dataframe(range_table, hide_index=True, width="stretch")

        future_dates = pd.bdate_range(prices["date"].iloc[-1] + pd.Timedelta(days=1), periods=len(historical))
        recent = prices.tail(60)
        range_chart = go.Figure()
        range_chart.add_scatter(x=recent["date"], y=recent["close"], name="Close", line={"width": 2})
        range_chart.add_scatter(x=future_dates, y=historical["high"], name=f"High ({high_p}%)", line={"width": 0})
        range_chart.add_scatter(
            x=future_dates, y=historical["low"], name=f"Low ({low_p}%)", line={"width": 0},
            fill="tonexty", fillcolor="rgba(99, 110, 250, 0.2)",
        )
        range_chart.add_scatter(x=future_dates, y=historical["mid"], name="Typical (median)", line={"dash": "dot"})
        range_chart.add_scatter(x=future_dates, y=formula["high"], name="Formula high", line={"dash": "dash", "width": 1})
        range_chart.add_scatter(x=future_dates, y=formula["low"], name="Formula low", line={"dash": "dash", "width": 1})
        range_chart.update_layout(height=380, margin={"t": 10, "b": 10}, legend={"orientation": "h"})
        st.plotly_chart(range_chart, width="stretch")

        ratio, message = cross_check(historical, formula)
        last = historical.iloc[-1]
        st.markdown(
            f"In {int(last['windows'])} past {PRICE_RANGE['horizon_days']}-day periods, 80% ended between "
            f"**{money(last['low'], currency)}** and **{money(last['high'], currency)}** "
            f"(measured from today's price). Daily volatility: {daily_volatility(closes) * 100:.2f}%."
        )
        st.caption(f"Cross-check{'' if ratio is None else f' (historical ÷ formula width = {ratio:.2f})'}: {message}")

    st.subheader("Chart patterns")
    patterns = detect_patterns(closes)
    if not patterns:
        st.write("No double bottom, double top or breakout in the recent data.")
    for pattern in patterns:
        line = (
            f"**{pattern['name']}** ({pattern['direction']}): {pattern['description']} "
            f"{pattern['level_name']}: {money(pattern['level'], currency)}."
        )
        if pattern["target"] is not None:
            line += f" Textbook target: {money(pattern['target'], currency)}."
        st.markdown(line)

    st.subheader("Key levels and summary")
    level_cols = st.columns(3)
    level_cols[0].metric(f"Support ({SIGNALS['levels_lookback_days']}-day low)", money(sig["support"], currency))
    level_cols[1].metric(f"Resistance ({SIGNALS['levels_lookback_days']}-day high)", money(sig["resistance"], currency))
    level_cols[2].metric(f"{SIGNALS['ma_long']}-day average", money(sig["ma_long"], currency))
    ups = sum(f["vote"] > 0 for f in sig["factors"])
    downs = sum(f["vote"] < 0 for f in sig["factors"])
    st.write(
        f"{sig['label']}: {ups} of 4 factors point up and {downs} point down. "
        f"RSI is {sig['rsi_status']}. A close below {money(sig['support'], currency)} or above "
        f"{money(sig['resistance'], currency)} would leave the recent 20-day range."
    )
    st.caption(DISCLAIMER)

# ── Tab 2: Trade edge (backtest) ────────────────────────────────────────────
with edge_tab:
    st.write(
        "Tests one simple rule on this stock's history: **buy when the fast moving average crosses "
        "above the slow one, sell after a fixed number of days** (or earlier if it crosses back)."
    )
    capital = st.number_input(f"Your trading capital ({currency})", min_value=100.0, value=100000.0, step=1000.0)

    results = run_backtests(closes)
    status, heading, explanation = overall_verdict(results)
    show = {"profitable": st.success, "mixed": st.warning, "not_profitable": st.error, "no_data": st.info}[status]
    show(f"**{heading}**\n\n{explanation}")

    columns = st.columns(len(results))
    for column, result in zip(columns, results):
        tf, stats = result["timeframe"], result["stats"]
        with column.container(border=True):
            st.markdown(f"**{tf['name']}** ({tf['fast']}/{tf['slow']}-day averages, hold {tf['hold_desc']})")
            st.markdown(f"### {result['label']}")
            if stats is None:
                st.caption(
                    f"Only {len(result['trades'])} simulated trades (need {BACKTEST['min_trades']}). "
                    "Add more price history."
                )
            else:
                st.write(
                    f"{stats['trades']} trades · won {stats['win_rate'] * 100:.0f}% · "
                    f"average {stats['expectancy']:+.2f}% per trade"
                )

    st.subheader("Best timeframe")
    best = best_timeframe(results)
    if best is None:
        st.write("No timeframe cleared the profit margin, so the backtest gives no reason to use this rule on this stock.")
    else:
        stats, tf = best["stats"], best["timeframe"]
        position = stats["position_fraction"] * capital
        best_cols = st.columns(3)
        best_cols[0].metric("Timeframe", tf["name"], f"hold {tf['hold_desc']}", delta_color="off")
        best_cols[1].metric("Average profit per trade", f"{stats['expectancy']:+.2f}%")
        best_cols[2].metric(
            "Position size (half Kelly, capped)", money(position, currency),
            f"{stats['position_fraction'] * 100:.1f}% of capital", delta_color="off",
        )

    with st.expander("Under the hood: how this was calculated"):
        rows = []
        for result in results:
            stats = result["stats"]
            row = {"Timeframe": result["timeframe"]["name"], "Trades": len(result["trades"])}
            if stats:
                row.update(
                    {
                        "Win rate": f"{stats['win_rate'] * 100:.1f}%",
                        "Average win": f"+{stats['avg_win']:.2f}%",
                        "Average loss": f"−{stats['avg_loss']:.2f}%",
                        "Average per trade": f"{stats['expectancy']:+.2f}%",
                        "Kelly": f"{stats['kelly'] * 100:.1f}%",
                        "Suggested share": f"{stats['position_fraction'] * 100:.1f}%",
                    }
                )
            rows.append(row)
        st.dataframe(pd.DataFrame(rows), hide_index=True, width="stretch")
        st.markdown(
            f"- **Average per trade (expectancy)**: the mean profit of all simulated trades. "
            f"Above {BACKTEST['profitable_min_expectancy_pct']}% counts as profitable; that margin "
            "covers typical brokerage, taxes and slippage, which this backtest does not subtract.\n"
            "- **Kelly**: f = W − (1 − W) / R, where W is the win rate and R is average win ÷ average loss. "
            f"StockLens suggests half of it, capped at {BACKTEST['max_position_fraction'] * 100:.0f}% of capital.\n"
            "- A trade still open at the end of the data is closed at the last price.\n"
            "- Past prices only. Market conditions change, so re-check with fresh data."
        )
    st.caption(DISCLAIMER)
