from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
import httpx
from datetime import datetime

app = FastAPI(title="ORIVA 001 - Live Hourly AQI Backend")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

PUNE_ZONES = [
    {"id": "shivajinagar", "name": "Shivajinagar", "lat": 18.5308, "lon": 73.8475},
    {"id": "bhosari",      "name": "Bhosari MIDC", "lat": 18.6298, "lon": 73.8470},
    {"id": "wagholi",      "name": "Wagholi",      "lat": 18.5808, "lon": 73.9787},
    {"id": "hinjewadi",    "name": "Hinjewadi",    "lat": 18.5913, "lon": 73.7389},
    {"id": "aundh",        "name": "Aundh",        "lat": 18.5580, "lon": 73.8075},
    {"id": "pashan",       "name": "Pashan",       "lat": 18.5362, "lon": 73.7929},
    {"id": "fc_road",      "name": "FC Road",      "lat": 18.5226, "lon": 73.8412},
    {"id": "karve_road",   "name": "Karve Road",   "lat": 18.5089, "lon": 73.8259},
]

def calc_sub_index(conc: float, breakpoints: list[tuple[float, float, int, int]]) -> int:
    if conc is None:
        return 0
    for c_low, c_high, i_low, i_high in breakpoints:
        if c_low <= conc <= c_high:
            return round(((i_high - i_low) / (c_high - c_low)) * (conc - c_low) + i_low)
    return 500

def compute_cpcb_aqi(pm25: float, pm10: float, no2: float, so2: float, o3: float) -> tuple[int, str]:
    pm25_bp = [(0,30,0,50), (30,60,51,100), (60,90,101,200), (90,120,201,300), (120,250,301,400), (250,500,401,500)]
    pm10_bp = [(0,50,0,50), (50,100,51,100), (100,250,101,200), (250,350,201,300), (350,430,301,400), (430,600,401,500)]
    no2_bp  = [(0,40,0,50), (40,80,51,100), (80,180,101,200), (180,280,201,300), (280,400,301,400), (400,800,401,500)]
    so2_bp  = [(0,40,0,50), (40,80,51,100), (80,380,101,200), (380,800,201,300), (800,1600,301,400), (1600,2400,401,500)]
    o3_bp   = [(0,50,0,50), (50,100,51,100), (100,168,101,200), (168,208,201,300), (208,748,301,400), (748,1000,401,500)]

    sub_indices = {
        "PM2.5": calc_sub_index(pm25, pm25_bp),
        "PM10":  calc_sub_index(pm10, pm10_bp),
        "NO2":   calc_sub_index(no2, no2_bp),
        "SO2":   calc_sub_index(so2, so2_bp),
        "O3":    calc_sub_index(o3, o3_bp),
    }
    dominant = max(sub_indices, key=sub_indices.get)
    return sub_indices[dominant], dominant

def get_cpcb_category(aqi: int) -> str:
    if aqi <= 50:  return "Good"
    if aqi <= 100: return "Satisfactory"
    if aqi <= 200: return "Moderate"
    if aqi <= 300: return "Poor"
    if aqi <= 400: return "Very Poor"
    return "Severe"

@app.get("/api/live-map")
async def get_live_map():
    lats = ",".join(str(z["lat"]) for z in PUNE_ZONES)
    lons = ",".join(str(z["lon"]) for z in PUNE_ZONES)

    aqi_url = (
        f"https://air-quality-api.open-meteo.com/v1/air-quality"
        f"?latitude={lats}&longitude={lons}"
        f"&current=pm10,pm2_5,carbon_monoxide,nitrogen_dioxide,sulphur_dioxide,ozone"
        f"&timezone=Asia%2FKolkata"
    )
    weather_url = (
        f"https://api.open-meteo.com/v1/forecast"
        f"?latitude={lats}&longitude={lons}"
        f"&current=temperature_2m,relative_humidity_2m,wind_speed_10m"
        f"&timezone=Asia%2FKolkata"
    )

    async with httpx.AsyncClient(timeout=15.0) as client:
        aqi_res = await client.get(aqi_url)
        weather_res = await client.get(weather_url)

    if aqi_res.status_code != 200 or weather_res.status_code != 200:
        raise HTTPException(status_code=502, detail="Upstream Open-Meteo API error")

    aqi_data = aqi_res.json()
    weather_data = weather_res.json()

    results = []
    for idx, zone in enumerate(PUNE_ZONES):
        curr_aqi = aqi_data[idx]["current"]
        curr_w = weather_data[idx]["current"]

        pm25 = curr_aqi.get("pm2_5", 0)
        pm10 = curr_aqi.get("pm10", 0)
        no2  = curr_aqi.get("nitrogen_dioxide", 0)
        so2  = curr_aqi.get("sulphur_dioxide", 0)
        o3   = curr_aqi.get("ozone", 0)
        co   = curr_aqi.get("carbon_monoxide", 0)

        cpcb_aqi, dominant = compute_cpcb_aqi(pm25, pm10, no2, so2, o3)

        results.append({
            "id": zone["id"],
            "name": zone["name"],
            "lat": zone["lat"],
            "lon": zone["lon"],
            "aqi": cpcb_aqi,
            "category": get_cpcb_category(cpcb_aqi),
            "dominant_pollutant": dominant,
            "temperature_c": curr_w.get("temperature_2m"),
            "humidity_pct": curr_w.get("relative_humidity_2m"),
            "wind_kmh": curr_w.get("wind_speed_10m"),
            "pollutants": {
                "pm25": pm25,
                "pm10": pm10,
                "no2": no2,
                "so2": so2,
                "o3": o3,
                "co": co,
            },
            "updated_at": curr_aqi.get("time"),
        })

    return {"source": "Open-Meteo Live (CPCB Scale)", "fetched_at": datetime.now().isoformat(), "stations": results}

@app.get("/api/hourly/{zone_id}")
async def get_hourly_series(zone_id: str, hours: int = 24):
    zone = next((z for z in PUNE_ZONES if z["id"] == zone_id), None)
    if not zone:
        raise HTTPException(status_code=404, detail=f"Zone '{zone_id}' not found")

    url = (
        f"https://air-quality-api.open-meteo.com/v1/air-quality"
        f"?latitude={zone['lat']}&longitude={zone['lon']}"
        f"&hourly=pm10,pm2_5,nitrogen_dioxide,sulphur_dioxide,ozone"
        f"&forecast_days=2&timezone=Asia%2FKolkata"
    )

    async with httpx.AsyncClient(timeout=15.0) as client:
        res = await client.get(url)
    if res.status_code != 200:
        raise HTTPException(status_code=502, detail="Failed to fetch hourly data")

    hourly = res.json()["hourly"]
    series = []
    limit = min(hours, len(hourly["time"]))

    for i in range(limit):
        pm25 = hourly["pm2_5"][i]
        pm10 = hourly["pm10"][i]
        no2  = hourly["nitrogen_dioxide"][i]
        so2  = hourly["sulphur_dioxide"][i]
        o3   = hourly["ozone"][i]
        aqi, dominant = compute_cpcb_aqi(pm25, pm10, no2, so2, o3)

        series.append({
            "time": hourly["time"][i],
            "aqi": aqi,
            "category": get_cpcb_category(aqi),
            "dominant_pollutant": dominant,
            "pm25": pm25,
            "pm10": pm10,
            "no2": no2,
        })

    return {"zone": zone["name"], "hours": limit, "hourly": series}
