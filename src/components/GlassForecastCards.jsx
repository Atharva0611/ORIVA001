import ForecastAnalyticsPanel from "./ForecastAnalyticsPanel";
import React, { useMemo, useState } from "react";

function SingleSeriesGlassCard({
  title,
  subtitle,
  rows,
  mode,
  accentHex,
  glowRgba,
  unitSuffix = "",
}) {
  const [hoverIdx, setHoverIdx] = useState(null);
  const series = Array.isArray(rows) ? rows.slice(0, 24) : [];

  const geom = useMemo(() => {
    if (!series.length) return null;

    const vals = series.map((r) => {
      if (mode === "temp") return Number(r.temperature_2m ?? 24);
      if (mode === "pm25") return Number(r.pm2_5 ?? 35);
      return Number(r.aqi ?? r.us_aqi ?? 100);
    });

    const valid = vals.filter((v) => Number.isFinite(v));
    if (!valid.length) return null;

    const padStep = mode === "temp" ? 2 : 5;
    const minV = Math.floor(Math.min(...valid) - padStep);
    const maxV = Math.ceil(Math.max(...valid) + padStep + 2);
    const span = Math.max(1, maxV - minV);

    const w = 760;
    const h = 196;
    const padL = 46;
    const padR = 16;
    const padT = 16;
    const padB = 28;
    const plotW = w - padL - padR;
    const plotH = h - padT - padB;

    const pts = series.map((r, i) => {
      const v = Number.isFinite(vals[i]) ? vals[i] : valid[0];
      const x = series.length <= 1 ? padL + plotW / 2 : padL + (i / (series.length - 1)) * plotW;
      const y = padT + plotH - ((v - minV) / span) * plotH;
      return {
        i,
        x,
        y,
        v,
        hour: r.hour_label || r.time || `+${i}h`,
        pm25: r.pm2_5 ?? "--",
        temp: r.temperature_2m ?? "--",
        aqi: r.aqi ?? r.us_aqi ?? "--",
        boost: r.evening_stagnation_boost ?? 0,
      };
    });

    const linePath = pts.map((p, idx) => `${idx === 0 ? "M" : "L"} ${p.x.toFixed(1)} ${p.y.toFixed(1)}`).join(" ");
    const areaPath = `${linePath} L ${pts[pts.length - 1].x.toFixed(1)} ${(padT + plotH).toFixed(1)} L ${pts[0].x.toFixed(1)} ${(padT + plotH).toFixed(1)} Z`;
    const gradId = `orivia-glass-grad-${mode}-${title.replace(/[^a-zA-Z0-9]/g, "")}`;

    return { w, h, padL, padT, padB, plotW, plotH, minV, maxV, pts, linePath, areaPath, gradId };
  }, [series, mode, title]);

  if (!geom) {
    return (
      <div className="orivia-glass-card rounded-2xl p-5 border border-white/10 bg-slate-900/55 backdrop-blur-xl">
        <div className="text-sm font-semibold text-slate-100">{title}</div>
        <div className="text-xs text-slate-400 mt-1">Awaiting 24-hour Open-Meteo series from :8086...</div>
      </div>
    );
  }

  const active = hoverIdx != null && geom.pts[hoverIdx] ? geom.pts[hoverIdx] : geom.pts[0];
  const formattedVal = mode === "temp" ? Number(active.v).toFixed(1) : active.v;

  return (
    <div
      className="orivia-glass-card group relative rounded-2xl p-5 border border-white/12 bg-gradient-to-br from-slate-900/75 via-slate-900/55 to-slate-950/75 backdrop-blur-xl transition-all duration-300 hover:-translate-y-0.5 hover:border-white/25"
      style={{ boxShadow: `0 16px 38px -18px ${glowRgba}` }}
    >
      <div className="flex items-start justify-between gap-3 flex-wrap mb-3">
        <div>
          <div className="flex items-center gap-2">
            <span
              className="inline-block h-2.5 w-2.5 rounded-full animate-pulse"
              style={{ backgroundColor: accentHex, boxShadow: `0 0 10px ${accentHex}` }}
            />
            <h3 className="text-sm font-bold tracking-wide text-slate-100">{title}</h3>
          </div>
          <p className="text-[11.5px] text-slate-400 mt-1">{subtitle}</p>
        </div>

        <div className="px-3 py-1.5 rounded-xl bg-slate-950/75 border border-white/10 text-xs font-semibold text-slate-100 tabular-nums transition-transform duration-200 group-hover:scale-[1.02]">
          <span className="text-slate-400 mr-1.5">{active.hour} IST</span>
          <span style={{ color: accentHex }} className="font-bold">
            {formattedVal}{unitSuffix}
          </span>
          {mode === "aqi" && (
            <span className="text-slate-400 ml-2 font-normal">
              ??? PM2.5 {active.pm25} ??? +{active.boost}
            </span>
          )}
          {mode === "temp" && (
            <span className="text-slate-400 ml-2 font-normal">
              ??? AQI {active.aqi}
            </span>
          )}
        </div>
      </div>

      <div className="w-full overflow-x-auto">
        <svg
          viewBox={`0 0 ${geom.w} ${geom.h}`}
          className="w-full min-w-[460px] h-auto overflow-visible"
          onMouseLeave={() => setHoverIdx(null)}
        >
          <defs>
            <linearGradient id={geom.gradId} x1="0" y1="0" x2="0" y2="1">
              <stop offset="0%" stopColor={accentHex} stopOpacity="0.36" />
              <stop offset="100%" stopColor={accentHex} stopOpacity="0.01" />
            </linearGradient>
          </defs>

          {[0, 0.5, 1].map((t, idx) => {
            const y = geom.padT + geom.plotH * (1 - t);
            const rawTick = geom.minV + t * (geom.maxV - geom.minV);
            const tickLabel = mode === "temp" ? `${rawTick.toFixed(0)}? deg` : `${Math.round(rawTick)}`;
            return (
              <g key={idx}>
                <line
                  x1={geom.padL}
                  x2={geom.w - 16}
                  y1={y}
                  y2={y}
                  stroke="rgba(148, 163, 184, 0.14)"
                  strokeDasharray="3 4"
                />
                <text
                  x={geom.padL - 8}
                  y={y + 4}
                  textAnchor="end"
                  fill="rgba(148, 163, 184, 0.78)"
                  fontSize="10.5"
                >
                  {tickLabel}
                </text>
              </g>
            );
          })}

          <path d={geom.areaPath} fill={`url(#${geom.gradId})`} className="transition-opacity duration-300" />
          <path
            d={geom.linePath}
            fill="none"
            stroke={accentHex}
            strokeWidth="2.6"
            strokeLinecap="round"
            strokeLinejoin="round"
            className="orivia-draw-path"
          />

          <line
            x1={active.x}
            x2={active.x}
            y1={geom.padT}
            y2={geom.padT + geom.plotH}
            stroke="rgba(226, 232, 240, 0.35)"
            strokeDasharray="2 3"
          />

          {geom.pts.map((p, idx) => {
            const step = geom.plotW / Math.max(1, geom.pts.length);
            const showTick = idx % 4 === 0 || idx === geom.pts.length - 1;
            const isHovered = hoverIdx === idx;
            return (
              <g key={idx}>
                <circle
                  cx={p.x}
                  cy={p.y}
                  r={isHovered ? 5.5 : 2.8}
                  fill={accentHex}
                  stroke="#060b16"
                  strokeWidth="1.5"
                  className="transition-all duration-150"
                />
                {showTick && (
                  <text
                    x={p.x}
                    y={geom.h - 8}
                    textAnchor="middle"
                    fill="rgba(148, 163, 184, 0.78)"
                    fontSize="10.5"
                  >
                    {p.hour}
                  </text>
                )}
                <rect
                  x={p.x - step / 2}
                  y={geom.padT}
                  width={Math.max(8, step)}
                  height={geom.plotH}
                  fill="transparent"
                  className="cursor-crosshair"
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

export default function GlassForecastCards({ locality = "Pune", rows = [], standard = "cpcb" }) {
  const scaledRows = useMemo(() => {
    if (!Array.isArray(rows)) return [];
    return rows.map((r) => {
      const base = Number(r.aqi ?? r.us_aqi ?? 100);
      const adj = standard === "epa" ? Math.max(10, Math.round(base * 0.86)) : base;
      return { ...r, aqi: adj };
    });
  }, [rows, standard]);

  return (
    <div className="grid grid-cols-1 xl:grid-cols-1 gap-4 mb-5">
      <SingleSeriesGlassCard
        title={`24-Hour AQI Prediction ??? ${locality}`}
        subtitle={`Model + locality adjusted index (${standard.toUpperCase()}) ??? Hover hours for PM2.5 & evening boost`}
        rows={scaledRows}
        mode="aqi"
        accentHex="#f59e0b"
        glowRgba="rgba(245, 158, 11, 0.28)"
      />
      <SingleSeriesGlassCard
        title={`24-Hour Temperature Prediction ??? ${locality}`}
        subtitle="Open-Meteo hourly ambient temperature ( C) ??? Hover hours for paired AQI"
        rows={scaledRows}
        mode="temp"
        accentHex="#38bdf8"
        glowRgba="rgba(56, 189, 248, 0.28)"
        unitSuffix=" C"
      />
      <ForecastAnalyticsPanel selectedLocality={locality} activeTab="forecasting" />
    </div>
  );
}