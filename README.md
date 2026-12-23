# StockPilot Quant

StockPilot is a research-first quant dashboard with a SnowballzV2-inspired dark navy / blue UI. It combines an automatically refreshed market snapshot, historical strategy testing, an experimental machine-learning lab, a browser-local paper portfolio and price alerts.

## Included

- **Market scanner:** 30-symbol US ETF/stock universe with price, daily move, RSI, 20-session momentum, annualized volatility and a transparent heuristic score.
- **Market overview:** SPY, QQQ and DIA dashboard cards plus normalized SPY/QQQ history chart.
- **Automated market data:** GitHub Actions refreshes `data/market.json` hourly on weekdays using Yahoo Finance data through `yfinance`. It is a delayed/periodic snapshot, not an exchange-grade real-time feed. Provider availability and rate limits can affect refreshes.
- **Watchlist:** browser-local saved symbols.
- **Backtesting:** momentum and mean-reversion examples run on downloaded daily close history, with a buy-and-hold comparison, transaction-cost assumption, drawdown and Sharpe estimate.
- **Paper portfolio:** $100,000 virtual starting cash, simulated buy/sell orders and mark-to-snapshot positions stored in the browser.
- **Price alerts:** browser-local thresholds checked when the dashboard refreshes; they do not send push, email or SMS.
- **AI Lab:** GitHub Actions trains a multi-symbol gradient-boosted five-session direction classifier after each new market snapshot and publishes out-of-sample metrics plus per-symbol estimates. An optional FastAPI endpoint also supports manual single-symbol experiments.
- **Backend:** FastAPI market quotes/history/scanner, historical backtests, model training/prediction and server-side paper-account endpoints.
- **CI checks:** Python compilation/import and JavaScript syntax validation.

## Open the dashboard

GitHub Pages URL: https://googleclassroom1234.github.io/StockPilot/

In GitHub, open **Settings → Pages** and select **GitHub Actions** as the build/deployment source if it is not already selected. The workflow in `.github/workflows/pages.yml` publishes the static dashboard.

The first automated data refresh may take several minutes. The dashboard will show a waiting state until `data/market.json` has been generated successfully.

## Optional API deployment

The static dashboard and the API are separate. Market snapshots, the automatically trained ML report, browser-local paper portfolio, watchlist, alerts and historical backtester work from GitHub Pages without an API server. The FastAPI service adds manual model experiments and server-side paper-account endpoints.

1. Open the repository's `render.yaml` Blueprint configuration.
2. Use Render's Blueprint deployment flow: https://render.com/deploy?repo=https://github.com/googleclassroom1234/StockPilot
3. After Render creates the service, copy its HTTPS service URL.
4. Paste that URL into **Settings → API base URL**, then select **Check backend**.

The included Render configuration uses a free instance. Its local SQLite database and trained model file are ephemeral on free hosting and can reset when the instance sleeps, restarts or is redeployed. Use a persistent database/storage service before relying on server-side portfolio records or saved models.

## Local setup

```bash
python -m venv .venv
source .venv/bin/activate  # Windows: .venv\\Scripts\\activate
pip install -r requirements.txt
python -m http.server 8080
```

Open http://localhost:8080. The static dashboard needs the generated `data/market.json` file; run `python scripts/build_market_data.py` to create it.

Start the API in a second terminal:

```bash
uvicorn backend.main:app --reload
```

API docs: http://127.0.0.1:8000/docs  
Health: http://127.0.0.1:8000/api/health

## Research and risk notes

- Yahoo Finance through yfinance is a convenient public data source, not a guaranteed or exchange-certified feed. This is not tick-by-tick streaming.
- The scanner score is a transparent technical heuristic, **not** a probability of profit. The AI Lab probabilities are statistical estimates for a five-session positive-return label, not a probability that a trade will make money. The training set uses a fixed current symbol universe and can contain survivorship/selection bias.
- The ML classifier's label is whether the next five-session return is positive. Displayed model scores are not calibrated probabilities. A chronological holdout is included, but one holdout is not enough to establish a robust edge. Current holdout results are close to random, so no predictive edge is demonstrated. Use walk-forward validation, multiple market regimes, and realistic costs.
- Backtests are hypothetical and do not fully model spread, market impact, taxes, borrow availability, corporate-action timing or order execution.
- Paper orders never reach a broker. No live-trading integration or live order execution is included.
- No strategy or model can guarantee profits. StockPilot is research software, not investment advice.
