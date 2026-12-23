import json
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import pandas as pd
import yfinance as yf

SYMBOLS = ["SPY","QQQ","DIA","IWM","AAPL","MSFT","NVDA","AMZN","GOOGL","META","TSLA","AVGO","AMD","NFLX","COST","JPM","LLY","WMT","ORCL","CRM","QCOM","MU","PLTR","XLF","XLK","SMH","UBER","COIN","SHOP","DIS"]

def main():
    result = {"source":"Yahoo Finance via yfinance","generated_at":datetime.now(timezone.utc).isoformat(),"quotes":[],"history":{},"errors":[]}
    for symbol in SYMBOLS:
        try:
            frame = yf.Ticker(symbol).history(period="2y", interval="1d", auto_adjust=True)
            if frame.empty or len(frame) < 30:
                raise ValueError("Insufficient price history")
            close = frame["Close"].astype(float)
            delta = close.diff()
            gain = delta.clip(lower=0).rolling(14).mean()
            loss = (-delta.clip(upper=0)).rolling(14).mean()
            rs = gain / loss.replace(0, np.nan)
            rsi = (100 - 100/(1+rs)).fillna(50)
            mom = close.pct_change(20)*100
            vol = close.pct_change().rolling(20).std()*np.sqrt(252)*100
            price = float(close.iloc[-1])
            change = (price/float(close.iloc[-2])-1)*100
            score = int(np.clip(50 + float(mom.iloc[-1])*2 + (float(rsi.iloc[-1])-50)*.35,0,100))
            signal = "Bullish" if score >= 68 and float(rsi.iloc[-1]) < 75 else ("Watch" if score < 43 or float(rsi.iloc[-1]) >= 75 else "Neutral")
            result["quotes"].append({"ticker":symbol,"price":round(price,2),"change_pct":round(change,2),
                "rsi":round(float(rsi.iloc[-1]),1),"momentum_20d_pct":round(float(mom.iloc[-1]),2),
                "volatility_annual_pct":round(float(vol.iloc[-1]),2),"signal":signal,"score":score,
                "as_of":frame.index[-1].date().isoformat()})
            result["history"][symbol] = [{"date":idx.date().isoformat(),"close":round(float(value),4)}
                for idx,value in close.dropna().items()]
            print(f"{symbol}: {price:.2f} {signal} ({score})")
        except Exception as exc:
            result["errors"].append({"ticker":symbol,"error":str(exc)})
            print(f"{symbol}: skipped ({exc})")
    result["quotes"].sort(key=lambda row:row["score"],reverse=True)
    Path("data").mkdir(exist_ok=True)
    Path("data/market.json").write_text(json.dumps(result,separators=(",",":")),encoding="utf-8")
    print(f"Wrote {len(result['quotes'])} symbols to data/market.json")

if __name__ == "__main__":
    main()

# Trigger the first automated market snapshot build.
