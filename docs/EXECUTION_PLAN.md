# StockPilot — Execution Plan

## Product direction

StockPilot starts as a research and paper-trading SaaS for US equities. The future prop-trading program is a separate, later business line and must not be launched until the operating model, legal structure, registrations/exemptions, customer disclosures, payout funding, and vendor contracts have been reviewed by qualified counsel.

## Current repository baseline

The current app is a GitHub Pages dashboard with a FastAPI companion API, scheduled Yahoo Finance snapshots, an experimental five-session classifier, historical backtests, and paper-trading UI. It is research-only: no broker order routing or live trading.

Known baseline limitations to address before charging customers:
- The browser UI still contains hard-coded sample symbols and synthetic chart/backtest series in app.js; these must be replaced with the published market snapshot/history.
- The current ML report is an experimental estimate, not a validated trading edge. README notes prior holdout ROC AUC near random.
- Yahoo Finance/yfinance is a convenient research source, not an exchange-grade real-time feed. Data licensing, latency, rate limits, and redistribution rights must be resolved before commercial use.
- Browser-local watchlists/alerts/paper state are not multi-user SaaS persistence.
- The Render free-service SQLite/model files are ephemeral; persistent storage is required before relying on server-side user data.
- The current scanner score is a heuristic, not a probability of profit.

## Build sequence

### Milestone 1 — Make the research dashboard truthful and data-driven
- Load data/market.json and data/model.json at runtime.
- Remove hard-coded quote cards and synthetic market charts.
- Build scanner rows from actual snapshot records and show each record's source/as-of timestamp.
- Backtest on actual historical bars with explicit assumptions and transaction costs.
- Display clear empty/error/stale-data states; never substitute fabricated prices.
- Add automated tests for parsing, calculations, and missing/stale data.

### Milestone 2 — Validate the research engine
- Use chronological walk-forward validation and multiple market regimes.
- Prevent look-ahead leakage and survivorship bias; document the universe construction.
- Include spread, slippage, commissions, borrow constraints where relevant, and realistic execution assumptions.
- Compare against simple benchmarks and report sample size, confidence intervals, drawdown, turnover, and out-of-sample results.
- Keep the product paper-only until independent validation is convincing. Do not market signals as guaranteed or high-probability winners.

### Milestone 3 — Turn the app into a secure SaaS
- Move accounts, watchlists, alerts, portfolios, and billing entitlements to a persistent database.
- Add secure authentication, authorization, row-level access controls, audit logs, rate limits, secrets management, backups, and privacy controls.
- Add subscription billing only after pricing, terms, support, refund/cancellation handling, and age eligibility are reviewed.
- Resolve market-data vendor licensing and redistribution rights before selling data-derived features.
- Add monitoring, error reporting, uptime checks, and deployment tests.

### Milestone 4 — Commercial launch
- Start with research, education, analytics, and paper-trading tools.
- Publish methodology, data freshness, limitations, risk disclosures, and transparent model-performance reports.
- Avoid personalized investment advice, auto-trading, custody, or brokerage activity unless counsel confirms the applicable regulatory path and required registrations/partners.

### Milestone 5 — Separate prop-trading feasibility project
- Research simulated evaluation vs. live proprietary trading models separately.
- Obtain specialist securities/commodities regulatory counsel before collecting evaluation fees or offering payouts.
- Model payout reserves, fraud controls, identity/age verification, disputes, prohibited strategies, market-data/platform contracts, and operational risk.
- Do not represent simulated account balances as customer cash or promise earnings.

## Definition of done for the first public beta
- No fabricated live-looking quotes or synthetic historical performance.
- Data source, timestamp, delays, and missing symbols are visible.
- Backtests are reproducible and clearly labeled hypothetical.
- Model results are out-of-sample, benchmarked, and accompanied by limitations.
- No live order execution.
- Security, privacy, data licensing, and customer terms have been reviewed before paid access.