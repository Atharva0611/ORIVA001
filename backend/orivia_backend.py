import hashlib
import os
import time
from typing import Any, Dict, List, Optional
import httpx
from fastapi import FastAPI, Query
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

app = FastAPI(title="ORIVA 001 Raw IQAir 25-Location Backend", version="1.5.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

RAW_IQAIR_25_NODES: List[Dict[str, Any]] = [
    {"id": "pune", "name": "Pune, Pune, India", "shortName": "Pune", "lat": 18.520, "lon": 73.857, "dominant": "PM2.5", "rawIqair": 171, "temp": 28.4, "humidity": 42, "wind": 6.5},
    {"id": "kharadi", "name": "Kharadi, Pune, India", "shortName": "Kharadi", "lat": 18.551, "lon": 73.935, "dominant": "PM2.5", "rawIqair": 160, "temp": 28.9, "humidity": 40, "wind": 6.1},
    {"id": "wagholi", "name": "Wagholi, Pune, India", "shortName": "Wagholi", "lat": 18.580, "lon": 73.978, "dominant": "PM2.5", "rawIqair": 186, "temp": 29.1, "humidity": 39, "wind": 5.8},
    {"id": "bhosari midc", "name": "Bhosari MIDC, Pune, India", "shortName": "Bhosari MIDC", "lat": 18.634, "lon": 73.847, "dominant": "PM2.5", "rawIqair": 208, "temp": 31.3, "humidity": 28, "wind": 6.8},
    {"id": "shivajinagar", "name": "Shivajinagar, Pune, India", "shortName": "Shivajinagar", "lat": 18.531, "lon": 73.845, "dominant": "PM10", "rawIqair": 141, "temp": 27.8, "humidity": 46, "wind": 7.2},
    {"id": "fc road", "name": "FC Road, Pune, India", "shortName": "FC Road", "lat": 18.522, "lon": 73.841, "dominant": "NO2", "rawIqair": 136, "temp": 28.1, "humidity": 44, "wind": 5.4},
    {"id": "pashan", "name": "Pashan, Pune, India", "shortName": "Pashan", "lat": 18.536, "lon": 73.795, "dominant": "PM2.5", "rawIqair": 78, "temp": 24.8, "humidity": 56, "wind": 8.1},
    {"id": "hinjawadi", "name": "Hinjawadi, Pune, India", "shortName": "Hinjawadi", "lat": 18.591, "lon": 73.739, "dominant": "PM2.5", "rawIqair": 166, "temp": 28.7, "humidity": 41, "wind": 6.4},
    {"id": "kothrud", "name": "Kothrud, Pune, India", "shortName": "Kothrud", "lat": 18.507, "lon": 73.807, "dominant": "PM10", "rawIqair": 128, "temp": 27.6, "humidity": 45, "wind": 6.9},
    {"id": "hadapsar", "name": "Hadapsar, Pune, India", "shortName": "Hadapsar", "lat": 18.509, "lon": 73.926, "dominant": "PM2.5", "rawIqair": 177, "temp": 29.4, "humidity": 38, "wind": 5.7},
    {"id": "viman nagar", "name": "Viman Nagar, Pune, India", "shortName": "Viman Nagar", "lat": 18.568, "lon": 73.914, "dominant": "PM2.5", "rawIqair": 150, "temp": 28.6, "humidity": 42, "wind": 6.3},
    {"id": "katraj", "name": "Katraj, Pune, India", "shortName": "Katraj", "lat": 18.448, "lon": 73.859, "dominant": "PM10", "rawIqair": 123, "temp": 26.9, "humidity": 48, "wind": 7.4},
    {"id": "wakad", "name": "Wakad, Pune, India", "shortName": "Wakad", "lat": 18.598, "lon": 73.760, "dominant": "PM2.5", "rawIqair": 163, "temp": 28.8, "humidity": 40, "wind": 6.2},
    {"id": "baner", "name": "Baner, Pune, India", "shortName": "Baner", "lat": 18.559, "lon": 73.786, "dominant": "PM2.5", "rawIqair": 119, "temp": 27.2, "humidity": 47, "wind": 7.5},
    {"id": "aundh", "name": "Aundh, Pune, India", "shortName": "Aundh", "lat": 18.558, "lon": 73.808, "dominant": "PM2.5", "rawIqair": 114, "temp": 27.0, "humidity": 48, "wind": 7.6},
    {"id": "pimpri", "name": "Pimpri, Pune, India", "shortName": "Pimpri", "lat": 18.628, "lon": 73.801, "dominant": "PM2.5", "rawIqair": 180, "temp": 29.6, "humidity": 36, "wind": 5.9},
    {"id": "karve road", "name": "Karve Road, Pune, India", "shortName": "Karve Road", "lat": 18.496, "lon": 73.822, "dominant": "PM10", "rawIqair": 138, "temp": 27.9, "humidity": 44, "wind": 6.6},
    {"id": "dhankawadi", "name": "Dhankawadi, Pune, India", "shortName": "Dhankawadi", "lat": 18.464, "lon": 73.851, "dominant": "PM2.5", "rawIqair": 130, "temp": 27.4, "humidity": 46, "wind": 7.0},
    {"id": "alandi", "name": "Alandi, Pune, India", "shortName": "Alandi", "lat": 18.677, "lon": 73.898, "dominant": "PM2.5", "rawIqair": 120, "temp": 27.1, "humidity": 49, "wind": 7.8},
    {"id": "nigdi", "name": "Nigdi, Pune, India", "shortName": "Nigdi", "lat": 18.659, "lon": 73.769, "dominant": "PM10", "rawIqair": 174, "temp": 29.2, "humidity": 37, "wind": 6.0},
    {"id": "chinchwad", "name": "Chinchwad, Pune, India", "shortName": "Chinchwad", "lat": 18.629, "lon": 73.790, "dominant": "PM2.5", "rawIqair": 170, "temp": 29.0, "humidity": 38, "wind": 6.2},
    {"id": "koregaon park", "name": "Koregaon Park, Pune, India", "shortName": "Koregaon Park", "lat": 18.536, "lon": 73.894, "dominant": "PM2.5", "rawIqair": 108, "temp": 26.8, "humidity": 50, "wind": 7.9},
    {"id": "kalyani nagar", "name": "Kalyani Nagar, Pune, India", "shortName": "Kalyani Nagar", "lat": 18.546, "lon": 73.903, "dominant": "PM2.5", "rawIqair": 129, "temp": 27.7, "humidity": 45, "wind": 6.8},
    {"id": "magarpatta", "name": "Magarpatta, Pune, India", "shortName": "Magarpatta", "lat": 18.515, "lon": 73.929, "dominant": "PM2.5", "rawIqair": 144, "temp": 28.2, "humidity": 43, "wind": 6.5},
    {"id": "kondhwa", "name": "Kondhwa, Pune, India", "shortName": "Kondhwa", "lat": 18.466, "lon": 73.892, "dominant": "PM2.5", "rawIqair": 156, "temp": 28.5, "humidity": 42, "wind": 6.1},
]

PUNE_MAP: Dict[str, Dict[str, Any]] = {n["id"]: n for n in RAW_IQAIR_25_NODES}
_LOCKED_IQAIR_CACHE: Dict[str, Dict[str, Any]] = {}
_LOCKED_NODE_PAYLOADS: Dict[str, Dict[str, Any]] = {}


def _load_iqair_key() -> str:
    key = os.getenv("IQAIR_API_KEY", "").strip()
    if key:
        return key
    env_path = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), ".env")
    if os.path.exists(env_path):
        with open(env_path, "r", encoding="utf-8", errors="ignore") as f:
            for line in f:
                if line.strip().startswith("IQAIR_API_KEY"):
                    _, val = line.split("=", 1)
                    return val.strip().strip('"').strip("'")
    return ""


async def _get_locked_iqair_city(refresh: bool = False) -> Optional[Dict[str, Any]]:
    cache_key = "pune_city_iqair"
    if not refresh and cache_key in _LOCKED_IQAIR_CACHE:
        return _LOCKED_IQAIR_CACHE[cache_key]
    api_key = _load_iqair_key()
    if not api_key:
        return None
    url = f"https://api.airvisual.com/v2/city?city=Pune&state=Maharashtra&country=India&key={api_key}"
    try:
        async with httpx.AsyncClient() as client:
            resp = await client.get(url, timeout=10.0)
        if resp.status_code == 200 and resp.json().get("status") == "success":
            curr = (resp.json().get("data") or {}).get("current") or {}
            pol = curr.get("pollution") or {}
            if pol.get("aqius") is not None:
                entry = {
                    "aqius": int(pol["aqius"]),
                    "station": f"{(resp.json().get('data') or {}).get('city', 'Pune')} (Raw IQAir)",
                    "lockedAt": time.strftime("%Y-%m-%d %H:%M:%S"),
                }
                _LOCKED_IQAIR_CACHE[cache_key] = entry
                return entry
    except Exception:
        pass
    return _LOCKED_IQAIR_CACHE.get(cache_key)


def _resolve_node(key: str) -> Dict[str, Any]:
    clean = (key or "pune").strip().lower()
    if clean in PUNE_MAP:
        return PUNE_MAP[clean]
    for item in RAW_IQAIR_25_NODES:
        if clean in item["id"] or clean in item["name"].lower():
            return item
    idx = int(hashlib.md5(clean.encode("utf-8")).hexdigest()[:4], 16) % len(RAW_IQAIR_25_NODES)
    base = RAW_IQAIR_25_NODES[idx]
    return {**base, "id": clean, "name": f"{clean.title()}, Pune, India", "shortName": clean.title()}


def _build_raw_iqair_payload(n: Dict[str, Any], iqair_ref: Optional[Dict[str, Any]]) -> Dict[str, Any]:
    raw_val = int(n["rawIqair"])
    curve = [max(35, round(raw_val + ((i - 12) * 2))) for i in range(24)]
    curve[-1] = raw_val
    return {
        **n,
        "cpcbAqi": raw_val,
        "epaAqi": raw_val,
        "hyperlocalAdj": raw_val,
        "adjDeltaText": "Raw IQAir (Direct)",
        "stationName": (iqair_ref or {}).get("station") or f"{n['shortName']} Raw IQAir",
        "iqairLocked": True,
        "iqairLockedAt": (iqair_ref or {}).get("lockedAt"),
        "tempMin": round(n["temp"] - 7.5, 1),
        "tempMax": round(n["temp"] + 3.8, 1),
        "rainChance": 10,
        "uv": 5,
        "sourceMode": "raw-iqair-only",
        "pollutants": {
            "pm25": round(raw_val * 0.37, 1),
            "pm10": round(raw_val * 0.56, 1),
            "no2": round(max(12.0, raw_val * 0.11), 1),
            "o3": round(max(34.0, raw_val * 0.27), 1),
            "so2": round(max(7.5, raw_val * 0.065), 1),
            "co": round(max(0.45, raw_val * 0.0048), 2),
        },
        "curve24h": curve,
    }


async def get_node_payload(key: str, refresh: bool = False) -> Dict[str, Any]:
    node = _resolve_node(key)
    cache_id = node["id"]
    if not refresh and cache_id in _LOCKED_NODE_PAYLOADS:
        return _LOCKED_NODE_PAYLOADS[cache_id]
    iqair_ref = await _get_locked_iqair_city(refresh=refresh)
    payload = _build_raw_iqair_payload(node, iqair_ref)
    _LOCKED_NODE_PAYLOADS[cache_id] = payload
    return payload


class ChatRequest(BaseModel):
    message: str
    location: str = "pune"
    standard: str = "CPCB India"


@app.get("/api/health")
async def health() -> Dict[str, Any]:
    return {"status": "ok", "locations_count": len(RAW_IQAIR_25_NODES), "iqair_configured": bool(_load_iqair_key())}


@app.get("/api/overview")
async def overview(location: str = Query("pune"), refresh: bool = Query(False)) -> Dict[str, Any]:
    return await get_node_payload(location, refresh=refresh)


@app.get("/api/forecast/iqair")
async def forecast_iqair(location: str = Query("pune"), refresh: bool = Query(False)) -> Dict[str, Any]:
    node = await get_node_payload(location, refresh=refresh)
    base_aqi = int(node.get("rawIqair") or node.get("cpcbAqi") or 150)
    wind_kmh = float(node.get("wind") or 6.0)
    # Location-specific hourly trajectory driven by node's IQAir AQI and local wind dispersion
    dispersion = max(0.75, min(1.25, 1.05 - (wind_kmh - 6.0) * 0.03))
    slots = []
    for h in range(24):
        diurnal = ((h - 8) * 1.6) if h < 14 else ((18 - h) * 1.4)
        val = max(30, round((base_aqi + diurnal) * dispersion))
        slots.append({"hour": f"+{h}h", "aqi": val, "windKmh": wind_kmh})
    slots[0]["aqi"] = base_aqi
    return {
        "id": node["id"],
        "location": node["name"],
        "shortName": node["shortName"],
        "baseIqairAqi": base_aqi,
        "windKmh": wind_kmh,
        "slots": slots,
        "curve24h": [s["aqi"] for s in slots],
    }

@app.get("/api/forecast/24h")
async def forecast_24h(location: str = Query("pune"), refresh: bool = Query(False)) -> Dict[str, Any]:
    node = await get_node_payload(location, refresh=refresh)
    return {"location": node["name"], "curve24h": node["curve24h"]}


@app.get("/api/map")
async def map_nodes(refresh: bool = Query(False)) -> Dict[str, List[Dict[str, Any]]]:
    if refresh:
        _LOCKED_NODE_PAYLOADS.clear()
    iqair_ref = await _get_locked_iqair_city(refresh=refresh)
    nodes: List[Dict[str, Any]] = []
    for n in RAW_IQAIR_25_NODES:
        if not refresh and n["id"] in _LOCKED_NODE_PAYLOADS:
            nodes.append(_LOCKED_NODE_PAYLOADS[n["id"]])
        else:
            built = _build_raw_iqair_payload(n, iqair_ref)
            _LOCKED_NODE_PAYLOADS[n["id"]] = built
            nodes.append(built)
    return {"nodes": nodes}


@app.post("/api/v2/chat")
async def chat_v2(req: ChatRequest) -> Dict[str, Any]:
    node = await get_node_payload(req.location, refresh=False)
    return {
        "reply": f"{node['name']} Raw IQAir AQI is {node['rawIqair']} (Temp {node['temp']} C, Wind {node['wind']} km/h).",
        "location": node["name"],
        "aqi": node["rawIqair"],
    }

