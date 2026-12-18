import OverviewDashboard from "./components/OverviewDashboard";
import LocationSourcesAndMeasures from "./components/LocationSourcesAndMeasures";
import LivePollutionMap19 from "./components/LivePollutionMap19";
import ModelMetricsBanner from "./components/ModelMetricsBanner";
import React, { useCallback, useEffect, useMemo, useState } from "react";
import GlassForecastCards from "./components/GlassForecastCards";
import LiveAirQualityExtras from "./components/LiveAirQualityExtras";

const API_BASE = "http://127.0.0.1:8095";

const PUNE_19_LOCALITIES = [
  "Wagholi", "Shivajinagar", "Hinjawadi", "Kothrud", "Hadapsar",
  "Viman Nagar", "Katraj", "Wakad", "Baner", "Aundh",
  "Pimpri", "Bhosari MIDC", "Kharadi", "Balewadi", "Magarpatta",
  "Kondhwa", "Warje", "Yerwada", "Pune",
];

const NAV_ITEMS = [
  { id: "overview", label: "Overview" },
  { id: "live", label: "Live Air Quality" },
  { id: "forecast", label: "Forecasting" },
  { id: "map", label: "Live Pollution Map" },
  { id: "sources", label: "Sources & Causes" },
  { id: "settings", label: "Settings" },
  { id: "login", label: "Login" },
];

function getAqiMeta(aqi, standard = "cpcb") {
  const n = Number(aqi);
  if (!Number.isFinite(n)) return { label: "No Data", color: "#94a3b8", pct: 10 };
  if (standard === "epa") {
    if (n <= 50) return { label: "Good", color: "#22c55e", pct: Math.min(100, Math.round((n / 300) * 100)) };
    if (n <= 100) return { label: "Moderate", color: "#eab308", pct: Math.min(100, Math.round((n / 300) * 100)) };
    if (n <= 150) return { label: "USG", color: "#f97316", pct: Math.min(100, Math.round((n / 300) * 100)) };
    if (n <= 200) return { label: "Unhealthy", color: "#ef4444", pct: Math.min(100, Math.round((n / 300) * 100)) };
    return { label: "Very Unhealthy", color: "#c084fc", pct: 100 };
  }
  if (n <= 50) return { label: "Good", color: "#22c55e", pct: Math.min(100, Math.round((n / 400) * 100)) };
  if (n <= 100) return { label: "Satisfactory", color: "#a3e635", pct: Math.min(100, Math.round((n / 400) * 100)) };
  if (n <= 200) return { label: "Moderate", color: "#fbbf24", pct: Math.min(100, Math.round((n / 400) * 100)) };
  if (n <= 300) return { label: "Poor", color: "#fb923c", pct: Math.min(100, Math.round((n / 400) * 100)) };
  if (n <= 400) return { label: "Very Poor", color: "#f87171", pct: Math.min(100, Math.round((n / 400) * 100)) };
  return { label: "Severe", color: "#ef4444", pct: 100 };
}

function toEpaAqi(cpcbOrUs) {
  const n = Number(cpcbOrUs);
  if (!Number.isFinite(n)) return null;
  return Math.max(10, Math.round(n * 0.86));
}

export default function App() {
  const [activeTab, setActiveTab] = useState("overview");
  const [standard, setStandard] = useState("cpcb");
  const [zones, setZones] = useState({});
  const [iitmStations, setIitmStations] = useState([]);
  const [selectedLocality, setSelectedLocality] = useState("Pune");
  const [searchInput, setSearchInput] = useState("Pune");
  const [hourlyData, setHourlyData] = useState(null);
  const [loading, setLoading] = useState(true);
  const [errorMsg, setErrorMsg] = useState("");
  const [copilotOpen, setCopilotOpen] = useState(false);
  const [copilotPrompt, setCopilotPrompt] = useState("");
  const [copilotReply, setCopilotReply] = useState(
    "Ask about any of the 19 Pune localities, 24-hour AQI & temperature curves, or IITM/MPCB stations."
  );

  const loadAllZones = useCallback(async () => {
    setLoading(true);
    setErrorMsg("");
    try {
      const res = await fetch(`${API_BASE}/api/aqi/all`, { cache: "no-store" });
      if (!res.ok) throw new Error(`Backend /api/aqi/all returned ${res.status}`);
      const data = await res.json();
      setZones(data && typeof data === "object" ? data : {});
    } catch (err) {
      setErrorMsg(err.message || "Could not reach backend on http://127.0.0.1:8095");
    } finally {
      setLoading(false);
    }
  }, []);

  const loadHourlyForLocality = useCallback(async (loc) => {
    if (!loc) return;
    try {
      const res = await fetch(`${API_BASE}/api/aqi/hourly?locality=${encodeURIComponent(loc)}`, { cache: "no-store" });
      if (!res.ok) return;
      const json = await res.json();
      setHourlyData(json);
    } catch {
      // Handled by loadAllZones error state
    }
  }, []);

  const loadStations = useCallback(async () => {
    try {
      const res = await fetch(`${API_BASE}/api/aqi/iitm/stations`, { cache: "no-store" });
      if (!res.ok) return;
      const json = await res.json();
      if (Array.isArray(json?.stations)) setIitmStations(json.stations);
      else if (Array.isArray(json)) setIitmStations(json);
    } catch {
      // Optional reference endpoint
    }
  }, []);

  useEffect(() => {
    loadAllZones();
    loadStations();
  }, [loadAllZones, loadStations]);

  useEffect(() => {
    loadHourlyForLocality(selectedLocality);
  }, [selectedLocality, loadHourlyForLocality]);

  const localityList = useMemo(() => {
    const keys = Object.keys(zones);
    return keys.length ? keys : PUNE_19_LOCALITIES;
  }, [zones]);

  const handleSearchSubmit = (e) => {
    e.preventDefault();
    const q = searchInput.trim().toLowerCase();
    if (!q) return;
    const match =
      localityList.find((n) => n.toLowerCase() === q) ||
      localityList.find((n) => n.toLowerCase().includes(q));
    if (match) {
      setSelectedLocality(match);
      setSearchInput(match);
    }
  };

  const activeObj = hourlyData || zones[selectedLocality] || {};
  const cur = activeObj.current || {};
  const rawAqi = cur.aqi ?? cur.us_aqi ?? 120;
  const displayAqi = standard === "epa" ? toEpaAqi(rawAqi) : rawAqi;
  const meta = getAqiMeta(displayAqi, standard);
  const hourly24 = Array.isArray(activeObj.hourly_24h) ? activeObj.hourly_24h : [];

  const tempVal = cur.temperature_2m != null ? `${cur.temperature_2m}C` : "--";
  const pm25Val = cur.pm2_5 ?? "--";
  const pm10Val = cur.pm10 ?? "--";
  const windVal = cur.wind_speed_10m != null ? `${cur.wind_speed_10m} km/h` : "--";
  const humVal = cur.relative_humidity_2m != null ? `${cur.relative_humidity_2m}%` : "--";

  const tempRange = useMemo(() => {
    const ts = hourly24.map((r) => Number(r.temperature_2m)).filter((v) => Number.isFinite(v));
    if (!ts.length) return { min: "--", max: "--" };
    return { min: `${Math.min(...ts).toFixed(1)}C`, max: `${Math.max(...ts).toFixed(1)}C` };
  }, [hourly24]);

  const handleCopilotAsk = async (e) => {
    e.preventDefault();
    if (!copilotPrompt.trim()) return;
    const msg = copilotPrompt.trim();
    setCopilotPrompt("");
    try {
      const res = await fetch(`${API_BASE}/api/v2/chat`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ message: msg, locality: selectedLocality }),
      });
      if (res.ok) {
        const d = await res.json();
        setCopilotReply(d.reply || d.response || JSON.stringify(d));
        return;
      }
    } catch {
      // Fallback to live telemetry summary
    }
    setCopilotReply(
      `${selectedLocality}: AQI ${displayAqi} (${meta.label}), Temp ${tempVal}, PM2.5 ${pm25Val} g/m, 24h Temp ${tempRange.min}${tempRange.max}.`
    );
  };

  return (
    <div className="min-h-screen bg-[#060b16] text-slate-100 flex relative overflow-x-hidden">
      <style>{`
        .orivia-glass-panel {
          background: linear-gradient(145deg, rgba(15, 23, 42, 0.72), rgba(9, 14, 28, 0.62));
          backdrop-filter: blur(18px);
          -webkit-backdrop-filter: blur(18px);
          border: 1px solid rgba(255, 255, 255, 0.11);
          box-shadow: 0 18px 40px -22px rgba(0, 0, 0, 0.75);
        }
        @keyframes oriviaFloat {
          0%, 100% { transform: translateY(0px); }
          50% { transform: translateY(-4px); }
        }
        .orivia-float {
          animation: oriviaFloat 5.5s ease-in-out infinite;
        }
        .orivia-draw-path {
          stroke-dasharray: 1400;
          stroke-dashoffset: 1400;
          animation: oriviaDraw 1.15s cubic-bezier(0.22, 1, 0.36, 1) forwards;
        }
        @keyframes oriviaDraw {
          to { stroke-dashoffset: 0; }
        }
      `}</style>

      {/* Ambient Glass Glow Orbs */}
      <div className="pointer-events-none fixed inset-0 overflow-hidden z-0">
        <div className="orivia-float absolute -top-28 -left-24 w-96 h-96 rounded-full bg-sky-500/12 blur-3xl" />
        <div className="orivia-float absolute top-1/3 right-0 w-96 h-96 rounded-full bg-amber-500/10 blur-3xl" />
      </div>

      {/* Left Sidebar */}
      <aside className="relative z-10 w-60 shrink-0 border-r border-white/10 bg-slate-950/70 backdrop-blur-xl p-4 flex flex-col justify-between">
        <div>
          <div className="pb-4 border-b border-white/10 px-2">
            <div className="text-2xl font-extrabold tracking-tight text-white">ORIVIA.</div>
            <div className="text-[11px] text-slate-400 mt-0.5">ORIVIA OO1  19 PUNE ZONES</div>
          </div>

          <div className="text-[10px] font-bold tracking-widest text-slate-500 px-2 mt-4 mb-2">
            MAIN MENU
          </div>

          <nav className="flex flex-col gap-1">
            {NAV_ITEMS.map((item) => {
              const active = activeTab === item.id;
              return (
                <button
                  key={item.id}
                  type="button"
                  onClick={() => setActiveTab(item.id)}
                  className={`text-left px-3 py-2 rounded-xl text-sm font-medium transition-all duration-200 cursor-pointer ${
                    active
                      ? "bg-sky-500/20 text-white border border-sky-400/35 shadow-sm shadow-sky-500/20"
                      : "text-slate-400 hover:text-slate-100 hover:bg-white/5 border border-transparent"
                  }`}
                >
                  {item.label}
                </button>
              );
            })}
          </nav>
        </div>

        <div className="orivia-glass-panel rounded-xl p-3 text-xs text-slate-300">
          <div className="font-semibold text-white">Open-Meteo Model Feed</div>
          <div className="text-[11px] text-slate-400 mt-0.5">
            {localityList.length} Pune localities  Model-derived indicator
          </div>
        </div>
      </aside>

      {/* Main Content */}
      <main className="relative z-10 flex-1 px-5 py-5 max-w-[1440px] mx-auto w-full pb-24">
      {String(activeTab).toLowerCase() === "overview" && <OverviewDashboard selectedLocality={selectedLocality} onSelectLocality={setSelectedLocality} />}
        {activeTab === "live" && (
          <LiveAirQualityExtras
            locality={selectedLocality}
            current={cur}
            hourly24={hourly24}
            zones={zones}
            selectedLocality={selectedLocality}
            onSelectLocality={(loc) => {
              setSelectedLocality(loc);
              setSearchInput(loc);
            }}
            standard={standard}
          />
        )}
        {activeTab === "live" && (
          <div className="orivia-glass-panel rounded-2xl p-4 mb-5">
            <div className="text-[11px] font-bold uppercase tracking-wider text-slate-400 mb-2.5">
              Live Pollutant & Index Blend - {selectedLocality}
            </div>
            <div className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-6 gap-2.5">
              <div className="rounded-xl bg-slate-950/65 border border-white/10 p-2.5">
                <div className="text-[10px] text-slate-400">PM2.5</div>
                <div className="text-xs font-bold text-white mt-0.5 tabular-nums">{pm25Val} ug/m3</div>
              </div>
              <div className="rounded-xl bg-slate-950/65 border border-white/10 p-2.5">
                <div className="text-[10px] text-slate-400">PM10</div>
                <div className="text-xs font-bold text-white mt-0.5 tabular-nums">{pm10Val} ug/m3</div>
              </div>
              <div className="rounded-xl bg-slate-950/65 border border-white/10 p-2.5">
                <div className="text-[10px] text-slate-400">Raw Open-Meteo</div>
                <div className="text-xs font-bold text-white mt-0.5 tabular-nums">{cur.raw_open_meteo_aqi ?? cur.us_aqi ?? "--"}</div>
              </div>
              <div className="rounded-xl bg-slate-950/65 border border-white/10 p-2.5">
                <div className="text-[10px] text-slate-400">CPCB PM2.5 Sub</div>
                <div className="text-xs font-bold text-white mt-0.5 tabular-nums">{cur.cpcb_pm25_subindex ?? "--"}</div>
              </div>
              <div className="rounded-xl bg-slate-950/65 border border-white/10 p-2.5">
                <div className="text-[10px] text-slate-400">Evening Boost</div>
                <div className="text-xs font-bold text-white mt-0.5 tabular-nums">+{cur.evening_stagnation_boost ?? 0}</div>
              </div>
              <div className="rounded-xl bg-slate-950/65 border border-white/10 p-2.5">
                <div className="text-[10px] text-slate-400">NO2</div>
                <div className="text-xs font-bold text-white mt-0.5 tabular-nums">{cur.no2 != null ? `${cur.no2} ug/m3` : "--"}</div>
              </div>
            </div>
          </div>
        )}
        <header className="flex flex-wrap items-center justify-between gap-3 mb-4">
          <div>
            <div className="text-[11px] font-semibold tracking-wider text-sky-400/90 uppercase">
              WORKSPACE / {activeTab}  OPEN-METEO MODEL-DERIVED LOCALITY FORECAST
            </div>
            <h1 className="text-2xl font-bold text-white mt-0.5">
              {NAV_ITEMS.find((n) => n.id === activeTab)?.label || "Overview"}
            </h1>
          </div>

          <div className="flex items-center gap-2 flex-wrap">
            <button
              type="button"
              onClick={() => setStandard("cpcb")}
              className={`px-3.5 py-1.5 rounded-full text-xs font-semibold transition cursor-pointer ${
                standard === "cpcb"
                  ? "bg-sky-500 text-slate-950 shadow-md shadow-sky-500/30"
                  : "orivia-glass-panel text-slate-300 hover:text-white"
              }`}
            >
              CPCB India
            </button>
            <button
              type="button"
              onClick={() => setStandard("epa")}
              className={`px-3.5 py-1.5 rounded-full text-xs font-semibold transition cursor-pointer ${
                standard === "epa"
                  ? "bg-sky-500 text-slate-950 shadow-md shadow-sky-500/30"
                  : "orivia-glass-panel text-slate-300 hover:text-white"
              }`}
            >
              US-EPA
            </button>
            <span className="orivia-glass-panel px-3.5 py-1.5 rounded-full text-xs text-slate-300">
              19 Localities
            </span>
          </div>
        </header>
      <ModelMetricsBanner selectedLocality={selectedLocality} />

        {/* Search & Locality Selector Bar */}
        <div className="orivia-glass-panel rounded-2xl p-3 mb-5 flex flex-wrap items-center justify-between gap-3">
          <form onSubmit={handleSearchSubmit} className="flex flex-wrap items-center gap-2">
            <input
              type="text"
              value={searchInput}
              onChange={(e) => setSearchInput(e.target.value)}
              placeholder="Search Pune locality (e.g. Katraj, Wagholi)..."
              className="px-3 py-1.5 rounded-xl bg-slate-950/75 border border-white/15 text-sm text-white placeholder:text-slate-500 focus:outline-none focus:border-sky-400"
            />
            <select
              value={selectedLocality}
              onChange={(e) => {
                setSelectedLocality(e.target.value);
                setSearchInput(e.target.value);
              }}
              className="px-3 py-1.5 rounded-xl bg-slate-950/75 border border-white/15 text-sm font-semibold text-white focus:outline-none focus:border-sky-400"
            >
              {localityList.map((loc) => (
                <option key={loc} value={loc} className="bg-slate-900 text-white">
                  {loc}
                </option>
              ))}
            </select>
            <button
              type="submit"
              className="px-4 py-1.5 rounded-xl bg-sky-500 hover:bg-sky-400 text-slate-950 text-sm font-bold transition cursor-pointer"
            >
              Load Location
            </button>
            <button
              type="button"
              onClick={() => {
                loadAllZones();
                loadHourlyForLocality(selectedLocality);
              }}
              className="px-3 py-1.5 rounded-xl bg-white/5 hover:bg-white/10 border border-white/15 text-sm text-slate-200 transition cursor-pointer"
            >
              Refresh
            </button>
          </form>

          <div className="text-xs text-slate-400">
            Active: <span className="text-white font-semibold">{selectedLocality}, Pune</span>
            {activeObj.updated_ist ? `  ${activeObj.updated_ist}` : ""}
          </div>
        </div>

        {errorMsg && (
          <div className="mb-4 px-4 py-3 rounded-xl bg-rose-500/15 border border-rose-400/35 text-rose-200 text-sm">
            {errorMsg}  live backend starting on port 8095.
          </div>
        )}

        {/* Top Telemetry Cards */}
        {((activeTab === "overview" || activeTab === "forecast")) && (
          <div className="grid grid-cols-1 md:grid-cols-3 gap-4 mb-5">
            <div className="orivia-glass-panel rounded-2xl p-5 flex items-center gap-4 transition-transform duration-300 hover:-translate-y-0.5">
              <div
                className="w-20 h-20 rounded-full flex items-center justify-center shrink-0"
                style={{ background: `conic-gradient(${meta.color} ${meta.pct}%, rgba(148,163,184,0.18) 0)` }}
              >
                <div className="w-16 h-16 rounded-full bg-slate-950/90 flex flex-col items-center justify-center">
                  <span className="text-lg font-extrabold text-white tabular-nums">{displayAqi}</span>
                  <span className="text-[9px] text-slate-400">{standard.toUpperCase()}</span>
                </div>
              </div>
              <div>
                <span
                  className="inline-block px-2.5 py-0.5 rounded-full text-[11px] font-bold"
                  style={{ backgroundColor: "rgba(255,255,255,0.07)", color: meta.color }}
                >
                  {meta.label}
                </span>
                <div className="text-base font-bold text-white mt-1">{selectedLocality}, Pune</div>
                <div className="text-xs text-slate-400 mt-0.5">Model-derived locality forecast</div>
              </div>
            </div>

            <div className="orivia-glass-panel rounded-2xl p-5 transition-transform duration-300 hover:-translate-y-0.5">
              <div className="text-[11px] font-bold tracking-wider text-slate-400 uppercase">
                Atmosphere & Wind
              </div>
              <div className="text-3xl font-extrabold text-white mt-2 tabular-nums">{tempVal}</div>
              <div className="text-xs text-slate-300 mt-1.5">
                24h Range: <span className="font-semibold text-sky-300">{tempRange.min}</span> {" "}
                <span className="font-semibold text-amber-300">{tempRange.max}</span>
              </div>
              <div className="text-xs text-slate-400 mt-1">
                Humidity: {humVal}  Wind: {windVal}
              </div>
            </div>

            <div className="orivia-glass-panel rounded-2xl p-5 transition-transform duration-300 hover:-translate-y-0.5">
              <div className="text-[11px] font-bold tracking-wider text-slate-400 uppercase mb-2.5">
                Pollutants & Index Blend
              </div>
              <div className="grid grid-cols-3 gap-2">
                {[
                  { k: "PM2.5", v: `${pm25Val} g/m` },
                  { k: "PM10", v: `${pm10Val} g/m` },
                  { k: "Raw US AQI", v: `${cur.raw_open_meteo_aqi ?? cur.us_aqi ?? "--"}` },
                  { k: "CPCB PM2.5", v: `${cur.cpcb_pm25_subindex ?? "--"}` },
                  { k: "Evening +", v: `+${cur.evening_stagnation_boost ?? 0}` },
                  { k: "NO2", v: cur.no2 != null ? `${cur.no2}` : "--" },
                ].map((m) => (
                  <div key={m.k} className="rounded-xl bg-slate-950/65 border border-white/10 p-2">
                    <div className="text-[10px] text-slate-400">{m.k}</div>
                    <div className="text-xs font-bold text-white mt-0.5 tabular-nums">{m.v}</div>
                  </div>
                ))}
              </div>
            </div>
          </div>
        )}

        {/* Separate Animated Glassmorphism 24-Hour AQI & Temperature Prediction Cards */}
        {((activeTab === "overview" || activeTab === "forecast")) && (
          <GlassForecastCards locality={selectedLocality} rows={hourly24} standard={standard} />
        )}

        {/* All 19 Pune Localities Grid */}
        {(activeTab === "map") && (
          <section className="orivia-glass-panel rounded-2xl p-5 mb-5">
          <LivePollutionMap19 selectedLocality={selectedLocality} />
            <div className="flex flex-wrap items-center justify-between gap-2 mb-3">
              <div>
                <h2 className="text-base font-bold text-white">
                  All 19 Pune Localities ({loading ? "Syncing..." : `${localityList.length} Zones`})
                </h2>
                <p className="text-xs text-slate-400 mt-0.5">
                  Click any locality card to inspect its separate 24-hour AQI and temperature prediction curves
                </p>
              </div>
            </div>

            <div className="grid grid-cols-2 sm:grid-cols-3 md:grid-cols-4 lg:grid-cols-5 gap-2.5">
              {localityList.map((loc) => {
                const z = zones[loc] || {};
                const zRaw = z.current?.aqi ?? z.current?.us_aqi ?? "--";
                const zVal = standard === "epa" && zRaw !== "--" ? toEpaAqi(zRaw) : zRaw;
                const zMeta = getAqiMeta(zVal, standard);
                const selected = loc === selectedLocality;
                return (
                  <button
                    key={loc}
                    type="button"
                    onClick={() => {
                      setSelectedLocality(loc);
                      setSearchInput(loc);
                    }}
                    className={`text-left rounded-xl p-3 transition-all duration-200 cursor-pointer hover:-translate-y-0.5 ${
                      selected
                        ? "bg-sky-500/20 border border-sky-400/50 shadow-md shadow-sky-500/15"
                        : "bg-slate-950/60 border border-white/10 hover:border-white/25"
                    }`}
                  >
                    <div className="text-xs font-semibold text-slate-200 truncate">{loc}</div>
                    <div className="text-xl font-extrabold mt-1 tabular-nums" style={{ color: zMeta.color }}>
                      {zVal}
                    </div>
                    <div className="text-[11px] text-slate-400 mt-0.5">
                      {z.current?.temperature_2m != null ? `${z.current.temperature_2m}C` : "--"}  {zMeta.label}
                    </div>
                  </button>
                );
              })}
            </div>
          </section>
        )}

        {/* Hourly Table & Station Context */}
        {(activeTab === "sources" || activeTab === "forecast" || activeTab === "settings" || activeTab === "login") && (
          <section style={{ display: String(activeTab).toLowerCase().includes("overview") || String(activeTab).toLowerCase().includes("forecast") ? "none" : undefined}} className="orivia-glass-panel rounded-2xl p-5">
            <h2 className="text-base font-bold text-white">
              {selectedLocality}  Hourly 24h Breakdown & IITM/MPCB Station Reference
            </h2>
            <p className="text-xs text-slate-400 mt-1 mb-3">
              19-locality values use Open-Meteo model-derived locality indicators. Active IITM/MPCB stations fetched from /api/aqi/iitm/stations: {iitmStations.length}.
            </p>
            <div className="overflow-x-auto">
              <table className="w-full text-left border-collapse text-xs">
                <thead>
                  <tr className="border-b border-white/10 text-slate-400 bg-slate-950/60">
                    <th className="py-2 px-3">Hour (IST)</th>
                    <th className="py-2 px-3">AQI</th>
                    <th className="py-2 px-3">Raw Model</th>
                    <th className="py-2 px-3">PM2.5</th>
                    <th className="py-2 px-3">PM10</th>
                    <th className="py-2 px-3">Temp (C)</th>
                  </tr>
                </thead>
                <tbody>
                  {hourly24.slice(0, 24).map((r, i) => {
                    const rAqi = r.aqi ?? r.us_aqi ?? "--";
                    return (
                      <tr key={r.time || i} className="border-b border-white/5 hover:bg-white/5">
                        <td className="py-2 px-3 font-semibold text-slate-200">{r.hour_label || r.time}</td>
                        <td className="py-2 px-3 font-bold tabular-nums" style={{ color: getAqiMeta(rAqi, standard).color }}>
                          {rAqi}
                        </td>
                        <td className="py-2 px-3 text-slate-300 tabular-nums">{r.raw_open_meteo_aqi ?? "--"}</td>
                        <td className="py-2 px-3 text-slate-300 tabular-nums">{r.pm2_5 ?? "--"}</td>
                        <td className="py-2 px-3 text-slate-300 tabular-nums">{r.pm10 ?? "--"}</td>
                        <td className="py-2 px-3 text-slate-300 tabular-nums">
                          {r.temperature_2m != null ? `${r.temperature_2m}C` : "--"}
                        </td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
          </section>
        )}
      </main>

      {/* Ask ORIVA Glass Drawer */}
      <div className="fixed right-5 bottom-5 z-40">
        {copilotOpen && (
          <div className="orivia-glass-panel w-80 rounded-2xl p-4 mb-2.5 border border-sky-400/30">
            <div className="flex items-center justify-between mb-2">
              <span className="text-xs font-bold text-white">Ask ORIVA Copilot</span>
              <button
                type="button"
                onClick={() => setCopilotOpen(false)}
                className="text-slate-400 hover:text-white text-xs cursor-pointer"
              >
                
              </button>
            </div>
            <div className="rounded-xl bg-slate-950/75 border border-white/10 p-2.5 text-xs text-slate-200 mb-2.5 max-h-28 overflow-y-auto">
              {copilotReply}
            </div>
            <form onSubmit={handleCopilotAsk} className="flex gap-1.5">
              <input
                type="text"
                value={copilotPrompt}
                onChange={(e) => setCopilotPrompt(e.target.value)}
                placeholder="Ask about Pune AQI..."
                className="flex-1 px-2.5 py-1.5 rounded-xl bg-slate-950/75 border border-white/15 text-xs text-white focus:outline-none focus:border-sky-400"
              />
              <button
                type="submit"
                className="px-3 py-1.5 rounded-xl bg-sky-500 hover:bg-sky-400 text-slate-950 text-xs font-bold cursor-pointer"
              >
                Send
              </button>
            </form>
          </div>
        )}
        <button
          type="button"
          onClick={() => setCopilotOpen((v) => !v)}
          className="px-4 py-2.5 rounded-full bg-sky-500 hover:bg-sky-400 text-slate-950 font-bold text-xs shadow-lg shadow-sky-500/30 transition cursor-pointer"
        >
          Ask ORIVA
        </button>
      </div>
    </div>
  );
}
