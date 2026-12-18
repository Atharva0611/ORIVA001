import React, { useMemo, useState } from "react";

export default function Overview24hPredictionGraph({ locality = "Pune", rows = [], standard = "cpcb" }) {
  const [hoverIdx, setHoverIdx] = useState(null);
  const series = Array.isArray(rows) ? rows.slice(0, 24) : [];

  const chart = useMemo(() => {
    if (!series.length) return null;

    const aqiVals = series.map((r) => {
      const base = Number(r.aqi ?? r.us_aqi ?? 100);
      return standard === "epa" ? Math.max(10, Math.round(base * 0.86)) : base;
    });
    const tempVals = series.map((r) => Number(r.temperature_2m ?? 24));

    const aqiMin = Math.floor(Math.min(...aqiVals) - 5);
    const aqiMax = Math.ceil(Math.max(...aqiVals) + 8);
    const aqiSpan = Math.max(1, aqiMax - aqiMin);

    const tMin = Math.floor(Math.min(...tempVals) - 2);
    const tMax = Math.ceil(Math.max(...tempVals) + 2);
    const tSpan = Math.max(1, tMax - tMin);

    const w = 920;
    const h = 235;
    const padL = 48;
    const padR = 46;
    const padT = 18;
    const padB = 32;
    const plotW = w - padL - padR;
    const plotH = h - padT - padB;

    const points = series.map((r, i) => {
      const x = series.length <= 1 ? padL + plotW / 2 : padL + (i / (series.length - 1)) * plotW;
      const aqi = aqiVals[i];
      const temp = tempVals[i];
      const aqiY = padT + plotH - ((aqi - aqiMin) / aqiSpan) * plotH;
      const tempY = padT + plotH - ((temp - tMin) / tSpan) * plotH;
      return {
        i,
        x,
        aqi,
        aqiY,
        temp,
        tempY,
        pm25: r.pm2_5 ?? "--",
        boost: r.evening_stagnation_boost ?? 0,
        hour: r.hour_label || r.time || `+${i}h`,
      };
    });

    const aqiLine = points.map((p, idx) => `${idx === 0 ? "M" : "L"} ${p.x.toFixed(1)} ${p.aqiY.toFixed(1)}`).join(" ");
    const aqiArea = `${aqiLine} L ${points[points.length - 1].x.toFixed(1)} ${(padT + plotH).toFixed(1)} L ${points[0].x.toFixed(1)} ${(padT + plotH).toFixed(1)} Z`;
    const tempLine = points.map((p, idx) => `${idx === 0 ? "M" : "L"} ${p.x.toFixed(1)} ${p.tempY.toFixed(1)}`).join(" ");

    return {
      w, h, padL, padR, padT, padB, plotW, plotH,
      aqiMin, aqiMax, tMin, tMax,
      points, aqiLine, aqiArea, tempLine,
    };
  }, [series, standard]);

  if (!chart) {
    return (
      <section style={{ background: "#0e172a", border: "1px solid rgba(148,163,184,0.14)", borderRadius: "14px", padding: "16px", marginBottom: "16px" }}>
        <div style={{ fontSize: "15px", fontWeight: 700, color: "#f8fafc" }}>
          24-Hour AQI & Temperature Prediction ??? {locality}
        </div>
        <div style={{ fontSize: "12.5px", color: "#94a3b8", marginTop: "6px" }}>
          Loading 24-hour forecast series from http://127.0.0.1:8086...
        </div>
      </section>
    );
  }

  const active = hoverIdx != null && chart.points[hoverIdx] ? chart.points[hoverIdx] : chart.points[0];

  return (
    <section style={{ background: "#0e172a", border: "1px solid rgba(148,163,184,0.16)", borderRadius: "14px", padding: "16px", marginBottom: "16px" }}>
      <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", flexWrap: "wrap", gap: "10px", marginBottom: "10px" }}>
        <div>
          <h2 style={{ margin: 0, fontSize: "16px", fontWeight: 700, color: "#f8fafc" }}>
            24-Hour AQI & Temperature Prediction ??? {locality}
          </h2>
          <div style={{ fontSize: "11.5px", color: "#94a3b8", marginTop: "2px" }}>
            Hover across hours to inspect predicted AQI, temperature ( C), PM2.5, and evening boost (model-derived locality forecast)
          </div>
        </div>

        <div style={{ display: "flex", alignItems: "center", gap: "14px", fontSize: "12px", flexWrap: "wrap" }}>
          <span style={{ color: "#fbbf24", fontWeight: 600 }}>? - ? AQI ({standard.toUpperCase()})</span>
          <span style={{ color: "#38bdf8", fontWeight: 600 }}>? - ? Temp ( C)</span>
          <span style={{ background: "#070d19", border: "1px solid rgba(148,163,184,0.18)", padding: "4px 10px", borderRadius: "8px", color: "#f8fafc", fontWeight: 600 }}>
            {active.hour} IST ??? AQI {active.aqi} ??? {active.temp} C ??? PM2.5 {active.pm25}
          </span>
        </div>
      </div>

      <div style={{ width: "100%", overflowX: "auto" }}>
        <svg
          viewBox={`0 0 ${chart.w} ${chart.h}`}
          style={{ width: "100%", minWidth: "560px", height: "auto", display: "block" }}
          onMouseLeave={() => setHoverIdx(null)}
        >
          <defs>
            <linearGradient id="overviewAqiGrad" x1="0" y1="0" x2="0" y2="1">
              <stop offset="0%" stopColor="#f59e0b" stopOpacity="0.34" />
              <stop offset="100%" stopColor="#f59e0b" stopOpacity="0.02" />
            </linearGradient>
          </defs>

          {[0, 0.5, 1].map((t, idx) => {
            const y = chart.padT + chart.plotH * (1 - t);
            const aqiTick = Math.round(chart.aqiMin + t * (chart.aqiMax - chart.aqiMin));
            const tempTick = Math.round(chart.tMin + t * (chart.tMax - chart.tMin));
            return (
              <g key={idx}>
                <line
                  x1={chart.padL}
                  x2={chart.w - chart.padR}
                  y1={y}
                  y2={y}
                  stroke="rgba(148,163,184,0.15)"
                  strokeDasharray="3 4"
                />
                <text x={chart.padL - 8} y={y + 4} textAnchor="end" fill="#fbbf24" fontSize="10.5">
                  {aqiTick}
                </text>
                <text x={chart.w - chart.padR + 8} y={y + 4} textAnchor="start" fill="#38bdf8" fontSize="10.5">
                  {tempTick}? deg
                </text>
              </g>
            );
          })}

          <path d={chart.aqiArea} fill="url(#overviewAqiGrad)" />
          <path d={chart.aqiLine} fill="none" stroke="#f59e0b" strokeWidth="2.5" />
          <path d={chart.tempLine} fill="none" stroke="#38bdf8" strokeWidth="2.2" strokeDasharray="5 3" />

          <line
            x1={active.x}
            x2={active.x}
            y1={chart.padT}
            y2={chart.padT + chart.plotH}
            stroke="rgba(226,232,240,0.35)"
            strokeDasharray="2 3"
          />

          {chart.points.map((p, idx) => {
            const step = chart.plotW / Math.max(1, chart.points.length);
            const showTick = idx % 3 === 0 || idx === chart.points.length - 1;
            const isHov = hoverIdx === idx;
            return (
              <g key={idx}>
                <circle cx={p.x} cy={p.aqiY} r={isHov ? 5 : 2.8} fill="#f59e0b" stroke="#0b1220" strokeWidth="1.5" />
                <circle cx={p.x} cy={p.tempY} r={isHov ? 4.5 : 2.4} fill="#38bdf8" stroke="#0b1220" strokeWidth="1.2" />
                {showTick && (
                  <text x={p.x} y={chart.h - 10} textAnchor="middle" fill="#94a3b8" fontSize="10.5">
                    {p.hour}
                  </text>
                )}
                <rect
                  x={p.x - step / 2}
                  y={chart.padT}
                  width={Math.max(8, step)}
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
    </section>
  );
}