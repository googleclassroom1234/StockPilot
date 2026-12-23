import json
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import pandas as pd
import yfinance as yf

SYMBOLS = ["SPY","QQQ","DIA","IWM","XLF","XLK","SMH","XLE","XLV","ARKK","AAPL","MSFT","NVDA","AMZN","GOOGL","GOOG","META","TSLA","AVGO","AMD","NFLX","COST","JPM","LLY","WMT","ORCL","CRM","QCOM","MU","PLTR","UBER","COIN","SHOP","DIS","TSM","ADBE","NOW","INTU","CSCO","IBM","AMAT","LRCX","KLAC","TXN","ADI","PANW","CRWD","SNPS","CDNS","MRVL","ARM","ANET","DELL","SMCI","HPQ","HPE","V","MA","AXP","BAC","WFC","GS","MS","C","BLK","SCHW","USB","PGR","CB","BRK-B","XOM","CVX","COP","SLB","OXY","CAT","DE","GE","HON","UNP","UPS","FDX","BA","RTX","LMT","NOC","ETN","PH","MMM","HD","LOW","TGT","TJX","NKE","MCD","SBUX","KO","PEP","MDLZ","CL","PG","PM","MO","EL","CAVA","CMG","ABNB","BKNG","MAR","HLT","RCL","DAL","UAL","LUV","F","GM","RIVN","LCID","PFE","MRK","ABBV","JNJ","UNH","ISRG","VRTX","REGN","AMGN","GILD","BMY","CVS","CI","HUM","MRNA","BSX","SYK","ZTS","TMO","DHR","PLD","AMT","EQIX","O","SPG","CCI","NEE","DUK","SO","CEG","FSLR","ENPH","SEDG","PYPL","SQ","HOOD","SOFI","AFRM","SHOP","SNAP","PINS","RDDT","ROKU","TTD","APP","EA","TTWO","RBLX","U","GME","CHWY","ETSY","WBD","PARA","CMCSA","T","VZ","TMUS","FANG","MPC","PSX","VLO","KMI","WMB","EOG","HES","NEM","FCX","NUE","STLD","AA","LIN","APD","SHW","ECL","DOW","LYB","FDX","AEP","EXC","VST","CEG","AES","ON","NXPI","MCHP","GFS","WDC","STX","DECK","LULU","ROST","DG","DLTR","KR","KHC","GIS","K","HSY","YUM","DPZ","ORLY","AZO","GWW","FAST","PAYX","ADP","CTAS","ROP","IT","ACN","WDAY","TEAM","DDOG","ZS","NET","FTNT","OKTA","MDB","SNOW","PATH","BIDU","PDD","BABA","JD","NIO","XPEV","LI","SE","MELI","GRAB","SPOT","SONY","TM","HMC","RACE","LVS","WYNN","CZR","MGM","CCL","NCLH","AAL","CHTR","FIS","FISV","GPN","ICE","CME","MCO","SPGI","MSCI","NDAQ","CBOE","AON","MMC","AJG","TRV","ALL","MET","PRU","AIG","AFL","ETR","ED","D","PCG","WEC","XEL","AWK","WM","RSG","CSX","NSC","CNI","CP","EMR","ROK","CMI","PCAR","URI","JCI","CARR","OTIS","IR","TT","GD","LHX","HII","TDG","LDOS","PLTR","RBLX","ASTS","RKLB","IONQ","QBTS","SOUN","AI","BBAI","MSTR","IBIT","GLD","SLV","USO","TLT","HYG","LQD"]

def main():
    result = {"source":"Yahoo Finance via yfinance","generated_at":datetime.now(timezone.utc).isoformat(),"quotes":[],"history":{},"errors":[]}
    for symbol in SYMBOLS:
        try:
            frame = yf.Ticker(symbol).history(period="2y", interval="1d", auto_adjust=True)
            if frame.empty or len(frame) < 30:
                raise ValueError("Insufficient price history")
            close = frame["Close"].dropna().astype(float)
            delta = close.diff()
            gain = delta.clip(lower=0).rolling(14).mean()
            loss = (-delta.clip(upper=0)).rolling(14).mean()
            rs = gain / loss.replace(0, np.nan)
            rsi = (100 - 100/(1+rs)).fillna(50)
            mom = (close.pct_change(20)*100).fillna(0)
            vol = (close.pct_change().rolling(20).std()*np.sqrt(252)*100).fillna(0)
            valid = pd.DataFrame({"rsi":rsi,"mom":mom,"vol":vol}).replace([np.inf,-np.inf],np.nan).dropna()
            if len(valid) < 2:
                raise ValueError("Insufficient valid indicator history")
            last = valid.iloc[-1]
            latest_date = valid.index[-1]
            price = float(close.loc[latest_date])
            previous_close = float(close.loc[:latest_date].iloc[-2])
            change = (price/previous_close-1)*100
            score = int(np.clip(50 + float(last["mom"])*2 + (float(last["rsi"])-50)*.35,0,100))
            signal = "Bullish" if score >= 68 and float(last["rsi"]) < 75 else ("Watch" if score < 43 or float(last["rsi"]) >= 75 else "Neutral")
            result["quotes"].append({"ticker":symbol,"price":round(price,2),"change_pct":round(change,2),
                "rsi":round(float(last["rsi"]),1),"momentum_20d_pct":round(float(last["mom"]),2),
                "volatility_annual_pct":round(float(last["vol"]),2),"signal":signal,"score":score,
                "as_of":latest_date.date().isoformat()})
            result["history"][symbol] = [{"date":idx.date().isoformat(),"close":round(float(value),4)}
                for idx,value in close.items()]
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

# Refresh pipeline now rebases its generated commit before publishing.
