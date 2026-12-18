import React, { useEffect, useMemo, useState } from "react";

const QUICK_STRIP = ["Wagholi", "Pimpri", "Katraj", "Pune", "Hinjawadi", "Hadapsar"];
const METRIC_TABS = [
  { id: "overview", label: "Overview" },
  { id: "precip", label: "Precipitation" },
  { id: "wind", label: "Wind" },
  { id: "aqi", label: "Air Quality" },
  { id: "humidity", label: "Humidity" },
  { id: "pressure", label: "Pressure" },
  { id: "uv", label: "UV" },
  { id: "visibility", label: "Visibility" },
];

export default function WeeklyMsnOverview({ selectedLocality = "Wagholi", onSelectLocality }) {
  const [activeLoc, setActiveLoc] = useState(selectedLocality || "Wagholi");
  const [allZones, setAllZones] = useState({});
  const [weekly, setWeekly] = useState(null);
  const [metricTab, setMetricTab] = useState("humidity");
  const [selectedDayIdx, setSelectedDayIdx] = useState(1); // Today by default

  useEffect(() => {
    if (selectedLocality) setActiveLoc(selectedLocality);
  }, [selectedLocality]);

  useEffect(() => {
    let active = true;
    async function loadAll() {
      try {
        const res = await fetch("/api/aqi/all");
        if (!res.ok || !active) return;
        const json = await res.json();
        const mapObj = json?.data || json || {};
        if (active && Object.keys(mapObj).length > 0) setAllZones(mapObj);
      } catch (_e) {}
    }
    loadAll();
    const t = setInterval(loadAll, 60000);
    return () => {
      active = false;
      clearInterval(t);
    };
  }, []);

  useEffect(() => {
    let active = true;
    async function loadWeekly() {
      try {
        const res = await fetch(`/api/aqi/weekly?locality=${encodeURIComponent(activeLoc)}`);
        if (!res.ok || !active) return;
        const json = await res.json();
        if (active && json?.days) setWeekly(json);
      } catch (_e) {}
    }
    loadWeekly();
    const t = setInterval(loadWeekly, 60000);
    return () => {
      active = false;
      clearInterval(t);
    };
  }, [activeLoc]);

  const selectZone = (loc) => {
    setActiveLoc(loc);
    if (onSelectLocality) onSelectLocality(loc);
  };

  const viewModel = useMemo(() => {
    const cur = weekly?.current || allZones[activeLoc]?.current || {};
    const days = Array.isArray(weekly?.days) ? weekly.days : [];
    const currentDay = days[selectedDayIdx] || days[1] || {
      temp_high: 33,
      temp_low: 18,
      aqi: cur.aqi ?? 110,
      pm2_5: cur.pm2_5 ?? 42.0,
      humidity_high: 76,
      humidity_low: 35,
      wind_kmh: cur.wind_speed_10m ?? 6,
      precip_mm: 0,
      uv: 5,
      visibility_km: 4.5,
      pressure_mb: 1015,
    };

    const tempC = cur.temperature_2m != null ? Math.round(Number(cur.temperature_2m)) : 30;
    const tempF = Math.round((tempC * 9) / 5 + 32);

    const cardRows = days.map((d, idx) => {
      if (metricTab === "aqi") {
        return {
          idx,
          dayNum: d.day_num,
          dayLabel: d.day_label,
          topVal: `${d.aqi}`,
          botVal: `${d.pm2_5}`,
          pct: Math.min(100, Math.max(18, Math.round((d.aqi / 220) * 100))),
          barColor: "#f59e0b",
        };
      }
      if (metricTab === "humidity") {
        return {
          idx,
          dayNum: d.day_num,
          dayLabel: d.day_label,
          topVal: `${d.humidity_high}%`,
          botVal: `${d.humidity_low}%`,
          pct: Math.min(100, Math.max(20, d.humidity_high)),
          barColor: "#38bdf8",
        };
      }
      if (metricTab === "wind") {
        return {
          idx,
          dayNum: d.day_num,
          dayLabel: d.day_label,
          topVal: `${Math.round(d.wind_kmh)}`,
          botVal: "km/h",
          pct: Math.min(100, Math.max(18, Math.round(d.wind_kmh * 7))),
          barColor: "#7dd3fc",
        };
      }
      if (metricTab === "precip") {
        return {
          idx,
          dayNum: d.day_num,
          dayLabel: d.day_label,
          topVal: `${d.precip_mm}`,
          botVal: "mm",
          pct: Math.min(100, Math.max(12, Math.round(d.precip_mm * 25 + 12))),
          barColor: "#60a5fa",
        };
      }
      if (metricTab === "pressure") {
        return {
          idx,
          dayNum: d.day_num,
          dayLabel: d.day_label,
          topVal: `${d.pressure_mb}`,
          botVal: "mb",
          pct: Math.min(100, Math.max(30, Math.round(((d.pressure_mb - 1000) / 30) * 100))),
          barColor: "#a78bfa",
        };
      }
      if (metricTab === "uv") {
        return {
          idx,
          dayNum: d.day_num,
          dayLabel: d.day_label,
          topVal: `${d.uv}`,
          botVal: "UV",
          pct: Math.min(100, Math.max(15, d.uv * 11)),
          barColor: "#fbbf24",
        };
      }
      if (metricTab === "visibility") {
        return {
          idx,
          dayNum: d.day_num,
          dayLabel: d.day_label,
          topVal: `${d.visibility_km}`,
          botVal: "km",
          pct: Math.min(100, Math.max(20, Math.round((d.visibility_km / 12) * 100))),
          barColor: "#6ee7b7",
        };
      }
      // Default Overview: High / Low Temp
      return {
        idx,
        dayNum: d.day_num,
        dayLabel: d.day_label,
        topVal: `${d.temp_high}?`,
        botVal: `${d.temp_low}?`,
        pct: Math.min(100, Math.max(22, Math.round(((d.temp_high - 15) / 25) * 100))),
        barColor: "#38bdf8",
      };
    });

    return {
      locName: weekly?.locality || activeLoc,
      category: weekly?.category || (Number(currentDay.aqi) <= 100 ? "Satisfactory" : "Moderate"),
      tempC,
      tempF,
      highTemp: currentDay.temp_high ?? 33,
      lowTemp: currentDay.temp_low ?? 18,
      aqi: currentDay.aqi ?? 110,
      pm25: currentDay.pm2_5 ?? 42.0,
      cardRows,
    };
  }, [weekly, allZones, activeLoc, selectedDayIdx, metricTab]);

  return (
    <div
      className="orivia-glass-card"
      style={{
        width: "100%",
        padding: "20px 22px",
        marginTop: "12px",
        color: "#f8fafc",
      }}
    >
      {/* Top Quick Locality Pills */}
      <div style={{ display: "flex", flexWrap: "wrap", gap: "8px", marginBottom: "18px" }}>
        {QUICK_STRIP.map((loc) => {
          const zCur = allZones[loc]?.current || {};
          const zTemp = zCur.temperature_2m != null ? `${Math.round(Number(zCur.temperature_2m))}?` : "28?";
          const isSel = loc === viewModel.locName;
          return (
            <button
              key={loc}
              type="button"
              onClick={() => selectZone(loc)}
              style={{
                display: "inline-flex",
                alignItems: "center",
                gap: "8px",
                padding: "7px 14px",
                borderRadius: "10px",
                border: isSel ? "1px solid rgba(56, 189, 248, 0.7)" : "1px solid rgba(255, 255, 255, 0.12)",
                background: isSel ? "rgba(30, 58, 138, 0.58)" : "rgba(15, 23, 42, 0.48)",
                color: "#f8fafc",
                fontSize: "12.5px",
                fontWeight: 600,
                cursor: "pointer",
              }}
            >
              <span>{loc}</span>
              <span style={{ color: "#fbbf24", fontWeight: 700 }}>{zTemp}</span>
            </button>
          );
        })}
      </div>

      {/* Hero Current Condition Block */}
      <div style={{ marginBottom: "16px" }}>
        <div style={{ display: "flex", alignItems: "baseline", gap: "12px" }}>
          <span style={{ fontSize: "52px", fontWeight: 700, lineHeight: 1 }}>{viewModel.tempC}?</span>
          <span style={{ fontSize: "18px", color: "#94a3b8" }}>
            <strong style={{ color: "#f8fafc" }}>C</strong> | {viewModel.tempF}?F
          </span>
        </div>
        <div style={{ display: "flex", gap: "12px", fontSize: "13px", color: "#cbd5e1", marginTop: "6px" }}>
          <strong style={{ color: "#ffffff" }}>{viewModel.locName} ? Clear / Sunny</strong>
          <span>H {viewModel.highTemp}?</span>
          <span>L {viewModel.lowTemp}?</span>
          <span style={{ color: "#7dd3fc" }}>AQI {viewModel.aqi} ({viewModel.pm25} ?g/m?)</span>
        </div>
        <div style={{ fontSize: "12.5px", color: "#94a3b8", marginTop: "6px" }}>
          {viewModel.category} &rsaquo;
        </div>
      </div>

      {/* Metric Tabs Bar (Overview, Precipitation, Wind, Air Quality, Humidity, Pressure, UV, Visibility) */}
      <div
        style={{
          display: "flex",
          flexWrap: "wrap",
          gap: "18px",
          borderBottom: "1px solid rgba(255, 255, 255, 0.1)",
          paddingBottom: "8px",
          marginBottom: "14px",
        }}
      >
        {METRIC_TABS.map((t) => {
          const active = metricTab === t.id;
          return (
            <button
              key={t.id}
              type="button"
              onClick={() => setMetricTab(t.id)}
              style={{
                background: "transparent",
                border: "none",
                borderBottom: active ? "2px solid #38bdf8" : "2px solid transparent",
                padding: "4px 2px 6px 2px",
                color: active ? "#ffffff" : "#94a3b8",
                fontWeight: active ? 700 : 500,
                fontSize: "13px",
                cursor: "pointer",
              }}
            >
              {t.label}
            </button>
          );
        })}
      </div>

      {/* Horizontal 8-Day Weekly Pill Cards Strip */}
      <div
        style={{
          display: "grid",
          gridTemplateColumns: "repeat(auto-fit, minmax(112px, 1fr))",
          gap: "10px",
          width: "100%",
        }}
      >
        {viewModel.cardRows.map((d) => {
          const isSelectedDay = d.idx === selectedDayIdx;
          return (
            <div
              key={`${d.dayLabel}-${d.dayNum}`}
              onClick={() => setSelectedDayIdx(d.idx)}
              style={{
                background: isSelectedDay ? "rgba(30, 58, 138, 0.52)" : "rgba(15, 23, 42, 0.56)",
                border: isSelectedDay ? "1px solid rgba(56, 189, 248, 0.65)" : "1px solid rgba(255, 255, 255, 0.09)",
                borderRadius: "12px",
                padding: "12px 14px",
                cursor: "pointer",
              }}
            >
              <div style={{ display: "flex", justifyContent: "space-between", fontSize: "12.5px", marginBottom: "10px" }}>
                <span style={{ fontWeight: 700, color: "#f8fafc" }}>{d.dayNum}</span>
                <span style={{ color: "#94a3b8" }}>{d.dayLabel}</span>
              </div>

              <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
                <div>
                  <div style={{ fontSize: "18px", fontWeight: 700, color: "#ffffff" }}>{d.topVal}</div>
                  <div style={{ fontSize: "13px", color: "#94a3b8", marginTop: "8px" }}>{d.botVal}</div>
                </div>

                {/* Vertical Pill Gauge */}
                <div
                  style={{
                    width: "16px",
                    height: "52px",
                    borderRadius: "999px",
                    background: "rgba(51, 65, 85, 0.6)",
                    display: "flex",
                    alignItems: "flex-end",
                    overflow: "hidden",
                    padding: "2px",
                  }}
                >
                  <div
                    style={{
                      width: "100%",
                      height: `${d.pct}%`,
                      borderRadius: "999px",
                      background: d.barColor,
                    }}
                  />
                </div>
              </div>
            </div>
          );
        })}
      </div>
    </div>
  );
}