"""Compare trailing volatility and two Ridge forecasts on chronological holdouts."""

from datetime import date
from pathlib import Path

import numpy as np
from sklearn.linear_model import Ridge
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

from forecast_dataset import OUTPUT as DATASET, TEXT_COLUMNS, keyed_rows, split_for
from price_coverage import write_csv

PRICE_COLUMNS = ("stock_volatility_60d", "stock_return_20d", "spy_volatility_60d")
TARGET = "forward_volatility_60d"
ALPHAS = (0.01, 0.1, 1.0, 10.0, 100.0, 1000.0)
RIDGE_MODELS = {"price_ridge": PRICE_COLUMNS, "price_text_ridge": PRICE_COLUMNS + TEXT_COLUMNS}


def split_rows(rows):
    groups = {"train": [], "validation": [], "test": []}
    for row in rows:
        split, purge = split_for(row["accepted_at"], date.fromisoformat(row["outcome_end"]))
        if (row["split"], row["purged"]) != (split, str(int(purge))):
            raise ValueError(f"{row['accession']}: inconsistent split or purge flag")
        if not purge:
            groups[split].append(row)
    if not all(groups.values()):
        raise ValueError("Each split needs at least one eligible filing")
    return groups


def matrix(rows, columns):
    x = np.array([[float(row[key]) for key in columns] for row in rows])
    if not np.isfinite(x).all():
        raise ValueError(f"Nonfinite value in {columns}")
    return x


def errors(actual, predicted):
    residuals = actual - predicted
    return {"mae": float(np.mean(np.abs(residuals))), "rmse": float(np.sqrt(np.mean(residuals**2)))}


def compare(rows, *, models=RIDGE_MODELS, alphas=ALPHAS):
    groups = split_rows(rows)
    actual = {split: matrix(group, [TARGET]).ravel() for split, group in groups.items()}
    if np.any(actual["train"] <= 0):
        raise ValueError("Training volatility must be positive for the log target")
    holdouts = ("validation", "test")
    predictions = {s: {"trailing_volatility": matrix(groups[s], PRICE_COLUMNS[:1]).ravel()}
                   for s in holdouts}
    penalties = {"trailing_volatility": ""}
    tuning = []
    for name, columns in models.items():
        x = {s: matrix(group, columns) for s, group in groups.items()}
        best_mae = float("inf")
        best_model = None
        # Pick the penalty on validation filings before scoring the test set.
        for alpha in alphas:
            model = make_pipeline(StandardScaler(), Ridge(alpha=alpha, solver="svd"))
            model.fit(x["train"], np.log(actual["train"]))
            estimate = np.exp(model.predict(x["validation"]))
            scores = errors(actual["validation"], estimate)
            tuning.append({"model": name, "alpha": alpha, **scores})
            if scores["mae"] < best_mae:
                best_mae, best_model = scores["mae"], model
                penalties[name] = alpha
                predictions["validation"][name] = estimate
        predictions["test"][name] = np.exp(best_model.predict(x["test"]))

    metrics, forecasts = [], []
    for split in holdouts:
        for name, predicted in predictions[split].items():
            metrics.append(dict(split=split, model=name, filings=len(predicted), alpha=penalties[name],
                                **errors(actual[split], predicted)))
        for i, row in enumerate(groups[split]):
            forecasts.append({k: row[k] for k in ("accession", "ticker", "forecast_session", "split", TARGET)}
                             | {name: float(values[i]) for name, values in predictions[split].items()})
    return metrics, forecasts, tuning


def main():
    metrics, forecasts, tuning = compare(keyed_rows(DATASET, "accession").values())
    evidence = Path("evidence")
    write_csv(evidence / "forecast_metrics.csv", metrics)
    write_csv(evidence / "filing_forecasts.csv", forecasts)
    write_csv(evidence / "ridge_validation.csv", tuning)
    for row in metrics:
        print(f"{row['split']:10s} {row['model']:20s} MAE {row['mae']:.5f}  RMSE {row['rmse']:.5f}")


if __name__ == "__main__":
    main()
