from typing import Optional
from fastapi import APIRouter, Query
from backend.iqair_telemetry import get_all_map_nodes, get_location_telemetry

router = APIRouter()


@router.get("/api/overview")
@router.get("/api/aqi")
async def api_overview(
    location: Optional[str] = Query(default="Pune"),
    q: Optional[str] = Query(default=None),
    lat: Optional[float] = Query(default=None),
    lon: Optional[float] = Query(default=None),
):
    return await get_location_telemetry(q or location or "Pune", lat, lon)


@router.get("/api/map")
@router.get("/api/map/nodes")
@router.get("/api/pune/stations")
@router.get("/api/stations")
async def api_map_nodes():
    return await get_all_map_nodes()


@router.get("/api/forecast/24h")
async def api_forecast_24h(
    location: Optional[str] = Query(default="Pune"),
    lat: Optional[float] = Query(default=None),
    lon: Optional[float] = Query(default=None),
):
    data = await get_location_telemetry(location or "Pune", lat, lon)
    return {
        "location": data["display_name"],
        "aqi": data["aqi"],
        "temp_c": data["temp_c"],
        "wind_kmh": data["wind_kmh"],
        "series": data["hourly_24h"],
        "hourly_24h": data["hourly_24h"],
    }
