# StockPilot Quant

A research-first quantitative trading workbench with a SnowballzV2-inspired dark navy / blue interface.

## Current features
- Responsive dashboard, market overview, scanner and local watchlist
- Strategy research cards for momentum and mean reversion
- Browser-side illustrative-data backtest with transaction-cost assumptions
- FastAPI health endpoint and a backend backtest endpoint
- Safe-by-default: no broker connection, no live order execution

## Run the dashboard
Open `index.html` directly, or serve the project root:

```bash
python -m http.server 8080
```

Then visit http://localhost:8080.

## Run the API
From the repository root:

```bash
python -m venv .venv
source .venv/bin/activate  # Windows: .venv\Scripts\activate
pip install -r requirements.txt
uvicorn backend.main:app --reload
```

API docs: http://127.0.0.1:8000/docs  
Health: http://127.0.0.1:8000/api/health

## Important data note
The included dashboard uses **illustrative sample values**, not live quotes. A market-data provider and its credentials must be configured before treating any output as market research. Do not put provider secrets in browser JavaScript; keep them in backend environment variables.

## Research standards before any real-money use
- Include commissions, spread, slippage, borrow costs and realistic fills.
- Avoid look-ahead and survivorship bias.
- Use point-in-time data and walk-forward / out-of-sample validation.
- Compare against a suitable benchmark and report drawdowns, turnover and exposure.
- Paper trade and independently review risk controls before considering deployment.

StockPilot is research software, not investment advice. Backtests are hypothetical and do not predict future performance.
