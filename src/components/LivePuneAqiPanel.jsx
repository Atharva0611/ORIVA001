import React, { useEffect, useMemo, useState } from "react";

const API_BASE = "http://127.0.0.1:8086";

const getAqiColor = (aqi) => {
  if (aqi == null || Number.isNaN(Number(aqi))) return "#64748b";
  if (aqi <= 50) return "#16a34a";
  if (aqi <= 100) return "#65a30d";
  if (aqi <= 150) return "#d97706";
  if (aqi <= 200) return "#ea580c";
  if (aqi <= 300) return "#dc2626";
  return "#7f1d1d";
};

function Forecast24hChart({ rows, showRawCams, showTemp }) {
  const [hoverIdx, setHoverIdx] = useState(null);

  const chart = useMemo(() => {
    const list = Array.isArray(rows) ? rows.slice(0, 24) : [];
    if (!list.length) return null;

    const width = 940;
    const height = 270;
    const pad = { top: 20, right: 56, bottom: 38, left: 48 };
    const plotW = width - pad.left - pad.right;
    const plotH = height - pad.top - pad.bottom;

    const aqiVals = list.flatMap((r) => {
      const vals = [];
      if (typeof r.aqi === "number") vals.push(r.aqi);
      else if (typeof r.us_aqi === "number") vals.push(r.us_aqi);
      if (showRawCams && typeof r.raw_open_meteo_aqi === "number") vals.push(r.raw_open_meteo_aqi);
      return vals;
    });

    const minAqi = Math.max(0, Math.floor(((aqiVals.length ? Math.min(...aqiVals) : 20) - 10) / 10) * 10);
    const maxAqi = Math.max(minAqi + 40, Math.ceil(((aqiVals.length ? Math.max(...aqiVals) : 150) + 15) / 10) * 10);

    const temps = list.map((r) => r.temperature_2m).filter((v) => typeof v === "number");
    const minTemp = temps.length ? Math.floor(Math.min(...temps) - 2) : 12;
    const maxTemp = temps.length ? Math.ceil(Math.max(...temps) + 2) : 34;

    const xAt = (idx) => (list.length <= 1 ? pad.left + plotW / 2 : pad.left + (idx / (list.length - 1)) * plotW);
    const yAqiAt = (val) => pad.top + plotH - ((val - minAqi) / (maxAqi - minAqi)) * plotH;
    const yTempAt = (val) => pad.top + plotH - ((val - minTemp) / Math.max(1, maxTemp - minTemp)) * plotH;

    const points = list.map((r, idx) => {
      const mainAqi = typeof r.aqi === "number" ? r.aqi : r.us_aqi;
      return {
        idx,
        row: r,
        x: xAt(idx),
        yAqi: typeof mainAqi === "number" ? yAqiAt(mainAqi) : null,
        yRaw: typeof r.raw_open_meteo_aqi === "number" ? yAqiAt(r.raw_open_meteo_aqi) : null,
        yTemp: typeof r.temperature_2m === "number" ? yTempAt(r.temperature_2m) : null,
        mainAqi,
      };
    });

    const toPath = (pts, getter) =>
      pts
        .filter((p) => typeof getter(p) === "number")
        .map((p, i) => `${i === 0 ? "M" : "L"} ${p.x.toFixed(1)} ${getter(p).toFixed(1)}`)
        .join(" ");

    const ticks = [0, 0.25, 0.5, 0.75, 1].map((t) => ({
      y: pad.top + plotH * (1 - t),
      aqiLabel: Math.round(minAqi + t * (maxAqi - minAqi)),
      tempLabel: (minTemp + t * (maxTemp - minTemp)).toFixed(0),
    }));

    return {
      width,
      height,
      pad,
      plotW,
      plotH,
      points,
      ticks,
      aqiPath: toPath(points, (p) => p.yAqi),
      rawPath: toPath(points, (p) => p.yRaw),
      tempPath: toPath(points, (p) => p.yTemp),
    };
  }, [rows, showRawCams, showTemp]);

  if (!chart) {
    return (
      <div style={{ padding: "18px", background: "#f8fafc", border: "1px solid #e2e8f0", borderRadius: "10px", color: "#64748b", fontSize: "13px" }}>
        No 24-hour forecast series returned for this locality.
      </div>
    );
  }

  const activePt = hoverIdx != null ? chart.points[hoverIdx] : chart.points[0];

  return (
    <div style={{ background: "#ffffff", border: "1px solid #e2e8f0", borderRadius: "12px", padding: "14px" }}>
      <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", flexWrap: "wrap", gap: "8px", marginBottom: "10px", fontSize: "12px" }}>
        <div style={{ display: "flex", gap: "14px", flexWrap: "wrap" }}>
          <span><strong style={{ color: "#2563eb" }}>??????</strong> Locality AQI</span>
          {showRawCams && <span><strong style={{ color: "#94a3b8" }}>??????</strong> Raw Open-Meteo</span>}
          {showTemp && <span><strong style={{ color: "#e11d48" }}>??????</strong> Temp ( C)</span>}
        </div>
        {activePt && (
          <div style={{ color: "#334155", fontWeight: 600 }}>
            {activePt.row.hour_label} IST ??? AQI:{" "}
            <span style={{ color: getAqiColor(activePt.mainAqi) }}>{activePt.mainAqi ?? "--"}</span>
            {activePt.row.temperature_2m != null ? ` ??? Temp: ${activePt.row.temperature_2m} C` : ""}
            {activePt.row.pm2_5 != null ? ` ??? PM2.5: ${activePt.row.pm2_5}` : ""}
          </div>
        )}
      </div>

      <div style={{ overflowX: "auto" }}>
        <svg
          viewBox={`0 0 ${chart.width} ${chart.height}`}
          style={{ width: "100%", minWidth: "620px", height: "auto", display: "block" }}
          onMouseLeave={() => setHoverIdx(null)}
        >
          {chart.ticks.map((tk, i) => (
            <g key={i}>
              <line
                x1={chart.pad.left}
                x2={chart.width - chart.pad.right}
                y1={tk.y}
                y2={tk.y}
                stroke="#e2e8f0"
                strokeDasharray="3 3"
              />
              <text x={chart.pad.left - 8} y={tk.y + 4} textAnchor="end" fontSize="11" fill="#64748b">
                {tk.aqiLabel}
              </text>
              {showTemp && (
                <text x={chart.width - chart.pad.right + 8} y={tk.y + 4} textAnchor="start" fontSize="11" fill="#e11d48">
                  {tk.tempLabel}? deg
                </text>
              )}
            </g>
          ))}

          {showRawCams && chart.rawPath && (
            <path d={chart.rawPath} fill="none" stroke="#94a3b8" strokeWidth="1.8" strokeDasharray="5 4" />
          )}
          {showTemp && chart.tempPath && (
            <path d={chart.tempPath} fill="none" stroke="#e11d48" strokeWidth="2" />
          )}
          {chart.aqiPath && (
            <path d={chart.aqiPath} fill="none" stroke="#2563eb" strokeWidth="2.8" />
          )}

          {chart.points.map((pt, idx) => {
            const showLabel = idx % 3 === 0 || idx === chart.points.length - 1;
            const colWidth = chart.plotW / Math.max(1, chart.points.length);
            return (
              <g key={pt.row.time || idx}>
                {typeof pt.yAqi === "number" && (
                  <circle
                    cx={pt.x}
                    cy={pt.yAqi}
                    r={hoverIdx === idx ? 5 : 3}
                    fill={getAqiColor(pt.mainAqi)}
                    stroke="#ffffff"
                    strokeWidth="1.5"
                  />
                )}
                {showLabel && (
                  <text
                    x={pt.x}
                    y={chart.height - chart.pad.bottom + 18}
                    textAnchor="middle"
                    fontSize="11"
                    fill="#475569"
                  >
                    {pt.row.hour_label}
                  </text>
                )}
                <rect
                  x={pt.x - colWidth / 2}
                  y={chart.pad.top}
                  width={Math.max(8, colWidth)}
                  height={chart.plotH}
                  fill="transparent"
                  style={{ cursor: "crosshair" }}
                  onMouseEnter={() => setHoverIdx(idx)}
                />
              </g>
            );
          })}
        </svg>
      </div>
    </div>
  );
}

export default function LivePuneAqiPanel() {
  const [allZones, setAllZones] = useState({});
  const [selectedLocality, setSelectedLocality] = useState("Wakad");
  const [filterText, setFilterText] = useState("");
  const [hourlyPayload, setHourlyPayload] = useState(null);
  const [showRawCams, setShowRawCams] = useState(true);
  const [showTemp, setShowTemp] = useState(true);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  useEffect(() => {
    let active = true;
    async function loadAll() {
      setLoading(true);
      setError("");
      try {
        const res = await fetch(`${API_BASE}/api/aqi/all`);
        if (!res.ok) throw new Error(`Backend /api/aqi/all returned HTTP ${res.status}`);
        const json = await res.json();
        if (!active) return;
        const map = json && typeof json === "object" ? json : {};
        setAllZones(map);
        const keys = Object.keys(map);
        if (keys.length && !map[selectedLocality]) {
          setSelectedLocality(keys.includes("Wakad") ? "Wakad" : keys[0]);
        }
      } catch (err) {
        if (active) setError(err.message || "Could not reach http://127.0.0.1:8086");
      } finally {
        if (active) setLoading(false);
      }
    }
    loadAll();
    return () => { active = false; };
  }, []);

  useEffect(() => {
    let active = true;
    async function loadHourly() {
      if (!selectedLocality) return;
      try {
        const res = await fetch(`${API_BASE}/api/aqi/hourly?locality=${encodeURIComponent(selectedLocality)}`);
        if (!res.ok) return;
        const json = await res.json();
        if (active) setHourlyPayload(json);
      } catch {
        // Error banner already handled if backend is offline
      }
    }
    loadHourly();
    return () => { active = false; };
  }, [selectedLocality]);

  const localityNames = useMemo(() => Object.keys(allZones), [allZones]);
  const visibleLocalities = useMemo(() => {
    const q = filterText.trim().toLowerCase();
    if (!q) return localityNames;
    return localityNames.filter((n) => n.toLowerCase().includes(q));
  }, [localityNames, filterText]);

  const zone = hourlyPayload || allZones[selectedLocality];
  const cur = zone?.current || {};
  const curAqi = cur.aqi ?? cur.us_aqi;
  const hourly = zone?.hourly_24h || [];

  const forecastStats = useMemo(() => {
    if (!hourly.length) return null;
    const aqis = hourly.map((r) => r.aqi ?? r.us_aqi).filter((v) => typeof v === "number");
    const temps = hourly.map((r) => r.temperature_2m).filter((v) => typeof v === "number");
    return {
      minAqi: aqis.length ? Math.min(...aqis) : null,
      maxAqi: aqis.length ? Math.max(...aqis) : null,
      minTemp: temps.length ? Math.min(...temps) : null,
      maxTemp: temps.length ? Math.max(...temps) : null,
    };
  }, [hourly]);

  return (
    <div style={{ padding: "20px", fontFamily: "system-ui, sans-serif", color: "#0f172a", maxWidth: "1240px", margin: "0 auto" }}>
      <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", flexWrap: "wrap", gap: "12px", marginBottom: "14px" }}>
        <div>
          <h2 style={{ margin: 0, fontSize: "22px" }}>ORIVIA Pune 19-Locality AQI & +24h Forecast</h2>
          <p style={{ margin: "4px 0 0", fontSize: "12px", color: "#475569" }}>
            Open-Meteo model-derived locality forecast ??? {localityNames.length} Pune localities loaded
            {zone?.updated_ist ? ` ??? Updated ${zone.updated_ist}` : ""}
          </p>
        </div>

        <div style={{ display: "flex", gap: "8px", flexWrap: "wrap", alignItems: "center" }}>
          <input
            type="text"
            value={filterText}
            onChange={(e) => setFilterText(e.target.value)}
            placeholder="Search locality..."
            style={{ padding: "8px 10px", borderRadius: "8px", border: "1px solid #cbd5e1", fontSize: "13px" }}
          />
          <select
            value={selectedLocality}
            onChange={(e) => setSelectedLocality(e.target.value)}
            style={{ padding: "8px 12px", borderRadius: "8px", border: "1px solid #cbd5e1", fontSize: "14px", fontWeight: 600 }}
          >
            {(localityNames.length ? localityNames : ["Wakad"]).map((loc) => (
              <option key={loc} value={loc}>{loc}</option>
            ))}
          </select>
        </div>
      </div>

      {error && (
        <div style={{ padding: "12px", background: "#fef2f2", border: "1px solid #fecaca", color: "#991b1b", borderRadius: "8px", marginBottom: "14px", fontSize: "13px" }}>
          {error} ??? start FastAPI on 127.0.0.1:8086 to load live forecast data.
        </div>
      )}

      {loading ? (
        <div style={{ padding: "24px", textAlign: "center", color: "#475569" }}>Loading 19 Pune localities and 24-hour forecasts...</div>
      ) : (
        <>
          <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(190px, 1fr))", gap: "12px", marginBottom: "20px" }}>
            <div style={{ padding: "14px", borderRadius: "12px", background: "#f8fafc", border: "1px solid #e2e8f0" }}>
              <div style={{ fontSize: "12px", color: "#64748b" }}>{selectedLocality} Current AQI</div>
              <div style={{ fontSize: "30px", fontWeight: 700, color: getAqiColor(curAqi) }}>{curAqi ?? "--"}</div>
              <div style={{ fontSize: "12px", fontWeight: 600 }}>{zone?.category || "--"}</div>
            </div>
            <div style={{ padding: "14px", borderRadius: "12px", background: "#f8fafc", border: "1px solid #e2e8f0" }}>
              <div style={{ fontSize: "12px", color: "#64748b" }}>24h AQI Range</div>
              <div style={{ fontSize: "22px", fontWeight: 700, marginTop: "6px" }}>
                {forecastStats?.minAqi ?? "--"} ??? {forecastStats?.maxAqi ?? "--"}
              </div>
              <div style={{ fontSize: "12px", color: "#64748b" }}>PM2.5: {cur.pm2_5 ?? "--"} ??g/m??</div>
            </div>
            <div style={{ padding: "14px", borderRadius: "12px", background: "#f8fafc", border: "1px solid #e2e8f0" }}>
              <div style={{ fontSize: "12px", color: "#64748b" }}>Current Temp & 24h Span</div>
              <div style={{ fontSize: "22px", fontWeight: 700, marginTop: "6px" }}>
                {cur.temperature_2m != null ? `${cur.temperature_2m} C` : "--"}
              </div>
              <div style={{ fontSize: "12px", color: "#64748b" }}>
                24h: {forecastStats?.minTemp != null ? `${forecastStats.minTemp} C` : "--"} to {forecastStats?.maxTemp != null ? `${forecastStats.maxTemp} C` : "--"}
              </div>
            </div>
            <div style={{ padding: "14px", borderRadius: "12px", background: "#f8fafc", border: "1px solid #e2e8f0" }}>
              <div style={{ fontSize: "12px", color: "#64748b" }}>Coordinates & Wind</div>
              <div style={{ fontSize: "14px", fontWeight: 700, marginTop: "6px" }}>
                {zone?.coordinates?.lat ?? "--"}, {zone?.coordinates?.lon ?? "--"}
              </div>
              <div style={{ fontSize: "12px", color: "#64748b" }}>Wind: {cur.wind_speed_10m ?? "--"} km/h</div>
            </div>
          </div>

          <h3 style={{ fontSize: "15px", marginBottom: "10px" }}>
            All Pune Localities ({visibleLocalities.length} / {localityNames.length})
          </h3>
          <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fill, minmax(150px, 1fr))", gap: "10px", marginBottom: "22px" }}>
            {visibleLocalities.map((loc) => {
              const item = allZones[loc];
              const zAqi = item?.current?.aqi ?? item?.current?.us_aqi;
              const isSelected = loc === selectedLocality;
              return (
                <button
                  key={loc}
                  type="button"
                  onClick={() => setSelectedLocality(loc)}
                  style={{
                    textAlign: "left",
                    padding: "10px 12px",
                    borderRadius: "10px",
                    cursor: "pointer",
                    background: isSelected ? "#eff6ff" : "#ffffff",
                    border: isSelected ? "2px solid #2563eb" : "1px solid #e2e8f0",
                  }}
                >
                  <div style={{ fontSize: "13px", fontWeight: 600 }}>{loc}</div>
                  <div style={{ fontSize: "20px", fontWeight: 700, color: getAqiColor(zAqi) }}>{zAqi ?? "--"}</div>
                  <div style={{ fontSize: "11px", color: "#64748b" }}>
                    {item?.current?.temperature_2m != null ? `${item.current.temperature_2m} C` : "--"} ??? {item?.category || "--"}
                  </div>
                </button>
              );
            })}
          </div>

          <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", flexWrap: "wrap", gap: "10px", marginBottom: "10px" }}>
            <h3 style={{ fontSize: "15px", margin: 0 }}>{selectedLocality} ??? 24-Hour AQI & Temperature Forecast</h3>
            <div style={{ display: "flex", gap: "12px", fontSize: "12px", color: "#334155" }}>
              <label style={{ display: "flex", alignItems: "center", gap: "4px", cursor: "pointer" }}>
                <input type="checkbox" checked={showRawCams} onChange={(e) => setShowRawCams(e.target.checked)} />
                Raw Open-Meteo
              </label>
              <label style={{ display: "flex", alignItems: "center", gap: "4px", cursor: "pointer" }}>
                <input type="checkbox" checked={showTemp} onChange={(e) => setShowTemp(e.target.checked)} />
                Temperature ( C)
              </label>
            </div>
          </div>

          <div style={{ marginBottom: "22px" }}>
            <Forecast24hChart rows={hourly} showRawCams={showRawCams} showTemp={showTemp} />
          </div>

          <div style={{ overflowX: "auto" }}>
            <table style={{ width: "100%", borderCollapse: "collapse", fontSize: "13px" }}>
              <thead>
                <tr style={{ background: "#f1f5f9", textAlign: "left" }}>
                  <th style={{ padding: "8px" }}>Hour (IST)</th>
                  <th style={{ padding: "8px" }}>Forecast AQI</th>
                  <th style={{ padding: "8px" }}>Raw Open-Meteo</th>
                  <th style={{ padding: "8px" }}>PM2.5</th>
                  <th style={{ padding: "8px" }}>PM10</th>
                  <th style={{ padding: "8px" }}>Temp ( C)</th>
                </tr>
              </thead>
              <tbody>
                {hourly.map((row) => {
                  const rAqi = row.aqi ?? row.us_aqi;
                  return (
                    <tr key={row.time} style={{ borderBottom: "1px solid #e2e8f0" }}>
                      <td style={{ padding: "8px", fontWeight: 600 }}>{row.hour_label}</td>
                      <td style={{ padding: "8px", fontWeight: 700, color: getAqiColor(rAqi) }}>{rAqi ?? "--"}</td>
                      <td style={{ padding: "8px", color: "#64748b" }}>{row.raw_open_meteo_aqi ?? "--"}</td>
                      <td style={{ padding: "8px" }}>{row.pm2_5 ?? "--"}</td>
                      <td style={{ padding: "8px" }}>{row.pm10 ?? "--"}</td>
                      <td style={{ padding: "8px" }}>{row.temperature_2m != null ? `${row.temperature_2m} C` : "--"}</td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        </>
      )}
    </div>
  );
}