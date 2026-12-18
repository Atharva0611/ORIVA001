import WeeklyMsnOverview from "./WeeklyMsnOverview";
import React, { useEffect, useMemo, useState } from "react";

const CLUSTERS = [
  { name: "Industrial & Auto", zones: ["Bhosari MIDC", "Pimpri"] },
  { name: "Eastern Highway & Realty", zones: ["Wagholi", "Kharadi", "Hadapsar", "Magarpatta", "Viman Nagar"] },
  { name: "Western IT & NH-48", zones: ["Hinjawadi", "Wakad", "Baner", "Balewadi", "Aundh"] },
  { name: "Central Core & Foothills", zones: ["Pune", "Shivajinagar", "Yerwada", "Kothrud", "Warje", "Katraj", "Kondhwa"] },
];

function aqiColor(aqi) {
  const v = Number(aqi) || 0;
  if (v <= 50) return "#10b981";
  if (v <= 100) return "#84cc16";
  if (v <= 200) return "#f59e0b";
  if (v <= 300) return "#f97316";
  return "#ef4444";
}

export default function OverviewDashboard({ selectedLocality = "Pune", onSelectLocality }) {
  const [zonesMap, setZonesMap] = useState({});
  const [evalSummary, setEvalSummary] = useState({ mean_persist_mae: 9.26, mean_persist_rmse: 12.98, mean_lag24_mae: 18.09 });
  const [forwardInfo, setForwardInfo] = useState({ paired_samples: 0, forward_mae: null });

  useEffect(() => {
    let active = true;
    async function load() {
      try {
        const [allRes, baseRes, fwdRes] = await Promise.allSettled([
          fetch("/api/aqi/all"),
          fetch("/api/evaluation/localities"),
          fetch(`/api/evaluation/forward?locality=${encodeURIComponent(selectedLocality || "Pune")}`),
        ]);
        if (!active) return;

        if (allRes.status === "fulfilled" && allRes.value.ok) {
          const json = await allRes.value.json();
          const payload = json?.data || json || {};
          if (Object.keys(payload).length > 0) setZonesMap(payload);
        }
        if (baseRes.status === "fulfilled" && baseRes.value.ok) {
          const bJson = await baseRes.value.json();
          if (bJson?.summary) setEvalSummary(bJson.summary);
        }
        if (fwdRes.status === "fulfilled" && fwdRes.value.ok) {
          const fJson = await fwdRes.value.json();
          if (fJson) setForwardInfo(fJson);
        }
      } catch (_e) {}
    }
    load();
    const timer = setInterval(load, 60000);
    return () => {
      active = false;
      clearInterval(timer);
    };
  }, [selectedLocality]);

  const data = useMemo(() => {
    const list = Object.values(zonesMap).filter((z) => z && z.current && z.current.aqi != null);
    if (!list.length) return null;

    const sorted = [...list].sort((a, b) => Number(b.current.aqi) - Number(a.current.aqi));
    const activeObj = zonesMap[selectedLocality] || zonesMap["Pune"] || sorted[0];

    // 1. Corridor Cluster Means
    const clusterStats = CLUSTERS.map((c) => {
      const items = c.zones.map((name) => zonesMap[name]).filter((z) => z && z.current);
      const meanAqi = items.length
        ? Math.round(items.reduce((s, z) => s + Number(z.current.aqi || 0), 0) / items.length)
        : 0;
      return { name: c.name, meanAqi };
    });

    // 2. CPCB Category Counts
    const cats = { Good: 0, Satisfactory: 0, Moderate: 0, PoorPlus: 0 };
    list.forEach((z) => {
      const v = Number(z.current.aqi) || 0;
      if (v <= 50) cats.Good += 1;
      else if (v <= 100) cats.Satisfactory += 1;
      else if (v <= 200) cats.Moderate += 1;
      else cats.PoorPlus += 1;
    });

    // 3. Best Outdoor Window vs Peak Stagnation for active locality
    const h24 = Array.isArray(activeObj.hourly_24h) ? activeObj.hourly_24h : [];
    let bestHr = { hour_label: "14:00", aqi: activeObj.current.aqi };
    let peakHr = { hour_label: "22:00", aqi: activeObj.current.aqi };
    if (h24.length > 0) {
      bestHr = h24.reduce((min, r) => (Number(r.aqi) < Number(min.aqi) ? r : min), h24[0]);
      peakHr = h24.reduce((max, r) => (Number(r.aqi) > Number(max.aqi) ? r : max), h24[0]);
    }

    // 5. Spatial Residual Outliers (ResAdj)
    const byRes = [...list].sort(
      (a, b) => Number(a.current.residual_model_adjustment || 0) - Number(b.current.residual_model_adjustment || 0)
    );
    const maxDispersion = byRes[0];
    const maxTrapped = byRes[byRes.length - 1];

    // 6. Advisory for active locality
    const curAqi = Number(activeObj.current.aqi) || 100;
    const maskTip = curAqi > 200 ? "N95/FFP2 mask required outdoors" : curAqi > 100 ? "N95 advised for sensitive groups" : "No mask needed for general public";
    const indoorTip = curAqi > 100 ? "Close windows 18:00?23:00; run HEPA" : "Natural cross-ventilation safe";

    return {
      sorted,
      activeObj,
      clusterStats,
      cats,
      bestHr,
      peakHr,
      maxDispersion,
      maxTrapped,
      curAqi,
      maskTip,
      indoorTip,
    };
  }, [zonesMap, selectedLocality]);

  if (!data) {
    return (
      <div className="orivia-glass-card" style={{ padding: "18px", marginTop: "12px" }}>
        Loading 19-locality overview intelligence...
      </div>
    );
  }

  return (
    <div style={{ width: "100%", display: "flex", flexDirection: "column", gap: "16px", marginTop: "12px" }}>
      <WeeklyMsnOverview selectedLocality={selectedLocality} onSelectLocality={onSelectLocality} />
      {/* 6 Compact Overview Intelligence Cards */}
      <div
        style={{
          display: "grid",
          gridTemplateColumns: "repeat(auto-fit, minmax(290px, 1fr))",
          gap: "12px",
        }}
      >
        {/* 1. Corridor Cluster Breakdown */}
        <div className="orivia-glass-card" style={{ padding: "14px 16px" }}>
          <div style={{ fontSize: "11.5px", fontWeight: 700, color: "#7dd3fc", marginBottom: "8px" }}>
            1. CORRIDOR CLUSTER BREAKDOWN
          </div>
          <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: "6px", fontSize: "12px" }}>
            {data.clusterStats.map((c) => (
              <div
                key={c.name}
                style={{
                  padding: "6px 8px",
                  borderRadius: "8px",
                  background: "rgba(15, 23, 42, 0.48)",
                  border: "1px solid rgba(255,255,255,0.07)",
                }}
              >
                <div style={{ color: "#94a3b8", fontSize: "10.5px", whiteSpace: "nowrap", overflow: "hidden", textOverflow: "ellipsis" }}>
                  {c.name}
                </div>
                <div style={{ fontWeight: 800, fontSize: "15px", color: aqiColor(c.meanAqi) }}>
                  AQI {c.meanAqi}
                </div>
              </div>
            ))}
          </div>
        </div>

        {/* 2. CPCB Category Distribution */}
        <div className="orivia-glass-card" style={{ padding: "14px 16px" }}>
          <div style={{ fontSize: "11.5px", fontWeight: 700, color: "#6ee7b7", marginBottom: "8px" }}>
            2. CPCB CATEGORY DISTRIBUTION (19 ZONES)
          </div>
          <div style={{ display: "grid", gridTemplateColumns: "repeat(4, 1fr)", gap: "6px", textAlign: "center" }}>
            {[
              { label: "Good", count: data.cats.Good, col: "#10b981" },
              { label: "Satisf.", count: data.cats.Satisfactory, col: "#84cc16" },
              { label: "Moder.", count: data.cats.Moderate, col: "#f59e0b" },
              { label: "Poor+", count: data.cats.PoorPlus, col: "#ef4444" },
            ].map((b) => (
              <div
                key={b.label}
                style={{
                  padding: "8px 4px",
                  borderRadius: "8px",
                  background: "rgba(15, 23, 42, 0.48)",
                  border: "1px solid rgba(255,255,255,0.07)",
                }}
              >
                <div style={{ fontSize: "18px", fontWeight: 800, color: b.col }}>{b.count}</div>
                <div style={{ fontSize: "10.5px", color: "#cbd5e1" }}>{b.label}</div>
              </div>
            ))}
          </div>
          <div style={{ fontSize: "11px", color: "#94a3b8", marginTop: "8px" }}>
            Live regional spread across Pune & PCMC wards
          </div>
        </div>

        {/* 3. Best Outdoor Activity Window */}
        <div className="orivia-glass-card" style={{ padding: "14px 16px" }}>
          <div style={{ fontSize: "11.5px", fontWeight: 700, color: "#38bdf8", marginBottom: "8px" }}>
            3. OUTDOOR WINDOW ({data.activeObj.locality.toUpperCase()})
          </div>
          <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: "8px" }}>
            <div>
              <div style={{ fontSize: "11px", color: "#94a3b8" }}>Cleanest Window</div>
              <div style={{ fontSize: "17px", fontWeight: 800, color: "#6ee7b7" }}>
                {data.bestHr.hour_label} <span style={{ fontSize: "12px" }}>(AQI {data.bestHr.aqi})</span>
              </div>
            </div>
            <div style={{ textAlign: "right" }}>
              <div style={{ fontSize: "11px", color: "#94a3b8" }}>Peak Trapping</div>
              <div style={{ fontSize: "17px", fontWeight: 800, color: "#f59e0b" }}>
                {data.peakHr.hour_label} <span style={{ fontSize: "12px" }}>(AQI {data.peakHr.aqi})</span>
              </div>
            </div>
          </div>
          <div style={{ fontSize: "11px", color: "#94a3b8", marginTop: "8px" }}>
            Afternoon thermal mixing lowers surface PM2.5 vs evening inversion
          </div>
        </div>

        {/* 4. Model Validation & SQLite Telemetry */}
        <div className="orivia-glass-card" style={{ padding: "14px 16px" }}>
          <div style={{ fontSize: "11.5px", fontWeight: 700, color: "#c084fc", marginBottom: "8px" }}>
            4. MODEL VALIDATION & SQLITE LOGS
          </div>
          <div style={{ display: "flex", justifyContent: "space-between", fontSize: "12px", marginBottom: "6px" }}>
            <span style={{ color: "#cbd5e1" }}>24h Persist Benchmark:</span>
            <strong style={{ color: "#6ee7b7" }}>
              {evalSummary.mean_persist_mae} MAE / {evalSummary.mean_persist_rmse} RMSE
            </strong>
          </div>
          <div style={{ display: "flex", justifyContent: "space-between", fontSize: "12px", marginBottom: "6px" }}>
            <span style={{ color: "#cbd5e1" }}>24h Lag Baseline:</span>
            <strong style={{ color: "#fca5a5" }}>{evalSummary.mean_lag24_mae} MAE</strong>
          </div>
          <div style={{ fontSize: "11px", color: "#94a3b8" }}>
            SQLite Forward Pairs ({data.activeObj.locality}):{" "}
            <strong style={{ color: "#e2e8f0" }}>{forwardInfo.paired_samples || 0} logged</strong>
          </div>
        </div>

        {/* 5. Spatial Residual Outliers */}
        <div className="orivia-glass-card" style={{ padding: "14px 16px" }}>
          <div style={{ fontSize: "11.5px", fontWeight: 700, color: "#fbbf24", marginBottom: "8px" }}>
            5. SPATIAL RESIDUAL OUTLIERS (RESADJ)
          </div>
          <div style={{ display: "flex", justifyContent: "space-between", fontSize: "12px", marginBottom: "6px" }}>
            <span style={{ color: "#cbd5e1" }}>Strongest Dispersion:</span>
            <strong style={{ color: "#6ee7b7" }}>
              {data.maxDispersion.locality} ({data.maxDispersion.current.residual_model_adjustment})
            </strong>
          </div>
          <div style={{ display: "flex", justifyContent: "space-between", fontSize: "12px", marginBottom: "6px" }}>
            <span style={{ color: "#cbd5e1" }}>Highest Core Trapping:</span>
            <strong style={{ color: "#f59e0b" }}>
              {data.maxTrapped.locality} ({data.maxTrapped.current.residual_model_adjustment})
            </strong>
          </div>
          <div style={{ fontSize: "11px", color: "#94a3b8" }}>
            Ridge spatial adjustment differentiates nearby CAMS grid cells
          </div>
        </div>

        {/* 6. Sensitive Group & Commuter Advisory */}
        <div className="orivia-glass-card" style={{ padding: "14px 16px" }}>
          <div style={{ fontSize: "11.5px", fontWeight: 700, color: "#fca5a5", marginBottom: "8px" }}>
            6. HEALTH & COMMUTER ADVISORY
          </div>
          <div style={{ fontSize: "12px", color: "#f8fafc", fontWeight: 600, marginBottom: "4px" }}>
            ? {data.maskTip}
          </div>
          <div style={{ fontSize: "12px", color: "#cbd5e1", marginBottom: "6px" }}>
            ? {data.indoorTip}
          </div>
          <div style={{ fontSize: "11px", color: "#94a3b8" }}>
            Active: <strong>{data.activeObj.locality}</strong> (AQI {data.curAqi} ? {data.activeObj.category})
          </div>
        </div>
      </div>

    </div>
  );
}