import json
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.ensemble import HistGradientBoostingClassifier
from sklearn.metrics import accuracy_score, precision_score, roc_auc_score

FEATURES = ["return_5d","return_20d","sma_gap_20d","sma_gap_50d","rsi_14","volatility_20d"]

def make_features(rows):
    frame=pd.DataFrame(rows)
    frame["date"]=pd.to_datetime(frame["date"])
    frame=frame.sort_values("date").set_index("date")
    close=frame["close"].astype(float)
    delta=close.diff()
    gain=delta.clip(lower=0).rolling(14).mean()
    loss=(-delta.clip(upper=0)).rolling(14).mean()
    rs=gain/loss.replace(0,np.nan)
    frame["rsi_14"]=(100-100/(1+rs)).fillna(50)
    frame["return_5d"]=close.pct_change(5)
    frame["return_20d"]=close.pct_change(20)
    frame["sma_gap_20d"]=close/close.rolling(20).mean()-1
    frame["sma_gap_50d"]=close/close.rolling(50).mean()-1
    frame["volatility_20d"]=close.pct_change().rolling(20).std()*np.sqrt(252)
    frame["target"]=(close.shift(-5)/close-1>0).astype(int)
    return frame.replace([np.inf,-np.inf],np.nan)

def main():
    path=Path("data/market.json")
    if not path.exists():
        raise SystemExit("Market snapshot is missing.")
    market=json.loads(path.read_text(encoding="utf-8"))
    if not market.get("history"):
        result={"status":"waiting_for_market_data","message":"The market snapshot has no usable history yet."}
        Path("data/model.json").write_text(json.dumps(result),encoding="utf-8")
        return
    panels=[]
    latest={}
    for ticker,rows in market["history"].items():
        try:
            frame=make_features(rows)
            usable=frame.dropna(subset=FEATURES+["target"]).copy()
            usable["ticker"]=ticker
            panels.append(usable)
            prediction_row=frame.dropna(subset=FEATURES).tail(1)
            if not prediction_row.empty:
                latest[ticker]=prediction_row
        except Exception as exc:
            print(f"{ticker}: {exc}")
    if not panels:
        raise SystemExit("No usable training rows.")
    data=pd.concat(panels).sort_index()
    dates=sorted(data.index.unique())
    if len(dates)<100:
        raise SystemExit("Not enough distinct sessions to train.")
    split_date=dates[int(len(dates)*.8)]
    train=data[data.index<split_date]
    test=data[data.index>=split_date]
    if train["target"].nunique()<2:
        raise SystemExit("Training set contains only one target class.")
    model=HistGradientBoostingClassifier(max_iter=140,learning_rate=.055,max_leaf_nodes=9,
        l2_regularization=2,random_state=42)
    model.fit(train[FEATURES],train["target"])
    matrix=model.predict_proba(test[FEATURES])
    probability=matrix[:,1] if matrix.shape[1]>1 else np.full(len(test),float(model.classes_[0]))
    predicted=(probability>=.5).astype(int)
    metrics={"accuracy":round(float(accuracy_score(test["target"],predicted)),4),
             "precision":round(float(precision_score(test["target"],predicted,zero_division=0)),4)}
    if test["target"].nunique()>1:
        metrics["roc_auc"]=round(float(roc_auc_score(test["target"],probability)),4)
    predictions=[]
    for ticker,frame in latest.items():
        p=float(model.predict_proba(frame[FEATURES])[0,1]) if len(model.classes_)>1 else float(model.classes_[0])
        row=frame.iloc[-1]
        predictions.append({"ticker":ticker,"probability_positive_5d":round(p,4),
            "rsi_14":round(float(row["rsi_14"]),1),"return_20d_pct":round(float(row["return_20d"])*100,2),
            "as_of":frame.index[-1].date().isoformat()})
    predictions.sort(key=lambda x:x["probability_positive_5d"],reverse=True)
    result={"status":"trained","model":"HistGradientBoostingClassifier","trained_at":datetime.now(timezone.utc).isoformat(),
        "target":"Positive return over the next five trading sessions","features":FEATURES,
        "training_rows":int(len(train)),"test_rows":int(len(test)),"symbols":int(data["ticker"].nunique()),
        "split":"Chronological 80/20 holdout by trading date","metrics":metrics,"predictions":predictions,
        "warning":"Experimental statistical model. Historical holdout metrics are not proof of a tradable edge."}
    Path("data/model.json").write_text(json.dumps(result,separators=(",",":")),encoding="utf-8")
    print(f"Trained with {len(train)} rows; test accuracy {metrics['accuracy']}; predictions {len(predictions)}")

if __name__=="__main__":
    main()
