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
async def iitm_stations():
    return {"stations": [], "note": "19-locality forecast uses Open-Meteo model-derived series"}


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