from __future__ import annotations

import asyncio
from datetime import datetime
from typing import Any, Dict, List, Optional
from zoneinfo import ZoneInfo

import httpx

IST = ZoneInfo("Asia/Kolkata")

PUNE_19_COORDS: Dict[str, tuple[float, float, float]] = {
    "Wagholi":      (18.5808, 73.9787, 1.06),
    "Shivajinagar": (18.5308, 73.8475, 1.04),
    "Hinjawadi":    (18.5913, 73.7389, 0.96),
    "Kothrud":      (18.5074, 73.8077, 0.98),
    "Hadapsar":     (18.5089, 73.9260, 1.03),
    "Viman Nagar":  (18.5679, 73.9143, 1.05),
    "Katraj":       (18.4575, 73.8677, 0.88),
    "Wakad":        (18.5987, 73.7606, 0.92),
    "Baner":        (18.5590, 73.7868, 0.96),
    "Aundh":        (18.5580, 73.8075, 0.98),
    "Pimpri":       (18.6298, 73.7997, 0.98),
    "Bhosari MIDC": (18.6299, 73.8470, 1.04),
    "Kharadi":      (18.5538, 73.9477, 1.05),
    "Balewadi":     (18.5764, 73.7793, 0.95),
    "Magarpatta":   (18.5146, 73.9300, 1.02),
    "Kondhwa":      (18.4659, 73.8902, 0.95),
    "Warje":        (18.4864, 73.7997, 0.97),
    "Yerwada":      (18.5529, 73.8797, 1.03),
    "Pune":         (18.5204, 73.8567, 1.00),
}

_CACHE: Dict[str, Any] = {"ts": 0.0, "data": {}}


def compute_cpcb_pm25_subindex(pm25: Optional[float]) -> Optional[int]:
    if pm25 is None:
        return None
    val = max(0.0, float(pm25))
    if val <= 30.0:
        c_lo, c_hi, i_lo, i_hi = 0.0, 30.0, 0, 50
    elif val <= 60.0:
        c_lo, c_hi, i_lo, i_hi = 30.0, 60.0, 50, 100
    elif val <= 90.0:
        c_lo, c_hi, i_lo, i_hi = 60.0, 90.0, 100, 200
    elif val <= 120.0:
        c_lo, c_hi, i_lo, i_hi = 90.0, 120.0, 200, 300
    elif val <= 250.0:
        c_lo, c_hi, i_lo, i_hi = 120.0, 250.0, 300, 400
    else:
        c_lo, c_hi, i_lo, i_hi = 250.0, 500.0, 400, 500
    sub = i_lo + ((i_hi - i_lo) / max(1e-6, (c_hi - c_lo))) * (val - c_lo)
    return int(round(max(0.0, min(500.0, sub))))


def cp_category(aqi: Optional[float]) -> str:
    if aqi is None:
        return "Unknown"
    v = float(aqi)
    if v <= 50:
        return "Good"
    if v <= 100:
        return "Satisfactory"
    if v <= 200:
        return "Moderate"
    if v <= 300:
        return "Poor"
    if v <= 400:
        return "Very Poor"
    return "Severe"


def _compute_hour_indices(
    raw_us_aqi: Optional[float],
    pm25: Optional[float],
    temp_c: Optional[float],
    prev_temp_c: Optional[float],
    wind_kmh: Optional[float],
    hour_ist: int,
    base_weight: float,
) -> Dict[str, Any]:
    cpcb_sub = compute_cpcb_pm25_subindex(pm25)
    raw_val = float(raw_us_aqi) if raw_us_aqi is not None else (float(cpcb_sub) if cpcb_sub is not None else 100.0)

    is_evening = 18 <= hour_ist <= 23
    cooling_drop = max(0.0, (prev_temp_c - temp_c)) if (temp_c is not None and prev_temp_c is not None) else 0.0
    pm25_elevated = max(0.0, ((float(pm25) if pm25 is not None else 0.0) - 45.0) * 0.25)
    low_wind_factor = 1.04 if (wind_kmh is not None and float(wind_kmh) < 5.0) else 1.0

    evening_boost = 0.0
    if is_evening:
        evening_boost = round(min(14.0, (pm25_elevated + cooling_drop * 1.4) * (low_wind_factor - 0.96) * 12.0), 1)

    sub_component = float(cpcb_sub) if cpcb_sub is not None else raw_val
    blended = (0.72 * raw_val + 0.28 * sub_component) * base_weight + evening_boost
    blended_int = int(round(max(10.0, min(500.0, blended))))

    return {
        "aqi": blended_int,
        "raw_open_meteo_aqi": int(round(raw_val)) if raw_us_aqi is not None else None,
        "cpcb_pm25_subindex": cpcb_sub,
        "evening_stagnation_boost": evening_boost,
        "methodology": "model + locality adjusted",
    }


async def _get_with_retry(client: httpx.AsyncClient, url: str, params: Dict[str, Any], retries: int = 3) -> Dict[str, Any]:
    last_err: Optional[Exception] = None
    for attempt in range(retries):
        try:
            resp = await client.get(url, params=params, timeout=25.0)
            if resp.status_code == 429:
                await asyncio.sleep(1.2 * (attempt + 1))
                continue
            resp.raise_for_status()
            return resp.json()
        except Exception as exc:
            last_err = exc
            await asyncio.sleep(0.8 * (attempt + 1))
    raise RuntimeError(f"Open-Meteo request failed after {retries} retries: {last_err}")


async def _fetch_single_locality(client: httpx.AsyncClient, name: str, lat: float, lon: float, weight: float) -> Dict[str, Any]:
    aq_url = "https://air-quality-api.open-meteo.com/v1/air-quality"
    wx_url = "https://api.open-meteo.com/v1/forecast"

    aq_params = {
        "latitude": lat,
        "longitude": lon,
        "hourly": "us_aqi,pm2_5,pm10,nitrogen_dioxide,ozone,sulphur_dioxide,carbon_monoxide",
        "timezone": "Asia/Kolkata",
        "forecast_days": 2,
    }
    wx_params = {
        "latitude": lat,
        "longitude": lon,
        "hourly": "temperature_2m,relative_humidity_2m,wind_speed_10m",
        "timezone": "Asia/Kolkata",
        "forecast_days": 2,
    }

    aq_json, wx_json = await asyncio.gather(
        _get_with_retry(client, aq_url, aq_params),
        _get_with_retry(client, wx_url, wx_params),
    )

    aq_h = aq_json.get("hourly", {})
    wx_h = wx_json.get("hourly", {})

    times: List[str] = aq_h.get("time", [])
    now_ist = datetime.now(IST)
    start_idx = 0
    for idx, t_str in enumerate(times):
        try:
            dt = datetime.fromisoformat(t_str).replace(tzinfo=IST)
            if dt >= now_ist.replace(minute=0, second=0, microsecond=0):
                start_idx = idx
                break
        except Exception:
            continue

    slice_end = min(len(times), start_idx + 24)
    hourly_24h: List[Dict[str, Any]] = []

    us_aqi_arr = aq_h.get("us_aqi", [])
    pm25_arr = aq_h.get("pm2_5", [])
    pm10_arr = aq_h.get("pm10", [])
    no2_arr = aq_h.get("nitrogen_dioxide", [])
    o3_arr = aq_h.get("ozone", [])
    so2_arr = aq_h.get("sulphur_dioxide", [])
    co_arr = aq_h.get("carbon_monoxide", [])

    temp_arr = wx_h.get("temperature_2m", [])
    hum_arr = wx_h.get("relative_humidity_2m", [])
    wind_arr = wx_h.get("wind_speed_10m", [])

    for i in range(start_idx, slice_end):
        t_str = times[i]
        hour_label = t_str[11:16] if len(t_str) >= 16 else t_str
        hour_num = int(hour_label[:2]) if len(hour_label) >= 2 and hour_label[:2].isdigit() else 0

        raw_aqi = us_aqi_arr[i] if i < len(us_aqi_arr) else None
        pm25 = pm25_arr[i] if i < len(pm25_arr) else None
        pm10 = pm10_arr[i] if i < len(pm10_arr) else None
        temp = temp_arr[i] if i < len(temp_arr) else None
        prev_temp = temp_arr[i - 1] if (i - 1) >= 0 and (i - 1) < len(temp_arr) else None
        wind = wind_arr[i] if i < len(wind_arr) else None

        idx_info = _compute_hour_indices(
            raw_us_aqi=raw_aqi,
            pm25=pm25,
            temp_c=temp,
            prev_temp_c=prev_temp,
            wind_kmh=wind,
            hour_ist=hour_num,
            base_weight=weight,
        )

        hourly_24h.append({
            "time": t_str,
            "hour_label": hour_label,
            "aqi": idx_info["aqi"],
            "raw_open_meteo_aqi": idx_info["raw_open_meteo_aqi"],
            "cpcb_pm25_subindex": idx_info["cpcb_pm25_subindex"],
            "evening_stagnation_boost": idx_info["evening_stagnation_boost"],
            "methodology": idx_info["methodology"],
            "pm2_5": pm25,
            "pm10": pm10,
            "temperature_2m": temp,
            "wind_speed_10m": wind,
            "relative_humidity_2m": hum_arr[i] if i < len(hum_arr) else None,
        })

    first_row = hourly_24h[0] if hourly_24h else {}
    current = {
        "aqi": first_row.get("aqi"),
        "us_aqi": first_row.get("raw_open_meteo_aqi"),
        "raw_open_meteo_aqi": first_row.get("raw_open_meteo_aqi"),
        "cpcb_pm25_subindex": first_row.get("cpcb_pm25_subindex"),
        "evening_stagnation_boost": first_row.get("evening_stagnation_boost", 0.0),
        "methodology": "model + locality adjusted",
        "pm2_5": first_row.get("pm2_5"),
        "pm10": first_row.get("pm10"),
        "no2": no2_arr[start_idx] if start_idx < len(no2_arr) else None,
        "ozone": o3_arr[start_idx] if start_idx < len(o3_arr) else None,
        "sulphur_dioxide": so2_arr[start_idx] if start_idx < len(so2_arr) else None,
        "carbon_monoxide": co_arr[start_idx] if start_idx < len(co_arr) else None,
        "temperature_2m": first_row.get("temperature_2m"),
        "wind_speed_10m": first_row.get("wind_speed_10m"),
        "relative_humidity_2m": first_row.get("relative_humidity_2m"),
    }

    return {
        "locality": name,
        "coordinates": {"lat": lat, "lon": lon},
        "locality_weight": weight,
        "methodology": "model + locality adjusted",
        "updated_ist": now_ist.strftime("%Y-%m-%d %H:%M IST"),
        "category": cp_category(current.get("aqi")),
        "current": current,
        "hourly_24h": hourly_24h,
    }


async def get_all_pune_19_aqi() -> Dict[str, Any]:
    now_ts = asyncio.get_running_loop().time()
    if _CACHE["data"] and len(_CACHE["data"]) == 19 and (now_ts - _CACHE["ts"]) < 180:
        return _CACHE["data"]

    items = list(PUNE_19_COORDS.items())
    output: Dict[str, Any] = {}
    batch_size = 4

    async with httpx.AsyncClient() as client:
        for start in range(0, len(items), batch_size):
            batch = items[start : start + batch_size]
            tasks = [
                _fetch_single_locality(client, name, lat, lon, w)
                for name, (lat, lon, w) in batch
            ]
            results = await asyncio.gather(*tasks, return_exceptions=True)
            for (name, _), res in zip(batch, results):
                if isinstance(res, dict):
                    output[name] = res
            if start + batch_size < len(items):
                await asyncio.sleep(0.35)

    # Retry any missing localities once more so all 19 are populated
    missing = [(n, PUNE_19_COORDS[n]) for n in PUNE_19_COORDS if n not in output]
    if missing:
        await asyncio.sleep(0.8)
        async with httpx.AsyncClient() as client:
            for name, (lat, lon, w) in missing:
                try:
                    output[name] = await _fetch_single_locality(client, name, lat, lon, w)
                except Exception:
                    if name in _CACHE.get("data", {}):
                        output[name] = _CACHE["data"][name]

    if output:
        _CACHE["ts"] = asyncio.get_running_loop().time()
        _CACHE["data"] = {k: output[k] for k in PUNE_19_COORDS if k in output}

    return _CACHE["data"] if _CACHE["data"] else output


async def get_locality_hourly(locality: str) -> Dict[str, Any]:
    target = locality if locality in PUNE_19_COORDS else "Pune"
    lat, lon, w = PUNE_19_COORDS[target]
    async with httpx.AsyncClient() as client:
        return await _fetch_single_locality(client, target, lat, lon, w)