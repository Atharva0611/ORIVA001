import React, { useEffect, useState } from "react";

export default function IitmComparisonCard() {
  const [data, setData] = useState(null);

  useEffect(() => {
    let active = true;
    async function load() {
      try {
        const res = await fetch("/api/aqi/compare-iitm");
        if (!res.ok || !active) return;
        const json = await res.json();
        if (active) setData(json);
      } catch (_e) {}
    }
    load();
    const timer = setInterval(load, 120000);
    return () => {
      active = false;
      clearInterval(timer);
    };
  }, []);

  if (!data || !Array.isArray(data.comparisons) || data.comparisons.length === 0) {
    return null;
  }

  const s = data.summary || {};

  return (
    <div
      className="orivia-glass-card"
      style={{
        width: "100%",
        boxSizing: "border-box",
        padding: "16px 18px",
        marginTop: "14px",
        color: "#f1f5f9",
      }}
    >
      <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", flexWrap: "wrap", gap: "8px", marginBottom: "10px" }}>
        <div>
          <div style={{ fontSize: "13px", fontWeight: 700, color: "#7dd3fc" }}>
            LIVE MODEL VS. IITM / MPCB STATION VALIDATION
          </div>
          <div style={{ fontSize: "11px", color: "#94a3b8" }}>
            Direct comparison against active Pune EWS monitors ({data.active_paired_count} active ? {data.offline_zero_stations_count} offline/0 filtered)
          </div>
        </div>
        <div style={{ display: "flex", gap: "12px", fontSize: "12px" }}>
          <span>IITM Mean: <strong style={{ color: "#fbbf24" }}>{s.mean_iitm_aqi}</strong></span>
          <span>ORIVIA Mean: <strong style={{ color: "#38bdf8" }}>{s.mean_orivia_aqi}</strong></span>
          <span>Bias: <strong style={{ color: "#6ee7b7" }}>{s.mean_bias_aqi > 0 ? `+${s.mean_bias_aqi}` : s.mean_bias_aqi}</strong></span>
          <span>MAE: <strong style={{ color: "#e2e8f0" }}>{s.paired_mae_aqi}</strong></span>
        </div>
      </div>

      <div style={{ overflowX: "auto" }}>
        <table style={{ width: "100%", borderCollapse: "collapse", fontSize: "12px" }}>
          <thead>
            <tr style={{ borderBottom: "1px solid rgba(255,255,255,0.12)", color: "#94a3b8", textAlign: "left" }}>
              <th style={{ padding: "6px 8px" }}>IITM / MPCB Station</th>
              <th style={{ padding: "6px 8px" }}>ORIVIA Locality</th>
              <th style={{ padding: "6px 8px" }}>IITM AQI</th>
              <th style={{ padding: "6px 8px" }}>ORIVIA AQI</th>
              <th style={{ padding: "6px 8px" }}>Diff</th>
            </tr>
          </thead>
          <tbody>
            {data.comparisons.map((row) => (
              <tr key={row.iitm_station} style={{ borderBottom: "1px solid rgba(255,255,255,0.06)" }}>
                <td style={{ padding: "6px 8px", color: "#e2e8f0" }}>{row.iitm_station}</td>
                <td style={{ padding: "6px 8px", fontWeight: 600, color: "#ffffff" }}>{row.orivia_locality}</td>
                <td style={{ padding: "6px 8px", color: "#fbbf24", fontWeight: 700 }}>{row.iitm_aqi}</td>
                <td style={{ padding: "6px 8px", color: "#38bdf8", fontWeight: 700 }}>{row.orivia_aqi}</td>
                <td style={{ padding: "6px 8px", color: Math.abs(row.diff_aqi) <= 15 ? "#6ee7b7" : "#fca5a5", fontWeight: 700 }}>
                  {row.diff_aqi > 0 ? `+${row.diff_aqi}` : row.diff_aqi}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}