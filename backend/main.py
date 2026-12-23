from datetime import datetime, timezone
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field
from typing import Literal

app = FastAPI(title="StockPilot Quant API", version="0.1.0",
              description="Research and backtesting API. No broker execution.")
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"])

class BacktestRequest(BaseModel):
    prices: list[float] = Field(min_length=30, max_length=5000)
    strategy: Literal["momentum", "mean_reversion"] = "momentum"
    starting_capital: float = Field(default=10000, gt=0)
    transaction_cost_bps: float = Field(default=5, ge=0, le=500)

@app.get("/api/health")
def health():
    return {"status": "ok", "mode": "research_only", "timestamp": datetime.now(timezone.utc).isoformat()}

@app.post("/api/backtest")
def backtest(req: BacktestRequest):
    prices = req.prices
    cost = req.transaction_cost_bps / 10000
    equity = req.starting_capital
    peak = equity
    max_drawdown = 0.0
    curve = [equity]
    daily_returns = []
    previous_position = 0
    for i in range(21, len(prices)):
        window = prices[i-20:i]
        average = sum(window) / len(window)
        prior_price = prices[i-1]
        if req.strategy == "momentum":
            position = 1 if prior_price > average else 0
        else:
            position = 1 if prior_price < average * 0.985 else 0
        market_return = prices[i] / prior_price - 1
        turnover_cost = cost if position != previous_position else 0
        strategy_return = position * market_return - turnover_cost
        equity *= 1 + strategy_return
        peak = max(peak, equity)
        max_drawdown = min(max_drawdown, equity / peak - 1)
        daily_returns.append(strategy_return)
        curve.append(equity)
        previous_position = position
    mean = sum(daily_returns) / len(daily_returns)
    variance = sum((r - mean) ** 2 for r in daily_returns) / len(daily_returns)
    volatility = variance ** 0.5
    sharpe = (mean / volatility * (252 ** 0.5)) if volatility else 0
    return {
        "mode": "historical_simulation",
        "strategy_return_pct": round((equity / req.starting_capital - 1) * 100, 3),
        "max_drawdown_pct": round(max_drawdown * 100, 3),
        "annualized_sharpe": round(sharpe, 3),
        "observations": len(daily_returns),
        "equity_curve": [round(v, 2) for v in curve],
        "disclaimer": "Backtest results are hypothetical and do not predict future performance."
    }

@app.get("/")
def root():
    return {"name": "StockPilot Quant", "docs": "/docs", "health": "/api/health"}
