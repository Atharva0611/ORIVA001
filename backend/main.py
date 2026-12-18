import os
from typing import Any, Dict, List, Optional
import httpx
from fastapi import FastAPI, Query
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

app = FastAPI(title="ORIVA OO1 Telemetry & RAG API", version="1.0.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://127.0.0.1:5179",
        "http://localhost:5179",
        "http://127.0.0.1:5185",
        "http://localhost:5185",
    ],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

PUNE_NODES: List[Dict[str, Any]] = [
    {"id": "pune", "name": "Pune, Pune, India", "shortName": "Pune", "lat": 18.520, "lon": 73.857, "rawIqair": 171, "dominant": "PM2.5", "temp": 28.4, "humidity": 42, "wind": 6.5},
    {"id": "kharadi", "name": "Kharadi, Pune, India", "shortName": "Kharadi", "lat": 18.551, "lon": 73.935, "rawIqair": 160, "dominant": "PM2.5", "temp": 28.9, "humidity": 40, "wind": 6.1},
    {"id": "wagholi", "name": "Wagholi, Pune, India", "shortName": "Wagholi", "lat": 18.580, "lon": 73.978, "rawIqair": 186, "dominant": "PM2.5", "temp": 29.1, "humidity": 39, "wind": 5.8},
    {"id": "bhosari midc", "name": "Bhosari MIDC, Pune, India", "shortName": "Bhosari MIDC", "lat": 18.634, "lon": 73.847, "rawIqair": 208, "dominant": "PM2.5", "temp": 31.3, "humidity": 28, "wind": 6.8},
    {"id": "shivajinagar", "name": "Shivajinagar, Pune, India", "shortName": "Shivajinagar", "lat": 18.531, "lon": 73.845, "rawIqair": 141, "dominant": "PM10", "temp": 27.8, "humidity": 46, "wind": 7.2},
    {"id": "fc road", "name": "FC Road, Pune, India", "shortName": "FC Road", "lat": 18.522, "lon": 73.841, "rawIqair": 136, "dominant": "NO2", "temp": 28.1, "humidity": 44, "wind": 5.4},
    {"id": "pashan", "name": "Pashan, Pune, India", "shortName": "Pashan", "lat": 18.536, "lon": 73.795, "rawIqair": 78, "dominant": "PM2.5", "temp": 24.8, "humidity": 56, "wind": 8.1},
    {"id": "hinjawadi", "name": "Hinjawadi, Pune, India", "shortName": "Hinjawadi", "lat": 18.591, "lon": 73.739, "rawIqair": 166, "dominant": "PM2.5", "temp": 28.7, "humidity": 41, "wind": 6.4},
    {"id": "kothrud", "name": "Kothrud, Pune, India", "shortName": "Kothrud", "lat": 18.507, "lon": 73.807, "rawIqair": 128, "dominant": "PM10", "temp": 27.6, "humidity": 45, "wind": 6.9},
    {"id": "hadapsar", "name": "Hadapsar, Pune, India", "shortName": "Hadapsar", "lat": 18.509, "lon": 73.926, "rawIqair": 177, "dominant": "PM2.5", "temp": 29.4, "humidity": 38, "wind": 5.7},
    {"id": "viman nagar", "name": "Viman Nagar, Pune, India", "shortName": "Viman Nagar", "lat": 18.568, "lon": 73.914, "rawIqair": 150, "dominant": "PM2.5", "temp": 28.6, "humidity": 42, "wind": 6.3},
    {"id": "katraj", "name": "Katraj, Pune, India", "shortName": "Katraj", "lat": 18.448, "lon": 73.859, "rawIqair": 123, "dominant": "PM10", "temp": 26.9, "humidity": 48, "wind": 7.4},
    {"id": "wakad", "name": "Wakad, Pune, India", "shortName": "Wakad", "lat": 18.598, "lon": 73.760, "rawIqair": 163, "dominant": "PM2.5", "temp": 28.8, "humidity": 40, "wind": 6.2},
    {"id": "baner", "name": "Baner, Pune, India", "shortName": "Baner", "lat": 18.559, "lon": 73.786, "rawIqair": 119, "dominant": "PM2.5", "temp": 27.2, "humidity": 47, "wind": 7.5},
    {"id": "aundh", "name": "Aundh, Pune, India", "shortName": "Aundh", "lat": 18.558, "lon": 73.808, "rawIqair": 114, "dominant": "PM2.5", "temp": 27.0, "humidity": 48, "wind": 7.6},
    {"id": "pimpri", "name": "Pimpri, Pune, India", "shortName": "Pimpri", "lat": 18.628, "lon": 73.801, "rawIqair": 180, "dominant": "PM2.5", "temp": 29.6, "humidity": 36, "wind": 5.9},
    {"id": "karve road", "name": "Karve Road, Pune, India", "shortName": "Karve Road", "lat": 18.496, "lon": 73.822, "rawIqair": 138, "dominant": "PM10", "temp": 27.9, "humidity": 44, "wind": 6.6},
    {"id": "dhankawadi", "name": "Dhankawadi, Pune, India", "shortName": "Dhankawadi", "lat": 18.464, "lon": 73.851, "rawIqair": 130, "dominant": "PM2.5", "temp": 27.4, "humidity": 46, "wind": 7.0},
    {"id": "alandi", "name": "Alandi, Pune, India", "shortName": "Alandi", "lat": 18.677, "lon": 73.898, "rawIqair": 120, "dominant": "PM2.5", "temp": 27.1, "humidity": 49, "wind": 7.8},
    {"id": "nigdi", "name": "Nigdi, Pune, India", "shortName": "Nigdi", "lat": 18.659, "lon": 73.769, "rawIqair": 174, "dominant": "PM10", "temp": 29.2, "humidity": 37, "wind": 6.0},
    {"id": "chinchwad", "name": "Chinchwad, Pune, India", "shortName": "Chinchwad", "lat": 18.629, "lon": 73.790, "rawIqair": 170, "dominant": "PM2.5", "temp": 29.0, "humidity": 38, "wind": 6.2},
    {"id": "koregaon park", "name": "Koregaon Park, Pune, India", "shortName": "Koregaon Park", "lat": 18.536, "lon": 73.894, "rawIqair": 108, "dominant": "PM2.5", "temp": 26.8, "humidity": 50, "wind": 7.9},
    {"id": "kalyani nagar", "name": "Kalyani Nagar, Pune, India", "shortName": "Kalyani Nagar", "lat": 18.546, "lon": 73.903, "rawIqair": 129, "dominant": "PM2.5", "temp": 27.7, "humidity": 45, "wind": 6.8},
    {"id": "magarpatta", "name": "Magarpatta, Pune, India", "shortName": "Magarpatta", "lat": 18.515, "lon": 73.929, "rawIqair": 144, "dominant": "PM2.5", "temp": 28.2, "humidity": 43, "wind": 6.5},
    {"id": "kondhwa", "name": "Kondhwa, Pune, India", "shortName": "Kondhwa", "lat": 18.466, "lon": 73.892, "rawIqair": 156, "dominant": "PM2.5", "temp": 28.5, "humidity": 42, "wind": 6.1},
]

def _find_node(query: str) -> Dict[str, Any]:
    q = (query or "pune").strip().lower()
    for n in PUNE_NODES:
        if n["id"] == q or n["shortName"].lower() == q or q in n["name"].lower():
            return dict(n)
    return dict(PUNE_NODES[0])

async def _fetch_iqair_live(lat: float, lon: float) -> Optional[Dict[str, Any]]:
    api_key = os.getenv("IQAIR_API_KEY", "").strip()
    if not api_key:
        return None
    try:
        url = f"https://api.airvisual.com/v2/nearest_city?lat={lat}&lon={lon}&key={api_key}"
        async with httpx.AsyncClient(timeout=4.0) as client:
            resp = await client.get(url)
            if resp.status_code == 200:
                data = resp.json().get("data", {})
                cur = data.get("current", {})
                pol = cur.get("pollution", {})
                wx = cur.get("weather", {})
                if pol.get("aqius") is not None:
                    return {
                        "aqius": int(pol["aqius"]),
                        "temp": float(wx.get("tp", 28.0)),
                        "humidity": int(wx.get("hu", 42)),
                        "wind": round(float(wx.get("ws", 2.0)) * 3.6, 1),
                        "source": "iqair_live",
                    }
    except Exception:
        return None
    return None

class ChatRequest(BaseModel):
    query: str
    location: Optional[str] = "pune"

@app.get("/api/health")
def health() -> Dict[str, Any]:
    return {
        "status": "ok",
        "service": "ORIVA OO1",
        "iqairKeyConfigured": bool(os.getenv("IQAIR_API_KEY", "").strip()),
        "nodeCount": len(PUNE_NODES),
    }

@app.get("/api/overview")
async def overview(location: str = Query("pune")) -> Dict[str, Any]:
    node = _find_node(location)
    live = await _fetch_iqair_live(node["lat"], node["lon"])
    if live:
        node["rawIqair"] = live["aqius"]
        node["temp"] = live["temp"]
        node["humidity"] = live["humidity"]
        node["wind"] = live["wind"]
        node["source"] = live["source"]
    else:
        node["source"] = "pune_raw_iqair_baseline_fallback"
    return node

@app.get("/api/map")
def map_nodes() -> Dict[str, Any]:
    return {"count": len(PUNE_NODES), "nodes": PUNE_NODES}

@app.get("/api/forecast/iqair")
async def forecast_iqair(location: str = Query("pune")) -> Dict[str, Any]:
    node = _find_node(location)
    live = await _fetch_iqair_live(node["lat"], node["lon"])
    base_aqi = live["aqius"] if live else int(node["rawIqair"])
    wind_kmh = float(node["wind"])
    dispersion = max(0.78, min(1.22, 1.04 - (wind_kmh - 6.0) * 0.025))
    slots = []
    for h in range(25):
        diurnal = ((h - 8) * 1.4) if h < 14 else ((18 - h) * 1.2)
        val = base_aqi if h == 0 else max(30, round((base_aqi + diurnal) * dispersion))
        slots.append({"hour": f"+{h}h", "aqi": val})
    return {
        "id": node["id"],
        "location": node["name"],
        "shortName": node["shortName"],
        "baseIqairAqi": base_aqi,
        "source": live["source"] if live else "iqair_anchored_projection",
        "slots": slots,
        "curve24h": [s["aqi"] for s in slots],
    }

@app.post("/api/v2/chat")
async def chat_v2(req: ChatRequest) -> Dict[str, Any]:
    node = _find_node(req.location or "pune")
    live = await _fetch_iqair_live(node["lat"], node["lon"])
    aqi = live["aqius"] if live else int(node["rawIqair"])
    reply = (
        f"{node['name']} currently shows {aqi} AQI ({node['dominant']} dominant) "
        f"with temperature {node['temp']} C, humidity {node['humidity']}%, and wind {node['wind']} km/h. "
        f"For CPCB AQI above 200, limit prolonged outdoor exertion and use N95 protection in high-traffic or MIDC pockets."
    )
    return {
        "location": node["name"],
        "aqi": aqi,
        "source": live["source"] if live else "pune_raw_iqair_baseline_fallback",
        "reply": reply,
        "citations": ["CPCB India AQI Scale & Health Advisory", "Pune 25-Node Telemetry Index"],
    }

# --- Open-Meteo Hourly AQI & Weather Routes ---
from fastapi import Query as _OMQuery
from backend.open_meteo_service import fetch_locality_open_meteo, fetch_all_pune_localities

@app.get("/api/aqi/hourly")
async def get_open_meteo_hourly(locality: str = _OMQuery("Pune")):
    return await fetch_locality_open_meteo(locality)

@app.get("/api/aqi/all")
async def get_all_pune_open_meteo():
    return await fetch_all_pune_localities()

# --- IITM-EWS Pune Raw Ground Stations Route ---
from backend.iitm_pune_service import fetch_iitm_raw_stations as _fetch_iitm_raw_stations

@app.get("/api/aqi/iitm/stations")
async def get_iitm_pune_stations():
    valid, all_parsed, qa = await _fetch_iitm_raw_stations()
    return {"qa": qa, "active_stations": valid, "all_stations": all_parsed}
