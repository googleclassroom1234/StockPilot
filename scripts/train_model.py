import json
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.ensemble import HistGradientBoostingClassifier
from sklearn.metrics import accuracy_score, precision_score, roc_auc_score

FEATURES = ["return_5d", "return_20d", "sma_gap_20d", "sma_gap_50d", "rsi_14", "volatility_20d"]
HORIZON = 5

def make_features(rows):
    frame = pd.DataFrame(rows)
    frame["date"] = pd.to_datetime(frame["date"])
    frame = frame.sort_values("date").set_index("date")
    close = frame["close"].astype(float)
    delta = close.diff()
    gain = delta.clip(lower=0).rolling(14).mean()
    loss = (-delta.clip(upper=0)).rolling(14).mean()
    rs = gain / loss.replace(0, np.nan)
    frame["rsi_14"] = (100 - 100 / (1 + rs)).fillna(50)
    frame["return_5d"] = close.pct_change(5)
    frame["return_20d"] = close.pct_change(20)
    frame["sma_gap_20d"] = close / close.rolling(20).mean() - 1
    frame["sma_gap_50d"] = close / close.rolling(50).mean() - 1
    frame["volatility_20d"] = close.pct_change().rolling(20).std() * np.sqrt(252)
    future_return = close.shift(-HORIZON) / close - 1
    frame["target"] = np.where(future_return.notna(), (future_return > 0).astype(float), np.nan)
    return frame.replace([np.inf, -np.inf], np.nan)

def main():
    path = Path("data/market.json")
    if not path.exists():
        raise SystemExit("Market snapshot is missing.")
    market = json.loads(path.read_text(encoding="utf-8"))
    if not market.get("history"):
        Path("data/model.json").write_text(json.dumps({
            "status": "waiting_for_market_data",
            "message": "The market snapshot has no usable history yet."
        }), encoding="utf-8")
        return

    panels, latest = [], {}
    for ticker, rows in market["history"].items():
        try:
            frame = make_features(rows)
            usable = frame.dropna(subset=FEATURES + ["target"]).copy()
            usable["ticker"] = ticker
            if not usable.empty:
                panels.append(usable)
            prediction_row = frame.dropna(subset=FEATURES).tail(1)
            if not prediction_row.empty:
                latest[ticker] = prediction_row
        except Exception as exc:
            print(f"{ticker}: {exc}")
    if not panels:
        raise SystemExit("No usable training rows.")

    data = pd.concat(panels).sort_index()
    dates = sorted(data.index.unique())
    if len(dates) < 150:
        raise SystemExit("Not enough distinct sessions to train.")
    split_index = int(len(dates) * 0.8)
    # Purge the five sessions immediately before the test window because each
    # label looks five sessions forward. This prevents overlapping labels
    # from leaking across the chronological train/test boundary.
    split_date = dates[split_index]
    purge_start = dates[max(0, split_index - HORIZON)]
    train = data[data.index < purge_start]
    test = data[data.index >= split_date]
    if train.empty or test.empty or train["target"].nunique() < 2:
        raise SystemExit("Insufficient training/test data after the leakage purge.")

    model = HistGradientBoostingClassifier(
        max_iter=140, learning_rate=0.055, max_leaf_nodes=9,
        l2_regularization=2, random_state=42
    )
    model.fit(train[FEATURES], train["target"].astype(int))
    matrix = model.predict_proba(test[FEATURES])
    probabilities = matrix[:, 1] if matrix.shape[1] > 1 else np.full(len(test), float(model.classes_[0]))
    predicted = (probabilities >= 0.5).astype(int)
    baseline = max(float((test["target"] == 0).mean()), float((test["target"] == 1).mean()))
    metrics = {
        "accuracy": round(float(accuracy_score(test["target"], predicted)), 4),
        "precision": round(float(precision_score(test["target"], predicted, zero_division=0)), 4),
        "majority_class_baseline_accuracy": round(baseline, 4)
    }
    if test["target"].nunique() > 1:
        metrics["roc_auc"] = round(float(roc_auc_score(test["target"], probabilities)), 4)

    predictions = []
    for ticker, frame in latest.items():
        p = float(model.predict_proba(frame[FEATURES])[0, 1]) if len(model.classes_) > 1 else float(model.classes_[0])
        row = frame.iloc[-1]
        predictions.append({
            "ticker": ticker,
            "probability_positive_5d": round(p, 4),
            "rsi_14": round(float(row["rsi_14"]), 1),
            "return_20d_pct": round(float(row["return_20d"]) * 100, 2),
            "as_of": frame.index[-1].date().isoformat()
        })
    predictions.sort(key=lambda item: item["probability_positive_5d"], reverse=True)
    result = {
        "status": "trained",
        "model": "HistGradientBoostingClassifier",
        "trained_at": datetime.now(timezone.utc).isoformat(),
        "target": "Positive return over the next five trading sessions",
        "features": FEATURES,
        "training_rows": int(len(train)),
        "test_rows": int(len(test)),
        "symbols": int(data["ticker"].nunique()),
        "split": "Chronological 80/20 holdout by trading date with a five-session purge",
        "metrics": metrics,
        "predictions": predictions,
        "warning": "Experimental, uncalibrated statistical estimates. A holdout result is not proof of a tradable edge; validate across more periods and realistic costs."
    }
    Path("data/model.json").write_text(json.dumps(result, separators=(",", ":")), encoding="utf-8")
    print(f"Trained with {len(train)} rows; test accuracy {metrics['accuracy']}; AUC {metrics.get('roc_auc', 'N/A')}; predictions {len(predictions)}")

if __name__ == "__main__":
    main()
