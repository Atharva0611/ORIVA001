import asyncio
import os
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import httpx

try:
    from dotenv import load_dotenv
    for env_p in (
        Path(__file__).resolve().parent.parent / ".env",
        Path(__file__).resolve().parent / ".env",
    ):
        if env_p.exists():
            load_dotenv(env_p, override=False)
except Exception:
    pass

LOCATIONS: Dict[str, Dict[str, Any]] = {
    "pune": {"name": "Pune", "region": "Pune, India", "lat": 18.5204, "lon": 73.8567, "station": "Pune Regional Node", "factor": 1.00},
    "wagholi": {"name": "Wagholi", "region": "Pune, India", "lat": 18.5808, "lon": 73.9786, "station": "Wagholi Corridor Node", "factor": 0.94},
    "bhosari midc": {"name": "Bhosari MIDC", "region": "PCMC, Pune, India", "lat": 18.6298, "lon": 73.8477, "station": "Bhosari Industrial Node", "factor": 1.14},
    "shivajinagar": {"name": "Shivajinagar", "region": "Pune, India", "lat": 18.5308, "lon": 73.8475, "station": "Shivajinagar CPCB Node", "factor": 1.02},
    "kharadi": {"name": "Kharadi", "region": "Pune, India", "lat": 18.5515, "lon": 73.9350, "station": "Kharadi IT & River Node", "factor": 0.98},
    "fc road": {"name": "FC Road", "region": "Pune, India", "lat": 18.5224, "lon": 73.8415, "station": "FC Road Traffic Node", "factor": 1.03},
    "pashan": {"name": "Pashan", "region": "Pune, India", "lat": 18.5362, "lon": 73.7898, "station": "Pashan Hill & Research Node", "factor": 0.91},
    "kothrud": {"name": "Kothrud", "region": "Pune, India", "lat": 18.5074, "lon": 73.8077, "station": "Kothrud West Node", "factor": 0.97},
    "hadapsar": {"name": "Hadapsar", "region": "Pune, India", "lat": 18.5089, "lon": 73.9260, "station": "Hadapsar East Node", "factor": 1.06},
    "wakad": {"name": "Wakad", "region": "PCMC, Pune, India", "lat": 18.5987, "lon": 73.7603, "station": "Wakad Highway Node", "factor": 1.05},
    "chakan midc": {"name": "Chakan MIDC", "region": "Pune, India", "lat": 18.7606, "lon": 73.8636, "station": "Chakan Industrial Belt", "factor": 1.16},
    "delhi": {"name": "Delhi", "region": "NCT, India", "lat": 28.6139, "lon": 77.2090, "station": "Delhi Central Node", "factor": 1.00},
    "mumbai": {"name": "Mumbai", "region": "Maharashtra, India", "lat": 19.0760, "lon": 72.8777, "station": "Mumbai Coastal Node", "factor": 1.00},
    "bengaluru": {"name": "Bengaluru", "region": "Karnataka, India", "lat": 12.9716, "lon": 77.5946, "station": "Bengaluru Central Node", "factor": 1.00},
    "hyderabad": {"name": "Hyderabad", "region": "Telangana, India", "lat": 17.3850, "lon": 78.4867, "station": "Hyderabad Central Node", "factor": 1.00},
    "kolkata": {"name": "Kolkata", "region": "West Bengal, India", "lat": 22.5726, "lon": 88.3639, "station": "Kolkata Metro Node", "factor": 1.00},
}

_CACHE: Dict[str, Tuple[float, Any]] = {}
CACHE_TTL_SECONDS = 300.0


def _cache_get(key: str) -> Optional[Any]:
    item = _CACHE.get(key)
    if not item:
        return None
    ts, val = item
    if (time.time() - ts) > CACHE_TTL_SECONDS:
        _CACHE.pop(key, None)
        return None
    return val


def _cache_set(key: str, val: Any) -> None:
    _CACHE[key] = (time.time(), val)


def _aqi_category(aqi: Optional[int]) -> str:
    if aqi is None:
        return "Moderate"
    if aqi <= 50:
        return "Good"
    if aqi <= 100:
        return "Moderate"
    if aqi <= 150:
        return "Unhealthy for Sensitive"
    if aqi <= 200:
        return "Unhealthy"
    if aqi <= 300:
        return "Very Unhealthy"
    return "Hazardous"


def _pm25_to_us_aqi(pm25: float) -> int:
    breakpoints = [
        (0.0, 12.0, 0, 50),
        (12.1, 35.4, 51, 100),
        (35.5, 55.4, 101, 150),
        (55.5, 150.4, 151, 200),
        (150.5, 250.4, 201, 300),
        (250.5, 500.4, 301, 500),
    ]
    c = max(0.0, float(pm25))
    for c_lo, c_hi, i_lo, i_hi in breakpoints:
        if c_lo <= c <= c_hi:
            return round(((i_hi - i_lo) / (c_hi - c_lo)) * (c - c_lo) + i_lo)
    return 500


def resolve_location(query: Optional[str], lat: Optional[float] = None, lon: Optional[float] = None) -> Dict[str, Any]:
    key = (query or "pune").strip().lower()
    if key in LOCATIONS:
        return dict(LOCATIONS[key], key=key)
    for k, meta in LOCATIONS.items():
        if k in key or meta["name"].lower() in key:
            return dict(meta, key=k)
    clean_name = (query or "Pune").strip().title()
    return {
        "key": key or "custom",
        "name": clean_name,
        "region": "India",
        "lat": lat if lat is not None else 18.5204,
        "lon": lon if lon is not None else 73.8567,
        "station": f"{clean_name} Monitoring Node",
        "factor": 1.00,
    }


async def _fetch_iqair_nearest(client: httpx.AsyncClient, lat: float, lon: float, api_key: str) -> Optional[Dict[str, Any]]:
    url = "https://api.airvisual.com/v2/nearest_city"
    resp = await client.get(url, params={"lat": lat, "lon": lon, "key": api_key})
    if resp.status_code != 200:
        return None
    payload = resp.json()
    if payload.get("status") != "success":
        return None
    data = payload.get("data") or {}
    current = data.get("current") or {}
    pollution = current.get("pollution") or {}
    weather = current.get("weather") or {}
    return {
        "city": data.get("city"),
        "state": data.get("state"),
        "country": data.get("country"),
        "aqius": pollution.get("aqius"),
        "mainus": pollution.get("mainus"),
        "temp_c": weather.get("tp"),
        "humidity": weather.get("hu"),
        "wind_kmh": round(float(weather.get("ws", 0.0)) * 3.6, 1) if weather.get("ws") is not None else None,
    }


async def _fetch_open_meteo(client: httpx.AsyncClient, lat: float, lon: float) -> Dict[str, Any]:
    aq_url = "https://air-quality-api.open-meteo.com/v1/air-quality"
    wx_url = "https://api.open-meteo.com/v1/forecast"

    aq_resp, wx_resp = await asyncio.gather(
        client.get(aq_url, params={
            "latitude": lat,
            "longitude": lon,
            "hourly": "pm2_5,pm10,us_aqi",
            "past_hours": 12,
            "forecast_hours": 12,
            "timezone": "Asia/Kolkata",
        }),
        client.get(wx_url, params={
            "latitude": lat,
            "longitude": lon,
            "current": "temperature_2m,relative_humidity_2m,wind_speed_10m,precipitation_probability",
            "hourly": "temperature_2m,relative_humidity_2m,wind_speed_10m,precipitation_probability",
            "past_hours": 12,
            "forecast_hours": 12,
            "timezone": "Asia/Kolkata",
        }),
    )

    hourly_series: List[Dict[str, Any]] = []
    current_wx: Dict[str, Any] = {}

    if wx_resp.status_code == 200:
        current_wx = (wx_resp.json().get("current") or {})

    if aq_resp.status_code == 200:
        aq_h = (aq_resp.json().get("hourly") or {})
        wx_h = (wx_resp.json().get("hourly") or {}) if wx_resp.status_code == 200 else {}
        times = aq_h.get("time") or []
        pm25_list = aq_h.get("pm2_5") or []
        aqi_list = aq_h.get("us_aqi") or []
        temp_list = wx_h.get("temperature_2m") or []
        wind_list = wx_h.get("wind_speed_10m") or []
        hum_list = wx_h.get("relative_humidity_2m") or []

        now_str = datetime.now().strftime("%Y-%m-%dT%H:00")
        for idx, t in enumerate(times):
            pm_val = pm25_list[idx] if idx < len(pm25_list) and pm25_list[idx] is not None else 24.0
            aqi_val = aqi_list[idx] if idx < len(aqi_list) and aqi_list[idx] is not None else _pm25_to_us_aqi(pm_val)
            t_val = temp_list[idx] if idx < len(temp_list) and temp_list[idx] is not None else current_wx.get("temperature_2m", 25.0)
            w_val = wind_list[idx] if idx < len(wind_list) and wind_list[idx] is not None else current_wx.get("wind_speed_10m", 10.0)
            h_val = hum_list[idx] if idx < len(hum_list) and hum_list[idx] is not None else current_wx.get("relative_humidity_2m", 55)
            label = t.split("T")[-1] if "T" in str(t) else str(t)
            hourly_series.append({
                "time": t,
                "label": label,
                "aqi": int(round(float(aqi_val))),
                "pm25": round(float(pm_val), 1),
                "temp_c": round(float(t_val), 1),
                "wind_kmh": round(float(w_val), 1),
                "humidity": int(round(float(h_val))),
                "is_now": str(t).startswith(now_str[:13]),
            })

    return {
        "hourly": hourly_series,
        "temp_c": current_wx.get("temperature_2m"),
        "humidity": current_wx.get("relative_humidity_2m"),
        "wind_kmh": current_wx.get("wind_speed_10m"),
        "rain_chance": current_wx.get("precipitation_probability", 10),
    }


async def get_location_telemetry(query: Optional[str] = "Pune", lat: Optional[float] = None, lon: Optional[float] = None) -> Dict[str, Any]:
    loc = resolve_location(query, lat, lon)
    cache_key = f"loc:{loc['key']}:{round(loc['lat'], 3)}:{round(loc['lon'], 3)}"
    cached = _cache_get(cache_key)
    if cached:
        return cached

    api_key = (os.getenv("IQAIR_API_KEY") or os.getenv("AIRVISUAL_API_KEY") or "").strip()
    iqair_data: Optional[Dict[str, Any]] = None

    async with httpx.AsyncClient(timeout=12.0) as client:
        if api_key:
            try:
                anchor_lat, anchor_lon = (
                    (18.5204, 73.8567)
                    if loc["key"] in LOCATIONS and loc["key"] not in {"delhi", "mumbai", "bengaluru", "hyderabad", "kolkata"}
                    else (loc["lat"], loc["lon"])
                )
                iqair_data = await _fetch_iqair_nearest(client, anchor_lat, anchor_lon, api_key)
            except Exception:
                iqair_data = None
        try:
            meteo_data = await _fetch_open_meteo(client, loc["lat"], loc["lon"])
        except Exception:
            meteo_data = {"hourly": [], "temp_c": 26.0, "humidity": 52, "wind_kmh": 11.0, "rain_chance": 10}

    hourly = meteo_data.get("hourly") or []
    now_point = next((pt for pt in hourly if pt.get("is_now")), None) or (hourly[len(hourly) // 2] if hourly else None)

    if iqair_data and iqair_data.get("aqius") is not None:
        base_aqi = int(iqair_data["aqius"])
        source_label = "IQAir + Open-Meteo"
    elif now_point and now_point.get("aqi") is not None:
        base_aqi = int(now_point["aqi"])
        source_label = "Open-Meteo CAMS"
    else:
        base_aqi = 76
        source_label = "Open-Meteo Fallback"

    raw_station_aqi = base_aqi
    adjusted_aqi = max(12, int(round(base_aqi * float(loc.get("factor", 1.0)))))
    scale = adjusted_aqi / max(1, base_aqi)

    adjusted_hourly = []
    for pt in hourly:
        adjusted_hourly.append({
            **pt,
            "raw_aqi": pt["aqi"],
            "aqi": max(10, int(round(pt["aqi"] * scale))),
            "pm25": round(pt["pm25"] * scale, 1),
        })

    temp_c = (
        iqair_data.get("temp_c")
        if (iqair_data and iqair_data.get("temp_c") is not None)
        else (meteo_data.get("temp_c") if meteo_data.get("temp_c") is not None else (now_point["temp_c"] if now_point else 26.0))
    )
    humidity = (
        iqair_data.get("humidity")
        if (iqair_data and iqair_data.get("humidity") is not None)
        else (meteo_data.get("humidity") if meteo_data.get("humidity") is not None else 52)
    )
    wind_kmh = (
        iqair_data.get("wind_kmh")
        if (iqair_data and iqair_data.get("wind_kmh") is not None)
        else (meteo_data.get("wind_kmh") if meteo_data.get("wind_kmh") is not None else 11.0)
    )
    rain_chance = meteo_data.get("rain_chance", 10)

    payload: Dict[str, Any] = {
        "location": loc["name"],
        "region": loc["region"],
        "display_name": f"{loc['name']}, {loc['region']}",
        "lat": loc["lat"],
        "lon": loc["lon"],
        "station": loc["station"],
        "dominant_pollutant": "PM2.5",
        "standard": "CPCB",
        "category": _aqi_category(adjusted_aqi),
        "raw_station_aqi": raw_station_aqi,
        "hyperlocal_adjusted_aqi": adjusted_aqi,
        "aqi": adjusted_aqi,
        "pm25": adjusted_hourly[len(adjusted_hourly) // 2]["pm25"] if adjusted_hourly else round(adjusted_aqi * 0.42, 1),
        "temp_c": round(float(temp_c), 1),
        "humidity": int(round(float(humidity))),
        "wind_kmh": round(float(wind_kmh), 1),
        "rain_chance": int(round(float(rain_chance if rain_chance is not None else 10))),
        "uv_index": 5,
        "primary_source": source_label,
        "iqair_active": bool(api_key and iqair_data is not None),
        "hourly_24h": adjusted_hourly,
        "updated_at": datetime.now(timezone.utc).isoformat(),
    }
    _cache_set(cache_key, payload)
    return payload


async def get_all_map_nodes() -> Dict[str, Any]:
    cache_key = "map:all_nodes"
    cached = _cache_get(cache_key)
    if cached:
        return cached

    nodes = await asyncio.gather(*(
        get_location_telemetry(meta["name"], meta["lat"], meta["lon"])
        for meta in LOCATIONS.values()
    ))
    formatted = [
        {
            "id": key,
            "name": tel["location"],
            "region": tel["region"],
            "station": tel["station"],
            "lat": tel["lat"],
            "lon": tel["lon"],
            "aqi": tel["hyperlocal_adjusted_aqi"],
            "raw_station_aqi": tel["raw_station_aqi"],
            "pm25": tel["pm25"],
            "temp_c": tel["temp_c"],
            "wind_kmh": tel["wind_kmh"],
            "category": tel["category"],
            "dominant_pollutant": tel["dominant_pollutant"],
            "primary_source": tel["primary_source"],
        }
        for key, tel in zip(LOCATIONS.keys(), nodes)
    ]
    result = {"count": len(formatted), "nodes": formatted, "stations": formatted}
    _cache_set(cache_key, result)
    return result
