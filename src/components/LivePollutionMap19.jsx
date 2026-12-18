import React, { useEffect, useMemo, useRef, useState } from "react";
import L from "leaflet";
import "leaflet/dist/leaflet.css";

const FALLBACK_COORDS = {
  "Wagholi": [18.5808, 73.9787],
  "Shivajinagar": [18.5308, 73.8475],
  "Hinjawadi": [18.5913, 73.7389],
  "Kothrud": [18.5074, 73.8077],
  "Hadapsar": [18.5089, 73.9260],
  "Viman Nagar": [18.5679, 73.9143],
  "Katraj": [18.4575, 73.8677],
  "Wakad": [18.5987, 73.7606],
  "Baner": [18.5590, 73.7868],
  "Aundh": [18.5580, 73.8075],
  "Pimpri": [18.6298, 73.7997],
  "Bhosari MIDC": [18.6299, 73.8470],
  "Kharadi": [18.5538, 73.9477],
  "Balewadi": [18.5764, 73.7793],
  "Magarpatta": [18.5146, 73.9300],
  "Kondhwa": [18.4659, 73.8902],
  "Warje": [18.4864, 73.7997],
  "Yerwada": [18.5529, 73.8797],
  "Pune": [18.5204, 73.8567],
};

function getAqiColor(aqi) {
  const v = Number(aqi) || 0;
  if (v <= 50) return { bg: "#10b981", ring: "rgba(16, 185, 129, 0.35)", label: "Good" };
  if (v <= 100) return { bg: "#84cc16", ring: "rgba(132, 204, 22, 0.35)", label: "Satisfactory" };
  if (v <= 200) return { bg: "#f59e0b", ring: "rgba(245, 158, 11, 0.38)", label: "Moderate" };
  if (v <= 300) return { bg: "#f97316", ring: "rgba(249, 115, 22, 0.40)", label: "Poor" };
  if (v <= 400) return { bg: "#ef4444", ring: "rgba(239, 68, 68, 0.42)", label: "Very Poor" };
  return { bg: "#991b1b", ring: "rgba(153, 27, 27, 0.45)", label: "Severe" };
}

export default function LivePollutionMap19({ selectedLocality = "Pune", onSelectLocality }) {
  const mapHostRef = useRef(null);
  const mapInstanceRef = useRef(null);
  const layerGroupRef = useRef(null);
  const tileLayerRef = useRef(null);

  const [zonesMap, setZonesMap] = useState({});
  const [mapStyle, setMapStyle] = useState("streets");
  const [activeZone, setActiveZone] = useState(selectedLocality || "Pune");
  const [lastUpdated, setLastUpdated] = useState("Loading...");

  useEffect(() => {
    if (selectedLocality) setActiveZone(selectedLocality);
  }, [selectedLocality]);

  useEffect(() => {
    let mounted = true;
    async function loadLiveZones() {
      try {
        const res = await fetch("/api/aqi/all");
        if (!res.ok || !mounted) return;
        const json = await res.json();
        const payload = json?.data || json || {};
        if (mounted && Object.keys(payload).length > 0) {
          setZonesMap(payload);
          const first = Object.values(payload)[0];
          if (first?.updated_ist) setLastUpdated(first.updated_ist);
        }
      } catch (_err) {
        // Retain last valid snapshot
      }
    }
    loadLiveZones();
    const timer = setInterval(loadLiveZones, 60000);
    return () => {
      mounted = false;
      clearInterval(timer);
    };
  }, []);

  // Initialize Leaflet map once
  useEffect(() => {
    if (!mapHostRef.current || mapInstanceRef.current) return;

    const map = L.map(mapHostRef.current, {
      center: [18.545, 73.855],
      zoom: 11,
      zoomControl: true,
    });

    const streets = L.tileLayer(
      "https://{s}.basemaps.cartocdn.com/rastertiles/voyager/{z}/{x}/{y}{r}.png",
      {
        attribution: "&copy; OpenStreetMap &copy; CARTO",
        maxZoom: 19,
      }
    );
    streets.addTo(map);
    tileLayerRef.current = streets;

    const group = L.layerGroup().addTo(map);
    layerGroupRef.current = group;
    mapInstanceRef.current = map;

    setTimeout(() => map.invalidateSize(), 250);

    return () => {
      map.remove();
      mapInstanceRef.current = null;
    };
  }, []);

  // Switch between Google-style Road Map, OpenStreetMap, and Satellite Imagery
  useEffect(() => {
    const map = mapInstanceRef.current;
    if (!map) return;
    if (tileLayerRef.current) {
      map.removeLayer(tileLayerRef.current);
    }

    let url = "https://{s}.basemaps.cartocdn.com/rastertiles/voyager/{z}/{x}/{y}{r}.png";
    let attr = "&copy; OpenStreetMap &copy; CARTO";

    if (mapStyle === "osm") {
      url = "https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png";
      attr = "&copy; OpenStreetMap contributors";
    } else if (mapStyle === "satellite") {
      url = "https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}";
      attr = "Tiles &copy; Esri";
    }

    const nextTile = L.tileLayer(url, { attribution: attr, maxZoom: 19 });
    nextTile.addTo(map);
    tileLayerRef.current = nextTile;
  }, [mapStyle]);

  const zoneList = useMemo(() => {
    return Object.keys(FALLBACK_COORDS).map((name) => {
      const item = zonesMap[name] || {};
      const coords = item.coordinates
        ? [Number(item.coordinates.lat), Number(item.coordinates.lon)]
        : FALLBACK_COORDS[name];
      const cur = item.current || {};
      return {
        locality: name,
        lat: coords[0],
        lon: coords[1],
        aqi: cur.aqi ?? "--",
        category: item.category || getAqiColor(cur.aqi).label,
        pm25: cur.pm2_5 ?? "--",
        pm10: cur.pm10 ?? "--",
        temp: cur.temperature_2m ?? "--",
        wind: cur.wind_speed_10m ?? "--",
        resAdj: cur.residual_model_adjustment ?? 0,
      };
    });
  }, [zonesMap]);

  // Render all 19 hotspot markers + translucent dispersion rings
  useEffect(() => {
    const map = mapInstanceRef.current;
    const group = layerGroupRef.current;
    if (!map || !group) return;

    group.clearLayers();

    zoneList.forEach((z) => {
      const palette = getAqiColor(z.aqi);
      const isSelected = z.locality === activeZone;

      // Translucent hotspot radius circle
      L.circle([z.lat, z.lon], {
        radius: isSelected ? 1900 : 1400,
        color: palette.bg,
        weight: isSelected ? 2 : 1,
        fillColor: palette.bg,
        fillOpacity: isSelected ? 0.28 : 0.16,
      }).addTo(group);

      // Custom AQI badge pin
      const iconHtml = `
        <div style="
          display:flex;
          flex-direction:column;
          align-items:center;
          transform: translate(-50%, -50%);
          cursor:pointer;
        ">
          <div style="
            background:${palette.bg};
            color:#0f172a;
            font-weight:800;
            font-size:12px;
            padding:3px 8px;
            border-radius:999px;
            border:2px solid ${isSelected ? "#ffffff" : "#0f172a"};
            box-shadow:0 0 0 5px ${palette.ring}, 0 4px 10px rgba(0,0,0,0.45);
            white-space:nowrap;
          ">${z.aqi}</div>
          <div style="
            margin-top:2px;
            background:rgba(15,23,42,0.88);
            color:#f8fafc;
            font-size:10px;
            font-weight:600;
            padding:1px 5px;
            border-radius:4px;
            white-space:nowrap;
          ">${z.locality}</div>
        </div>
      `;

      const marker = L.marker([z.lat, z.lon], {
        icon: L.divIcon({
          className: "",
          html: iconHtml,
          iconSize: [0, 0],
        }),
      });

      marker.bindPopup(`
        <div style="min-width:190px;font-family:system-ui,sans-serif;color:#0f172a;">
          <div style="font-weight:800;font-size:14px;margin-bottom:4px;">${z.locality}</div>
          <div style="font-size:12px;margin-bottom:6px;">
            Live AQI: <strong>${z.aqi}</strong> (${z.category})
          </div>
          <div style="font-size:11.5px;line-height:1.5;">
            PM2.5: <strong>${z.pm25} ?g/m?</strong> | PM10: <strong>${z.pm10} ?g/m?</strong><br/>
            Temp: <strong>${z.temp} ?C</strong> | Wind: <strong>${z.wind} km/h</strong><br/>
            Spatial Residual: <strong>${Number(z.resAdj) >= 0 ? "+" : ""}${z.resAdj}</strong>
          </div>
        </div>
      `);

      marker.on("click", () => {
        setActiveZone(z.locality);
        if (onSelectLocality) onSelectLocality(z.locality);
      });

      marker.addTo(group);
    });
  }, [zoneList, activeZone, onSelectLocality]);

  const handleFocusZone = (z) => {
    setActiveZone(z.locality);
    if (onSelectLocality) onSelectLocality(z.locality);
    if (mapInstanceRef.current) {
      mapInstanceRef.current.flyTo([z.lat, z.lon], 13, { duration: 0.7 });
    }
  };

  return (
    <div
      style={{
        width: "100%",
        background: "rgba(15, 23, 42, 0.85)",
        border: "1px solid rgba(148, 163, 184, 0.2)",
        borderRadius: "14px",
        padding: "14px",
        color: "#f8fafc",
      }}
    >
      {/* Top Map Controls */}
      <div
        style={{
          display: "flex",
          justifyContent: "space-between",
          alignItems: "center",
          flexWrap: "wrap",
          gap: "10px",
          marginBottom: "10px",
        }}
      >
        <div>
          <div style={{ fontSize: "16px", fontWeight: 700 }}>
            Pune & PCMC Live 19-Location Pollution Hotspot Map
          </div>
          <div style={{ fontSize: "12px", color: "#94a3b8" }}>
            Live Open-Meteo CAMS + Rolling CPCB + Spatial Residual ? Updated: {lastUpdated}
          </div>
        </div>

        <div style={{ display: "flex", gap: "6px", flexWrap: "wrap" }}>
          {[
            { id: "streets", label: "Road Map" },
            { id: "osm", label: "Street Detail" },
            { id: "satellite", label: "Satellite" },
          ].map((btn) => (
            <button
              key={btn.id}
              type="button"
              onClick={() => setMapStyle(btn.id)}
              style={{
                padding: "5px 11px",
                borderRadius: "8px",
                border: "1px solid rgba(148, 163, 184, 0.3)",
                background: mapStyle === btn.id ? "#0284c7" : "rgba(30, 41, 59, 0.9)",
                color: "#ffffff",
                fontSize: "12px",
                fontWeight: 600,
                cursor: "pointer",
              }}
            >
              {btn.label}
            </button>
          ))}
        </div>
      </div>

      {/* Interactive Real Map Container */}
      <div
        ref={mapHostRef}
        style={{
          width: "100%",
          height: "520px",
          borderRadius: "12px",
          overflow: "hidden",
          border: "1px solid rgba(148, 163, 184, 0.25)",
        }}
      />

      {/* Quick-Jump 19 Locality Hotspot Pills */}
      <div
        style={{
          marginTop: "12px",
          display: "flex",
          flexWrap: "wrap",
          gap: "6px",
        }}
      >
        {zoneList.map((z) => {
          const pal = getAqiColor(z.aqi);
          const selected = z.locality === activeZone;
          return (
            <button
              key={z.locality}
              type="button"
              onClick={() => handleFocusZone(z)}
              style={{
                display: "inline-flex",
                alignItems: "center",
                gap: "6px",
                padding: "4px 9px",
                borderRadius: "999px",
                border: selected ? "1px solid #38bdf8" : "1px solid rgba(148, 163, 184, 0.22)",
                background: selected ? "rgba(56, 189, 248, 0.18)" : "rgba(30, 41, 59, 0.75)",
                color: "#f1f5f9",
                fontSize: "11.5px",
                cursor: "pointer",
              }}
            >
              <span
                style={{
                  width: "8px",
                  height: "8px",
                  borderRadius: "50%",
                  background: pal.bg,
                }}
              />
              <span>{z.locality}</span>
              <strong style={{ color: pal.bg }}>{z.aqi}</strong>
            </button>
          );
        })}
      </div>
    </div>
  );
}