import csv
import math
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import numpy as np
from sklearn.ensemble import HistGradientBoostingRegressor
from sklearn.linear_model import Ridge
from sklearn.metrics import mean_absolute_error, r2_score, root_mean_squared_error

try:
    from xgboost import XGBRegressor
    _HAS_XGB = True
except Exception:
    XGBRegressor = None
    _HAS_XGB = False

ROOT_DIR = Path(__file__).resolve().parent.parent
DB_PATH = ROOT_DIR / "data" / "oriva_8092.sqlite3"
REPORTS_DIR = ROOT_DIR / "reports"
REPORTS_DIR.mkdir(parents=True, exist_ok=True)

CSV_OUT = REPORTS_DIR / "oriva_ml_evaluation_metrics.csv"
MD_OUT = REPORTS_DIR / "ORIVA_ML_Evaluation_Report.md"

# Official Indian CPCB NAQI PM2.5 (24-hr ug/m3) linear breakpoints
CPCB_PM25_BREAKPOINTS: List[Tuple[float, float, int, int]] = [
    (0.0, 30.0, 0, 50),
    (30.0, 60.0, 51, 100),
    (60.0, 90.0, 101, 200),
    (90.0, 120.0, 201, 300),
    (120.0, 250.0, 301, 400),
    (250.0, 1000.0, 401, 500),
]


def pm25_to_cpcb_aqi(pm25: float) -> int:
    val = max(0.0, min(1000.0, float(pm25)))
    for c_lo, c_hi, i_lo, i_hi in CPCB_PM25_BREAKPOINTS:
        if c_lo <= val <= c_hi:
            if c_hi == c_lo:
                return i_hi
            return int(round(((i_hi - i_lo) / (c_hi - c_lo)) * (val - c_lo) + i_lo))
    return 500


def cpcb_category(aqi: int) -> str:
    if aqi <= 50:
        return "Good"
    if aqi <= 100:
        return "Satisfactory"
    if aqi <= 200:
        return "Moderate"
    if aqi <= 300:
        return "Poor"
    if aqi <= 400:
        return "Very Poor"
    return "Severe"


def build_features(rows: List[Tuple[Any, ...]]) -> Tuple[np.ndarray, np.ndarray, np.ndarray]:
    X_list: List[List[float]] = []
    y_true_list: List[float] = []
    y_cams_list: List[float] = []

    for ts_s, g_pm, c_pm, tp_v, wd_v in rows:
        try:
            hr = float(datetime.fromisoformat(str(ts_s).replace("Z", "+00:00")).hour)
        except Exception:
            hr = 12.0
        c_val = float(c_pm)
        g_val = float(g_pm)
        t_val = float(tp_v) if tp_v is not None else 25.0
        w_val = float(wd_v) if wd_v is not None else 8.0
        X_list.append([
            c_val,
            t_val,
            w_val,
            math.sin(2.0 * math.pi * hr / 24.0),
            math.cos(2.0 * math.pi * hr / 24.0),
        ])
        y_true_list.append(g_val)
        y_cams_list.append(c_val)

    return (
        np.asarray(X_list, dtype=float),
        np.asarray(y_true_list, dtype=float),
        np.asarray(y_cams_list, dtype=float),
    )


def fit_residual_model(X_train: np.ndarray, y_resid_train: np.ndarray) -> Tuple[Any, str]:
    if _HAS_XGB:
        model = XGBRegressor(
            n_estimators=60,
            max_depth=3,
            learning_rate=0.08,
            subsample=0.85,
            reg_lambda=1.5,
            random_state=42,
            verbosity=0,
        )
        name = "XGBOOST_RESIDUAL"
    elif len(X_train) >= 80:
        model = HistGradientBoostingRegressor(
            max_iter=60,
            max_depth=3,
            l2_regularization=1.5,
            random_state=42,
        )
        name = "HIST_GBDT_RESIDUAL"
    else:
        model = Ridge(alpha=2.0)
        name = "RIDGE_RESIDUAL"

    model.fit(X_train, y_resid_train)
    return model, name


def main() -> None:
    if not DB_PATH.exists():
        raise FileNotFoundError(f"SQLite database not found at {DB_PATH}")

    with sqlite3.connect(DB_PATH) as conn:
        stations = [
            r[0]
            for r in conn.execute(
                "SELECT DISTINCT station_key FROM telemetry_snapshots ORDER BY station_key ASC"
            ).fetchall()
        ]

        results: List[Dict[str, Any]] = []
        all_true: List[float] = []
        all_cams: List[float] = []
        all_pred: List[float] = []

        for st_key in stations:
            rows = conn.execute(
                """
                SELECT timestamp, ground_pm25, cams_pm25, temp_c, wind_kph
                FROM telemetry_snapshots
                WHERE station_key = ? AND ground_pm25 IS NOT NULL AND cams_pm25 IS NOT NULL
                ORDER BY timestamp ASC, id ASC
                """,
                (st_key,),
            ).fetchall()

            if len(rows) < 20:
                continue

            X, y_true, y_cams = build_features(rows)
            split_idx = max(12, int(len(rows) * 0.75))
            if split_idx >= len(rows) - 3:
                continue

            X_tr, X_te = X[:split_idx], X[split_idx:]
            y_tr, y_te = y_true[:split_idx], y_true[split_idx:]
            cams_tr, cams_te = y_cams[:split_idx], y_cams[split_idx:]

            model, model_name = fit_residual_model(X_tr, y_tr - cams_tr)
            pred_resid = model.predict(X_te)
            y_pred = np.clip(cams_te + pred_resid, 2.0, 600.0)

            raw_rmse = float(root_mean_squared_error(y_te, cams_te))
            ml_rmse = float(root_mean_squared_error(y_te, y_pred))
            raw_mae = float(mean_absolute_error(y_te, cams_te))
            ml_mae = float(mean_absolute_error(y_te, y_pred))
            ml_r2 = float(r2_score(y_te, y_pred)) if np.std(y_te) > 1e-6 else 1.0

            true_cats = [cpcb_category(pm25_to_cpcb_aqi(v)) for v in y_te]
            cams_cats = [cpcb_category(pm25_to_cpcb_aqi(v)) for v in cams_te]
            pred_cats = [cpcb_category(pm25_to_cpcb_aqi(v)) for v in y_pred]

            raw_cat_acc = 100.0 * sum(t == c for t, c in zip(true_cats, cams_cats)) / len(true_cats)
            ml_cat_acc = 100.0 * sum(t == p for t, p in zip(true_cats, pred_cats)) / len(true_cats)
            rmse_gain = 100.0 * (raw_rmse - ml_rmse) / raw_rmse if raw_rmse > 1e-6 else 0.0

            results.append({
                "station_key": st_key,
                "model_type": model_name,
                "total_rows": len(rows),
                "train_rows": len(X_tr),
                "test_rows": len(X_te),
                "raw_cams_rmse_ugm3": round(raw_rmse, 2),
                "ml_rmse_ugm3": round(ml_rmse, 2),
                "rmse_improvement_pct": round(rmse_gain, 1),
                "raw_cams_mae_ugm3": round(raw_mae, 2),
                "ml_mae_ugm3": round(ml_mae, 2),
                "ml_r2": round(ml_r2, 4),
                "raw_cpcb_cat_acc_pct": round(raw_cat_acc, 1),
                "ml_cpcb_cat_acc_pct": round(ml_cat_acc, 1),
            })

            all_true.extend(y_te.tolist())
            all_cams.extend(cams_te.tolist())
            all_pred.extend(y_pred.tolist())

    if not results:
        raise RuntimeError("Not enough rows in telemetry_snapshots to run train/test evaluation.")

    fieldnames = list(results[0].keys())
    with CSV_OUT.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(results)

    g_raw_rmse = float(root_mean_squared_error(all_true, all_cams))
    g_ml_rmse = float(root_mean_squared_error(all_true, all_pred))
    g_raw_mae = float(mean_absolute_error(all_true, all_cams))
    g_ml_mae = float(mean_absolute_error(all_true, all_pred))
    g_r2 = float(r2_score(all_true, all_pred))

    g_true_cat = [cpcb_category(pm25_to_cpcb_aqi(v)) for v in all_true]
    g_cams_cat = [cpcb_category(pm25_to_cpcb_aqi(v)) for v in all_cams]
    g_pred_cat = [cpcb_category(pm25_to_cpcb_aqi(v)) for v in all_pred]

    g_raw_acc = 100.0 * sum(t == c for t, c in zip(g_true_cat, g_cams_cat)) / len(g_true_cat)
    g_ml_acc = 100.0 * sum(t == p for t, p in zip(g_true_cat, g_pred_cat)) / len(g_true_cat)
    g_gain = 100.0 * (g_raw_rmse - g_ml_rmse) / g_raw_rmse if g_raw_rmse > 1e-6 else 0.0

    generated_ts = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    md_lines = [
        "# ORIVA 001 — Air Quality Residual Forecasting Evaluation Report",
        "",
        f"- **Generated:** {generated_ts}",
        f"- **Database Source:** `{DB_PATH}` (`telemetry_snapshots`)",
        f"- **Evaluated Zones:** {len(results)} stations / localities (75% chronological train / 25% out-of-sample holdout)",
        f"- **Active Residual Engine:** `{results[0]['model_type']}`",
        "",
        "## Aggregate Out-of-Sample Benchmark (Raw CAMS vs. ORIVA Residual ML)",
        "",
        "| Metric | Raw Open-Meteo CAMS Baseline | ORIVA Residual ML Model | Net Improvement |",
        "| :--- | :---: | :---: | :---: |",
        f"| **PM2.5 RMSE (µg/m³)** | {g_raw_rmse:.2f} | **{g_ml_rmse:.2f}** | **-{g_gain:.1f}%** |",
        f"| **PM2.5 MAE (µg/m³)** | {g_raw_mae:.2f} | **{g_ml_mae:.2f}** | **-{g_raw_mae - g_ml_mae:.2f} µg/m³** |",
        f"| **Coefficient of Determination (R²)** | — | **{g_r2:.4f}** | — |",
        f"| **CPCB NAQI Category Accuracy (%)** | {g_raw_acc:.1f}% | **{g_ml_acc:.1f}%** | **+{g_ml_acc - g_raw_acc:.1f}%** |",
        "",
        "## Per-Station Holdout Performance Table",
        "",
        "| Station / Locality | Engine | Rows (Train/Test) | Raw CAMS RMSE | ML RMSE | Raw MAE | ML MAE | R² | Raw CPCB Cat Acc | ML CPCB Cat Acc |",
        "| :--- | :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |",
    ]

    for r in sorted(results, key=lambda x: x["ml_rmse_ugm3"]):
        md_lines.append(
            f"| {r['station_key']} | {r['model_type']} | {r['train_rows']}/{r['test_rows']} | "
            f"{r['raw_cams_rmse_ugm3']:.2f} | **{r['ml_rmse_ugm3']:.2f}** | "
            f"{r['raw_cams_mae_ugm3']:.2f} | **{r['ml_mae_ugm3']:.2f}** | "
            f"{r['ml_r2']:.4f} | {r['raw_cpcb_cat_acc_pct']:.1f}% | **{r['ml_cpcb_cat_acc_pct']:.1f}%** |"
        )

    MD_OUT.write_text("\n".join(md_lines) + "\n", encoding="utf-8")

    print(f"Exported CSV metrics  -> {CSV_OUT}")
    print(f"Exported Markdown doc -> {MD_OUT}")
    print(
        f"Aggregate Holdout ({len(all_true)} test samples): "
        f"Raw RMSE={g_raw_rmse:.2f} -> ML RMSE={g_ml_rmse:.2f} (-{g_gain:.1f}%), "
        f"Raw MAE={g_raw_mae:.2f} -> ML MAE={g_ml_mae:.2f}, "
        f"CPCB Category Acc={g_raw_acc:.1f}% -> {g_ml_acc:.1f}%"
    )


if __name__ == "__main__":
    main()