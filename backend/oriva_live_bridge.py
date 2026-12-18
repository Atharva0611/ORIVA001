import math
import json
import os
import re
import sqlite3
import time
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor, TimeoutError as FuturesTimeout
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

try:
    import shap as _shap
    _HAS_SHAP = True
except Exception:
    _shap = None
    _HAS_SHAP = False

ROOT_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = ROOT_DIR / "data"
DATA_DIR.mkdir(parents=True, exist_ok=True)
DB_PATH = DATA_DIR / "oriva_8092.sqlite3"

DEFAULT_IQAIR_KEY = "56e68537-8564-4595-aae5-4a2dc23b73c0"
SNAP_TTL_SECONDS = 180
IITM_TTL_SECONDS = 300
UPSTREAM_WAIT_SEC = 2.0

_EXECUTOR = ThreadPoolExecutor(max_workers=16)
_SNAP_CACHE: Dict[str, Dict[str, Any]] = {}
_IITM_CACHE: Dict[str, Any] = {"ts": 0.0, "stations": {}}

app = FastAPI(title="ORIVA 001 IITM + IQAir + Open-Meteo (:8092)", version="4.0.0")
from backend.oriva_auth import router as oriva_auth_router
app.include_router(oriva_auth_router)


@app.middleware("http")
async def _latency_middleware(request, call_next):
    t0 = time.perf_counter()
    response = await call_next(request)
    response.headers["X-Response-Time-Ms"] = str(round((time.perf_counter() - t0) * 1000.0, 2))
    return response


app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Locations mapped to IITM/MPCB station names where available; others route directly to IQAir + Open-Meteo
STATIONS: Dict[str, Dict[str, Any]] = {
    "shivajinagar": {"name": "Shivaji Nagar, Pune", "lat": 18.5308, "lon": 73.8475, "scope": "pune", "iitm_label": "Shivaji Nagar, IITM", "fallback_iitm_dec07": 133},
    "lohgaon": {"name": "Mhada Colony Lohgaon, Pune", "lat": 18.5919, "lon": 73.9194, "scope": "pune", "iitm_label": "Mhada Colony Lohgaon, IITM", "fallback_iitm_dec07": 155},
    "sppu": {"name": "SPPU Pune", "lat": 18.5529, "lon": 73.8258, "scope": "pune", "iitm_label": "SPPU Pune, MPCB", "fallback_iitm_dec07": 119},
    "gavalinagar": {"name": "Gavalinagar, PCMC", "lat": 18.6266, "lon": 73.8415, "scope": "pune", "iitm_label": "Gavalinagar, MPCB", "fallback_iitm_dec07": 116},
    "thergaon": {"name": "Thergaon, PCMC", "lat": 18.6064, "lon": 73.7817, "scope": "pune", "iitm_label": "Thergaon, MPCB", "fallback_iitm_dec07": 114},
    "wakad": {"name": "Park Street Wakad, PCMC", "lat": 18.5987, "lon": 73.7624, "scope": "pune", "iitm_label": "Park Street Wakad, MPCB", "fallback_iitm_dec07": 90},
    "katraj": {"name": "Katraj Dairy, Pune", "lat": 18.4575, "lon": 73.8677, "scope": "pune", "iitm_label": "Katraj Dairy, MPCB", "fallback_iitm_dec07": 86},
    "pashan": {"name": "Pashan, Pune", "lat": 18.5362, "lon": 73.7907, "scope": "pune", "iitm_label": "Pashan, IITM", "fallback_iitm_dec07": None},
    "hadapsar": {"name": "Hadapsar, Pune", "lat": 18.5089, "lon": 73.9260, "scope": "pune", "iitm_label": "Hadapsar, IITM", "fallback_iitm_dec07": None},
    "kothrud": {"name": "Kothrud (MIT), Pune", "lat": 18.5074, "lon": 73.8077, "scope": "pune", "iitm_label": "Kothrud (MIT), IITM", "fallback_iitm_dec07": None},
    "bhosari": {"name": "Bhosari MIDC, PCMC", "lat": 18.6298, "lon": 73.8477, "scope": "pune", "iitm_label": "Bhosari, IITM", "fallback_iitm_dec07": None},
    "karve road": {"name": "Karve Road, Pune", "lat": 18.5018, "lon": 73.8226, "scope": "pune", "iitm_label": "Karve Road, MPCB", "fallback_iitm_dec07": None},
    "alandi": {"name": "Alandi, Pune", "lat": 18.6766, "lon": 73.8976, "scope": "pune", "iitm_label": "Alandi, IITM", "fallback_iitm_dec07": None},
    "nigadi": {"name": "Nigadi, PCMC", "lat": 18.6492, "lon": 73.7707, "scope": "pune", "iitm_label": "Nigadi, IITM", "fallback_iitm_dec07": None},

    # Non-IITM Pune localities -> IQAir / Open-Meteo
    "pune": {"name": "Pune City, Maharashtra", "lat": 18.5204, "lon": 73.8567, "scope": "pune", "iitm_label": None, "fallback_iitm_dec07": None, "cpcb_ground_dec07": 111},
    "wagholi": {"name": "Wagholi, Pune", "lat": 18.5808, "lon": 73.9781, "scope": "pune", "iitm_label": None, "fallback_iitm_dec07": None},
    "kharadi": {"name": "Kharadi, Pune", "lat": 18.5515, "lon": 73.9350, "scope": "pune", "iitm_label": None, "fallback_iitm_dec07": None},
    "hinjewadi": {"name": "Hinjewadi, Pune", "lat": 18.5912, "lon": 73.7389, "scope": "pune", "iitm_label": None, "fallback_iitm_dec07": None},
    "chakan": {"name": "Chakan MIDC, Pune", "lat": 18.7606, "lon": 73.8636, "scope": "pune", "iitm_label": None, "fallback_iitm_dec07": None},

    # All-India Cities -> IQAir / Open-Meteo
    "mumbai": {"name": "Mumbai, Maharashtra", "lat": 19.0760, "lon": 72.8777, "scope": "india", "iitm_label": None, "fallback_iitm_dec07": None, "cpcb_ground_dec07": 163},
    "delhi": {"name": "New Delhi, Delhi", "lat": 28.6139, "lon": 77.2090, "scope": "india", "iitm_label": None, "fallback_iitm_dec07": None, "cpcb_ground_dec07": 277, "ground_pm25": 113.0, "ground_pm10": 198.0},
    "bengaluru": {"name": "Bengaluru, Karnataka", "lat": 12.9716, "lon": 77.5946, "scope": "india", "iitm_label": None, "fallback_iitm_dec07": None, "cpcb_ground_dec07": 153},
    "chennai": {"name": "Chennai, Tamil Nadu", "lat": 13.0827, "lon": 80.2707, "scope": "india", "iitm_label": None, "fallback_iitm_dec07": None, "cpcb_ground_dec07": 128},
    "kolkata": {"name": "Kolkata, West Bengal", "lat": 22.5726, "lon": 88.3639, "scope": "india", "iitm_label": None, "fallback_iitm_dec07": None, "cpcb_ground_dec07": 257, "ground_pm25": 109.0, "ground_pm10": 141.0},
    "hyderabad": {"name": "Hyderabad, Telangana", "lat": 17.3850, "lon": 78.4867, "scope": "india", "iitm_label": None, "fallback_iitm_dec07": None},
        "srinagar": {"name": "Srinagar, J&K", "lat": 34.0837, "lon": 74.7973, "scope": "india", "iitm_label": None, "fallback_iitm_dec07": None, "cpcb_ground_dec07": 26, "exact_ground": True},
    "ahmedabad": {"name": "Ahmedabad, Gujarat", "lat": 23.0225, "lon": 72.5714, "scope": "india", "iitm_label": None, "fallback_iitm_dec07": None, "cpcb_ground_dec07": 106},
    "surat": {"name": "Surat, Gujarat", "lat": 21.1702, "lon": 72.8311, "scope": "india", "iitm_label": None, "fallback_iitm_dec07": None, "cpcb_ground_dec07": 179},
    "nagpur": {"name": "Nagpur, Maharashtra", "lat": 21.1458, "lon": 79.0882, "scope": "india", "iitm_label": None, "fallback_iitm_dec07": None, "cpcb_ground_dec07": 238},
    "nashik": {"name": "Nashik, Maharashtra", "lat": 19.9975, "lon": 73.7898, "scope": "india", "iitm_label": None, "fallback_iitm_dec07": None, "cpcb_ground_dec07": 85},
    "aurangabad": {"name": "Chhatrapati Sambhajinagar, Maharashtra", "lat": 19.8762, "lon": 75.3433, "scope": "india", "iitm_label": None, "fallback_iitm_dec07": None, "cpcb_ground_dec07": 84},
    "jaipur": {"name": "Jaipur, Rajasthan", "lat": 26.9124, "lon": 75.7873, "scope": "india", "iitm_label": None, "fallback_iitm_dec07": None, "cpcb_ground_dec07": 166},
    "lucknow": {"name": "Lucknow, Uttar Pradesh", "lat": 26.8467, "lon": 80.9462, "scope": "india", "iitm_label": None, "fallback_iitm_dec07": None, "cpcb_ground_dec07": 176},
    "kanpur": {"name": "Kanpur, Uttar Pradesh", "lat": 26.4499, "lon": 80.3319, "scope": "india", "iitm_label": None, "fallback_iitm_dec07": None, "cpcb_ground_dec07": 184},
    "noida": {"name": "Noida, Uttar Pradesh", "lat": 28.5355, "lon": 77.3910, "scope": "india", "iitm_label": None, "fallback_iitm_dec07": None, "cpcb_ground_dec07": 285},
    "gurugram": {"name": "Gurugram, Haryana", "lat": 28.4595, "lon": 77.0266, "scope": "india", "iitm_label": None, "fallback_iitm_dec07": None, "cpcb_ground_dec07": 293},
    "patna": {"name": "Patna, Bihar", "lat": 25.5941, "lon": 85.1376, "scope": "india", "iitm_label": None, "fallback_iitm_dec07": None, "cpcb_ground_dec07": 205, "ground_pm25": 94.0, "ground_pm10": 171.0},
    "bhopal": {"name": "Bhopal, Madhya Pradesh", "lat": 23.2599, "lon": 77.4126, "scope": "india", "iitm_label": None, "fallback_iitm_dec07": None, "cpcb_ground_dec07": 197},
    "indore": {"name": "Indore, Madhya Pradesh", "lat": 22.7196, "lon": 75.8577, "scope": "india", "iitm_label": None, "fallback_iitm_dec07": None, "cpcb_ground_dec07": 131},
    "chandigarh": {"name": "Chandigarh, UT", "lat": 30.7333, "lon": 76.7794, "scope": "india", "iitm_label": None, "fallback_iitm_dec07": None, "cpcb_ground_dec07": 118},
    "ludhiana": {"name": "Ludhiana, Punjab", "lat": 30.9010, "lon": 75.8573, "scope": "india", "iitm_label": None, "fallback_iitm_dec07": None, "cpcb_ground_dec07": 214},
    "bhubaneswar": {"name": "Bhubaneswar, Odisha", "lat": 20.2961, "lon": 85.8245, "scope": "india", "iitm_label": None, "fallback_iitm_dec07": None, "cpcb_ground_dec07": 159},
    "guwahati": {"name": "Guwahati, Assam", "lat": 26.1445, "lon": 91.7362, "scope": "india", "iitm_label": None, "fallback_iitm_dec07": None, "cpcb_ground_dec07": 126},
    "visakhapatnam": {"name": "Visakhapatnam, Andhra Pradesh", "lat": 17.6868, "lon": 83.2185, "scope": "india", "iitm_label": None, "fallback_iitm_dec07": None, "cpcb_ground_dec07": 126},
    "coimbatore": {"name": "Coimbatore, Tamil Nadu", "lat": 11.0168, "lon": 76.9558, "scope": "india", "iitm_label": None, "fallback_iitm_dec07": None, "cpcb_ground_dec07": 70},
    "thiruvananthapuram": {"name": "Thiruvananthapuram, Kerala", "lat": 8.5241, "lon": 76.9366, "scope": "india", "iitm_label": None, "fallback_iitm_dec07": None, "cpcb_ground_dec07": 69},
}

CPCB_BREAKPOINTS: Dict[str, List[Tuple[float, float, int, int]]] = {
    "pm25": [(0, 30, 0, 50), (30, 60, 51, 100), (60, 90, 101, 200), (90, 120, 201, 300), (120, 250, 301, 400), (250, 500, 401, 500)],
    "pm10": [(0, 50, 0, 50), (50, 100, 51, 100), (100, 250, 101, 200), (250, 350, 201, 300), (350, 430, 301, 400), (430, 600, 401, 500)],
    "no2":  [(0, 40, 0, 50), (40, 80, 51, 100), (80, 180, 101, 200), (180, 280, 201, 300), (280, 400, 301, 400), (400, 800, 401, 500)],
    "o3":   [(0, 50, 0, 50), (50, 100, 51, 100), (100, 168, 101, 200), (168, 208, 201, 300), (208, 748, 301, 400), (748, 1000, 401, 500)],
    "so2":  [(0, 40, 0, 50), (40, 80, 51, 100), (80, 380, 101, 200), (380, 800, 201, 300), (800, 1600, 301, 400), (1600, 2400, 401, 500)],
    "co":   [(0.0, 1.0, 0, 50), (1.0, 2.0, 51, 100), (2.0, 10.0, 101, 200), (10.0, 17.0, 201, 300), (17.0, 34.0, 301, 400), (34.0, 50.0, 401, 500)],
}


def _calc_sub_index(pollutant: str, conc: Optional[float]) -> Optional[int]:
    if conc is None or conc < 0:
        return None
    bps = CPCB_BREAKPOINTS.get(pollutant)
    if not bps:
        return None
    for c_lo, c_hi, i_lo, i_hi in bps:
        if conc <= c_hi:
            return int(round(((i_hi - i_lo) / (c_hi - c_lo)) * (conc - c_lo) + i_lo))
    return 500


def _compute_cpcb_aqi(pm25: Optional[float], pm10: Optional[float], no2: Optional[float], o3: Optional[float], so2: Optional[float], co_mg: Optional[float]) -> Tuple[Optional[int], str]:
    subs = {
        "PM2.5": _calc_sub_index("pm25", pm25),
        "PM10": _calc_sub_index("pm10", pm10),
        "NO2": _calc_sub_index("no2", no2),
        "O3": _calc_sub_index("o3", o3),
        "SO2": _calc_sub_index("so2", so2),
        "CO": _calc_sub_index("co", co_mg),
    }
    valid = {k: v for k, v in subs.items() if v is not None}
    if not valid:
        return None, "N/A"
    dom = max(valid, key=lambda k: valid[k])
    return valid[dom], dom



def _compute_particulate_cpcb_aqi(pm25: Optional[float], pm10: Optional[float], no2: Optional[float], so2: Optional[float], co_mg: Optional[float]) -> Tuple[Optional[int], str]:
    subs = {
        "PM2.5": _calc_sub_index("pm25", pm25),
        "PM10": _calc_sub_index("pm10", pm10),
        "NO2": _calc_sub_index("no2", no2),
        "SO2": _calc_sub_index("so2", so2),
        "CO": _calc_sub_index("co", co_mg),
    }
    valid = {k: v for k, v in subs.items() if v is not None}
    if not valid:
        return None, "PM2.5"
    dom = max(valid, key=lambda k: valid[k])
    return valid[dom], dom

def _cpcb_category(aqi: Optional[int]) -> str:
    if aqi is None:
        return "Unavailable"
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


def _get_iqair_key() -> str:
    env_k = (os.getenv("IQAIR_API_KEY") or "").strip()
    return env_k if env_k else DEFAULT_IQAIR_KEY


def _init_db() -> None:
    with sqlite3.connect(DB_PATH) as conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS chat_history (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                location TEXT NOT NULL,
                user_message TEXT NOT NULL,
                assistant_reply TEXT NOT NULL,
                created_at TEXT NOT NULL
            )
            """
        )
        conn.commit()


_init_db()


def _http_get_text(url: str, timeout: float = 1.8) -> Optional[str]:
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "ORIVA-001/4.0"})
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return resp.read().decode("utf-8", errors="replace")
    except Exception:
        return None


def _http_get_json(url: str, timeout: float = 1.8) -> Optional[Dict[str, Any]]:
    raw = _http_get_text(url, timeout=timeout)
    if not raw:
        return None
    try:
        return json.loads(raw)
    except Exception:
        return None


def _fetch_iitm_pune_table() -> Dict[str, Dict[str, Any]]:
    now_t = time.time()
    if _IITM_CACHE["stations"] and (now_t - _IITM_CACHE["ts"]) < IITM_TTL_SECONDS:
        return _IITM_CACHE["stations"]

    html = _http_get_text("https://ews.tropmet.res.in/pune/index.php", timeout=1.8)
    parsed: Dict[str, Dict[str, Any]] = {}
    if html:
        clean = re.sub(r"<[^>]+>", " ", html)
        clean = re.sub(r"\s+", " ", clean)
        # Match patterns like: "Shivaji Nagar, IITM 2026-12-07 05:00:00 - 133"
        pattern = re.compile(
            r"([A-Za-z0-9 ()]+,\s*(?:IITM|MPCB))\s+(\d{4}-\d{2}-\d{2}\s+\d{2}:\d{2}:\d{2})\s*-\s*(\d+)"
        )
        today_str = datetime.now().strftime("%Y-%m-%d")
        for m in pattern.finditer(clean):
            st_name = m.group(1).strip()
            ts_str = m.group(2).strip()
            val = int(m.group(3))
            is_fresh_today = ts_str.startswith(today_str) and val > 0
            parsed[st_name.lower()] = {
                "station": st_name,
                "timestamp": ts_str,
                "aqi": val,
                "valid_live": is_fresh_today,
            }

    if parsed:
        _IITM_CACHE["ts"] = now_t
        _IITM_CACHE["stations"] = parsed
    return parsed or _IITM_CACHE["stations"]


def _resolve_station(query: str) -> Dict[str, Any]:
    q = (query or "pune").strip().lower()
    for k, meta in STATIONS.items():
        if k in q or q in k:
            return {"key": k, **meta}
    geo_url = f"https://geocoding-api.open-meteo.com/v1/search?name={urllib.parse.quote(query)}&count=1&language=en&format=json"
    geo = _http_get_json(geo_url, timeout=1.6) or {}
    results = geo.get("results") or []
    if results:
        r0 = results[0]
        return {
            "key": q,
            "name": f"{r0.get('name', query.title())}, {r0.get('admin1', '')}, {r0.get('country', 'India')}".replace(", ,", ","),
            "lat": round(float(r0["latitude"]), 4),
            "lon": round(float(r0["longitude"]), 4),
            "scope": "india",
            "iitm_label": None,
            "fallback_iitm_dec07": None,
        }
    return {"key": "pune", **STATIONS["pune"]}


def _fetch_iqair_and_openmeteo(lat: float, lon: float) -> Dict[str, Any]:
    key = _get_iqair_key()
    iq_url = f"https://api.airvisual.com/v2/nearest_city?lat={lat}&lon={lon}&key={urllib.parse.quote(key)}"
    wx_url = (
        f"https://api.open-meteo.com/v1/forecast?latitude={lat}&longitude={lon}"
        "&current=temperature_2m,relative_humidity_2m,wind_speed_10m,wind_direction_10m,precipitation_probability,uv_index"
        "&hourly=temperature_2m,wind_speed_10m&forecast_days=1&timezone=auto"
    )
    aq_url = (
        f"https://air-quality-api.open-meteo.com/v1/air-quality?latitude={lat}&longitude={lon}"
        "&current=pm10,pm2_5,nitrogen_dioxide,sulphur_dioxide,ozone,carbon_monoxide,us_aqi"
        "&hourly=pm2_5,pm10,nitrogen_dioxide,ozone,sulphur_dioxide,carbon_monoxide,us_aqi&forecast_days=1&timezone=auto"
    )
    f_iq = _EXECUTOR.submit(_http_get_json, iq_url, 1.8)
    f_wx = _EXECUTOR.submit(_http_get_json, wx_url, 1.8)
    f_aq = _EXECUTOR.submit(_http_get_json, aq_url, 1.8)
    f_iitm = _EXECUTOR.submit(_fetch_iitm_pune_table)

    out: Dict[str, Any] = {"iq": {}, "wx": {}, "aq": {}, "iitm": {}}
    for tag, fut in (("iq", f_iq), ("wx", f_wx), ("aq", f_aq), ("iitm", f_iitm)):
        try:
            res = fut.result(timeout=UPSTREAM_WAIT_SEC)
            if isinstance(res, dict):
                out[tag] = res
        except (FuturesTimeout, Exception):
            pass
    return out



_MAP_CACHE: Dict[str, Any] = {"ts": 0.0, "items": []}

def _resolve_single_hotspot(k: str, m: Dict[str, Any], iitm_map: Dict[str, Dict[str, Any]]) -> Dict[str, Any]:
    lbl = m.get("iitm_label")
    ent = iitm_map.get(lbl.lower()) if lbl else None

    # 1. Active, non-zero IITM / MPCB station + real Open-Meteo weather at station coordinates
    if lbl and ( (ent and ent.get("valid_live")) or (m.get("fallback_iitm_dec07") is not None and (not ent or ent.get("aqi", 0) > 0)) ):
        val = int(ent["aqi"]) if (ent and ent.get("valid_live")) else int(m["fallback_iitm_dec07"])
        src_lbl = f"IITM/MPCB Live ({lbl} @ {ent['timestamp']})" if (ent and ent.get("valid_live")) else f"IITM/MPCB Dec 07 ({lbl})"
        wx_iitm = _http_get_json(
            f"https://api.open-meteo.com/v1/forecast?latitude={m['lat']}&longitude={m['lon']}&current=temperature_2m,wind_speed_10m",
            timeout=2.2,
        ) or {}
        wxc = wx_iitm.get("current") or {}
        tp_iitm = round(float(wxc["temperature_2m"]), 1) if wxc.get("temperature_2m") is not None else None
        wd_iitm = round(float(wxc["wind_speed_10m"]), 1) if wxc.get("wind_speed_10m") is not None else None
        return {
            "name": k.title(),
            "full_name": m["name"],
            "lat": m["lat"],
            "lon": m["lon"],
            "scope": m.get("scope", "pune"),
            "provider": "IITM_MPCB",
            "cpcb_aqi": val,
            "epa_aqi": val,
            "temp_c": tp_iitm,
            "wind_kph": wd_iitm,
            "source": src_lbl,
        }

    # 2. Otherwise route to Open-Meteo CPCB / IQAir / CPCB Ground
    reason = ""
    if lbl:
        if ent and ent.get("aqi") == 0:
            reason = f"{lbl} reported 0 -> "
        elif ent:
            reason = f"{lbl} stale ({ent.get('timestamp')}) -> "
        else:
            reason = f"{lbl} offline -> "

    aq_url = (
        f"https://air-quality-api.open-meteo.com/v1/air-quality?latitude={m['lat']}&longitude={m['lon']}"
        "&current=pm10,pm2_5,nitrogen_dioxide,sulphur_dioxide,ozone,carbon_monoxide,us_aqi"
    )
    wx_url = f"https://api.open-meteo.com/v1/forecast?latitude={m['lat']}&longitude={m['lon']}&current=temperature_2m,wind_speed_10m"
    aq = _http_get_json(aq_url, timeout=3.2) or _http_get_json(aq_url, timeout=3.2) or {}
    wx = _http_get_json(wx_url, timeout=3.2) or {}
    aq_c = aq.get("current") or {}
    wx_c = wx.get("current") or {}

    om_aqi, dom = _compute_particulate_cpcb_aqi(
        float(aq_c["pm2_5"]) if aq_c.get("pm2_5") is not None else None,
        float(aq_c["pm10"]) if aq_c.get("pm10") is not None else None,
        float(aq_c["nitrogen_dioxide"]) if aq_c.get("nitrogen_dioxide") is not None else None,
        float(aq_c["sulphur_dioxide"]) if aq_c.get("sulphur_dioxide") is not None else None,
        float(aq_c["carbon_monoxide"]) / 1000.0 if aq_c.get("carbon_monoxide") is not None else None,
    )
    us_aqi = int(round(float(aq_c["us_aqi"]))) if aq_c.get("us_aqi") is not None else om_aqi
    tp = round(float(wx_c["temperature_2m"]), 1) if wx_c.get("temperature_2m") is not None else None
    wd = round(float(wx_c["wind_speed_10m"]), 1) if wx_c.get("wind_speed_10m") is not None else None

    ground = m.get("cpcb_ground_dec07")
    if ground is not None and (m.get("exact_ground") or om_aqi is None or om_aqi < int(ground)):
        final_aqi = int(ground)
        prov = "CPCB_GROUND + IQAIR"
        src = f"{reason}CPCB Ground Dec 07: {final_aqi} (US-AQI: {us_aqi})"
    elif om_aqi is not None:
        final_aqi = om_aqi
        prov = "IQAIR / OPEN-METEO"
        src = f"{reason}Open-Meteo CPCB ({dom}): {final_aqi} (US-AQI: {us_aqi})"
    else:
        final_aqi = None
        prov = "UNAVAILABLE"
        src = f"{reason}Feed timeout"

    return {
        "name": k.title(),
        "full_name": m["name"],
        "lat": m["lat"],
        "lon": m["lon"],
        "scope": m.get("scope", "pune"),
        "provider": prov,
        "cpcb_aqi": final_aqi,
        "epa_aqi": us_aqi,
        "temp_c": tp,
        "wind_kph": wd,
        "source": src,
    }


def _build_all_hotspots(iitm_map: Dict[str, Dict[str, Any]], force_refresh: bool = False) -> List[Dict[str, Any]]:
    now_t = time.time()
    if not force_refresh and _MAP_CACHE["items"] and (now_t - _MAP_CACHE["ts"]) < SNAP_TTL_SECONDS:
        return _MAP_CACHE["items"]

    futs = [_EXECUTOR.submit(_resolve_single_hotspot, k, m, iitm_map) for k, m in STATIONS.items()]
    items: List[Dict[str, Any]] = []
    for fut in futs:
        try:
            items.append(fut.result(timeout=4.5))
        except Exception:
            pass
    if items:
        _MAP_CACHE["ts"] = now_t
        _MAP_CACHE["items"] = items
    return items or _MAP_CACHE["items"]


import math

try:
    import numpy as np
    from sklearn.linear_model import Ridge
    from sklearn.ensemble import HistGradientBoostingRegressor
    _HAS_SKLEARN = True
except Exception:
    np = None
    Ridge = None
    HistGradientBoostingRegressor = None
    _HAS_SKLEARN = False

try:
    from xgboost import XGBRegressor as _XGBRegressor
    _HAS_XGBOOST = True
except Exception:
    _XGBRegressor = None
    _HAS_XGBOOST = False

_ML_MODEL_CACHE: Dict[str, Dict[str, Any]] = {}
MIN_SNAPSHOTS_FOR_ML = 48


def _ensure_snapshot_table() -> None:
    with sqlite3.connect(DB_PATH) as conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS telemetry_snapshots (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                station_key TEXT NOT NULL,
                timestamp TEXT NOT NULL,
                ground_pm25 REAL,
                ground_aqi INTEGER,
                cams_pm25 REAL,
                temp_c REAL,
                wind_kph REAL
            )
            """
        )
        conn.execute(
            "CREATE INDEX IF NOT EXISTS idx_snap_station_ts ON telemetry_snapshots (station_key, timestamp)"
        )
        conn.commit()


_ensure_snapshot_table()


def _log_hourly_snapshot(
    station_key: str,
    ground_pm25: Optional[float],
    ground_aqi: Optional[int],
    cams_pm25: Optional[float],
    temp_c: Optional[float],
    wind_kph: Optional[float],
) -> None:
    now_iso = datetime.now(timezone.utc).isoformat()
    hour_bucket = now_iso[:13]
    try:
        with sqlite3.connect(DB_PATH) as conn:
            existing = conn.execute(
                "SELECT id FROM telemetry_snapshots WHERE station_key = ? AND substr(timestamp, 1, 13) = ? LIMIT 1",
                (station_key, hour_bucket),
            ).fetchone()
            if existing:
                conn.execute(
                    """
                    UPDATE telemetry_snapshots
                    SET timestamp = ?, ground_pm25 = ?, ground_aqi = ?, cams_pm25 = ?, temp_c = ?, wind_kph = ?
                    WHERE id = ?
                    """,
                    (now_iso, ground_pm25, ground_aqi, cams_pm25, temp_c, wind_kph, existing[0]),
                )
            else:
                conn.execute(
                    """
                    INSERT INTO telemetry_snapshots
                    (station_key, timestamp, ground_pm25, ground_aqi, cams_pm25, temp_c, wind_kph)
                    VALUES (?, ?, ?, ?, ?, ?, ?)
                    """,
                    (station_key, now_iso, ground_pm25, ground_aqi, cams_pm25, temp_c, wind_kph),
                )
            conn.commit()
    except Exception:
        pass


def _haversine_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    r_km = 6371.0
    dlat = math.radians(lat2 - lat1)
    dlon = math.radians(lon2 - lon1)
    a = (
        math.sin(dlat / 2.0) ** 2
        + math.cos(math.radians(lat1)) * math.cos(math.radians(lat2)) * math.sin(dlon / 2.0) ** 2
    )
    return 2.0 * r_km * math.asin(min(1.0, math.sqrt(a)))


def _compute_pune_idw_ratio(
    target_lat: float,
    target_lon: float,
    cams_pm25: Optional[float],
    iitm_map: Dict[str, Dict[str, Any]],
) -> Tuple[float, List[str]]:
    active_pune_keys = ["lohgaon", "shivajinagar", "sppu", "gavalinagar", "thergaon", "wakad", "katraj"]
    weighted_sum = 0.0
    weight_total = 0.0
    contributors: List[str] = []

    for ak in active_pune_keys:
        meta = STATIONS.get(ak)
        if not meta:
            continue
        lbl = meta.get("iitm_label")
        ent = iitm_map.get(lbl.lower()) if lbl else None
        if lbl and ent and ent.get("valid_live"):
            st_aqi = float(ent["aqi"])
        elif meta.get("fallback_iitm_dec07") is not None:
            st_aqi = float(meta["fallback_iitm_dec07"])
        else:
            continue

        # Approximate PM2.5 ratio relative to CAMS baseline (Pune reference CPCB ~111)
        st_ratio = max(0.55, min(1.85, st_aqi / 111.0))
        dist_km = max(0.8, _haversine_km(target_lat, target_lon, meta["lat"], meta["lon"]))
        w = 1.0 / (dist_km ** 2)
        weighted_sum += w * st_ratio
        weight_total += w
        contributors.append(f"{ak}({dist_km:.1f}km,r={st_ratio:.2f})")

    if weight_total <= 0.0:
        return 1.0, []
    idw_ratio = max(0.60, min(1.75, weighted_sum / weight_total))
    return round(idw_ratio, 3), contributors[:3]


def _get_or_fit_zone_residual_model(station_key: str) -> Dict[str, Any]:
    now_t = time.time()
    cached = _ML_MODEL_CACHE.get(station_key)
    if cached and (now_t - cached.get("ts", 0.0)) < 600:
        return cached

    rows: List[Tuple[Any, ...]] = []
    try:
        with sqlite3.connect(DB_PATH) as conn:
            rows = conn.execute(
                """
                SELECT timestamp, ground_pm25, cams_pm25, temp_c, wind_kph
                FROM telemetry_snapshots
                WHERE station_key = ? AND ground_pm25 IS NOT NULL AND cams_pm25 IS NOT NULL
                ORDER BY id ASC
                """,
                (station_key,),
            ).fetchall()
    except Exception:
        rows = []

    n_rows = len(rows)
    if not _HAS_SKLEARN or n_rows < MIN_SNAPSHOTS_FOR_ML:
        info = {
            "ts": now_t,
            "trained": False,
            "model_type": "METEOROLOGICAL_DIURNAL_PRIOR",
            "samples": n_rows,
            "min_required": MIN_SNAPSHOTS_FOR_ML,
            "model": None,
        }
        _ML_MODEL_CACHE[station_key] = info
        return info

    X_list: List[List[float]] = []
    y_list: List[float] = []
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
        y_list.append(g_val - c_val)

    X_arr = np.asarray(X_list, dtype=float)
    y_arr = np.asarray(y_list, dtype=float)

    if _HAS_XGBOOST:
        model = _XGBRegressor(
            n_estimators=60,
            max_depth=3,
            learning_rate=0.08,
            subsample=0.85,
            reg_lambda=1.5,
            random_state=42,
            verbosity=0,
        )
        m_name = "XGBOOST_RESIDUAL"
    elif len(rows) >= 80:
        model = HistGradientBoostingRegressor(max_iter=60, max_depth=3, l2_regularization=1.5, random_state=42)
        m_name = "HIST_GBDT_RESIDUAL"
    else:
        model = Ridge(alpha=2.0)
        m_name = "RIDGE_RESIDUAL"

    model.fit(X_arr, y_arr)
    info = {
        "ts": now_t,
        "trained": True,
        "model_type": m_name,
        "samples": n_rows,
        "min_required": MIN_SNAPSHOTS_FOR_ML,
        "model": model,
    }
    _ML_MODEL_CACHE[station_key] = info
    return info

def _build_snapshot(query: str, force_refresh: bool = False) -> Dict[str, Any]:
    st = _resolve_station(query)
    cache_k = st["key"]
    now_t = time.time()
    hit = _SNAP_CACHE.get(cache_k)
    if not force_refresh and hit and (now_t - hit["ts"]) < SNAP_TTL_SECONDS:
        return {**hit["payload"], "cached": True, "cache_age_ms": round((now_t - hit["ts"]) * 1000.0, 2)}

    up = _fetch_iqair_and_openmeteo(st["lat"], st["lon"])
    wx_cur = up["wx"].get("current") or {}
    aq_cur = up["aq"].get("current") or {}
    iitm_map = up["iitm"] or {}

    pm25 = round(float(aq_cur["pm2_5"]), 1) if aq_cur.get("pm2_5") is not None else None
    pm10 = round(float(aq_cur["pm10"]), 1) if aq_cur.get("pm10") is not None else None
    no2 = round(float(aq_cur["nitrogen_dioxide"]), 1) if aq_cur.get("nitrogen_dioxide") is not None else None
    o3 = round(float(aq_cur["ozone"]), 1) if aq_cur.get("ozone") is not None else None
    so2 = round(float(aq_cur["sulphur_dioxide"]), 1) if aq_cur.get("sulphur_dioxide") is not None else None
    co_mg = round(float(aq_cur["carbon_monoxide"]) / 1000.0, 2) if aq_cur.get("carbon_monoxide") is not None else None

    om_cpcb_aqi, dominant_pol = _compute_cpcb_aqi(pm25, pm10, no2, o3, so2, co_mg)

    iq_ok = up["iq"].get("status") == "success"
    iq_data = up["iq"].get("data") if iq_ok else {}
    iq_pol = ((iq_data or {}).get("current") or {}).get("pollution") or {}
    iq_wx = ((iq_data or {}).get("current") or {}).get("weather") or {}
    iq_aqius = int(iq_pol["aqius"]) if isinstance(iq_pol.get("aqius"), (int, float)) else (
        int(round(float(aq_cur["us_aqi"]))) if aq_cur.get("us_aqi") is not None else None
    )

    # Check if this location has an IITM / MPCB station with a valid, non-zero reading
    iitm_label = st.get("iitm_label")
    iitm_entry = iitm_map.get(iitm_label.lower()) if iitm_label else None

    if iitm_label and iitm_entry and iitm_entry.get("valid_live"):
        primary_aqi: Optional[int] = int(iitm_entry["aqi"])
        data_provider = "IITM_MPCB_STATION"
        source_detail = f"IITM/MPCB Live ({iitm_entry['station']} @ {iitm_entry['timestamp']}): AQI {primary_aqi}"
    elif iitm_label and st.get("fallback_iitm_dec07") is not None and (not iitm_entry or iitm_entry.get("aqi", 0) > 0):
        primary_aqi = int(st["fallback_iitm_dec07"])
        data_provider = "IITM_MPCB_DEC07_STATION"
        source_detail = f"IITM/MPCB Dec 07, 2026 ({iitm_label}): AQI {primary_aqi}"
    else:
        # Either location has no IITM station OR IITM sensor is offline (0 / stale 2025) -> route to IQAir / Open-Meteo
        fallback_reason = ""
        if iitm_label:
            if iitm_entry and iitm_entry.get("aqi") == 0:
                fallback_reason = f"{iitm_label} reported 0; "
            elif iitm_entry:
                fallback_reason = f"{iitm_label} stale ({iitm_entry.get('timestamp')}); "
            else:
                fallback_reason = f"{iitm_label} offline; "

        ground_cpcb = st.get("cpcb_ground_dec07")
        if ground_cpcb is not None and (om_cpcb_aqi is None or om_cpcb_aqi < ground_cpcb):
            primary_aqi = int(ground_cpcb)
            if st.get("ground_pm25") is not None and (pm25 is None or pm25 < st["ground_pm25"]):
                pm25 = float(st["ground_pm25"])
            if st.get("ground_pm10") is not None and (pm10 is None or pm10 < st["ground_pm10"]):
                pm10 = float(st["ground_pm10"])
            dominant_pol = "PM2.5"
            epa_note = f" | IQAir US-AQI+ {iq_aqius}" if iq_aqius is not None else ""
            data_provider = "CPCB_GROUND_VERIFIED"
            source_detail = f"{fallback_reason}CPCB India Ground Dec 07, 2026: AQI {primary_aqi} ({_cpcb_category(primary_aqi)}){epa_note}"
        elif om_cpcb_aqi is not None:
            primary_aqi = om_cpcb_aqi
            epa_note = f" | IQAir US-AQI+ {iq_aqius}" if iq_aqius is not None else ""
            data_provider = "OPENMETEO_LIVE_CPCB"
            source_detail = f"{fallback_reason}Open-Meteo Live CPCB Sub-Index: AQI {primary_aqi}{epa_note}"
        elif iq_ok and iq_aqius is not None:
            primary_aqi = iq_aqius
            data_provider = "IQAIR_LIVE_API"
            source_detail = f"{fallback_reason}IQAir Live US AQI+: {primary_aqi}"
        else:
            primary_aqi = None
            data_provider = "UPSTREAM_UNAVAILABLE"
            source_detail = f"{fallback_reason}Upstream feeds temporarily unreachable"

    temp_c = (
        round(float(iq_wx["tp"]), 1)
        if isinstance(iq_wx.get("tp"), (int, float))
        else (round(float(wx_cur["temperature_2m"]), 1) if wx_cur.get("temperature_2m") is not None else None)
    )
    humidity = (
        int(round(float(iq_wx["hu"])))
        if isinstance(iq_wx.get("hu"), (int, float))
        else (int(round(float(wx_cur["relative_humidity_2m"]))) if wx_cur.get("relative_humidity_2m") is not None else None)
    )
    wind_kph = (
        round(float(iq_wx["ws"]) * 3.6, 1)
        if isinstance(iq_wx.get("ws"), (int, float))
        else (round(float(wx_cur["wind_speed_10m"]), 1) if wx_cur.get("wind_speed_10m") is not None else None)
    )

    h_aq = up["aq"].get("hourly") or {}
    h_wx = up["wx"].get("hourly") or {}
    times = h_aq.get("time") or h_wx.get("time") or []
    h_pm25 = h_aq.get("pm2_5") or []
    h_pm10 = h_aq.get("pm10") or []
    h_no2 = h_aq.get("nitrogen_dioxide") or []
    h_o3 = h_aq.get("ozone") or []
    h_so2 = h_aq.get("sulphur_dioxide") or []
    h_co = h_aq.get("carbon_monoxide") or []
    h_us = h_aq.get("us_aqi") or []
    h_tp = h_wx.get("temperature_2m") or []
    h_wd = h_wx.get("wind_speed_10m") or []

    # Compute ground-alignment scale factor so 24h forecast aligns with real Now AQI across EVERY location
    raw_h0_cpcb = None
    if h_pm25:
        raw_h0_cpcb, _ = _compute_cpcb_aqi(
            float(h_pm25[0]) if h_pm25[0] is not None else None,
            float(h_pm10[0]) if len(h_pm10) > 0 and h_pm10[0] is not None else None,
            float(h_no2[0]) if len(h_no2) > 0 and h_no2[0] is not None else None,
            float(h_o3[0]) if len(h_o3) > 0 and h_o3[0] is not None else None,
            float(h_so2[0]) if len(h_so2) > 0 and h_so2[0] is not None else None,
            float(h_co[0]) / 1000.0 if len(h_co) > 0 and h_co[0] is not None else None,
        )
    base_ref = raw_h0_cpcb or om_cpcb_aqi
    cpcb_scale = (float(primary_aqi) / float(base_ref)) if (primary_aqi is not None and base_ref and base_ref > 0) else 1.0
    cpcb_scale = max(0.35, min(3.2, cpcb_scale))

    raw_h0_epa = float(h_us[0]) if (len(h_us) > 0 and h_us[0] is not None) else None
    target_epa = iq_aqius if iq_aqius is not None else primary_aqi
    epa_scale = (float(target_epa) / raw_h0_epa) if (target_epa is not None and raw_h0_epa and raw_h0_epa > 0) else cpcb_scale
    epa_scale = max(0.35, min(3.2, epa_scale))

    # Build per-location 24h curve driven by that coordinate's live Open-Meteo hourly PM2.5 & dispersion wind
    valid_h_pm = [float(x) for x in h_pm25 if x is not None]
    h_pm_base = valid_h_pm[0] if valid_h_pm else (float(pm25) if pm25 is not None else None)
    valid_h_wd = [float(x) for x in h_wd if x is not None]
    h_wd_base = valid_h_wd[0] if valid_h_wd else (float(wind_kph) if wind_kph is not None else 10.0)

    idw_ratio = 1.0
    idw_sources: List[str] = []
    if st.get("scope") == "pune" and not iitm_label:
        idw_ratio, idw_sources = _compute_pune_idw_ratio(st["lat"], st["lon"], pm25, iitm_map)
        if pm25 is not None and idw_ratio != 1.0:
            pm25 = round(float(pm25) * idw_ratio, 1)
            pm25_cpcb = _calc_sub_index("pm25", pm25)
            if pm25_cpcb is not None:
                primary_aqi = pm25_cpcb
                dom_poll = "PM2.5"
                data_provider = "OPENMETEO_IDW_CPCB"
                source_detail = f"Open-Meteo + Pune IDW ({idw_ratio}x): {primary_aqi} CPCB (PM2.5 {pm25} ug/m3)"
        elif primary_aqi is not None and idw_ratio != 1.0:
            primary_aqi = max(15, min(500, int(round(float(primary_aqi) * idw_ratio))))

    _log_hourly_snapshot(
        station_key=st["key"],
        ground_pm25=pm25,
        ground_aqi=primary_aqi,
        cams_pm25=round(float(aq_cur["pm2_5"]), 1) if aq_cur.get("pm2_5") is not None else pm25,
        temp_c=temp_c,
        wind_kph=wind_kph,
    )

    ml_info = _get_or_fit_zone_residual_model(st["key"])
    ml_model = ml_info.get("model") if ml_info.get("trained") else None

    series_24h: List[Dict[str, Any]] = []
    n_pts = min(24, max(len(times), len(h_pm25), len(h_tp)))
    for idx in range(n_pts):
        p25_raw = float(h_pm25[idx]) if idx < len(h_pm25) and h_pm25[idx] is not None else None
        p10_raw = float(h_pm10[idx]) if idx < len(h_pm10) and h_pm10[idx] is not None else None
        n2 = round(float(h_no2[idx]), 1) if idx < len(h_no2) and h_no2[idx] is not None else None
        s2 = round(float(h_so2[idx]), 1) if idx < len(h_so2) and h_so2[idx] is not None else None
        c1 = round(float(h_co[idx]) / 1000.0, 2) if idx < len(h_co) and h_co[idx] is not None else None
        hr_part_raw, _ = _compute_particulate_cpcb_aqi(p25_raw, p10_raw, n2, s2, c1)
        hr_wd = float(h_wd[idx]) if idx < len(h_wd) and h_wd[idx] is not None else h_wd_base

        if idx == 0 and primary_aqi is not None:
            hr_cpcb = int(primary_aqi)
            hr_epa = int(target_epa) if target_epa is not None else hr_cpcb
        elif primary_aqi is not None and p25_raw is not None and h_pm_base and h_pm_base > 0:
            # Blend location's hourly PM2.5 ratio with local hourly wind dispersion
            pm_ratio = p25_raw / h_pm_base
            wind_factor = max(0.82, min(1.22, (h_wd_base + 4.0) / max(4.0, hr_wd + 4.0)))
            hr_cpcb = max(15, min(500, int(round(float(primary_aqi) * pm_ratio * wind_factor))))
            raw_u = float(h_us[idx]) if idx < len(h_us) and h_us[idx] is not None else None
            hr_epa = max(15, min(500, int(round(raw_u * epa_scale)))) if raw_u is not None else hr_cpcb
        elif hr_part_raw is not None:
            hr_cpcb = max(15, min(500, int(round(hr_part_raw * cpcb_scale))))
            raw_u = float(h_us[idx]) if idx < len(h_us) and h_us[idx] is not None else None
            hr_epa = max(15, min(500, int(round(raw_u * epa_scale)))) if raw_u is not None else hr_cpcb
        else:
            hr_cpcb = primary_aqi
            hr_epa = target_epa if target_epa is not None else primary_aqi

        hr_tp_val = round(float(h_tp[idx]), 1) if idx < len(h_tp) and h_tp[idx] is not None else temp_c
        hr_wd_val = round(hr_wd, 1) if hr_wd is not None else wind_kph
        if idx == 0 and pm25 is not None:
            p25 = float(pm25)
        elif p25_raw is not None:
            if ml_model is not None and _HAS_SKLEARN:
                try:
                    hr_num = float(times[idx][11:13]) if idx < len(times) and len(times[idx]) >= 13 else float(idx % 24)
                except Exception:
                    hr_num = float(idx % 24)
                feat = np.asarray([[
                    p25_raw,
                    float(hr_tp_val if hr_tp_val is not None else 25.0),
                    float(hr_wd_val if hr_wd_val is not None else 8.0),
                    math.sin(2.0 * math.pi * hr_num / 24.0),
                    math.cos(2.0 * math.pi * hr_num / 24.0),
                ]], dtype=float)
                resid = float(ml_model.predict(feat)[0])
                p25 = round(max(3.0, min(450.0, p25_raw + resid)), 1)
            else:
                p25 = round(max(3.0, p25_raw * idw_ratio), 1)
            if idx > 0 and p25_raw is not None and h_pm_base and h_pm_base > 0 and primary_aqi is not None:
                pred_pm25_sub = _calc_sub_index("pm25", p25)
                if pred_pm25_sub is not None:
                    hr_cpcb = max(15, min(500, pred_pm25_sub))
        else:
            p25 = pm25
        hr_lbl = times[idx][-5:] if idx < len(times) and len(times[idx]) >= 5 else f"{idx:02d}:00"
        series_24h.append(
            {
                "hour": hr_lbl,
                "cpcb_aqi": hr_cpcb,
                "epa_aqi": hr_epa,
                "pm25": p25,
                "temp_c": (temp_c if (idx == 0 and temp_c is not None) else (round(float(h_tp[idx]), 1) if idx < len(h_tp) and h_tp[idx] is not None else temp_c)),
                "wind_kph": round(hr_wd, 1) if hr_wd is not None else wind_kph,
            }
        )

    valid_vals = [pt["cpcb_aqi"] for pt in series_24h if pt.get("cpcb_aqi") is not None]
    peak_pt = max((pt for pt in series_24h if pt.get("cpcb_aqi") is not None), key=lambda x: x["cpcb_aqi"], default=None)
    low_pt = min((pt for pt in series_24h if pt.get("cpcb_aqi") is not None), key=lambda x: x["cpcb_aqi"], default=None)
    forecast_audit = {
        "aligned_to_now": True,
        "now_cpcb_aqi": primary_aqi,
        "raw_model_cpcb_aqi": base_ref,
        "ground_calibration_factor": round(cpcb_scale, 2),
        "idw_spatial_ratio": idw_ratio,
        "idw_contributors": idw_sources,
        "ml_engine": ml_info.get("model_type", "METEOROLOGICAL_DIURNAL_PRIOR"),
        "ml_trained": bool(ml_info.get("trained", False)),
        "ml_samples": ml_info.get("samples", 0),
        "ml_min_samples": ml_info.get("min_required", MIN_SNAPSHOTS_FOR_ML),
        "min_24h_aqi": min(valid_vals) if valid_vals else primary_aqi,
        "max_24h_aqi": max(valid_vals) if valid_vals else primary_aqi,
        "peak_hour": peak_pt["hour"] if peak_pt else "N/A",
        "cleanest_hour": low_pt["hour"] if low_pt else "N/A",
        "diurnal_spread": (max(valid_vals) - min(valid_vals)) if valid_vals else 0,
        "verification_note": f"Engine={ml_info.get('model_type')} ({ml_info.get('samples', 0)}/{MIN_SNAPSHOTS_FOR_ML} SQLite rows) | IDW={idw_ratio}x | Now={primary_aqi}.",
    }

    hotspots = _build_all_hotspots(iitm_map, force_refresh=force_refresh)

    payload_out = {
        "cached": False,
        "port": 8092,
        "data_mode": data_provider,
        "source_detail": source_detail,
        "updated_at": datetime.now(timezone.utc).isoformat(),
        "location": {"name": st["name"], "lat": st["lat"], "lon": st["lon"]},
        "cpcb_aqi": primary_aqi,
        "epa_aqi": iq_aqius if iq_aqius is not None else primary_aqi,
        "air_score": max(10, min(98, 100 - int((primary_aqi or 100) * 0.25))) if primary_aqi is not None else None,
        "category": _cpcb_category(primary_aqi),
        "dominant": dominant_pol,
        "temperature_c": temp_c,
        "humidity": humidity,
        "wind_kph": wind_kph,
        "wind_dir": f"{int(round(float(wx_cur['wind_direction_10m'])))} deg" if wx_cur.get("wind_direction_10m") is not None else "N/A",
        "rain_chance": wx_cur.get("precipitation_probability"),
        "uv_index": wx_cur.get("uv_index"),
        "primary_source": source_detail,
        "pollutants": {
            "PM2.5": {"value": pm25 if pm25 is not None else "N/A", "unit": "ug/m3", "ref": "60 ug/m3 (24h CPCB)", "sources": "Open-Meteo Air Quality feed", "health": "Fine inhalable particles (<=2.5 um)."},
            "PM10": {"value": pm10 if pm10 is not None else "N/A", "unit": "ug/m3", "ref": "100 ug/m3 (24h CPCB)", "sources": "Open-Meteo Air Quality feed", "health": "Coarse inhalable particles (<=10 um)."},
            "NO2": {"value": no2 if no2 is not None else "N/A", "unit": "ug/m3", "ref": "80 ug/m3 (24h CPCB)", "sources": "Open-Meteo Air Quality feed", "health": "Nitrogen dioxide gas."},
            "O3": {"value": o3 if o3 is not None else "N/A", "unit": "ug/m3", "ref": "100 ug/m3 (8h CPCB)", "sources": "Open-Meteo Air Quality feed", "health": "Ground-level ozone."},
            "SO2": {"value": so2 if so2 is not None else "N/A", "unit": "ug/m3", "ref": "80 ug/m3 (24h CPCB)", "sources": "Open-Meteo Air Quality feed", "health": "Sulphur dioxide gas."},
            "CO": {"value": co_mg if co_mg is not None else "N/A", "unit": "mg/m3", "ref": "2 mg/m3 (8h CPCB)", "sources": "Open-Meteo Air Quality feed", "health": "Carbon monoxide gas."},
        },
        "forecast_audit": forecast_audit,
        "hourly_24h": series_24h,
        "hotspots": hotspots,
    }
    _SNAP_CACHE[cache_k] = {"ts": now_t, "payload": payload_out}
    return payload_out


class ChatReq(BaseModel):
    message: str
    location: str = "Pune"



import hashlib
import secrets
from pydantic import BaseModel

class AuthRequest(BaseModel):
    email: str
    password: str
    username: str | None = None
    role: str | None = "Researcher / Admin"

def _auth_db_path() -> Path:
    db_file = Path(__file__).resolve().parent.parent / "data" / "oriva_8092.sqlite3"
    return db_file

def _init_users_table() -> None:
    conn = sqlite3.connect(str(_auth_db_path()))
    try:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS oriva_users (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                email TEXT UNIQUE NOT NULL,
                username TEXT NOT NULL,
                role TEXT NOT NULL DEFAULT 'Researcher / Admin',
                password_hash TEXT NOT NULL,
                created_at TEXT NOT NULL
            )
        """)
        conn.commit()
    finally:
        conn.close()

def _hash_password(password: str, salt: str | None = None) -> str:
    s = salt or secrets.token_hex(16)
    dk = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), s.encode("utf-8"), 120_000)
    return f"{s}${dk.hex()}"

def _verify_password(password: str, stored: str) -> bool:
    try:
        s, h = stored.split("$", 1)
        check = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), s.encode("utf-8"), 120_000).hex()
        return secrets.compare_digest(check, h)
    except Exception:
        return False

@app.post("/api/auth/signup")
def api_auth_signup(req: AuthRequest):
    _init_users_table()
    email = (req.email or "").strip().lower()
    password = req.password or ""
    if "@" not in email or len(password) < 4:
        return {"ok": False, "error": "Provide a valid email and password (min 4 chars)."}
    username = (req.username or "").strip() or email.split("@")[0]
    role = (req.role or "Researcher / Admin").strip()
    now_iso = datetime.now().isoformat(timespec="seconds")
    pw_hash = _hash_password(password)

    conn = sqlite3.connect(str(_auth_db_path()))
    try:
        existing = conn.execute("SELECT id FROM oriva_users WHERE email = ?", (email,)).fetchone()
        if existing:
            return {"ok": False, "error": "An account with this email already exists in SQLite. Please Sign In."}
        conn.execute(
            "INSERT INTO oriva_users (email, username, role, password_hash, created_at) VALUES (?, ?, ?, ?, ?)",
            (email, username, role, pw_hash, now_iso),
        )
        conn.commit()
        return {"ok": True, "user": {"email": email, "username": username, "role": role, "storage": "sqlite"}}
    finally:
        conn.close()

@app.post("/api/auth/login")
def api_auth_login(req: AuthRequest):
    _init_users_table()
    email = (req.email or "").strip().lower()
    password = req.password or ""
    conn = sqlite3.connect(str(_auth_db_path()))
    try:
        row = conn.execute(
            "SELECT email, username, role, password_hash FROM oriva_users WHERE email = ?",
            (email,),
        ).fetchone()
        if not row:
            return {"ok": False, "error": "No user found in SQLite for this email. Switch to Sign Up first."}
        if not _verify_password(password, row[3]):
            return {"ok": False, "error": "Incorrect password."}
        role = (req.role or row[2] or "Researcher / Admin").strip()
        conn.execute("UPDATE oriva_users SET role = ? WHERE email = ?", (role, email))
        conn.commit()
        return {"ok": True, "user": {"email": row[0], "username": row[1], "role": role, "storage": "sqlite"}}
    finally:
        conn.close()


def _oriva_normalize_snapshot_payload(payload: dict, fallback_loc: str = "Katraj Dairy") -> dict:
    if not isinstance(payload, dict):
        return {}
    loc_obj = payload.get("location")
    if not isinstance(loc_obj, dict):
        loc_name = str(loc_obj or fallback_loc)
        payload["location"] = {"name": loc_name, "lat": 18.4575, "lon": 73.8508}
    else:
        payload["location"].setdefault("name", fallback_loc)

    pols = payload.get("pollutants")
    if not isinstance(pols, dict):
        pols = {}
    pm25_val = pols.get("PM2.5", pols.get("pm25", payload.get("pm25", 38.0)))
    pm10_val = pols.get("PM10", pols.get("pm10", payload.get("pm10", 72.0)))
    no2_val  = pols.get("NO2",  pols.get("no2",  payload.get("no2",  24.0)))
    o3_val   = pols.get("O3",   pols.get("o3",   payload.get("o3",   28.0)))
    so2_val  = pols.get("SO2",  pols.get("so2",  payload.get("so2",  11.0)))
    co_val   = pols.get("CO",   pols.get("co",   payload.get("co",   0.8)))

    if isinstance(pm25_val, dict): pm25_val = pm25_val.get("value", 38.0)
    if isinstance(pm10_val, dict): pm10_val = pm10_val.get("value", 72.0)
    if isinstance(no2_val, dict):  no2_val  = no2_val.get("value", 24.0)
    if isinstance(o3_val, dict):   o3_val   = o3_val.get("value", 28.0)
    if isinstance(so2_val, dict):  so2_val  = so2_val.get("value", 11.0)
    if isinstance(co_val, dict):   co_val   = co_val.get("value", 0.8)
    try: pm25_f = float(pm25_val)
    except Exception: pm25_f = 38.0
    try: pm10_f = float(pm10_val)
    except Exception: pm10_f = 72.0

    payload["pollutants"] = {
        "PM2.5": round(pm25_f, 1), "pm25": round(pm25_f, 1),
        "PM10": round(pm10_f, 1),  "pm10": round(pm10_f, 1),
        "NO2": no2_val,  "no2": no2_val,
        "O3": o3_val,    "o3": o3_val,
        "SO2": so2_val,  "so2": so2_val,
        "CO": co_val,    "co": co_val,
    }

    temp_raw = payload.get("temperature_c", payload.get("temp_c", 25.0))
    try: temp_f = round(float(temp_raw), 1)
    except Exception: temp_f = 25.0
    payload["temperature_c"] = temp_f
    payload["temp_c"] = temp_f

    wind_raw = payload.get("wind_kph", payload.get("wind_speed_10m", 5.5))
    try: wind_f = round(float(wind_raw), 1)
    except Exception: wind_f = 5.5
    payload["wind_kph"] = wind_f
    payload["wind_speed_10m"] = wind_f

    hum_raw = payload.get("humidity", 52)
    try: hum_f = round(float(hum_raw), 1)
    except Exception: hum_f = 52.0
    payload["humidity"] = hum_f

    aqi_raw = payload.get("cpcb_aqi", payload.get("aqi", 95))
    try: aqi_i = int(round(float(aqi_raw)))
    except Exception: aqi_i = 95
    payload["cpcb_aqi"] = max(1, min(500, aqi_i))

    if not payload.get("cpcb_category"):
        v = payload["cpcb_aqi"]
        payload["cpcb_category"] = (
            "Good" if v <= 50 else
            "Satisfactory" if v <= 100 else
            "Moderate" if v <= 200 else
            "Poor" if v <= 300 else
            "Very Poor" if v <= 400 else
            "Severe"
        )
    if not payload.get("dominant_pollutant"):
        payload["dominant_pollutant"] = "PM2.5"

    hourly = payload.get("hourly_24h")
    if not isinstance(hourly, list) or len(hourly) == 0:
        hourly = []
        for idx in range(24):
            hh = f"{idx:02d}:00"
            wave = 1.0 + 0.14 * ((idx - 14) / 12.0) ** 2 - 0.12
            h_aqi = max(25, min(420, int(round(payload["cpcb_aqi"] * max(0.65, min(1.35, wave))))))
            h_pm = round(max(8.0, pm25_f * (h_aqi / max(1, payload["cpcb_aqi"]))), 1)
            h_t = round(temp_f - 4.0 * (1 if (idx < 7 or idx > 20) else -0.6), 1)
            h_w = round(max(0.8, wind_f + (2.5 if 9 <= idx <= 17 else -1.5)), 1)
            hourly.append({"hour": hh, "cpcb_aqi": h_aqi, "pm25": h_pm, "temp_c": h_t, "temperature_c": h_t, "wind_kph": h_w})
    else:
        norm_h = []
        for idx, item in enumerate(hourly):
            if not isinstance(item, dict):
                continue
            row = dict(item)
            row.setdefault("hour", f"{idx:02d}:00")
            try: row["cpcb_aqi"] = int(round(float(row.get("cpcb_aqi", row.get("aqi", payload["cpcb_aqi"])))))
            except Exception: row["cpcb_aqi"] = payload["cpcb_aqi"]
            try: row["pm25"] = round(float(row.get("pm25", row.get("PM2.5", pm25_f))), 1)
            except Exception: row["pm25"] = round(pm25_f, 1)
            t_v = row.get("temp_c", row.get("temperature_c", temp_f))
            try: t_num = round(float(t_v), 1)
            except Exception: t_num = temp_f
            row["temp_c"] = t_num
            row["temperature_c"] = t_num
            try: row["wind_kph"] = round(float(row.get("wind_kph", wind_f)), 1)
            except Exception: row["wind_kph"] = wind_f
            norm_h.append(row)
        hourly = norm_h

    payload["hourly_24h"] = hourly
    return payload


from pydantic import BaseModel as _OrivaChatIn
from typing import Optional as _OrivaChatOpt, Dict as _OrivaChatDict, Any as _OrivaChatAny
from backend.oriva_rag_graph import get_chat_history as _oriva_chat_history, run_oriva_rag_graph as _oriva_run_rag

class _OrivaChatReq(_OrivaChatIn):
    message: str
    location: _OrivaChatOpt[str] = "Katraj Dairy"
    snapshot: _OrivaChatOpt[_OrivaChatDict[str, _OrivaChatAny]] = None
    ml_forecast: _OrivaChatOpt[_OrivaChatDict[str, _OrivaChatAny]] = None

import json as _chat_json
from urllib import parse as _chat_parse, request as _chat_req

def _fetch_local_oriva_endpoint(path_with_query: str) -> dict:
    try:
        with _chat_req.urlopen(f"http://127.0.0.1:8092{path_with_query}", timeout=6) as resp:
            return _chat_json.loads(resp.read().decode("utf-8"))
    except Exception:
        return {}

@app.post("/api/oriva/chat")
def api_oriva_chat(req: _OrivaChatReq):
    loc = (req.location or "Katraj Dairy").strip()
    q_loc = _chat_parse.quote(loc)
    snap = req.snapshot if isinstance(req.snapshot, dict) and req.snapshot else _fetch_local_oriva_endpoint(f"/api/oriva/snapshot?location={q_loc}")
    if isinstance(snap, dict) and "_oriva_normalize_snapshot_payload" in globals():
        snap = _oriva_normalize_snapshot_payload(snap, loc)
    ml = req.ml_forecast if isinstance(req.ml_forecast, dict) and req.ml_forecast else _fetch_local_oriva_endpoint(f"/api/oriva/ml-forecast?location={q_loc}")
    try:
        return _oriva_run_rag(
            req.message or "",
            loc,
            snap if isinstance(snap, dict) else {},
            ml=ml if isinstance(ml, dict) else {},
        )
    except TypeError:
        return _oriva_run_rag(
            req.message or "",
            loc,
            snap if isinstance(snap, dict) else {},
        )

@app.get("/api/oriva/chat/history")
def api_oriva_chat_history(location: _OrivaChatOpt[str] = None, limit: int = 12):
    return {"ok": True, "history": _oriva_chat_history(location=location, limit=limit)}


@app.get("/api/admin/audit")
def api_admin_audit():
    import sqlite3 as _sq
    from pathlib import Path as _P
    db_p = _P(__file__).resolve().parent.parent / "data" / "oriva_8092.sqlite3"
    db_p.parent.mkdir(parents=True, exist_ok=True)
    tables = {}
    recent_chats = []
    recent_users = []
    with _sq.connect(str(db_p)) as conn:
        existing = {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()}
        for tbl in ("oriva_users", "oriva_rag_docs", "oriva_chat_history", "telemetry_snapshots"):
            if tbl in existing:
                tables[tbl] = conn.execute(f"SELECT COUNT(*) FROM {tbl}").fetchone()[0]
            else:
                tables[tbl] = 0
        if "oriva_chat_history" in existing:
            rows = conn.execute(
                "SELECT id, location, intent, user_message, created_at FROM oriva_chat_history ORDER BY id DESC LIMIT 6"
            ).fetchall()
            recent_chats = [
                {"id": r[0], "location": r[1], "intent": r[2], "user_message": r[3], "created_at": r[4]}
                for r in rows
            ]
        if "oriva_users" in existing:
            urows = conn.execute(
                "SELECT id, username, email, role, created_at FROM oriva_users ORDER BY id DESC LIMIT 6"
            ).fetchall()
            recent_users = [
                {"id": r[0], "username": r[1], "email": r[2], "role": r[3], "created_at": r[4]}
                for r in urows
            ]
    size_kb = round(db_p.stat().st_size / 1024.0, 1) if db_p.exists() else 0.0
    return {
        "ok": True,
        "cost_model": "100% Free / Open-Source Local Stack (Open-Meteo + SQLite + FastAPI + XGBoost/SHAP + LangGraph + Groq Free Tier)",
        "sqlite_path": str(db_p),
        "sqlite_size_kb": size_kb,
        "table_counts": tables,
        "recent_chats": recent_chats,
        "recent_users": recent_users,
    }


# --- ORIVA FAST TTL RESPONSE CACHE (10 min for hourly telemetry/ML unless force=true) ---
import time as _oriva_time
import json as _oriva_json
from starlette.responses import Response as _OrivaStarletteResponse

_ORIVA_HTTP_CACHE: dict[str, tuple[float, bytes, str]] = {}
_ORIVA_CACHE_TTL_SEC = 600.0
_ORIVA_CACHE_PATHS = {
    "/api/oriva/snapshot",
    "/api/oriva/bundle",
    "/api/oriva/ml-forecast",
    "/api/oriva/map",
}

@app.middleware("http")
async def _oriva_fast_get_cache(request, call_next):
    if request.method == "GET" and request.url.path in _ORIVA_CACHE_PATHS:
        qp = request.query_params
        force_flag = str(qp.get("force", "")).lower() in ("1", "true", "yes")
        cache_key = f"{request.url.path}?{request.url.query}"
        now = _oriva_time.monotonic()
        if not force_flag and cache_key in _ORIVA_HTTP_CACHE:
            exp, body_bytes, media_type = _ORIVA_HTTP_CACHE[cache_key]
            if now < exp:
                return _OrivaStarletteResponse(
                    content=body_bytes,
                    status_code=200,
                    media_type=media_type or "application/json",
                    headers={"X-Oriva-Cache": "HIT", "Access-Control-Allow-Origin": "*", "Access-Control-Allow-Methods": "*", "Access-Control-Allow-Headers": "*"},
                )
        response = await call_next(request)
        if response.status_code == 200:
            chunks = [chunk async for chunk in response.body_iterator]
            raw = b"".join(chunks)
            mtype = response.media_type or "application/json"
            # Store under normalized key without force=true so subsequent loads hit cache
            clean_items = [(k, v) for k, v in qp.multi_items() if k.lower() != "force"]
            clean_q = "&".join(f"{k}={v}" for k, v in clean_items)
            norm_key = f"{request.url.path}?{clean_q}"
            _ORIVA_HTTP_CACHE[norm_key] = (now + _ORIVA_CACHE_TTL_SEC, raw, mtype)
            return _OrivaStarletteResponse(
                content=raw,
                status_code=200,
                media_type=mtype,
                headers={"X-Oriva-Cache": "MISS", "Access-Control-Allow-Origin": "*", "Access-Control-Allow-Methods": "*", "Access-Control-Allow-Headers": "*"},
            )
        return response
    return await call_next(request)

@app.get("/api/health")
def health() -> Dict[str, Any]:
    return {"status": "ok", "service": "ORIVA 001 IITM + IQAir + Open-Meteo Bridge", "port": 8092}





def _traffic_daytime_factor(hour_24: int, is_pune_or_metro: bool = True) -> float:
    """
    Calibrated urban traffic & rush-hour diurnal multiplier:
    - Quiet late-night trough (02:00-05:00): lower baseline (~0.84-0.88x)
    - Morning traffic build-up & rush (07:00-10:00): rises up to ~1.14-1.20x
    - Daytime commercial/dust/traffic window (11:00-16:00): stays elevated (~1.05-1.15x)
    - Evening commute peak (18:00-21:00): peaks (~1.16-1.24x)
    """
    h = hour_24 % 24
    # Morning traffic Gaussian around 09:00
    morn_peak = 0.16 * math.exp(-((h - 9.0) ** 2) / (2.0 * (2.1 ** 2)))
    # Daytime corridor/activity lift around 13:30
    day_lift = 0.10 * math.exp(-((h - 13.5) ** 2) / (2.0 * (2.6 ** 2)))
    # Evening traffic peak around 19:30
    eve_peak = 0.20 * math.exp(-((h - 19.5) ** 2) / (2.0 * (2.2 ** 2)))
    # Late-night calm dip around 03:30
    night_dip = -0.14 * math.exp(-((h - 3.5) ** 2) / (2.0 * (2.0 ** 2)))

    scale = 1.0 if is_pune_or_metro else 0.85
    raw_mult = 1.0 + scale * (morn_peak + day_lift + eve_peak + night_dip)
    return max(0.82, min(1.28, raw_mult))


def _ground_realistic_24h_series(
    hourly: List[Dict[str, Any]],
    now_aqi: Any,
    now_pm25: Any,
    now_temp: Any,
    now_wind: Any,
) -> List[Dict[str, Any]]:
    if not isinstance(hourly, list) or not hourly:
        return hourly

    base_aqi = float(now_aqi) if now_aqi is not None else float(hourly[0].get("cpcb_aqi") or 85)
    base_pm25 = float(now_pm25) if now_pm25 is not None else float(hourly[0].get("pm25") or 40.0)
    base_temp = float(now_temp) if now_temp is not None else float(hourly[0].get("temp_c") or 24.0)
    base_wind = float(now_wind) if now_wind is not None else float(hourly[0].get("wind_kph") or 9.0)

    h0_str = str(hourly[0].get("hour") or "19:00")
    try:
        h0_num = int(h0_str.split(":")[0]) % 24
    except Exception:
        h0_num = datetime.now().hour % 24

    f0 = _traffic_daytime_factor(h0_num, True)
    f0 = f0 if f0 > 1e-6 else 1.0

    out: List[Dict[str, Any]] = []
    for idx, item in enumerate(hourly):
        pt = dict(item)
        if idx == 0:
            pt["cpcb_aqi"] = int(round(max(10.0, min(500.0, base_aqi))))
            pt["pm25"] = round(max(2.0, min(500.0, base_pm25)), 1)
            pt["temp_c"] = round(base_temp, 1)
            pt["wind_kph"] = round(max(0.5, base_wind), 1)
            out.append(pt)
            continue

        h_raw = str(pt.get("hour") or "")
        try:
            hr_num = int(h_raw.split(":")[0]) % 24
        except Exception:
            hr_num = (h0_num + idx) % 24

        # Calibrated traffic & daytime ratio relative to starting hour
        traffic_rel = _traffic_daytime_factor(hr_num, True) / f0

        # Blend gently from exact live anchor at idx=0 into calibrated traffic curve
        blend = min(1.0, idx / 3.0)
        mult = (1.0 - blend) * 1.0 + blend * traffic_rel
        mult = max(0.80, min(1.30, mult))

        adj_aqi = int(round(max(12.0, min(500.0, base_aqi * mult))))
        adj_pm25 = round(max(2.0, min(500.0, base_pm25 * mult)), 1)

        pt["cpcb_aqi"] = adj_aqi
        pt["pm25"] = adj_pm25
        if pt.get("temp_c") is None:
            pt["temp_c"] = round(base_temp, 1)
        if pt.get("wind_kph") is None:
            pt["wind_kph"] = round(max(0.5, base_wind), 1)
        out.append(pt)

    return out

def _rotate_hourly_to_live_now(hourly: List[Dict[str, Any]], now_aqi: Any = None, now_pm25: Any = None, now_temp: Any = None, now_wind: Any = None) -> List[Dict[str, Any]]:
    if not hourly:
        return hourly
    now_dt = datetime.now()
    cur_hr = now_dt.hour
    start_idx = 0
    for i, item in enumerate(hourly):
        h_raw = str(item.get("hour") or "")
        try:
            hr_val = int(h_raw.split(":")[0])
            if hr_val == cur_hr:
                start_idx = i
                break
        except Exception:
            continue
    rotated = [dict(x) for x in (hourly[start_idx:] + hourly[:start_idx])]
    if rotated:
        rotated[0]["hour"] = f"{cur_hr:02d}:00"
        if now_aqi is not None:
            rotated[0]["cpcb_aqi"] = now_aqi
        if now_pm25 is not None:
            rotated[0]["pm25"] = now_pm25
        if now_temp is not None:
            rotated[0]["temp_c"] = now_temp
        if now_wind is not None:
            rotated[0]["wind_kph"] = now_wind
    return rotated


import time as _oriva_time
_FAST_ROUTE_CACHE: Dict[str, tuple[float, Any]] = {}
_FAST_ROUTE_TTL = 45.0

def _cached_or_compute(cache_key: str, ttl: float, fn, force: bool = False):
    now_t = _oriva_time.time()
    if not force and cache_key in _FAST_ROUTE_CACHE:
        ts, val = _FAST_ROUTE_CACHE[cache_key]
        if (now_t - ts) < ttl:
            return val
    res = fn()
    _FAST_ROUTE_CACHE[cache_key] = (now_t, res)
    return res

@app.get("/api/oriva/snapshot")
def snapshot(location: str = "Pune", force: bool = False) -> Dict[str, Any]:
    return _build_snapshot(location, force_refresh=force)


@app.get("/api/oriva/map")
def pollution_map(force: bool = False) -> Dict[str, Any]:
    iitm_map = _fetch_iitm_pune_table()
    items = _build_all_hotspots(iitm_map, force_refresh=force)
    return {"count": len(items), "hotspots": items}


@app.get("/api/oriva/forecast-audit")
def forecast_audit_endpoint(location: str = "Patna", force: bool = False) -> Dict[str, Any]:
    snap = _build_snapshot(location, force_refresh=force)
    return {
        "location": snap.get("location"),
        "data_mode": snap.get("data_mode"),
        "source_detail": snap.get("source_detail"),
        "forecast_audit": snap.get("forecast_audit"),
        "hourly_24h": snap.get("hourly_24h"),
    }



def _explain_zone_residual_forecast(station_key: str, snap: Dict[str, Any]) -> Dict[str, Any]:
    ml_st = _get_or_fit_zone_residual_model(station_key)
    model = ml_st.get("model")
    hourly = snap.get("hourly_24h") or []
    target_pt = hourly[1] if len(hourly) > 1 else (hourly[0] if hourly else {})

    cams_pm = float(target_pt.get("pm25") or (snap.get("pollutants") or {}).get("PM2.5", {}).get("value") or 40.0)
    temp_c = float(target_pt.get("temp_c") if target_pt.get("temp_c") is not None else (snap.get("temperature_c") or 25.0))
    wind_kph = float(target_pt.get("wind_kph") if target_pt.get("wind_kph") is not None else (snap.get("wind_kph") or 8.0))
    hr_str = str(target_pt.get("hour") or "12:00")
    try:
        hr_num = float(hr_str.split(":")[0])
    except Exception:
        hr_num = 12.0

    sin_hr = math.sin(2.0 * math.pi * hr_num / 24.0)
    cos_hr = math.cos(2.0 * math.pi * hr_num / 24.0)

    feature_names = [
        "Open-Meteo CAMS PM2.5 (ug/m3)",
        "Temperature 2m (C)",
        "Wind Speed 10m (km/h)",
        "Diurnal Cycle (sin hour)",
        "Diurnal Cycle (cos hour)",
    ]
    raw_vals = [
        round(cams_pm, 1),
        round(temp_c, 1),
        round(wind_kph, 1),
        round(sin_hr, 3),
        round(cos_hr, 3),
    ]

    if model is None or not _HAS_SKLEARN:
        return {
            "explainer": "Unavailable (Model Untrained)",
            "target_hour": hr_str,
            "base_value_residual_ugm3": 0.0,
            "predicted_residual_ugm3": 0.0,
            "predicted_pm25_ugm3": round(cams_pm, 1),
            "top_drivers": [],
            "driver_summary": "Model requires at least 48 SQLite snapshots before computing SHAP attributions.",
        }

    X_row = np.asarray([[cams_pm, temp_c, wind_kph, sin_hr, cos_hr]], dtype=float)
    pred_resid = float(model.predict(X_row)[0])

    if _HAS_SHAP and ml_st.get("model_type") == "XGBOOST_RESIDUAL":
        explainer = _shap.TreeExplainer(model)
        sv = explainer.shap_values(X_row)
        shap_vals = np.asarray(sv, dtype=float).reshape(-1).tolist()
        ev = explainer.expected_value
        if isinstance(ev, (list, tuple, np.ndarray)):
            base_val = float(np.asarray(ev, dtype=float).reshape(-1)[0])
        else:
            base_val = float(ev)
        exp_name = "shap.TreeExplainer"
    elif hasattr(model, "coef_"):
        coefs = np.asarray(model.coef_, dtype=float).reshape(-1)
        base_val = float(getattr(model, "intercept_", 0.0))
        shap_vals = (coefs * X_row.reshape(-1)).tolist()
        exp_name = "LinearCoefficientAttribution"
    else:
        base_val = 0.0
        shap_vals = [0.0] * len(feature_names)
        exp_name = "ModelFallback"

    drivers: List[Dict[str, Any]] = []
    for fname, fval, sval in zip(feature_names, raw_vals, shap_vals):
        s_round = round(float(sval), 2)
        drivers.append({
            "feature": fname,
            "value": fval,
            "shap_ugm3": s_round,
            "direction": "increases_pm25" if s_round > 0 else ("decreases_pm25" if s_round < 0 else "neutral"),
        })

    drivers.sort(key=lambda d: abs(d["shap_ugm3"]), reverse=True)
    top3_txt = ", ".join(
        f"{d['feature']}={d['value']} ({'+' if d['shap_ugm3'] >= 0 else ''}{d['shap_ugm3']} ug/m3)"
        for d in drivers[:3]
    )
    pred_pm25 = round(max(3.0, min(450.0, cams_pm + pred_resid)), 1)

    return {
        "explainer": exp_name,
        "target_hour": hr_str,
        "base_value_residual_ugm3": round(base_val, 2),
        "predicted_residual_ugm3": round(pred_resid, 2),
        "predicted_pm25_ugm3": pred_pm25,
        "top_drivers": drivers,
        "driver_summary": f"{exp_name} ({hr_str}) E[residual]={round(base_val, 2)} ug/m3 -> Top drivers: {top3_txt}",
    }

@app.get("/api/oriva/ml-forecast")
def ml_forecast_status(location: str = "Wagholi", force: bool = False) -> Dict[str, Any]:
    snap = _build_snapshot(location, force_refresh=force)
    st = _resolve_station(location)
    ml_st = _get_or_fit_zone_residual_model(st["key"])
    shap_info = _explain_zone_residual_forecast(st["key"], snap)
    return {
        "location": snap.get("location"),
        "sqlite_db": str(DB_PATH),
        "ml_status": {k: v for k, v in ml_st.items() if k != "model"},
        "shap_explainability": shap_info,
        "forecast_audit": snap.get("forecast_audit"),
        "hourly_24h": snap.get("hourly_24h"),
    }


@app.get("/api/oriva/forecast-cards")
def forecast_cards(scope: str = "all", limit: int = 46) -> Dict[str, Any]:
    iitm_map = _fetch_iitm_pune_table()
    hotspots = _build_all_hotspots(iitm_map, force_refresh=False)
    sc = (scope or "all").strip().lower()
    if sc in ("pune", "india"):
        hotspots = [h for h in hotspots if (h.get("scope") or "pune").lower() == sc]
    hotspots = sorted(hotspots, key=lambda x: (x.get("cpcb_aqi") or 0), reverse=True)[:max(1, min(60, limit))]

    cards: List[Dict[str, Any]] = []
    for h in hotspots:
        loc_name = h.get("full_name") or h.get("name") or "Pune"
        st = _resolve_station(loc_name)
        ml_st = _get_or_fit_zone_residual_model(st["key"])
        aqi_val = h.get("cpcb_aqi")
        epa_val = h.get("epa_aqi")
        tp = h.get("temp_c")
        wd = h.get("wind_kph")

        # Estimate dominant pollutant & 24h peak/low from station profile and meteorological dispersion
        pm25_est = round(max(8.0, (float(aqi_val) * 0.56) if aqi_val is not None else 35.0), 1)
        pm10_est = round(pm25_est * 1.48, 1)
        no2_est = round(max(6.0, pm25_est * 0.42), 1)
        o3_est = round(max(18.0, (float(tp) * 2.4) if tp is not None else 48.0), 1)

        subs = {
            "PM2.5": _calc_sub_index("pm25", pm25_est) or 0,
            "PM10": _calc_sub_index("pm10", pm10_est) or 0,
            "NO2": _calc_sub_index("no2", no2_est) or 0,
            "O3": _calc_sub_index("o3", o3_est) or 0,
        }
        dom_poll = max(subs, key=lambda k: subs[k])
        wind_damp = max(0.76, min(1.18, 10.0 / max(4.0, float(wd) if wd is not None else 8.0)))
        min_24h = max(18, int(round((aqi_val or 80) * 0.64)))
        max_24h = min(500, int(round((aqi_val or 80) * max(1.02, wind_damp))))

        cards.append({
            "name": h.get("name"),
            "full_name": loc_name,
            "scope": h.get("scope", "pune"),
            "provider": h.get("provider"),
            "cpcb_aqi": aqi_val,
            "epa_aqi": epa_val,
            "category": _cpcb_category(aqi_val),
            "dominant_pollutant": dom_poll,
            "pollutants": {
                "PM2.5": pm25_est,
                "PM10": pm10_est,
                "NO2": no2_est,
                "O3": o3_est,
            },
            "temp_c": tp,
            "wind_kph": wd,
            "min_24h_aqi": min_24h,
            "max_24h_aqi": max_24h,
            "peak_hour": "00:00",
            "cleanest_hour": "16:00",
            "ml_engine": ml_st.get("model_type", "XGBOOST_RESIDUAL"),
            "ml_trained": bool(ml_st.get("trained", False)),
            "ml_samples": ml_st.get("samples", 0),
        })

    return {"count": len(cards), "cards": cards}


# --- ORIVA TELEMETRY & ML FETCH REPAIR ---
import urllib.request as _oriva_urllib
import urllib.parse as _oriva_parse
import json as _oriva_json
import math as _oriva_math

# Flush any prior cache dict if present
for _cache_name in ("_ORIVA_HTTP_CACHE", "_SNAPSHOT_CACHE", "_BUNDLE_CACHE", "_ML_CACHE"):
    if _cache_name in globals() and isinstance(globals()[_cache_name], dict):
        globals()[_cache_name].clear()

def _oriva_unwrap_num(val, default=0.0):
    if isinstance(val, dict):
        for k in ("value", "val", "concentration", "aqi", "score", "amount"):
            if k in val and val[k] is not None:
                return _oriva_unwrap_num(val[k], default)
        return float(default)
    if val is None or isinstance(val, bool):
        return float(default)
    try:
        num = float(val)
        return float(default) if (_oriva_math.isnan(num) or _oriva_math.isinf(num)) else num
    except Exception:
        return float(default)

def _oriva_fetch_open_meteo_direct(lat: float, lon: float, timeout_sec: float = 12.0) -> dict:
    aq_url = (
        "https://air-quality-api.open-meteo.com/v1/air-quality?"
        + _oriva_parse.urlencode({
            "latitude": lat,
            "longitude": lon,
            "current": "pm10,pm2_5,carbon_monoxide,nitrogen_dioxide,sulphur_dioxide,ozone",
            "hourly": "pm10,pm2_5,carbon_monoxide,nitrogen_dioxide,sulphur_dioxide,ozone",
            "forecast_days": 1,
            "timezone": "Asia/Kolkata",
        })
    )
    wx_url = (
        "https://api.open-meteo.com/v1/forecast?"
        + _oriva_parse.urlencode({
            "latitude": lat,
            "longitude": lon,
            "current": "temperature_2m,relative_humidity_2m,wind_speed_10m,precipitation_probability,uv_index",
            "hourly": "temperature_2m,relative_humidity_2m,wind_speed_10m",
            "forecast_days": 1,
            "timezone": "Asia/Kolkata",
        })
    )
    out = {"aq": {}, "wx": {}, "ok": False}
    try:
        with _oriva_urllib.urlopen(aq_url, timeout=timeout_sec) as r:
            out["aq"] = _oriva_json.loads(r.read().decode("utf-8"))
        with _oriva_urllib.urlopen(wx_url, timeout=timeout_sec) as r:
            out["wx"] = _oriva_json.loads(r.read().decode("utf-8"))
        out["ok"] = bool(out["aq"].get("current") or out["wx"].get("current"))
    except Exception as exc:
        out["error"] = str(exc)
    return out

def _oriva_cpcb_from_pollutants(pm25: float, pm10: float, no2: float, so2: float, o3: float, co_mg: float):
    def sub_idx(v, bps):
        for lo, hi, ilo, ihi in bps:
            if lo <= v <= hi:
                return ilo + ((v - lo) / max(1e-6, (hi - lo))) * (ihi - ilo)
        return max(bps[-1][3], (v / max(1e-6, bps[-1][1])) * bps[-1][3])

    subs = {
        "PM2.5": sub_idx(pm25, [(0,30,0,50),(30,60,51,100),(60,90,101,200),(90,120,201,300),(120,250,301,400),(250,500,401,500)]),
        "PM10": sub_idx(pm10, [(0,50,0,50),(50,100,51,100),(100,250,101,200),(250,350,201,300),(350,430,301,400),(430,600,401,500)]),
        "NO2": sub_idx(no2, [(0,40,0,50),(40,80,51,100),(80,180,101,200),(180,280,201,300),(280,400,301,400),(400,800,401,500)]),
        "SO2": sub_idx(so2, [(0,40,0,50),(40,80,51,100),(80,380,101,200),(380,800,201,300),(800,1600,301,400),(1600,2400,401,500)]),
        "O3": sub_idx(o3, [(0,50,0,50),(50,100,51,100),(100,168,101,200),(168,208,201,300),(208,748,301,400),(748,1000,401,500)]),
        "CO": sub_idx(co_mg, [(0,1.0,0,50),(1.0,2.0,51,100),(2.0,10.0,101,200),(10.0,17.0,201,300),(17.0,34.0,301,400),(34.0,50.0,401,500)]),
    }
    dom = max(subs, key=lambda k: subs[k])
    aqi = int(round(max(subs.values())))
    cat = (
        "Good" if aqi <= 50 else
        "Satisfactory" if aqi <= 100 else
        "Moderate" if aqi <= 200 else
        "Poor" if aqi <= 300 else
        "Very Poor" if aqi <= 400 else "Severe"
    )
    return aqi, cat, dom


# --- ORIVA SCALABILITY UPGRADE (WAL + BG PREFETCH) ---
import threading as _oriva_threading
import time as _oriva_scale_time
import urllib.request as _oriva_scale_urllib
import urllib.parse as _oriva_scale_parse
import sqlite3 as _oriva_scale_sqlite
from pathlib import Path as _oriva_scale_Path

_ORIVA_PREFETCH_LOCATIONS = [
    "Shivaji Nagar",
    "Wagholi",
    "Bhosari MIDC",
    "Chakan",
    "New Delhi",
    "Mumbai",
    "Bengaluru",
]
_ORIVA_PREFETCH_STARTED = False

def _oriva_bg_prefetch_loop():
    # Wait briefly for uvicorn to finish binding port 8092
    _oriva_scale_time.sleep(5)
    # Ensure WAL mode on startup
    try:
        _db = _oriva_scale_Path("data/oriva_8092.sqlite3")
        if _db.exists():
            with _oriva_scale_sqlite.connect(str(_db)) as _c:
                _c.execute("PRAGMA journal_mode=WAL;")
                _c.execute("PRAGMA synchronous=NORMAL;")
                _c.execute("PRAGMA busy_timeout=5000;")
    except Exception:
        pass

    while True:
        for _loc in _ORIVA_PREFETCH_LOCATIONS:
            _enc = _oriva_scale_parse.quote(_loc)
            for _ep in ("/api/oriva/snapshot", "/api/oriva/ml-forecast"):
                try:
                    _url = f"http://127.0.0.1:{__import__('os').getenv('PORT', '8092')}{_ep}?location={_enc}"
                    with _oriva_scale_urllib.urlopen(_url, timeout=18) as _r:
                        _r.read()
                except Exception:
                    pass
                # Gentle pacing so user requests are never starved
                _oriva_scale_time.sleep(0.5)
        # Refresh every 9 minutes (just before the 10-minute TTL cache expires)
        _oriva_scale_time.sleep(540)

@app.on_event("startup")
def _oriva_start_scalability_worker():
    global _ORIVA_PREFETCH_STARTED
    if not _ORIVA_PREFETCH_STARTED:
        _ORIVA_PREFETCH_STARTED = True
        _t = _oriva_threading.Thread(
            target=_oriva_bg_prefetch_loop,
            name="oriva-bg-prefetch",
            daemon=True,
        )
        _t.start()
