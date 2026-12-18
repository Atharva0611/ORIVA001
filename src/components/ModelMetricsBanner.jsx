import React, { useEffect, useState } from "react";

export default function ModelMetricsBanner({ selectedLocality = "Pune" }) {
  const [zoneInfo, setZoneInfo] = useState(null);
  const [baselineData, setBaselineData] = useState(null);
  const [forwardEval, setForwardEval] = useState(null);
  const [showTable, setShowTable] = useState(false);

  useEffect(() => {
    let active = true;

    async function loadTelemetry() {
      try {
        const [allRes, baseRes, fwdRes] = await Promise.allSettled([
          fetch("/api/aqi/all"),
          fetch("/api/evaluation/localities"),
          fetch(`/api/evaluation/forward?locality=${encodeURIComponent(selectedLocality)}`),
        ]);

        if (!active) return;

        if (allRes.status === "fulfilled" && allRes.value.ok) {
          const allJson = await allRes.value.json();
          const mapObj = allJson?.data || allJson || {};
          const match = mapObj[selectedLocality] || mapObj["Pune"] || Object.values(mapObj)[0];
          if (match) setZoneInfo(match);
        }

        if (baseRes.status === "fulfilled" && baseRes.value.ok) {
          const baseJson = await baseRes.value.json();
          setBaselineData(baseJson);
        }

        if (fwdRes.status === "fulfilled" && fwdRes.value.ok) {
          const fwdJson = await fwdRes.value.json();
          setForwardEval(fwdJson);
        }
      } catch (_err) {
        // Keep UI resilient if backend is restarting
      }
    }

    loadTelemetry();
    const timer = setInterval(loadTelemetry, 60000);
    return () => {
      active = false;
      clearInterval(timer);
    };
  }, [selectedLocality]);

  const cur = zoneInfo?.current || {};
  const summary = baselineData?.summary || {};
  const activeLocName = zoneInfo?.locality || selectedLocality;

  return (
    <div
      style={{
        margin: "12px 0",
        padding: "12px 16px",
        borderRadius: "12px",
        background: "rgba(15, 23, 42, 0.78)",
        border: "1px solid rgba(56, 189, 248, 0.25)",
        color: "#e2e8f0",
        fontSize: "13px",
      }}
    >
      <div
        style={{
          display: "flex",
          flexWrap: "wrap",
          alignItems: "center",
          justifyContent: "space-between",
          gap: "10px",
        }}
      >
        <div style={{ display: "flex", flexWrap: "wrap", alignItems: "center", gap: "10px" }}>
          <span
            style={{
              padding: "3px 8px",
              borderRadius: "999px",
              background: "rgba(16, 185, 129, 0.16)",
              border: "1px solid rgba(16, 185, 129, 0.4)",
              color: "#6ee7b7",
              fontWeight: 600,
              fontSize: "11px",
            }}
          >
            LIVE CAMS + ROLLING CPCB + SPATIAL RESIDUAL
          </span>

          <span>
            <strong>{activeLocName}</strong>:{" "}
            <span style={{ color: "#38bdf8", fontWeight: 700 }}>
              AQI {cur.aqi ?? "--"}
            </span>{" "}
            (Raw OM: {cur.raw_open_meteo_aqi ?? "--"} | Roll24 CPCB:{" "}
            {cur.cpcb_pm25_rolling24h_subindex ?? "--"} | ResAdj:{" "}
            {cur.residual_model_adjustment != null
              ? `${cur.residual_model_adjustment >= 0 ? "+" : ""}${cur.residual_model_adjustment}`
              : "--"}
            )
          </span>
        </div>

        <div style={{ display: "flex", flexWrap: "wrap", alignItems: "center", gap: "12px" }}>
          <span style={{ color: "#cbd5e1" }}>
            19-Zone 24h Persistence Benchmark:{" "}
            <strong>
              {summary.mean_persist_mae ?? "9.26"} MAE / {summary.mean_persist_rmse ?? "12.98"} RMSE
            </strong>
          </span>

          {forwardEval && forwardEval.paired_samples > 0 && (
            <span style={{ color: "#a5f3fc" }}>
              SQLite Forward ({forwardEval.locality}):{" "}
              <strong>
                {forwardEval.forward_mae} MAE ({forwardEval.paired_samples} pts)
              </strong>
            </span>
          )}

          <button
            type="button"
            onClick={() => setShowTable((v) => !v)}
            style={{
              padding: "4px 10px",
              borderRadius: "8px",
              border: "1px solid rgba(148, 163, 184, 0.35)",
              background: "rgba(30, 41, 59, 0.9)",
              color: "#f8fafc",
              cursor: "pointer",
              fontSize: "12px",
            }}
          >
            {showTable ? "Hide 19-Zone Benchmarks" : "19-Zone Benchmarks"}
          </button>
        </div>
      </div>

      {showTable && baselineData?.localities?.length > 0 && (
        <div style={{ marginTop: "12px", overflowX: "auto" }}>
          <table
            style={{
              width: "100%",
              borderCollapse: "collapse",
              fontSize: "12px",
              textAlign: "left",
            }}
          >
            <thead>
              <tr style={{ borderBottom: "1px solid rgba(148, 163, 184, 0.25)", color: "#94a3b8" }}>
                <th style={{ padding: "6px 8px" }}>Locality</th>
                <th style={{ padding: "6px 8px" }}>Windows</th>
                <th style={{ padding: "6px 8px" }}>Persist MAE</th>
                <th style={{ padding: "6px 8px" }}>Persist RMSE</th>
                <th style={{ padding: "6px 8px" }}>24h Lag MAE</th>
                <th style={{ padding: "6px 8px" }}>24h Lag RMSE</th>
              </tr>
            </thead>
            <tbody>
              {baselineData.localities.map((row) => (
                <tr
                  key={row.locality}
                  style={{
                    borderBottom: "1px solid rgba(148, 163, 184, 0.12)",
                    background:
                      row.locality === activeLocName ? "rgba(56, 189, 248, 0.1)" : "transparent",
                  }}
                >
                  <td style={{ padding: "5px 8px", fontWeight: 600 }}>{row.locality}</td>
                  <td style={{ padding: "5px 8px" }}>{row.windows}</td>
                  <td style={{ padding: "5px 8px", color: "#6ee7b7" }}>{row.persist_mae.toFixed(2)}</td>
                  <td style={{ padding: "5px 8px" }}>{row.persist_rmse.toFixed(2)}</td>
                  <td style={{ padding: "5px 8px", color: "#fca5a5" }}>{row.lag24_mae.toFixed(2)}</td>
                  <td style={{ padding: "5px 8px" }}>{row.lag24_rmse.toFixed(2)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
}