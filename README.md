# StockLens (Python)

A stock analysis tool for daily price data you download yourself. Paste a
CSV and get:

- **Stock analyser**: moving averages, RSI, a 4-factor signal score, the
  price's position in its 1-year range, a realistic 10-day price range,
  3 chart patterns, and key support/resistance levels.
- **Trade edge**: a backtest of a moving-average crossover rule on 3
  timeframes, with win rate, average profit per trade, and a half-Kelly
  position size.

> **Educational tool.** It uses past prices only and is not financial
> advice. Past results do not guarantee future returns.

## How it works

```
pasted CSV ──► data_loader.py   find Date + Close, clean numbers, parse dates, sort
                    │
        ┌───────────┴─────────────┐
        ▼                         ▼
  Stock analyser             Trade edge
  indicators.py   signals    backtest.py   crossover backtest, stats, verdict
  price_range.py  10-day range
  patterns.py     3 patterns
        └───────────┬─────────────┘
                    ▼
              dashboard.py (Streamlit + Plotly)
```

All thresholds live in `config.py`.

### Signal score

Each factor votes +1 (up), 0 or −1 (down); the total (−4 to +4) becomes a
label such as "Mildly bullish signals".

| Factor | Points up when | Points down when |
|---|---|---|
| Trend | price above the 20- and 50-day averages (RSI oversold adds, overbought subtracts) | price below them |
| Momentum | 5-day move > +2% and/or 20-day move > +6% | the same, negative |
| Last day | last day's move > +0.7% | < −0.7% |
| Range position | in the bottom 28% of the 1-year range ("value zone") | in the top 28% ("stretched") |

### 10-day price range

1. **Historical windows** (main): every past N-day % change, then the
   10th, 50th and 90th percentiles, applied to today's price.
2. **Volatility formula** (cross-check): ±1.2816 × daily volatility × √N,
   which covers 80% of outcomes if moves are normally distributed.

If the historical range is clearly wider, the stock has more extreme moves
than a normal distribution expects.

### Backtest

Buy when the fast moving average crosses above the slow one; sell after a
fixed number of days, or earlier if it crosses back. Timeframes: 5/20 days
(hold 5), 20/50 (hold 20), 50/200 (hold 60). Brokerage, taxes and
slippage are not subtracted, so "historically profitable" requires an
average of more than 0.5% per trade.

## Files

| File | Purpose |
|---|---|
| `dashboard.py` | Streamlit page: inputs, both tabs, charts |
| `config.py` | Every threshold and setting |
| `data_loader.py` | CSV parsing and the synthetic demo data |
| `indicators.py` | Moving averages, RSI, momentum, signal score |
| `price_range.py` | Historical-window range and volatility formula |
| `patterns.py` | Double bottom, double top, breakout |
| `backtest.py` | Crossover backtest, statistics, Kelly sizing, verdicts |
| `tests/` | `unittest` suite, including a headless run of the dashboard |

## Setup and running (Windows PowerShell)

```powershell
python -m venv .venv
.venv\Scripts\python.exe -m pip install -r requirements.txt
.venv\Scripts\python.exe -m streamlit run dashboard.py
```

The dashboard opens at http://localhost:8501. Click **Load synthetic demo data**
to try it, or paste a CSV from Yahoo Finance (Historical Data → Download).

Run the tests:

```powershell
.venv\Scripts\python.exe -m unittest discover tests
```

## Getting data

Yahoo Finance: search the ticker (e.g. `TATASTEEL.NS`) → Historical Data →
Download. Open the file in Notepad, copy everything, and paste it. Accepted
date formats include `2025-01-31`, `31-Jan-2025`, `31/01/2025` and
`Jan 31, 2025`.

The demo data is a synthetic random walk, not a real stock.

## Future work

- Market-regime modelling (e.g. a Markov chain of calm/volatile, up/down
  states) and Monte Carlo simulation on top of it
- More chart patterns (flags, triangles, head and shoulders)
- Transaction costs in the backtest
- Saving each analysis to a database to track a stock over time
- ML-based anomaly detection on price and volume

## License

MIT License. See [LICENSE](LICENSE).
