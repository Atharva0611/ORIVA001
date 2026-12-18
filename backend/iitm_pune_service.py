from __future__ import annotations
import asyncio, html, math, re, time
from datetime import datetime, timedelta, timezone
import httpx

IST = timezone(timedelta(hours=5, minutes=30))
IITM_URL = "https://ews.tropmet.res.in/pune/index.php"
CACHE_TTL = 900          # 15 minutes
STALE_HOURS = 30.0       # Keeps afternoon 16:00 IST IITM/MPCB updates active overnight
_CACHE: tuple[float, dict[str, dict]] | None = None

# 13 Target Pune & PCMC Localities
PUNE_COORDS: dict[str, tuple[float, float]] = {
    "Wagholi": (18.5808, 73.9787), "Shivajinagar": (18.5308, 73.8475),
    "Hinjawadi": (18.5913, 73.7389), "Kothrud": (18.5074, 73.8077),
    "Hadapsar": (18.5089, 73.9259), "Viman Nagar": (18.5679, 73.9143),
    "Katraj": (18.4529, 73.8652), "Wakad": (18.5987, 73.7688),
    "Baner": (18.5590, 73.7868), "Aundh": (18.5580, 73.8075),
    "Pimpri": (18.6298, 73.7997), "Bhosari MIDC": (18.6386, 73.8478),
    "Kharadi": (18.5512, 73.9350),
    "Balewadi": (18.5765, 73.7787),
    "Magarpatta": (18.5158, 73.9272),
    "Kondhwa": (18.4771, 73.8907),
    "Warje": (18.4867, 73.8037),
    "Yerwada": (18.5529, 73.8797),
    "Pune": (18.5204, 73.8567),
}

# All 16 Official IITM & MPCB stations listed on ews.tropmet.res.in/pune/index.php
IITM_STATIONS: list[tuple[str, float, float]] = [
    ("Shivaji Nagar, IITM", 18.5308, 73.8475),
    ("Mhada Colony Lohgaon, IITM", 18.5993, 73.9245),
    ("Katraj Dairy, MPCB", 18.4575, 73.8508),
    ("SPPU Pune, MPCB", 18.5529, 73.8246),
    ("Gavalinagar, MPCB", 18.6298, 73.8425),
    ("Park Street Wakad, MPCB", 18.5987, 73.7688),
    ("Thergaon, MPCB", 18.6095, 73.7764),
    ("Pashan, IITM", 18.5362, 73.8056),
    ("Alandi, IITM", 18.6770, 73.8986),
    ("Katraj, IITM", 18.4529, 73.8652),
    ("Hadapsar, IITM", 18.5089, 73.9259),
    ("Bhosari, IITM", 18.6386, 73.8478),
    ("Nigadi, IITM", 18.6517, 73.7707),
    ("Bhumkar Chowk, IITM", 18.6031, 73.7518),
    ("Kothrud (MIT), IITM", 18.5180, 73.8152),
    ("Karve Road, MPCB", 18.5042, 73.8265),
]

PUNE_LUR: dict[str, float] = {
    "Bhosari MIDC": 0.16, "Hadapsar": 0.10, "Wagholi": 0.09,
    "Pimpri": 0.08, "Viman Nagar": 0.07, "Shivajinagar": 0.05,
    "Kharadi": 0.08,
    "Balewadi": -0.03,
    "Magarpatta": 0.06,
    "Kondhwa": 0.05,
    "Warje": -0.04,
    "Yerwada": 0.07,
    "Pune": 0.04, "Hinjawadi": 0.02, "Wakad": -0.02,
    "Baner": -0.04, "Aundh": -0.05, "Kothrud": -0.07, "Katraj": -0.10,
}

def _indian_aqi_category(aqi: int | float | None) -> str:
    if aqi is None:
        return "Unknown"
    if aqi <= 50: return "Good"
    if aqi <= 100: return "Satisfactory"
    if aqi <= 200: return "Moderate"
    if aqi <= 300: return "Poor"
    if aqi <= 400: return "Very Poor"
    return "Severe"

def _haversine_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp, dl = math.radians(lat2 - lat1), math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 12742.0 * math.atan2(math.sqrt(a), math.sqrt(1 - a))

async def fetch_iitm_raw_stations() -> tuple[list[dict], list[dict], dict]:
    """Fetch and QA-filter live Pune stations from https://ews.tropmet.res.in/pune/index.php."""
    qa = {"source_url": IITM_URL, "matched": 0, "valid": 0, "dropped_zero": 0, "dropped_stale": 0, "error": None}
    headers = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) ORIVIA-OO1/1.0"}
    raw_html = ""

    for verify_ssl in (True, False):
        try:
            async with httpx.AsyncClient(timeout=15.0, follow_redirects=True, verify=verify_ssl, headers=headers) as client:
                r = await client.get(IITM_URL)
                r.raise_for_status()
                raw_html = r.text
                break
        except Exception as exc:
            qa["error"] = str(exc)

    if not raw_html:
        return [], [], qa

    # Normalize HTML tags and entities to plain single-spaced text
    plain = html.unescape(re.sub(r"<[^>]+>", " ", raw_html))
    plain = re.sub(r"\s+", " ", plain)

    now_ist = datetime.now(IST)
    valid_stations: list[dict] = []
    all_parsed: list[dict] = []

    for name, lat, lon in IITM_STATIONS:
        pat = re.compile(
            re.escape(name) + r"[^0-9]{0,50}(\d{4}-\d{2}-\d{2}\s+\d{2}:\d{2}:\d{2})\s*[- - ",
            re.IGNORECASE,
        )
        m = pat.search(plain)
        if not m:
            continue

        qa["matched"] += 1
        ts_str, aqi_val = m.group(1).strip(), float(m.group(2))
        status = "valid"

        if aqi_val < 5.0 or aqi_val > 500.0:
            qa["dropped_zero"] += 1
            status = "dropped_zero_or_invalid"
        else:
            try:
                dt = datetime.strptime(ts_str, "%Y-%m-%d %H:%M:%S").replace(tzinfo=IST)
                age_h = (now_ist - dt).total_seconds() / 3600.0
                if age_h > STALE_HOURS or age_h < -2.0:
                    qa["dropped_stale"] += 1
                    status = f"dropped_stale ({round(age_h, 1)}h old)"
            except ValueError:
                status = "invalid_timestamp"

        record = {
            "station": name, "lat": lat, "lon": lon,
            "aqi": round(aqi_val), "category": _indian_aqi_category(aqi_val),
            "observed_ist": ts_str, "qa_status": status,
        }
        all_parsed.append(record)
        if status == "valid":
            valid_stations.append(record)

    qa["valid"] = len(valid_stations)
    if valid_stations:
        qa["error"] = None
    return valid_stations, all_parsed, qa

def _idw_anchor(lat: float, lon: float, stations: list[dict]) -> dict | None:
    w_sum = v_sum = 0.0
    nearest, best_d, used = None, 999.0, 0
    for s in stations:
        d = _haversine_km(lat, lon, s["lat"], s["lon"])
        if d > 30.0:
            continue
        w = 1.0 / ((d + 0.5) ** 2)
        w_sum += w
        v_sum += w * s["aqi"]
        used += 1
        if d < best_d:
            best_d, nearest = d, s
    if w_sum <= 0 or nearest is None:
        return None
    return {
        "idw_aqi": v_sum / w_sum,
        "nearest_station": nearest["station"],
        "nearest_station_aqi": nearest["aqi"],
        "distance_km": round(best_d, 2),
        "observed_ist": nearest["observed_ist"],
        "stations_used": used,
    }

def _fallback_factor(name: str, hr: int, wind: float | None, mean_wind: float, hum: float | None) -> float:
    u = wind if (wind is not None and wind >= 0) else mean_wind
    rh = hum if (hum is not None and hum >= 0) else 50.0
    rush = 1.15 if (8 <= hr <= 11 or 18 <= hr <= 22) else (0.85 if 13 <= hr <= 16 else 0.95)
    f = (((mean_wind + 2.0) / (u + 2.0)) ** 0.20) * (1.0 + 0.0015 * max(0.0, rh - 65.0)) * (1.0 + 0.80 * PUNE_LUR.get(name, 0.0) * rush)
    return max(0.75, min(1.30, f))

def _build_locality(
    name: str, lat: float, lon: float, aq: dict, wx: dict,
    valid_stations: list[dict], qa: dict, mean_wind_map: dict[str, float]
) -> dict:
    aq_h, wx_h, wx_c = aq.get("hourly", {}), wx.get("hourly", {}), wx.get("current", {})
    times = aq_h.get("time", [])
    t_map = dict(zip(wx_h.get("time", []), wx_h.get("temperature_2m", [])))
    h_map = dict(zip(wx_h.get("time", []), wx_h.get("relative_humidity_2m", [])))
    w_map = dict(zip(wx_h.get("time", []), wx_h.get("wind_speed_10m", [])))

    now_p = datetime.now(IST).strftime("%Y-%m-%dT%H:00")
    start = times.index(now_p) if now_p in times else 0
    raw_aqis = aq_h.get("us_aqi", [])
    base_om = raw_aqis[start] if start < len(raw_aqis) else None
    idw = _idw_anchor(lat, lon, valid_stations) if valid_stations else None
    use_iitm = idw is not None and base_om is not None
    bias = (idw["idw_aqi"] - base_om) if use_iitm else 0.0

    hourly_24h = []
    for step, i in enumerate(range(start, min(start + 24, len(times)))):
        t = times[i]
        hr = int(t[11:13]) if len(t) >= 13 else 12
        r_aqi = raw_aqis[i] if i < len(raw_aqis) else None
        r_p25a = aq_h.get("us_aqi_pm2_5", [None])[i] if i < len(aq_h.get("us_aqi_pm2_5", [])) else None
        r_p25 = aq_h.get("pm2_5", [None])[i] if i < len(aq_h.get("pm2_5", [])) else None
        r_p10 = aq_h.get("pm10", [None])[i] if i < len(aq_h.get("pm10", [])) else None
        wind, hum, temp = w_map.get(t), h_map.get(t), t_map.get(t)
        mw = mean_wind_map.get(t, 5.0)

        if r_aqi is not None:
            adj = max(5, round(r_aqi + (0.93 ** step) * bias)) if use_iitm else max(5, round(r_aqi * _fallback_factor(name, hr, wind, mw, hum)))
            ratio = max(0.45, min(2.20, adj / r_aqi)) if r_aqi > 0 else 1.0
        else:
            adj, ratio = None, 1.0

        hourly_24h.append({
            "time": t, "hour_label": t[11:16], "us_aqi": adj, "aqi": adj,
            "raw_open_meteo_aqi": r_aqi,
            "us_aqi_pm2_5": max(5, round(r_p25a * ratio)) if r_p25a is not None else None,
            "pm2_5": round(r_p25 * ratio, 1) if r_p25 is not None else None,
            "pm10": round(r_p10 * ratio, 1) if r_p10 is not None else None,
            "temperature_2m": temp, "humidity": hum, "wind_speed_10m": wind,
        })

    h0 = hourly_24h[0] if hourly_24h else {}
    return {
        "locality": name, "coordinates": {"lat": lat, "lon": lon},
        "aqi_standard": "Indian CPCB NAQI (IITM-MPCB Anchored)" if use_iitm else "US AQI (Open-Meteo Fallback)",
        "downscaling_method": "iitm_ews_idw_open_meteo" if use_iitm else "open_meteo_met_lur_fallback",
        "source": "IITM-EWS Pune (MPCB/IITM Live Stations) + Open-Meteo +24h Curve" if use_iitm else "Open-Meteo Fallback",
        "category": _indian_aqi_category(h0.get("aqi")),
        "bias_delta": round(bias, 1) if use_iitm else None,
        "nearest_station": idw if use_iitm else None,
        "sensor_qa": qa,
        "updated_ist": datetime.now(IST).strftime("%Y-%m-%d %H:%M IST"),
        "current": {
            "aqi": h0.get("aqi"), "us_aqi": h0.get("us_aqi"), "raw_open_meteo_aqi": h0.get("raw_open_meteo_aqi"),
            "pm2_5": h0.get("pm2_5"), "pm10": h0.get("pm10"),
            "temperature_2m": wx_c.get("temperature_2m") if wx_c.get("temperature_2m") is not None else h0.get("temperature_2m"),
            "humidity": wx_c.get("relative_humidity_2m") if wx_c.get("relative_humidity_2m") is not None else h0.get("humidity"),
            "wind_speed_10m": wx_c.get("wind_speed_10m") if wx_c.get("wind_speed_10m") is not None else h0.get("wind_speed_10m"),
        },
        "hourly_24h": hourly_24h,
    }

async def fetch_all_pune_iitm(force_refresh: bool = False) -> dict[str, dict]:
    global _CACHE
    now = time.time()
    if not force_refresh and _CACHE and (now - _CACHE[0] < CACHE_TTL):
        return _CACHE[1]

    names = list(PUNE_COORDS.keys())
    lats = ",".join(str(PUNE_COORDS[n][0]) for n in names)
    lons = ",".join(str(PUNE_COORDS[n][1]) for n in names)

    async with httpx.AsyncClient(timeout=15.0) as client:
        aq_r, wx_r, (valid_stations, _, qa) = await asyncio.gather(
            client.get("https://air-quality-api.open-meteo.com/v1/air-quality", params={"latitude": lats, "longitude": lons, "current": "us_aqi,pm2_5,pm10", "hourly": "us_aqi,us_aqi_pm2_5,pm2_5,pm10", "timezone": "Asia/Kolkata", "forecast_days": 2}),
            client.get("https://api.open-meteo.com/v1/forecast", params={"latitude": lats, "longitude": lons, "current": "temperature_2m,relative_humidity_2m,wind_speed_10m", "hourly": "temperature_2m,relative_humidity_2m,wind_speed_10m", "timezone": "Asia/Kolkata", "forecast_days": 2}),
            fetch_iitm_raw_stations(),
        )
        aq_r.raise_for_status()
        wx_r.raise_for_status()

    aq_l = aq_r.json() if isinstance(aq_r.json(), list) else [aq_r.json()]
    wx_l = wx_r.json() if isinstance(wx_r.json(), list) else [wx_r.json()]

    wind_buckets: dict[str, list[float]] = {}
    for wx in wx_l:
        wh = wx.get("hourly", {})
        for t, w in zip(wh.get("time", []), wh.get("wind_speed_10m", [])):
            if w is not None:
                wind_buckets.setdefault(t, []).append(float(w))
    mean_wind_map = {t: (sum(v) / len(v)) for t, v in wind_buckets.items() if v}

    res = {
        n: _build_locality(n, PUNE_COORDS[n][0], PUNE_COORDS[n][1], aq_l[i], wx_l[i], valid_stations, qa, mean_wind_map)
        for i, n in enumerate(names)
    }
    _CACHE = (now, res)
    return res

async def fetch_locality_iitm(locality: str = "Pune") -> dict:
    data = await fetch_all_pune_iitm()
    for k, v in data.items():
        if k.lower() == locality.strip().lower():
            return v
    return data["Pune"]

if __name__ == "__main__":
    async def _run_check():
        valid, all_st, qa = await fetch_iitm_raw_stations()
        print("=== 1. Official IITM / MPCB Pune Stations Parsed ===")
        print(f"QA Summary: {qa}\n")
        for s in all_st:
            print(f"  {s['station']:28} | AQI={str(s['aqi']):>3} | {s['observed_ist']} | {s['qa_status']}")
        print("\n=== 2. 13 Pune Localities Anchored to IITM/MPCB + Open-Meteo +24h ===")
        out = await fetch_all_pune_iitm(force_refresh=True)
        print(f"{'Locality':14} | {'RawOM':>5} | {'IITM_IDW':>8} | {'Category':12} | {'Temp':>5} | {'Nearest Official Station'}")
        print("-" * 98)
        for k, v in out.items():
            c = v["current"]
            ns = v["nearest_station"]
            st_txt = f"{ns['nearest_station']} ({ns['distance_km']} km, stAQI={ns['nearest_station_aqi']})" if ns else "Open-Meteo Fallback"
            print(f"{k:14} | {str(c['raw_open_meteo_aqi']):>5} | {str(c['aqi']):>8} | {v['category']:12} | {str(c['temperature_2m']):>5} | {st_txt}")
    asyncio.run(_run_check())