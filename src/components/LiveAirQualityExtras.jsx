import React, { useMemo, useState } from "react";

const POLLUTANT_META = {
  PM25: {
    label: "PM2.5",
    role: "Fine Inhalable Aerosols",
    sources: "Vehicle exhaust, road dust resuspension, biomass/waste burning, secondary aerosols.",
    tip: "Watch sharp hour-to-hour increases during evening cooling when dispersion drops.",
  },
  PM10: {
    label: "PM10",
    role: "Coarse & Fine Particulate Matter",
    sources: "Road dust resuspension, construction corridors, arterial traffic movement.",
    tip: "Compare against PM2.5 to distinguish fine combustion particles from coarse dust.",
  },
  NO2: {
    label: "NO2",
    role: "Nitrogen Dioxide",
    sources: "Diesel and petrol vehicles, congested junctions, combustion plumes.",
    tip: "Tracks traffic density closely along busy urban corridors and highways.",
  },
  O3: {
    label: "O3",
    role: "Ground-Level Ozone",
    sources: "Sunlight-driven photochemical reactions involving precursor gases.",
    tip: "Typically responds to daytime solar radiation rather than late-night cooling.",
  },
  SO2: {
    label: "SO2",
    role: "Sulfur Dioxide",
    sources: "Fuel combustion, boilers, and industrial emissions.",
    tip: "Monitor alongside industrial/eastern corridors during low-dispersion hours.",
  },
  CO: {
    label: "CO",
    role: "Carbon Monoxide",
    sources: "Incomplete fuel combustion in slow-moving traffic.",
    tip: "Can build up in congested pockets when surface winds are calm.",
  },
};

const CORRIDORS = [
  { name: "East / Airport", zones: ["Wagholi", "Viman Nagar", "Kharadi", "Yerwada"] },
  { name: "West / IT Belt", zones: ["Hinjawadi", "Wakad", "Baner", "Balewadi", "Aundh"] },
  { name: "PCMC / Industrial", zones: ["Pimpri", "Bhosari MIDC"] },
  { name: "South / Central", zones: ["Katraj", "Kondhwa", "Kothrud", "Warje", "Shivajinagar", "Hadapsar", "Magarpatta"] },
];

function MiniGlassSparkGraph({
  title,
  subtitle,
  pointsData,
  accentHex,
  glowRgba,
  unitSuffix = "",
  allowSigned = false,
}) {
  const [hoverIdx, setHoverIdx] = useState(null);
  const list = Array.isArray(pointsData) ? pointsData.slice(0, 24) : [];

  const chart = useMemo(() => {
    if (!list.length) return null;
    const nums = list.map((d) => Number(d.val));
    const valid = nums.filter((v) => Number.isFinite(v));
    if (!valid.length) return null;

    let minV = Math.floor(Math.min(...valid));
    let maxV = Math.ceil(Math.max(...valid));
    if (allowSigned) {
      const absMax = Math.max(2, Math.ceil(Math.max(...valid.map((v) => Math.abs(v)))));
      minV = -absMax;
      maxV = absMax;
    } else {
      minV = Math.floor(Math.min(...valid) - 1);
      maxV = Math.ceil(Math.max(...valid) + 1.5);
    }
    const span = Math.max(1, maxV - minV);

    const w = 620;
    const h = 168;
    const padL = 44;
    const padR = 14;
    const padT = 14;
    const padB = 26;
    const plotW = w - padL - padR;
    const plotH = h - padT - padB;

    const coords = list.map((d, i) => {
      const v = Number.isFinite(nums[i]) ? nums[i] : valid[0];
      const x = list.length <= 1 ? padL + plotW / 2 : padL + (i / (list.length - 1)) * plotW;
      const y = padT + plotH - ((v - minV) / span) * plotH;
      return { ...d, i, x, y, v };
    });

    const lineD = coords.map((p, i) => `${i === 0 ? "M" : "L"} ${p.x.toFixed(1)} ${p.y.toFixed(1)}`).join(" ");
    const zeroY = padT + plotH - ((0 - minV) / span) * plotH;
    const baseY = allowSigned ? Math.max(padT, Math.min(padT + plotH, zeroY)) : padT + plotH;
    const areaD = `${lineD} L ${coords[coords.length - 1].x.toFixed(1)} ${baseY.toFixed(1)} L ${coords[0].x.toFixed(1)} ${baseY.toFixed(1)} Z`;
    const gradId = `live-spark-${title.replace(/[^a-zA-Z0-9]/g, "")}`;

    return { w, h, padL, padT, padB, plotW, plotH, minV, maxV, zeroY, allowSigned, coords, lineD, areaD, gradId };
  }, [list, title, allowSigned]);

  if (!chart) {
    return (
      <div className="orivia-glass-panel rounded-2xl p-4">
        <div className="text-xs font-bold text-white">{title}</div>
        <div className="text-[11px] text-slate-400 mt-1">Awaiting hourly data from backend...</div>
      </div>
    );
  }

  const active = hoverIdx != null && chart.coords[hoverIdx] ? chart.coords[hoverIdx] : chart.coords[0];
  const prefix = allowSigned && Number(active.v) > 0 ? "+" : "";
  const dispNum = Number.isFinite(Number(active.v)) ? Number(active.v).toFixed(1) : "--";

  return (
    <div
      className="orivia-glass-panel group rounded-2xl p-4 transition-all duration-300 hover:-translate-y-0.5 hover:border-white/25"
      style={{ boxShadow: `0 14px 32px -18px ${glowRgba}` }}
    >
      <div className="flex items-start justify-between gap-2 flex-wrap mb-2">
        <div>
          <div className="flex items-center gap-2">
            <span
              className="w-2 h-2 rounded-full"
              style={{ backgroundColor: accentHex, boxShadow: `0 0 8px ${accentHex}` }}
            />
            <h4 className="text-xs font-bold tracking-wide text-white uppercase">{title}</h4>
          </div>
          <p className="text-[11px] text-slate-400 mt-0.5">{subtitle}</p>
        </div>

        <span
          className="px-2.5 py-1 rounded-lg bg-slate-950/80 border border-white/10 text-[11px] font-bold tabular-nums"
          style={{ color: accentHex }}
        >
          {active.hour} IST | {prefix}{dispNum}{unitSuffix}
        </span>
      </div>

      <div className="w-full overflow-x-auto">
        <svg
          viewBox={`0 0 ${chart.w} ${chart.h}`}
          className="w-full min-w-[340px] h-auto overflow-visible"
          onMouseLeave={() => setHoverIdx(null)}
        >
          <defs>
            <linearGradient id={chart.gradId} x1="0" y1="0" x2="0" y2="1">
              <stop offset="0%" stopColor={accentHex} stopOpacity="0.34" />
              <stop offset="100%" stopColor={accentHex} stopOpacity="0.02" />
            </linearGradient>
          </defs>

          {[0, 0.5, 1].map((t, idx) => {
            const y = chart.padT + chart.plotH * (1 - t);
            const tickVal = chart.minV + t * (chart.maxV - chart.minV);
            return (
              <g key={idx}>
                <line
                  x1={chart.padL}
                  x2={chart.w - 14}
                  y1={y}
                  y2={y}
                  stroke="rgba(148,163,184,0.14)"
                  strokeDasharray="3 4"
                />
                <text x={chart.padL - 6} y={y + 3.5} textAnchor="end" fill="rgba(148,163,184,0.75)" fontSize="9.5">
                  {tickVal.toFixed(0)}{unitSuffix}
                </text>
              </g>
            );
          })}

          {chart.allowSigned && (
            <line
              x1={chart.padL}
              x2={chart.w - 14}
              y1={chart.zeroY}
              y2={chart.zeroY}
              stroke="rgba(251,191,36,0.45)"
              strokeDasharray="2 2"
            />
          )}

          <path d={chart.areaD} fill={`url(#${chart.gradId})`} />
          <path
            d={chart.lineD}
            fill="none"
            stroke={accentHex}
            strokeWidth="2.3"
            strokeLinecap="round"
            strokeLinejoin="round"
            className="orivia-draw-path"
          />

          {chart.coords.map((p, idx) => {
            const step = chart.plotW / Math.max(1, chart.coords.length);
            const showTick = idx % 6 === 0 || idx === chart.coords.length - 1;
            const isHov = hoverIdx === idx;
            return (
              <g key={idx}>
                <circle
                  cx={p.x}
                  cy={p.y}
                  r={isHov ? 4.8 : 2.3}
                  fill={accentHex}
                  stroke="#060b16"
                  strokeWidth="1.2"
                />
                {showTick && (
                  <text x={p.x} y={chart.h - 6} textAnchor="middle" fill="rgba(148,163,184,0.75)" fontSize="9.5">
                    {p.hour}
                  </text>
                )}
                <rect
                  x={p.x - step / 2}
                  y={chart.padT}
                  width={Math.max(8, step)}
                  height={chart.plotH}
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

export default function LiveAirQualityExtras({
  locality,
  current = {},
  hourly24 = [],
  zones = {},
  selectedLocality,
  onSelectLocality,
  standard = "cpcb",
}) {
  const [selectedPol, setSelectedPol] = useState("PM25");
  const [sortBy, setSortBy] = useState("aqi-desc");

  const rawAqi = Number(current.aqi ?? current.us_aqi ?? 100);
  const liveAqi = Number.isFinite(rawAqi)
    ? standard === "epa"
      ? Math.max(10, Math.round(rawAqi * 0.86))
      : Math.round(rawAqi)
    : "--";

  const pm25Num = Number(current.pm2_5);
  const pm10Num = Number(current.pm10);
  const windNum = Number(current.wind_speed_10m);
  const humNum = Number(current.relative_humidity_2m);

  const fineSharePct =
    Number.isFinite(pm25Num) && Number.isFinite(pm10Num) && pm10Num > 0
      ? Math.max(5, Math.min(95, Math.round((pm25Num / pm10Num) * 100)))
      : 68;

  const stagnationScore = useMemo(() => {
    const wPen = Number.isFinite(windNum) ? Math.max(0, Math.min(45, (15 - windNum) * 3.5)) : 20;
    const hPen = Number.isFinite(humNum) ? Math.max(0, Math.min(25, (humNum - 35) * 0.45)) : 10;
    const pPen = Number.isFinite(pm25Num) ? Math.max(0, Math.min(30, pm25Num * 0.45)) : 15;
    return Math.max(8, Math.min(98, Math.round(wPen + hPen + pPen)));
  }, [windNum, humNum, pm25Num]);

  const stagnationLabel =
    stagnationScore >= 65 ? "High Trapping Risk" : stagnationScore >= 40 ? "Moderate Mixing" : "Good Dispersion";

  const windSeries = useMemo(
    () =>
      (hourly24 || []).slice(0, 24).map((r, i) => ({
        hour: r.hour_label || r.time || `+${i}h`,
        val: Number(r.wind_speed_10m ?? 6),
      })),
    [hourly24]
  );

  const tempSeries = useMemo(
    () =>
      (hourly24 || []).slice(0, 24).map((r, i) => ({
        hour: r.hour_label || r.time || `+${i}h`,
        val: Number(r.temperature_2m ?? 24),
      })),
    [hourly24]
  );

  const pm25IncreaseSeries = useMemo(() => {
    const list = (hourly24 || []).slice(0, 24);
    return list.map((r, i) => {
      const curP = Number(r.pm2_5);
      const prevP = i > 0 ? Number(list[i - 1].pm2_5) : curP;
      const delta = Number.isFinite(curP) && Number.isFinite(prevP) ? Number((curP - prevP).toFixed(1)) : 0;
      return {
        hour: r.hour_label || r.time || `+${i}h`,
        val: delta,
      };
    });
  }, [hourly24]);

  const peakIncrease = useMemo(() => {
    if (!pm25IncreaseSeries.length) return { hour: "--", val: 0 };
    return pm25IncreaseSeries.reduce((best, item) => (item.val > best.val ? item : best), pm25IncreaseSeries[0]);
  }, [pm25IncreaseSeries]);

  const valuesMap = {
    PM25: current.pm2_5 != null ? `${current.pm2_5} ug/m3` : "--",
    PM10: current.pm10 != null ? `${current.pm10} ug/m3` : "--",
    NO2: current.no2 != null ? `${current.no2} ug/m3` : "--",
    O3: current.ozone != null ? `${current.ozone} ug/m3` : "--",
    SO2: current.sulphur_dioxide != null ? `${current.sulphur_dioxide} ug/m3` : "--",
    CO: current.carbon_monoxide != null ? `${current.carbon_monoxide} mg/m3` : "--",
  };

  const zoneRows = useMemo(() => {
    const list = Object.entries(zones || {}).map(([name, info]) => {
      const rVal = Number(info?.current?.aqi ?? info?.current?.us_aqi);
      const val = Number.isFinite(rVal)
        ? standard === "epa"
          ? Math.max(10, Math.round(rVal * 0.86))
          : Math.round(rVal)
        : 0;
      const temp = info?.current?.temperature_2m != null ? Number(info.current.temperature_2m) : null;
      return { name, val, temp };
    });

    if (sortBy === "name") return [...list].sort((a, b) => a.name.localeCompare(b.name));
    if (sortBy === "aqi-asc") return [...list].sort((a, b) => a.val - b.val);
    return [...list].sort((a, b) => b.val - a.val);
  }, [zones, standard, sortBy]);

  const maxZoneAqi = useMemo(() => {
    const vals = zoneRows.map((z) => z.val).filter((v) => v > 0);
    return vals.length ? Math.max(...vals) : 150;
  }, [zoneRows]);

  const info = POLLUTANT_META[selectedPol] || POLLUTANT_META.PM25;

  return (
    <div className="space-y-4">
      <div className="grid grid-cols-1 sm:grid-cols-2 xl:grid-cols-4 gap-4">
        <div className="orivia-glass-panel rounded-2xl p-4 border-t-2 border-t-amber-400/60 transition-transform duration-300 hover:-translate-y-0.5">
          <div className="text-[10.5px] font-bold uppercase tracking-wider text-amber-300">
            Live Index ({standard.toUpperCase()})
          </div>
          <div className="flex items-baseline justify-between mt-2">
            <span className="text-3xl font-black text-white tabular-nums">{liveAqi}</span>
            <span className="text-xs font-semibold text-slate-300">{locality}, Pune</span>
          </div>
          <div className="text-[11px] text-slate-400 mt-1.5">
            Raw {current.raw_open_meteo_aqi ?? current.us_aqi ?? "--"} | Sub {current.cpcb_pm25_subindex ?? "--"} | +{current.evening_stagnation_boost ?? 0}
          </div>
        </div>

        <div className="orivia-glass-panel rounded-2xl p-4 border-t-2 border-t-rose-400/60 transition-transform duration-300 hover:-translate-y-0.5">
          <div className="flex items-center justify-between">
            <span className="text-[10.5px] font-bold uppercase tracking-wider text-rose-300">
              Stagnation Index
            </span>
            <span className="text-[11px] font-bold text-white tabular-nums">{stagnationScore}/100</span>
          </div>
          <div className="text-lg font-extrabold text-white mt-1.5">{stagnationLabel}</div>
          <div className="w-full h-1.5 rounded-full bg-slate-950/80 overflow-hidden mt-2">
            <div
              className="h-full rounded-full bg-gradient-to-r from-emerald-400 via-amber-400 to-rose-500 transition-all duration-500"
              style={{ width: `${stagnationScore}%` }}
            />
          </div>
        </div>

        <div className="orivia-glass-panel rounded-2xl p-4 border-t-2 border-t-sky-400/60 transition-transform duration-300 hover:-translate-y-0.5">
          <div className="flex items-center justify-between">
            <span className="text-[10.5px] font-bold uppercase tracking-wider text-sky-300">
              Fine Aerosol Share
            </span>
            <span className="text-[11px] font-bold text-sky-200 tabular-nums">{fineSharePct}%</span>
          </div>
          <div className="text-lg font-extrabold text-white mt-1.5 tabular-nums">
            PM2.5 {valuesMap.PM25}
          </div>
          <div className="w-full h-1.5 rounded-full bg-slate-950/80 overflow-hidden mt-2">
            <div
              className="h-full rounded-full bg-gradient-to-r from-sky-400 to-indigo-400 transition-all duration-500"
              style={{ width: `${fineSharePct}%` }}
            />
          </div>
        </div>

        <div className="orivia-glass-panel rounded-2xl p-4 border-t-2 border-t-emerald-400/60 transition-transform duration-300 hover:-translate-y-0.5">
          <div className="text-[10.5px] font-bold uppercase tracking-wider text-emerald-300">
            Largest Hourly PM2.5 Jump
          </div>
          <div className="text-lg font-extrabold text-white mt-1.5 tabular-nums">
            {peakIncrease.val > 0 ? `+${peakIncrease.val} ug/m3` : `${peakIncrease.val} ug/m3`}
          </div>
          <div className="text-[11px] text-slate-400 mt-1.5">
            Peak step near <span className="text-slate-200 font-semibold">{peakIncrease.hour} IST</span> | Wind {current.wind_speed_10m ?? "--"} km/h
          </div>
        </div>
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-3 gap-4">
        <MiniGlassSparkGraph
          title="Wind Speed (km/h)"
          subtitle="Surface dispersion wind across 24h"
          pointsData={windSeries}
          accentHex="#34d399"
          glowRgba="rgba(52, 211, 153, 0.25)"
          unitSuffix=" km/h"
        />
        <MiniGlassSparkGraph
          title="Temperature (C)"
          subtitle="Diurnal thermal curve & cooling swing"
          pointsData={tempSeries}
          accentHex="#38bdf8"
          glowRgba="rgba(56, 189, 248, 0.25)"
          unitSuffix=" C"
        />
        <MiniGlassSparkGraph
          title="PM2.5 Hourly Increase (delta)"
          subtitle="Hour-to-hour buildup (+) vs clearing (-)"
          pointsData={pm25IncreaseSeries}
          accentHex="#fbbf24"
          glowRgba="rgba(251, 191, 36, 0.25)"
          unitSuffix=""
          allowSigned={true}
        />
      </div>

      <div className="orivia-glass-panel rounded-2xl p-4">
        <div className="text-xs font-bold uppercase tracking-wider text-slate-400 mb-2.5">
          Pune & PCMC Corridor Quick-Jump (Model-Derived Locality Indicators)
        </div>
        <div className="grid grid-cols-1 sm:grid-cols-2 xl:grid-cols-4 gap-3">
          {CORRIDORS.map((grp) => (
            <div key={grp.name} className="rounded-xl bg-slate-950/60 border border-white/10 p-2.5">
              <div className="text-[11px] font-bold text-sky-300 mb-1.5">{grp.name}</div>
              <div className="flex flex-wrap gap-1.5">
                {grp.zones.map((zName) => {
                  const active = zName === selectedLocality;
                  return (
                    <button
                      key={zName}
                      type="button"
                      onClick={() => onSelectLocality(zName)}
                      className={`px-2 py-1 rounded-lg text-[11px] font-medium transition cursor-pointer ${
                        active
                          ? "bg-sky-500 text-slate-950 font-bold"
                          : "bg-white/5 text-slate-300 hover:bg-white/10"
                      }`}
                    >
                      {zName}
                    </button>
                  );
                })}
              </div>
            </div>
          ))}
        </div>
      </div>

      <div className="orivia-glass-panel rounded-2xl p-4">
        <div className="text-xs font-bold uppercase tracking-wider text-slate-400 mb-2.5">
          Pollutant Breakdown & Source Context - {locality}
        </div>
        <div className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-6 gap-2 mb-3">
          {Object.keys(POLLUTANT_META).map((k) => {
            const m = POLLUTANT_META[k];
            const isSel = selectedPol === k;
            return (
              <button
                key={k}
                type="button"
                onClick={() => setSelectedPol(k)}
                className={`text-left rounded-xl p-2.5 transition cursor-pointer ${
                  isSel
                    ? "bg-sky-500/20 border border-sky-400/50"
                    : "bg-slate-950/60 border border-white/10 hover:border-white/25"
                }`}
              >
                <div className="text-[11px] text-slate-400">{m.label}</div>
                <div className="text-sm font-bold text-white mt-0.5 tabular-nums">{valuesMap[k]}</div>
              </button>
            );
          })}
        </div>

        <div className="rounded-xl bg-slate-950/75 border border-white/10 p-3 text-xs text-slate-300 space-y-1">
          <div className="font-bold text-white">
            {info.label} ({valuesMap[selectedPol]}) - {info.role}
          </div>
          <div>
            <span className="text-slate-400">Typical drivers:</span> {info.sources}
          </div>
          <div className="text-sky-200/90">
            <span className="font-semibold text-sky-300">Note:</span> {info.tip}
          </div>
        </div>
      </div>

      <div className="orivia-glass-panel rounded-2xl p-4">
        <div className="flex flex-wrap items-center justify-between gap-2 mb-3">
          <div>
            <h3 className="text-sm font-bold text-white">
              All 19 Pune Localities - Live Comparative Bars
            </h3>
            <p className="text-[11.5px] text-slate-400">
              Model-derived Open-Meteo locality indicators across all 19 zones
            </p>
          </div>
          <div className="flex gap-1.5 text-xs">
            <button
              type="button"
              onClick={() => setSortBy("aqi-desc")}
              className={`px-2.5 py-1 rounded-lg cursor-pointer ${sortBy === "aqi-desc" ? "bg-sky-500 text-slate-950 font-bold" : "bg-white/5 text-slate-300"}`}
            >
              Highest AQI
            </button>
            <button
              type="button"
              onClick={() => setSortBy("aqi-asc")}
              className={`px-2.5 py-1 rounded-lg cursor-pointer ${sortBy === "aqi-asc" ? "bg-sky-500 text-slate-950 font-bold" : "bg-white/5 text-slate-300"}`}
            >
              Lowest AQI
            </button>
            <button
              type="button"
              onClick={() => setSortBy("name")}
              className={`px-2.5 py-1 rounded-lg cursor-pointer ${sortBy === "name" ? "bg-sky-500 text-slate-950 font-bold" : "bg-white/5 text-slate-300"}`}
            >
              A-Z
            </button>
          </div>
        </div>

        <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-2.5">
          {zoneRows.map((z) => {
            const pct = Math.max(8, Math.min(100, Math.round((z.val / Math.max(1, maxZoneAqi)) * 100)));
            const isSel = z.name === selectedLocality;
            return (
              <button
                key={z.name}
                type="button"
                onClick={() => onSelectLocality(z.name)}
                className={`text-left rounded-xl p-3 transition cursor-pointer ${
                  isSel
                    ? "bg-sky-500/20 border border-sky-400/50"
                    : "bg-slate-950/60 border border-white/10 hover:border-white/25"
                }`}
              >
                <div className="flex justify-between items-baseline text-xs">
                  <span className="font-bold text-white">{z.name}</span>
                  <span className="font-extrabold text-amber-300 tabular-nums">
                    {z.val} {standard.toUpperCase()} | {z.temp != null ? `${z.temp} C` : "--"}
                  </span>
                </div>
                <div className="w-full h-1.5 rounded-full bg-slate-900 overflow-hidden mt-2">
                  <div
                    className="h-full rounded-full bg-gradient-to-r from-sky-400 to-amber-400"
                    style={{ width: `${pct}%` }}
                  />
                </div>
              </button>
            );
          })}
        </div>
      </div>
    </div>
  );
}