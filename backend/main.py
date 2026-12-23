import os
import sqlite3
import json
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor, as_completed
from contextlib import contextmanager
from datetime import datetime, timezone, date
from pathlib import Path
from typing import Literal

import joblib
import numpy as np
import pandas as pd
import yfinance as yf
from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field
from sklearn.ensemble import HistGradientBoostingClassifier
from sklearn.metrics import accuracy_score, precision_score, roc_auc_score
from sklearn.model_selection import TimeSeriesSplit

APP_DIR = Path(__file__).resolve().parent
MODEL_PATH = Path(os.getenv("MODEL_PATH", str(APP_DIR / "stockpilot_model.joblib")))
DB_PATH = Path(os.getenv("DATABASE_PATH", str(APP_DIR / "stockpilot.db")))
DEFAULT_UNIVERSE = ["AAPL","MSFT","NVDA","AMZN","GOOGL","META","TSLA","AVGO","AMD","NFLX","COST","JPM","LLY","WMT","ORCL","CRM","QCOM","MU","PLTR","SPY","QQQ","IWM","DIA","XLF","XLK"]
FINNHUB_API_KEY = os.getenv("FINNHUB_API_KEY", "").strip()

app = FastAPI(title="StockPilot Quant API", version="1.0.0", description="Market research, ML experiments and paper trading. No live broker execution.")
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"])

class BacktestRequest(BaseModel):
    ticker: str = Field(default="SPY", pattern=r"^[A-Za-z.\-]{1,12}$")
    strategy: Literal["momentum", "mean_reversion"] = "momentum"
    period: Literal["3mo","6mo","1y","2y","5y"] = "2y"
    starting_capital: float = Field(default=10000, gt=0, le=100000000)
    transaction_cost_bps: float = Field(default=5, ge=0, le=500)

class TrainRequest(BaseModel):
    ticker: str = Field(default="SPY", pattern=r"^[A-Za-z.\-]{1,12}$")
    period: Literal["2y","5y","10y"] = "5y"

class PaperOrder(BaseModel):
    ticker: str = Field(pattern=r"^[A-Za-z.\-]{1,12}$")
    side: Literal["buy","sell"]
    quantity: float = Field(gt=0, le=1000000)

@contextmanager
def db():
    conn = sqlite3.connect(DB_PATH, timeout=15)
    conn.row_factory = sqlite3.Row
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()

def init_db():
    with db() as c:
        c.execute("""CREATE TABLE IF NOT EXISTS paper_account (
            id INTEGER PRIMARY KEY CHECK(id=1), cash REAL NOT NULL, created_at TEXT NOT NULL)""")
        c.execute("""CREATE TABLE IF NOT EXISTS paper_positions (
            ticker TEXT PRIMARY KEY, quantity REAL NOT NULL, avg_cost REAL NOT NULL)""")
        c.execute("""CREATE TABLE IF NOT EXISTS paper_orders (
            id INTEGER PRIMARY KEY AUTOINCREMENT, ticker TEXT NOT NULL, side TEXT NOT NULL,
            quantity REAL NOT NULL, price REAL NOT NULL, total REAL NOT NULL, created_at TEXT NOT NULL)""")
        c.execute("INSERT OR IGNORE INTO paper_account(id,cash,created_at) VALUES(1,100000,?)",
                  (datetime.now(timezone.utc).isoformat(),))

init_db()

def history(ticker: str, period: str = "1y") -> pd.DataFrame:
    ticker = ticker.upper().strip()
    try:
        frame = yf.download(ticker, period=period, interval="1d", auto_adjust=True, progress=False, threads=False)
        if frame is None or frame.empty:
            raise ValueError("No price history returned. Check the symbol or try again later.")
        if isinstance(frame.columns, pd.MultiIndex):
            frame.columns = frame.columns.get_level_values(0)
        frame = frame.rename(columns=str.title)
        required = ["Close"]
        if not all(col in frame.columns for col in required):
            raise ValueError("The data provider returned an unexpected price format.")
        if "Volume" not in frame:
            frame["Volume"] = 0
        frame = frame[["Open","High","Low","Close","Volume"]].dropna(subset=["Close"])
        return frame
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"Market data unavailable for {ticker}: {exc}") from exc

def indicators(frame: pd.DataFrame) -> pd.DataFrame:
    x = frame.copy()
    close = x["Close"].astype(float)
    delta = close.diff()
    gain = delta.clip(lower=0).rolling(14).mean()
    loss = (-delta.clip(upper=0)).rolling(14).mean()
    rs = gain / loss.replace(0, np.nan)
    x["rsi"] = (100 - (100 / (1 + rs))).fillna(50)
    x["mom_5"] = close.pct_change(5) * 100
    x["mom_20"] = close.pct_change(20) * 100
    x["sma_20"] = close.rolling(20).mean()
    x["sma_50"] = close.rolling(50).mean()
    x["trend_gap"] = (close / x["sma_20"] - 1) * 100
    x["volatility"] = close.pct_change().rolling(20).std() * np.sqrt(252) * 100
    x["volume_change"] = x["Volume"].pct_change().replace([np.inf,-np.inf], np.nan).fillna(0)
    return x

def quote_payload(ticker: str, frame: pd.DataFrame):
    x = indicators(frame).dropna(subset=["mom_20","sma_20"])
    if x.empty:
        raise HTTPException(status_code=422, detail=f"Not enough history for {ticker}")
    last = x.iloc[-1]
    prev = x.iloc[-2] if len(x) > 1 else last
    price = float(last["Close"])
    change = (price / float(prev["Close"]) - 1) * 100 if float(prev["Close"]) else 0
    rsi = float(last["rsi"])
    mom = float(last["mom_20"])
    score = int(np.clip(50 + mom * 2 + (rsi - 50) * .35, 0, 100))
    signal = "Bullish" if score >= 68 and rsi < 75 else ("Watch" if score < 43 or rsi >= 75 else "Neutral")
    return {"ticker":ticker.upper(),"price":round(price,2),"change_pct":round(change,2),
            "rsi":round(rsi,1),"momentum_20d_pct":round(mom,2),"volatility_annual_pct":round(float(last["volatility"]),2),
            "signal":signal,"score":score,"as_of":frame.index[-1].date().isoformat(),"source":"Yahoo Finance via yfinance"}

@app.get("/")
def root():
    return {"name":"StockPilot Quant API","version":"1.0.0","docs":"/docs","health":"/api/health","mode":"research_and_paper"}

@app.get("/api/health")
def health():
    return {"status":"ok","mode":"research_and_paper","market_data":"yfinance","live_quotes_configured":bool(FINNHUB_API_KEY),"model_exists":MODEL_PATH.exists(),
            "timestamp":datetime.now(timezone.utc).isoformat()}

@app.get("/api/market/live")
def live_market_quotes(symbols: str = Query(..., min_length=1)):
    """Fetch a bounded batch of real-time US quotes through Finnhub.
    The free Finnhub tier is intended for personal use; commercial display needs an appropriate license.
    """
    if not FINNHUB_API_KEY:
        raise HTTPException(503, "Live quotes are not configured. Add FINNHUB_API_KEY to the backend environment.")
    tickers = list(dict.fromkeys(s.strip().upper() for s in symbols.split(",") if s.strip()))
    if not tickers or len(tickers) > 30:
        raise HTTPException(400, "Request between 1 and 30 symbols per batch.")
    for ticker in tickers:
        if not ticker.replace(".", "").replace("-", "").isalnum() or len(ticker) > 12:
            raise HTTPException(400, f"Invalid ticker: {ticker}")

    def fetch_one(ticker):
        query = urllib.parse.urlencode({"symbol": ticker})
        request = urllib.request.Request(
            f"https://finnhub.io/api/v1/quote?{query}",
            headers={"X-Finnhub-Token": FINNHUB_API_KEY, "Accept": "application/json"}
        )
        try:
            with urllib.request.urlopen(request, timeout=12) as response:
                payload = json.loads(response.read().decode("utf-8"))
            price = float(payload.get("c") or 0)
            previous = float(payload.get("pc") or 0)
            if price <= 0 or previous <= 0:
                return ticker, None, "No current quote"
            return ticker, {
                "ticker": ticker, "price": round(price, 4),
                "change_pct": round(float(payload.get("dp") or 0), 3),
                "change": round(float(payload.get("d") or 0), 4),
                "previous_close": round(previous, 4),
                "high": payload.get("h"), "low": payload.get("l"),
                "open": payload.get("o"),
                "as_of": datetime.now(timezone.utc).isoformat(),
                "source": "Finnhub real-time US quote", "is_live": True
            }, None
        except Exception as exc:
            return ticker, None, str(exc)

    results, errors = [], []
    with ThreadPoolExecutor(max_workers=8) as pool:
        futures = [pool.submit(fetch_one, ticker) for ticker in tickers]
        for future in as_completed(futures):
            ticker, quote, error = future.result()
            if quote:
                results.append(quote)
            elif error:
                errors.append({"ticker": ticker, "error": error})
    results.sort(key=lambda item: tickers.index(item["ticker"]))
    return {"quotes": results, "errors": errors, "count": len(results),
            "as_of": datetime.now(timezone.utc).isoformat(),
            "source": "Finnhub real-time US quotes"}

@app.get("/api/market/quote")
def market_quote(symbol: str = Query(..., min_length=1, max_length=12)):
    frame = history(symbol, "3mo")
    return quote_payload(symbol.upper(), frame)

@app.get("/api/market/history")
def market_history(symbol: str = "SPY", period: str = "1y"):
    if period not in {"3mo","6mo","1y","2y","5y","10y"}:
        raise HTTPException(400, "Unsupported history period")
    frame = history(symbol, period)
    return {"ticker":symbol.upper(),"period":period,"source":"Yahoo Finance via yfinance",
            "data":[{"date":idx.date().isoformat(),"close":round(float(row.Close),4),"volume":int(row.Volume or 0)}
                    for idx,row in frame.iterrows()]}

@app.get("/api/scan")
def scan(symbols: str = ",".join(DEFAULT_UNIVERSE)):
    tickers = list(dict.fromkeys(s.strip().upper() for s in symbols.split(",") if s.strip()))[:60]
    results, errors = [], []
    for ticker in tickers:
        if not ticker.replace(".","").replace("-","").isalnum() or len(ticker)>12:
            continue
        try:
            results.append(quote_payload(ticker, history(ticker, "6mo")))
        except Exception as exc:
            errors.append({"ticker":ticker,"error":str(exc.detail if isinstance(exc,HTTPException) else exc)})
    results.sort(key=lambda item:item["score"], reverse=True)
    return {"results":results,"errors":errors,"count":len(results),"source":"Yahoo Finance via yfinance",
            "as_of":datetime.now(timezone.utc).isoformat()}

@app.post("/api/backtest")
def backtest(req: BacktestRequest):
    frame = history(req.ticker, req.period)
    close = frame["Close"].astype(float)
    sma = close.rolling(20).mean()
    if req.strategy == "momentum":
        position = (close.shift(1) > sma.shift(1)).astype(float)
    else:
        position = (close.shift(1) < sma.shift(1) * .985).astype(float)
    daily = close.pct_change().fillna(0)
    turnover = position.diff().abs().fillna(position.abs())
    strategy_returns = position * daily - turnover * (req.transaction_cost_bps / 10000)
    equity = req.starting_capital * (1 + strategy_returns).cumprod()
    benchmark = req.starting_capital * (1 + daily).cumprod()
    peak = equity.cummax()
    drawdown = equity / peak - 1
    returns = strategy_returns.dropna()
    vol = float(returns.std())
    sharpe = float(returns.mean() / vol * np.sqrt(252)) if vol > 0 else 0
    return {"ticker":req.ticker.upper(),"strategy":req.strategy,"period":req.period,"mode":"historical_simulation",
            "strategy_return_pct":round((float(equity.iloc[-1])/req.starting_capital-1)*100,2),
            "benchmark_return_pct":round((float(benchmark.iloc[-1])/req.starting_capital-1)*100,2),
            "max_drawdown_pct":round(float(drawdown.min())*100,2),"annualized_sharpe":round(sharpe,2),
            "observations":int(len(returns)),"equity_curve":[{"date":i.date().isoformat(),"strategy":round(float(v),2),"benchmark":round(float(benchmark.loc[i]),2)} for i,v in equity.items()],
            "disclaimer":"Hypothetical backtest; does not predict future performance. Results exclude taxes, borrow costs and market impact."}

FEATURES = ["rsi","mom_5","mom_20","trend_gap","volatility","volume_change"]

@app.post("/api/model/train")
def train_model(req: TrainRequest):
    frame = indicators(history(req.ticker, req.period))
    frame["target"] = (frame["Close"].shift(-5) / frame["Close"] - 1 > 0).astype(int)
    data = frame[FEATURES + ["target"]].replace([np.inf,-np.inf],np.nan).dropna()
    if len(data) < 180:
        raise HTTPException(422, "At least 180 usable observations are required to train.")
    split = int(len(data)*.8)
    x_train, x_test = data[FEATURES].iloc[:split], data[FEATURES].iloc[split:]
    y_train, y_test = data["target"].iloc[:split], data["target"].iloc[split:]
    model = HistGradientBoostingClassifier(max_iter=120, learning_rate=.06, max_leaf_nodes=7,
                                           l2_regularization=2, random_state=42)
    model.fit(x_train,y_train)
    probability_matrix = model.predict_proba(x_test)
    probabilities = probability_matrix[:,1] if probability_matrix.shape[1] > 1 else np.full(len(x_test), float(model.classes_[0]))
    predictions = (probabilities >= .5).astype(int)
    metrics = {"accuracy":round(float(accuracy_score(y_test,predictions)),3),
               "precision":round(float(precision_score(y_test,predictions,zero_division=0)),3)}
    if len(np.unique(y_test)) > 1:
        metrics["roc_auc"] = round(float(roc_auc_score(y_test,probabilities)),3)
    joblib.dump({"model":model,"ticker":req.ticker.upper(),"features":FEATURES,"trained_at":datetime.now(timezone.utc).isoformat()},MODEL_PATH)
    return {"status":"trained","ticker":req.ticker.upper(),"training_rows":len(x_train),"test_rows":len(x_test),
            "metrics":metrics,"validation":"Chronological 80/20 holdout","target":"Whether next 5-session return is positive",
            "warning":"A single ticker's historical model is an experiment, not a validated trading edge."}

@app.get("/api/model/predict")
def predict_model(symbol: str = "SPY"):
    if not MODEL_PATH.exists():
        raise HTTPException(404,"No model trained yet. Train one in AI Lab.")
    bundle = joblib.load(MODEL_PATH)
    frame = indicators(history(symbol, "6mo")).dropna(subset=FEATURES)
    if frame.empty:
        raise HTTPException(422,"Not enough recent data for prediction.")
    row = frame[FEATURES].iloc[[-1]]
    probability = float(bundle["model"].predict_proba(row)[0,1])
    return {"ticker":symbol.upper(),"probability_positive_5d":round(probability,4),
            "model_ticker":bundle["ticker"],"trained_at":bundle["trained_at"],
            "interpretation":"Model estimate only; not a recommendation."}

@app.get("/api/paper/account")
def paper_account():
    with db() as c:
        account = c.execute("SELECT cash FROM paper_account WHERE id=1").fetchone()
        positions = c.execute("SELECT ticker,quantity,avg_cost FROM paper_positions WHERE quantity>0 ORDER BY ticker").fetchall()
        orders = c.execute("SELECT id,ticker,side,quantity,price,total,created_at FROM paper_orders ORDER BY id DESC LIMIT 20").fetchall()
    holdings, market_value = [], 0.0
    for p in positions:
        try:
            price = quote_payload(p["ticker"],history(p["ticker"],"3mo"))["price"]
        except Exception:
            price = float(p["avg_cost"])
        value = price * p["quantity"]; market_value += value
        holdings.append({"ticker":p["ticker"],"quantity":p["quantity"],"avg_cost":round(p["avg_cost"],2),
                         "price":round(price,2),"market_value":round(value,2),"unrealized_pl":round((price-p["avg_cost"])*p["quantity"],2)})
    cash=float(account["cash"])
    return {"cash":round(cash,2),"market_value":round(market_value,2),"equity":round(cash+market_value,2),
            "positions":holdings,"recent_orders":[dict(o) for o in orders],"mode":"paper_only"}

@app.post("/api/paper/order")
def paper_order(order: PaperOrder):
    ticker=order.ticker.upper()
    price=quote_payload(ticker,history(ticker,"3mo"))["price"]
    with db() as c:
        c.execute("BEGIN IMMEDIATE")
        account=c.execute("SELECT cash FROM paper_account WHERE id=1").fetchone()
        row=c.execute("SELECT quantity,avg_cost FROM paper_positions WHERE ticker=?",(ticker,)).fetchone()
        held=float(row["quantity"]) if row else 0.0
        cash=float(account["cash"]); qty=float(order.quantity); total=price*qty
        if order.side=="buy":
            if total>cash: raise HTTPException(400,"Not enough paper cash for this order.")
            new_qty=held+qty; avg=(held*float(row["avg_cost"])+total)/new_qty if row else price
            c.execute("UPDATE paper_account SET cash=cash-? WHERE id=1",(total,))
            c.execute("INSERT INTO paper_positions(ticker,quantity,avg_cost) VALUES(?,?,?) ON CONFLICT(ticker) DO UPDATE SET quantity=excluded.quantity,avg_cost=excluded.avg_cost",(ticker,new_qty,avg))
        else:
            if qty>held: raise HTTPException(400,"Not enough shares in the paper portfolio.")
            c.execute("UPDATE paper_account SET cash=cash+? WHERE id=1",(total,))
            remaining=held-qty
            if remaining < 1e-8: c.execute("DELETE FROM paper_positions WHERE ticker=?",(ticker,))
            else: c.execute("UPDATE paper_positions SET quantity=? WHERE ticker=?",(remaining,ticker))
        c.execute("INSERT INTO paper_orders(ticker,side,quantity,price,total,created_at) VALUES(?,?,?,?,?,?)",
                  (ticker,order.side,qty,price,total,datetime.now(timezone.utc).isoformat()))
    return {"status":"filled","mode":"paper_only","ticker":ticker,"side":order.side,"quantity":qty,"price":price,"total":round(total,2)}
