from __future__ import annotations

import asyncio
import csv
import math
import sqlite3
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional
from zoneinfo import ZoneInfo

import httpx

from open_meteo_service import PUNE_19_COORDS, _compute_hour_indices, compute_cpcb_pm25_subindex

IST = ZoneInfo("Asia/Kolkata")
PIMPRI_LOCALITY = "Pimpri"
DB_PATH = Path(__file__).resolve().parent / "orivia_forecast_eval.db"
CSV_OUT = Path(__file__).resolve().parent / "orivia_19_baselines.csv"


def mae(y_true: List[float], y_pred: List[float]) -> float:
    return sum(abs(t - p) for t, p in zip(y_true, y_pred)) / len(y_true)


def rmse(y_true: List[float], y_pred: List[float]) -> float:
    mse = sum((t - p) ** 2 for t, p in zip(y_true, y_pred)) / len(y_true)
    return math.sqrt(mse)


def init_db(db_path: Path = DB_PATH) -> None:
    with sqlite3.connect(db_path) as conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS forecast_snapshots (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                locality TEXT NOT NULL,
                origin_time_ist TEXT NOT NULL,
                target_time_ist TEXT NOT NULL,
                horizon_hours INTEGER NOT NULL,
                predicted_aqi REAL NOT NULL,
                realized_aqi REAL
            )
            """
        )
        conn.commit()


def record_and_backfill_snapshots(locality: str, series: List[Dict[str, Any]], db_path: Path = DB_PATH) -> Dict[str, Any]:
    init_db(db_path)
    recorded = 0
    by_time = {r["time"]: float(r["aqi"]) for r in series if r.get("time") and r.get("aqi") is not None}

    with sqlite3.connect(db_path) as conn:
        for t_str, r_aqi in by_time.items():
            conn.execute(
                """
                UPDATE forecast_snapshots
                SET realized_aqi = ?
                WHERE locality = ? AND target_time_ist = ? AND realized_aqi IS NULL
                """,
                (r_aqi, locality, t_str),
            )

        if series:
            origin_t = series[0]["time"]
            for h_idx in range(1, min(25, len(series))):
                row = series[h_idx]
                exists = conn.execute(
                    """
                    SELECT 1 FROM forecast_snapshots
                    WHERE locality = ? AND origin_time_ist = ? AND target_time_ist = ?
                    LIMIT 1
                    """,
                    (locality, origin_t, row["time"]),
                ).fetchone()
                if not exists:
                    conn.execute(
                        """
                        INSERT INTO forecast_snapshots
                            (locality, origin_time_ist, target_time_ist, horizon_hours, predicted_aqi, realized_aqi)
                        VALUES (?, ?, ?, ?, ?, NULL)
                        """,
                        (locality, origin_t, row["time"], h_idx, float(row["aqi"])),
                    )
                    recorded += 1

        backfilled_rows = conn.execute(
            """
            SELECT predicted_aqi, realized_aqi
            FROM forecast_snapshots
            WHERE locality = ? AND realized_aqi IS NOT NULL
            """,
            (locality,),
        ).fetchall()
        conn.commit()

    fwd_mae = round(mae([r[1] for r in backfilled_rows], [r[0] for r in backfilled_rows]), 2) if backfilled_rows else None
    fwd_rmse = round(rmse([r[1] for r in backfilled_rows], [r[0] for r in backfilled_rows]), 2) if backfilled_rows else None
    return {
        "new_logged": recorded,
        "backfilled_pairs": len(backfilled_rows),
        "forward_mae": fwd_mae,
        "forward_rmse": fwd_rmse,
    }


def evaluate_baselines(series: List[Dict[str, Any]], horizon: int = 24) -> Dict[str, Any]:
    y_true: List[float] = []
    y_persist: List[float] = []
    y_lag24: List[float] = []
    windows = 0

    for t in range(horizon, len(series) - horizon):
        anchor = series[t]["aqi"]
        fut = series[t + 1 : t + 1 + horizon]
        lag_slice = series[t + 1 - horizon : t + 1]
        if len(fut) < horizon or len(lag_slice) < horizon:
            continue

        windows += 1
        for f_row, l_row in zip(fut, lag_slice):
            y_true.append(f_row["aqi"])
            y_persist.append(anchor)
            y_lag24.append(l_row["aqi"])

    if not y_true:
        raise ValueError("Insufficient series length for 24h window baseline evaluation.")

    p_mae = mae(y_true, y_persist)
    p_rmse = rmse(y_true, y_persist)
    l_mae = mae(y_true, y_lag24)
    l_rmse = rmse(y_true, y_lag24)

    return {
        "windows": windows,
        "pairs": len(y_true),
        "persist_mae": round(p_mae, 2),
        "persist_rmse": round(p_rmse, 2),
        "lag24_mae": round(l_mae, 2),
        "lag24_rmse": round(l_rmse, 2),
        "lag24_vs_persist_mae_pct": round(((p_mae - l_mae) / p_mae) * 100.0, 2) if p_mae > 0 else 0.0,
        "lag24_vs_persist_rmse_pct": round(((p_rmse - l_rmse) / p_rmse) * 100.0, 2) if p_rmse > 0 else 0.0,
    }


async def _get_json_retry(client: httpx.AsyncClient, url: str, params: Dict[str, Any], retries: int = 3) -> Dict[str, Any]:
    last_err: Optional[Exception] = None
    for attempt in range(retries):
        try:
            resp = await client.get(url, params=params, timeout=25.0)
            if resp.status_code == 429:
                await asyncio.sleep(1.3 * (attempt + 1))
                continue
            resp.raise_for_status()
            return resp.json()
        except Exception as exc:
            last_err = exc
            await asyncio.sleep(0.8 * (attempt + 1))
    raise RuntimeError(f"Failed request to {url}: {last_err}")


async def fetch_locality_history(
    client: httpx.AsyncClient,
    locality: str,
    lat: float,
    lon: float,
    weight: float,
    bias: float,
    past_days: int = 5,
) -> List[Dict[str, Any]]:
    aq_url = "https://air-quality-api.open-meteo.com/v1/air-quality"
    wx_url = "https://api.open-meteo.com/v1/forecast"

    aq_params = {
        "latitude": lat,
        "longitude": lon,
        "hourly": "us_aqi,pm2_5",
        "timezone": "Asia/Kolkata",
        "past_days": past_days,
        "forecast_days": 1,
    }
    wx_params = {
        "latitude": lat,
        "longitude": lon,
        "hourly": "temperature_2m,wind_speed_10m",
        "timezone": "Asia/Kolkata",
        "past_days": past_days,
        "forecast_days": 1,
    }

    aq_json, wx_json = await asyncio.gather(
        _get_json_retry(client, aq_url, aq_params),
        _get_json_retry(client, wx_url, wx_params),
    )

    aq_h = aq_json.get("hourly", {})
    wx_h = wx_json.get("hourly", {})

    times: List[str] = aq_h.get("time", [])
    us_aqi_arr: List[Optional[float]] = aq_h.get("us_aqi", [])
    pm25_arr: List[Optional[float]] = aq_h.get("pm2_5", [])
    temp_arr: List[Optional[float]] = wx_h.get("temperature_2m", [])
    wind_arr: List[Optional[float]] = wx_h.get("wind_speed_10m", [])

    series: List[Dict[str, Any]] = []
    for i, t_str in enumerate(times):
        raw_aqi = us_aqi_arr[i] if i < len(us_aqi_arr) else None
        pm25 = pm25_arr[i] if i < len(pm25_arr) else None
        temp = temp_arr[i] if i < len(temp_arr) else None
        prev_temp = temp_arr[i - 1] if (i - 1) >= 0 and (i - 1) < len(temp_arr) else None
        wind = wind_arr[i] if i < len(wind_arr) else None

        if raw_aqi is None and pm25 is None:
            continue

        hour_label = t_str[11:16] if len(t_str) >= 16 else t_str
        hour_num = int(hour_label[:2]) if len(hour_label) >= 2 and hour_label[:2].isdigit() else 0

        win_start = max(0, i - 23)
        pm_win = [float(x) for x in pm25_arr[win_start : i + 1] if x is not None and not math.isnan(float(x))]
        pm25_roll24 = (sum(pm_win) / len(pm_win)) if pm_win else (float(pm25) if pm25 is not None else None)

        idx_info = _compute_hour_indices(
            raw_us_aqi=raw_aqi,
            pm25=pm25,
            temp_c=temp,
            prev_temp_c=prev_temp,
            wind_kmh=wind,
            hour_ist=hour_num,
            base_weight=weight,
            local_bias=bias,
            pm25_rolling24_mean=pm25_roll24,
        )
        series.append({
            "time": t_str,
            "aqi": float(idx_info["aqi"]),
            "pm25": float(pm25) if pm25 is not None else None,
        })

    return series


def compare_against_station_pm25(series: List[Dict[str, Any]], station_readings: Dict[str, float]) -> Optional[Dict[str, Any]]:
    """
    Optional ground-truth helper: pass {timestamp_iso: station_pm25_ug_m3} from CPCB/MPCB/IITM
    to compute station PM2.5 sub-index MAE and RMSE against model hourly PM2.5 sub-index.
    """
    pairs = [
        (float(compute_cpcb_pm25_subindex(station_readings[r["time"]])), float(compute_cpcb_pm25_subindex(r["pm25"])))
        for r in series
        if r.get("time") in station_readings and r.get("pm25") is not None
    ]
    if not pairs:
        return None
    y_s = [p[0] for p in pairs]
    y_m = [p[1] for p in pairs]
    return {"samples": len(pairs), "station_vs_model_mae": round(mae(y_s, y_m), 2), "station_vs_model_rmse": round(rmse(y_s, y_m), 2)}


async def evaluate_all_19_localities(past_days: int = 5, horizon: int = 24) -> List[Dict[str, Any]]:
    items = list(PUNE_19_COORDS.items())
    results: List[Dict[str, Any]] = []
    batch_size = 4

    async with httpx.AsyncClient() as client:
        for start in range(0, len(items), batch_size):
            batch = items[start : start + batch_size]
            tasks = [
                fetch_locality_history(client, name, lat, lon, w, b, past_days=past_days)
                for name, (lat, lon, w, b) in batch
            ]
            batch_series = await asyncio.gather(*tasks, return_exceptions=True)

            for (name, (lat, lon, w, b)), ser in zip(batch, batch_series):
                if isinstance(ser, Exception):
                    results.append({
                        "locality": name,
                        "weight": w,
                        "bias": b,
                        "windows": 0,
                        "persist_mae": None,
                        "persist_rmse": None,
                        "lag24_mae": None,
                        "lag24_rmse": None,
                        "lag24_vs_persist_mae_pct": None,
                        "error": str(ser),
                    })
                    continue

                record_and_backfill_snapshots(name, ser)
                m = evaluate_baselines(ser, horizon=horizon)
                results.append({
                    "locality": name,
                    "weight": w,
                    "bias": b,
                    "windows": m["windows"],
                    "persist_mae": m["persist_mae"],
                    "persist_rmse": m["persist_rmse"],
                    "lag24_mae": m["lag24_mae"],
                    "lag24_rmse": m["lag24_rmse"],
                    "lag24_vs_persist_mae_pct": m["lag24_vs_persist_mae_pct"],
                    "error": "",
                })

            if start + batch_size < len(items):
                await asyncio.sleep(0.4)

    return results


def print_summary_table(rows: List[Dict[str, Any]]) -> None:
    header = (
        f"{'Locality':<14} | {'W':>3} | {'Pers MAE':>8} | {'Pers RMSE':>9} | "
        f"{'Lag24 MAE':>9} | {'Lag24 RMSE':>10} | {'Lag24 vs Pers':>13}"
    )
    sep = "-" * len(header)
    print(f"\nORIVIA 24h Baseline Evaluation Across 19 Pune/PCMC Zones ({datetime.now(IST).strftime('%Y-%m-%d %H:%M IST')})")
    print(sep)
    print(header)
    print(sep)

    valid_p_mae: List[float] = []
    valid_p_rmse: List[float] = []
    valid_l_mae: List[float] = []
    valid_l_rmse: List[float] = []

    for r in rows:
        if r.get("error"):
            print(f"{r['locality']:<14} | {'ERR':>3} | {r['error']}")
            continue

        p_mae = float(r["persist_mae"])
        p_rmse = float(r["persist_rmse"])
        l_mae = float(r["lag24_mae"])
        l_rmse = float(r["lag24_rmse"])
        diff_pct = float(r["lag24_vs_persist_mae_pct"])

        valid_p_mae.append(p_mae)
        valid_p_rmse.append(p_rmse)
        valid_l_mae.append(l_mae)
        valid_l_rmse.append(l_rmse)

        print(
            f"{r['locality']:<14} | {r['windows']:>3} | {p_mae:>8.2f} | {p_rmse:>9.2f} | "
            f"{l_mae:>9.2f} | {l_rmse:>10.2f} | {diff_pct:>12.2f}%"
        )

    print(sep)
    if valid_p_mae:
        avg_pm = sum(valid_p_mae) / len(valid_p_mae)
        avg_pr = sum(valid_p_rmse) / len(valid_p_rmse)
        avg_lm = sum(valid_l_mae) / len(valid_l_mae)
        avg_lr = sum(valid_l_rmse) / len(valid_l_rmse)
        avg_pct = ((avg_pm - avg_lm) / avg_pm * 100.0) if avg_pm > 0 else 0.0
        print(
            f"{'MEAN (19)':<14} | {'-':>3} | {avg_pm:>8.2f} | {avg_pr:>9.2f} | "
            f"{avg_lm:>9.2f} | {avg_lr:>10.2f} | {avg_pct:>12.2f}%"
        )
    print(sep)


def write_csv(rows: List[Dict[str, Any]], out_path: Path = CSV_OUT) -> None:
    fieldnames = [
        "locality",
        "weight",
        "bias",
        "windows",
        "persist_mae",
        "persist_rmse",
        "lag24_mae",
        "lag24_rmse",
        "lag24_vs_persist_mae_pct",
        "error",
    ]
    with out_path.open("w", newline="", encoding="ascii") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)


async def main() -> None:
    rows = await evaluate_all_19_localities(past_days=5, horizon=24)
    print_summary_table(rows)
    write_csv(rows, CSV_OUT)
    print(f"Saved CSV report to: {CSV_OUT}")


if __name__ == "__main__":
    asyncio.run(main())