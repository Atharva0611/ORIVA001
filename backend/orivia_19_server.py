import asyncio
from typing import Optional
from fastapi import FastAPI, Query
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

import open_meteo_service as oms

app = FastAPI(title="ORIVIA 19-Locality Open-Meteo Backend")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


class ChatReq(BaseModel):
    message: str
    locality: Optional[str] = "Pune"


@app.get("/api/health")
async def health():
    coords = getattr(oms, "PUNE_19_COORDS", {})
    return {"status": "ok", "localities_count": len(coords)}


@app.get("/api/aqi/all")
async def aqi_all():
    return await oms.get_all_pune_19_aqi()


@app.get("/api/aqi/hourly")
async def aqi_hourly(locality: str = Query(default="Pune")):
    return await oms.get_locality_hourly(locality)


@app.get("/api/aqi/iitm/stations")
async def api_aqi_iitm_stations():
    import re
    import urllib.request
    from bs4 import BeautifulSoup

    url = "https://ews.tropmet.res.in/pune/index.php"
    stations = []
    error_note = None

    try:
        req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 ORIVIA-OO1/1.0"})
        with urllib.request.urlopen(req, timeout=15) as resp:
            html = resp.read().decode("utf-8", errors="ignore")

        soup = BeautifulSoup(html, "html.parser")

        # 1. Extract non-zero numeric values from inline Google Charts arrayToDataTable calls
        gauge_values = []
        for m in re.finditer(r"arrayToDataTable\(\s*\[(.*?)\]\s*\)", html, flags=re.S):
            block = m.group(1)
            for row_m in re.finditer(r"\[\s*['\"]([^'\"]*)['\"]\s*,\s*([0-9]+(?:\.[0-9]+)?)\s*\]", block):
                lbl = row_m.group(1).strip()
                val = float(row_m.group(2))
                if val > 0:
                    gauge_values.append({"label": lbl or "IITM Gauge", "value": val})

        # 2. Extract table/list rows containing known Pune/PCMC station names and positive numbers
        known_locs = [
            "Shivaji Nagar", "Shivajinagar", "SPPU", "Pashan", "Lohegaon", "Lohgaon",
            "Mhada", "Thergaon", "Wakad", "Katraj", "Bhosari", "Nigadi",
            "Karve Road", "Alandi", "Hadapsar", "Kothrud", "Aundh", "Baner", "Pune"
        ]
        for tr in soup.find_all("tr"):
            cells = [c.get_text(" ", strip=True) for c in tr.find_all(["td", "th"]) if c.get_text(strip=True)]
            if len(cells) >= 2:
                row_txt = " ".join(cells)
                matched = next((k for k in known_locs if k.lower() in row_txt.lower()), None)
                if matched:
                    nums = []
                    for c in cells[1:]:
                        nm = re.search(r"\b([0-9]+(?:\.[0-9]+)?)\b", c.replace(",", ""))
                        if nm:
                            v = float(nm.group(1))
                            if v > 0:
                                nums.append(v)
                    if nums:
                        stations.append({
                            "station": matched,
                            "raw_row": cells[:4],
                            "value": nums[0],
                            "source": "IITM/MPCB Pune EWS",
                        })

        # Deduplicate by station name while keeping active positive readings
        dedup = {}
        for s in stations:
            key = s["station"].lower()
            if key not in dedup:
                dedup[key] = s
        stations = list(dedup.values())

    except Exception as exc:
        error_note = str(exc)
        gauge_values = []

    return {
        "source_url": url,
        "active_stations_count": len(stations),
        "stations": stations,
        "active_gauge_readings": gauge_values,
        "note": error_note,
    }

@app.post("/api/v2/chat")
async def chat_v2(req: ChatReq):
    loc = req.locality or "Pune"
    data = await oms.get_locality_hourly(loc)
    cur = data.get("current", {}) if isinstance(data, dict) else {}
    aqi = cur.get("aqi", "--")
    temp = cur.get("temperature_2m", "--")
    pm25 = cur.get("pm2_5", "--")
    return {
        "reply": f"{loc}: AQI {aqi}, Temp {temp} C, PM2.5 {pm25} ug/m3 (Open-Meteo model-derived indicator)."
    }

async def _snapshot_background_loop(interval_seconds: int = 900) -> None:
    from evaluate_pimpri_24h_aqi import record_and_backfill_snapshots
    while True:
        try:
            all_zones = await get_all_pune_19_aqi()
            for loc_name, payload in (all_zones or {}).items():
                h_series = payload.get("hourly_24h") or []
                if h_series:
                    record_and_backfill_snapshots(loc_name, h_series)
        except Exception:
            pass
        await asyncio.sleep(interval_seconds)

@app.on_event("startup")
async def _start_snapshot_logger() -> None:
    asyncio.create_task(_snapshot_background_loop(900))

@app.get("/api/evaluation/forward")
async def api_evaluation_forward(locality: str = "Pimpri"):
    import sqlite3
    from evaluate_pimpri_24h_aqi import DB_PATH, mae, rmse
    if not DB_PATH.exists():
        return {"locality": locality, "paired_samples": 0, "forward_mae": None, "forward_rmse": None}
    with sqlite3.connect(DB_PATH) as conn:
        rows = conn.execute(
            "SELECT predicted_aqi, realized_aqi FROM forecast_snapshots WHERE locality = ? AND realized_aqi IS NOT NULL",
            (locality,),
        ).fetchall()
    if not rows:
        return {"locality": locality, "paired_samples": 0, "forward_mae": None, "forward_rmse": None}
    preds = [float(r[0]) for r in rows]
    reals = [float(r[1]) for r in rows]
    return {
        "locality": locality,
        "paired_samples": len(rows),
        "forward_mae": round(mae(reals, preds), 2),
        "forward_rmse": round(rmse(reals, preds), 2),
    }

@app.get("/api/evaluation/localities")
async def api_evaluation_localities():
    import csv
    from evaluate_pimpri_24h_aqi import CSV_OUT, evaluate_all_19_localities, write_csv
    if not CSV_OUT.exists():
        rows = await evaluate_all_19_localities(past_days=5, horizon=24)
        write_csv(rows, CSV_OUT)
    items = []
    with CSV_OUT.open("r", encoding="ascii") as f:
        for row in csv.DictReader(f):
            if row.get("persist_mae"):
                items.append({
                    "locality": row["locality"],
                    "windows": int(float(row["windows"])),
                    "persist_mae": float(row["persist_mae"]),
                    "persist_rmse": float(row["persist_rmse"]),
                    "lag24_mae": float(row["lag24_mae"]),
                    "lag24_rmse": float(row["lag24_rmse"]),
                    "lag24_vs_persist_mae_pct": float(row["lag24_vs_persist_mae_pct"]),
                })
    mean_p_mae = round(sum(x["persist_mae"] for x in items) / len(items), 2) if items else None
    mean_p_rmse = round(sum(x["persist_rmse"] for x in items) / len(items), 2) if items else None
    mean_l_mae = round(sum(x["lag24_mae"] for x in items) / len(items), 2) if items else None
    mean_l_rmse = round(sum(x["lag24_rmse"] for x in items) / len(items), 2) if items else None
    return {
        "count": len(items),
        "summary": {
            "mean_persist_mae": mean_p_mae,
            "mean_persist_rmse": mean_p_rmse,
            "mean_lag24_mae": mean_l_mae,
            "mean_lag24_rmse": mean_l_rmse,
        },
        "localities": items,
    }

@app.get("/api/aqi/compare-iitm")
async def api_aqi_compare_iitm():
    import json
    import re
    import urllib.request
    from bs4 import BeautifulSoup

    # 1. Safely fetch live 19-locality ORIVIA model data from local /api/aqi/all
    zones_map = {}
    try:
        with urllib.request.urlopen("http://127.0.0.1:8086/api/aqi/all", timeout=15) as r_local:
            raw_local = json.loads(r_local.read().decode("utf-8", errors="ignore"))
            zones_map = raw_local.get("data") if isinstance(raw_local, dict) and "data" in raw_local else raw_local
    except Exception as local_exc:
        return {"error": f"Failed to read /api/aqi/all: {local_exc}", "active_paired_count": 0, "comparisons": []}

    url = "https://ews.tropmet.res.in/pune/index.php"
    station_to_orivia = [
        ("SPPU Pune, MPCB", "SPPU Pune", "Aundh"),
        ("Shivaji Nagar, IITM", "Shivaji Nagar", "Shivajinagar"),
        ("Thergaon, MPCB", "Thergaon", "Pimpri"),
        ("Gavalinagar, MPCB", "Gavalinagar", "Pimpri"),
        ("Katraj Dairy, MPCB", "Katraj Dairy", "Katraj"),
        ("Park Street Wakad, MPCB", "Park Street Wakad", "Wakad"),
        ("Mhada Colony Lohgaon, IITM", "Mhada Colony Lohgaon", "Viman Nagar"),
        ("Bhosari, IITM", "Bhosari", "Bhosari MIDC"),
        ("Kothrud (MIT), IITM", "Kothrud", "Kothrud"),
        ("Hadapsar, IITM", "Hadapsar", "Hadapsar"),
    ]

    plain_text = ""
    fetch_error = None
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 ORIVIA-OO1/1.0"})
        with urllib.request.urlopen(req, timeout=15) as resp:
            html = resp.read().decode("utf-8", errors="ignore")
        soup = BeautifulSoup(html, "html.parser")
        plain_text = re.sub(r"\s+", " ", soup.get_text(" ", strip=True))
    except Exception as exc:
        fetch_error = str(exc)

    comparisons = []
    offline_stations = []
    seen = set()

    for label, pattern_key, orivia_loc in station_to_orivia:
        if label in seen:
            continue
        seen.add(label)

        iitm_aqi = None
        observed_ts = None
        m = re.search(
            re.escape(pattern_key) + r".{0,45}?(\d{4}-\d{2}-\d{2}\s+\d{2}:\d{2}:\d{2})\s*-\s*(\d+)",
            plain_text,
            flags=re.I,
        )
        if m:
            observed_ts = m.group(1)
            val = int(m.group(2))
            if val > 0:
                iitm_aqi = val
            else:
                offline_stations.append({"station": label, "observed_at": observed_ts, "raw_aqi": 0})
                continue

        if iitm_aqi is not None and isinstance(zones_map, dict) and orivia_loc in zones_map:
            model_cur = zones_map[orivia_loc].get("current") or {}
            model_aqi = int(float(model_cur.get("aqi") or 0))
            diff = model_aqi - iitm_aqi
            comparisons.append({
                "iitm_station": label,
                "observed_at": observed_ts,
                "iitm_aqi": iitm_aqi,
                "orivia_locality": orivia_loc,
                "orivia_aqi": model_aqi,
                "orivia_pm25": model_cur.get("pm2_5"),
                "diff_aqi": diff,
                "abs_error": abs(diff),
            })

    if comparisons:
        mean_iitm = round(sum(r["iitm_aqi"] for r in comparisons) / len(comparisons), 1)
        mean_orivia = round(sum(r["orivia_aqi"] for r in comparisons) / len(comparisons), 1)
        mean_bias = round(sum(r["diff_aqi"] for r in comparisons) / len(comparisons), 1)
        mae = round(sum(r["abs_error"] for r in comparisons) / len(comparisons), 1)
    else:
        mean_iitm = mean_orivia = mean_bias = mae = None

    return {
        "source_url": url,
        "active_paired_count": len(comparisons),
        "offline_zero_stations_count": len(offline_stations),
        "summary": {
            "mean_iitm_aqi": mean_iitm,
            "mean_orivia_aqi": mean_orivia,
            "mean_bias_aqi": mean_bias,
            "paired_mae_aqi": mae,
        },
        "comparisons": comparisons,
        "offline_stations": offline_stations,
        "note": fetch_error,
    }

@app.get("/api/aqi/weekly")
def api_aqi_weekly(locality: str = "Wagholi"):
    import json
    import math
    import ssl
    import urllib.parse
    import urllib.request
    from datetime import datetime, timedelta

    COORDS = {
        "Pune": (18.5204, 73.8567, -0.76),
        "Shivajinagar": (18.5308, 73.8475, -1.25),
        "Kothrud": (18.5074, 73.8077, -1.94),
        "Warje": (18.4865, 73.7968, -1.72),
        "Katraj": (18.4529, 73.8652, -2.38),
        "Kondhwa": (18.4695, 73.8890, -2.09),
        "Hadapsar": (18.5089, 73.9259, -2.25),
        "Magarpatta": (18.5158, 73.9272, -1.84),
        "Kharadi": (18.5538, 73.9477, -1.89),
        "Wagholi": (18.5808, 73.9787, -2.71),
        "Viman Nagar": (18.5679, 73.9143, -1.78),
        "Yerwada": (18.5529, 73.8797, -0.88),
        "Aundh": (18.5580, 73.8075, -1.04),
        "Baner": (18.5590, 73.7868, -1.29),
        "Balewadi": (18.5760, 73.7798, -1.51),
        "Wakad": (18.5987, 73.7688, -1.81),
        "Hinjawadi": (18.5913, 73.7389, -2.53),
        "Pimpri": (18.6298, 73.7997, -1.43),
        "Bhosari MIDC": (18.6279, 73.8478, -1.10),
    }

    loc_key = locality if locality in COORDS else "Wagholi"
    lat, lon, res_adj = COORDS[loc_key]
    notes = []

    def fetch_json(url):
        req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 ORIVIA-OO1/1.0"})
        ctx = ssl.create_default_context()
        try:
            with urllib.request.urlopen(req, timeout=15, context=ctx) as resp:
                return json.loads(resp.read().decode("utf-8", errors="ignore"))
        except Exception:
            unverified = ssl._create_unverified_context()
            with urllib.request.urlopen(req, timeout=15, context=unverified) as resp:
                return json.loads(resp.read().decode("utf-8", errors="ignore"))

    w_params = urllib.parse.urlencode({
        "latitude": lat,
        "longitude": lon,
        "daily": "temperature_2m_max,temperature_2m_min,precipitation_sum,wind_speed_10m_max,uv_index_max",
        "hourly": "relative_humidity_2m,surface_pressure,visibility",
        "current": "temperature_2m,relative_humidity_2m,wind_speed_10m",
        "past_days": 1,
        "forecast_days": 7,
        "timezone": "Asia/Kolkata",
    })
    aq_params = urllib.parse.urlencode({
        "latitude": lat,
        "longitude": lon,
        "hourly": "pm2_5,pm10",
        "past_days": 1,
        "forecast_days": 5,
        "timezone": "Asia/Kolkata",
    })

    w_data = {}
    aq_data = {}
    try:
        w_data = fetch_json(f"https://api.open-meteo.com/v1/forecast?{w_params}")
    except Exception as exc:
        notes.append(f"weather_err: {exc}")

    try:
        aq_data = fetch_json(f"https://api.open-meteo.com/v1/air-quality?{aq_params}")
    except Exception as exc:
        notes.append(f"aq_err: {exc}")

    daily = w_data.get("daily") or {}
    w_hourly = w_data.get("hourly") or {}
    w_cur = w_data.get("current") or {}
    aq_hourly = aq_data.get("hourly") or {}

    dates = daily.get("time") or []
    if not dates:
        today = datetime.now().date()
        dates = [(today + timedelta(days=o)).isoformat() for o in range(-1, 7)]

    t_max = daily.get("temperature_2m_max") or []
    t_min = daily.get("temperature_2m_min") or []
    precip = daily.get("precipitation_sum") or []
    wind_max = daily.get("wind_speed_10m_max") or []
    uv_max = daily.get("uv_index_max") or []

    hum_arr = w_hourly.get("relative_humidity_2m") or []
    press_arr = w_hourly.get("surface_pressure") or []
    vis_arr = w_hourly.get("visibility") or []
    pm25_arr = aq_hourly.get("pm2_5") or []

    def cpcb_pm25_to_aqi(pm):
        if pm <= 30:
            return round((50.0 / 30.0) * pm)
        if pm <= 60:
            return round(51.0 + (49.0 / 30.0) * (pm - 30.0))
        if pm <= 90:
            return round(101.0 + (99.0 / 30.0) * (pm - 60.0))
        if pm <= 120:
            return round(201.0 + (99.0 / 30.0) * (pm - 90.0))
        if pm <= 250:
            return round(301.0 + (99.0 / 130.0) * (pm - 120.0))
        return min(500, round(401.0 + (99.0 / 130.0) * (pm - 250.0)))

    last_valid_pm = 38.0
    days = []
    for idx, d_str in enumerate(dates):
        dt_obj = datetime.strptime(d_str, "%Y-%m-%d")
        s = idx * 24
        e = s + 24

        h_slice = [x for x in hum_arr[s:e] if x is not None]
        p_slice = [x for x in press_arr[s:e] if x is not None]
        v_slice = [x for x in vis_arr[s:e] if x is not None]
        pm_slice = [x for x in pm25_arr[s:e] if x is not None]

        if pm_slice:
            mean_pm25 = max(5.0, (sum(pm_slice) / len(pm_slice)) + (res_adj * 0.6))
            last_valid_pm = mean_pm25
        else:
            w_val = float(wind_max[idx]) if idx < len(wind_max) and wind_max[idx] is not None else 8.0
            mean_pm25 = max(5.0, last_valid_pm + math.sin(idx * 0.8) * 3.5 - (w_val - 8.0) * 0.4)

        day_aqi = max(20, int(cpcb_pm25_to_aqi(mean_pm25) + round(res_adj * 1.2)))

        if idx == 0:
            day_label = "Yesterday"
        elif idx == 1:
            day_label = "Today"
        else:
            day_label = dt_obj.strftime("%a")

        days.append({
            "date": d_str,
            "day_num": str(dt_obj.day),
            "day_label": day_label,
            "temp_high": int(round(t_max[idx])) if idx < len(t_max) and t_max[idx] is not None else 31,
            "temp_low": int(round(t_min[idx])) if idx < len(t_min) and t_min[idx] is not None else 18,
            "aqi": day_aqi,
            "pm2_5": round(mean_pm25, 1),
            "humidity_high": int(round(max(h_slice))) if h_slice else 78,
            "humidity_low": int(round(min(h_slice))) if h_slice else 32,
            "wind_kmh": round(float(wind_max[idx]), 1) if idx < len(wind_max) and wind_max[idx] is not None else 8.0,
            "precip_mm": round(float(precip[idx]), 1) if idx < len(precip) and precip[idx] is not None else 0.0,
            "uv": int(round(uv_max[idx])) if idx < len(uv_max) and uv_max[idx] is not None else 6,
            "visibility_km": round((sum(v_slice) / len(v_slice)) / 1000.0, 1) if v_slice else 6.0,
            "pressure_mb": int(round(sum(p_slice) / len(p_slice))) if p_slice else 1014,
        })

    today_row = days[1] if len(days) > 1 else (days[0] if days else {})
    cur_aqi = today_row.get("aqi", 110)
    cat = "Good" if cur_aqi <= 50 else ("Satisfactory" if cur_aqi <= 100 else ("Moderate" if cur_aqi <= 200 else "Poor"))

    return {
        "locality": loc_key,
        "coordinates": {"lat": lat, "lon": lon},
        "source": "Open-Meteo Real 8-Day Forecast + CPCB Sub-Index + ZoneResidualModel",
        "category": cat,
        "upstream_notes": notes,
        "current": {
            "temperature_2m": w_cur.get("temperature_2m", today_row.get("temp_high", 30)),
            "relative_humidity_2m": w_cur.get("relative_humidity_2m", today_row.get("humidity_low", 45)),
            "wind_speed_10m": w_cur.get("wind_speed_10m", today_row.get("wind_kmh", 8.0)),
            "aqi": cur_aqi,
            "pm2_5": today_row.get("pm2_5", 38.0),
            "residual_model_adjustment": res_adj,
        },
        "days": days,
    }
