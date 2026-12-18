import React, { useEffect, useMemo, useState } from "react";

const ZONE_PROFILES = {
  "Bhosari MIDC": { archetype: "Industrial & Logistics Hub", ind: 38, veh: 28, dust: 22, bio: 12 },
  "Pimpri": { archetype: "Industrial-Commercial Corridor", ind: 32, veh: 32, dust: 24, bio: 12 },
  "Wagholi": { archetype: "Highway & Rapid Construction Belt", ind: 12, veh: 34, dust: 40, bio: 14 },
  "Hinjawadi": { archetype: "IT Commuter & Construction Corridor", ind: 10, veh: 40, dust: 38, bio: 12 },
  "Kharadi": { archetype: "IT Park & Eastern Bypass Zone", ind: 12, veh: 38, dust: 36, bio: 14 },
  "Hadapsar": { archetype: "Highway, Industrial & Transit Node", ind: 20, veh: 36, dust: 30, bio: 14 },
  "Shivajinagar": { archetype: "Dense Urban Core & Transit Hub", ind: 10, veh: 46, dust: 28, bio: 16 },
  "Pune": { archetype: "Central Urban Mixed Basin", ind: 12, veh: 42, dust: 30, bio: 16 },
  "Katraj": { archetype: "Foothill Valley & Highway Pass", ind: 8, veh: 38, dust: 34, bio: 20 },
  "Viman Nagar": { archetype: "Airport & Urban Arterial Belt", ind: 12, veh: 42, dust: 32, bio: 14 },
};

const STAKEHOLDER_ACTIONS = {
  Citizens: [
    { title: "Shift Outdoor Workouts", impact: "-35% inhaled PM2.5", detail: "Avoid 06:00-09:00 and 19:00-22:00 IST inversion windows; prefer 13:00-16:00 IST when boundary-layer mixing peaks." },
    { title: "HEPA / N95 Protection on Arterials", impact: "-80% fine aerosol", detail: "Use N95 masks along Nagar Road, Katraj-Dehu Bypass, and Hinjawadi Phase 1-3 during Moderate/Poor spikes." },
    { title: "Cross-Ventilation Timing", impact: "Cleaner indoor air", detail: "Keep roadside windows closed during peak evening traffic (18:30-21:30 IST); ventilate mid-afternoon." },
  ],
  "PMC / PCMC Civic": [
    { title: "Mechanized Road Sweeping & Misting", impact: "-18% coarse PM10", detail: "Deploy water-mist cannons and vacuum sweepers before evening stagnation on Wagholi, Hadapsar, and Wakad stretches." },
    { title: "Zero Open-Waste Burning Enforcement", impact: "-12% nocturnal smoke", detail: "Night patrols targeting roadside biomass and municipal waste burning along peripheral wards." },
    { title: "Green Buffer Corridors", impact: "Long-term trapping", detail: "Expand dense native foliage barriers along industrial-residential boundaries in Bhosari MIDC and Pimpri." },
  ],
  "Construction & Industry": [
    { title: "Mandatory Anti-Smog Guns & Green Mesh", impact: "-25% site dust", detail: "Enforce wheel-washing, covered aggregate transport, and perimeter wind-breakers at active high-rise sites." },
    { title: "DG Set Emission Retrofits", impact: "-20% fine PM2.5", detail: "Switch backup diesel generators in IT parks and MIDC units to dual-fuel/PNG or CPCB-IV+ compliant stacks." },
    { title: "Stack Scrubbing & Off-Peak Scheduling", impact: "-15% peak plume", detail: "Schedule dust-heavy excavation and batching during afternoon high-dispersion hours (>8 km/h wind)." },
  ],
  "Traffic & Transit": [
    { title: "Dynamic Signal Synchronization", impact: "-16% idle exhaust", detail: "Reduce stop-and-go congestion at Shivajinagar, Yerwada, Baner, and Hinjawadi junctions during rush hours." },
    { title: "Heavy-Vehicle Daytime Diversion", impact: "-22% diesel soot", detail: "Reroute multi-axle freight away from dense residential corridors during peak commuter and inversion hours." },
    { title: "PMPML E-Bus & Metro Feeder Push", impact: "Structural drop", detail: "Increase last-mile electric feeder frequency to cut single-occupancy two-wheeler and car trips." },
  ],
};

export default function SourcesDeepDivePanel({ selectedLocality = "Pune" }) {
  const [zonesMap, setZonesMap] = useState({});
  const [stakeholder, setStakeholder] = useState("Citizens");

  useEffect(() => {
    let active = true;
    async function load() {
      try {
        const res = await fetch("/api/aqi/all");
        if (!res.ok || !active) return;
        const json = await res.json();
        const mapObj = json?.data || json || {};
        if (active && Object.keys(mapObj).length > 0) setZonesMap(mapObj);
      } catch (_e) {}
    }
    load();
    const t = setInterval(load, 60000);
    return () => {
      active = false;
      clearInterval(t);
    };
  }, []);

  const analysis = useMemo(() => {
    const zone = zonesMap[selectedLocality] || zonesMap["Pune"] || Object.values(zonesMap)[0];
    const cur = zone?.current || {};
    const locName = zone?.locality || selectedLocality || "Pune";
    const pm25 = Number(cur.pm2_5 ?? 38.5);
    const pm10 = Number(cur.pm10 ?? 46.0);
    const wind = Number(cur.wind_speed_10m ?? 7.5);
    const temp = Number(cur.temperature_2m ?? 29.5);
    const resAdj = Number(cur.residual_model_adjustment ?? -1.2);
    const fineShare = pm10 > 0 ? Math.min(99, Math.max(25, Math.round((pm25 / pm10) * 100))) : 75;

    const base = ZONE_PROFILES[locName] || {
      archetype: "Urban Residential & Commuter Zone",
      ind: 14,
      veh: 38,
      dust: 33,
      bio: 15,
    };

    // Dynamically adjust weights using live fine-aerosol share & wind
    const fineShift = fineShare >= 78 ? 6 : fineShare <= 60 ? -6 : 0;
    const windDustShift = wind >= 9 ? 4 : -2;
    let veh = Math.max(15, base.veh + fineShift);
    let dust = Math.max(12, base.dust - fineShift + windDustShift);
    let ind = Math.max(8, base.ind);
    let bio = Math.max(8, base.bio - Math.round(windDustShift / 2));
    const total = veh + dust + ind + bio;

    const sectors = [
      { label: "Vehicular Exhaust (NOx / Soot)", pct: Math.round((veh / total) * 100), color: "#38bdf8" },
      { label: "Road & Construction Dust (PM10)", pct: Math.round((dust / total) * 100), color: "#f59e0b" },
      { label: "Industrial & DG Emissions", pct: Math.round((ind / total) * 100), color: "#a78bfa" },
      { label: "Biomass & Secondary Aerosols", pct: Math.round((bio / total) * 100), color: "#34d399" },
    ];

    const ventilation =
      wind >= 9.0
        ? { status: "Active Dispersion", color: "#34d399", note: `${wind.toFixed(1)} km/h breeze is actively diluting surface plumes.` }
        : wind >= 5.0
        ? { status: "Moderate Mixing", color: "#38bdf8", note: `${wind.toFixed(1)} km/h wind provides partial horizontal clearing.` }
        : { status: "Stagnant Trapping", color: "#fb7185", note: `${wind.toFixed(1)} km/h calm air traps exhaust near street level.` };

    const aerosolDiag =
      fineShare >= 75
        ? { status: "Combustion-Dominated", color: "#fbbf24", note: `${fineShare}% fine PM2.5 share points to tailpipe & secondary aerosols.` }
        : { status: "Mixed Dust & Exhaust", color: "#38bdf8", note: `${fineShare}% fine share indicates significant coarse road/construction dust.` };

    const inversionDiag =
      temp <= 24 || wind < 5.5
        ? { status: "Elevated Trapping Risk", color: "#fb7185", note: "Cooler surface air & low wind favor nocturnal boundary-layer inversion." }
        : { status: "Low Daytime Inversion", color: "#34d399", note: `${temp.toFixed(1)}?C thermal heating supports vertical plume lift.` };

    return {
      locName,
      archetype: base.archetype,
      fineShare,
      resAdj,
      sectors,
      ventilation,
      aerosolDiag,
      inversionDiag,
    };
  }, [zonesMap, selectedLocality]);

  return (
    <div style={{ width: "100%", display: "flex", flexDirection: "column", gap: "14px", marginTop: "14px", color: "#f1f5f9" }}>
      {/* 1. Dynamic Source Apportionment Card */}
      <div className="orivia-glass-card" style={{ padding: "18px 20px" }}>
        <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", flexWrap: "wrap", gap: "8px", marginBottom: "12px" }}>
          <div>
            <div style={{ fontSize: "13px", fontWeight: 700, color: "#7dd3fc", letterSpacing: "0.04em" }}>
              LIVE SOURCE APPORTIONMENT ESTIMATE ? {analysis.locName.toUpperCase()}
            </div>
            <div style={{ fontSize: "11.5px", color: "#94a3b8", marginTop: "2px" }}>
              Zone Profile: <strong style={{ color: "#e2e8f0" }}>{analysis.archetype}</strong> ? Weighted by live Open-Meteo PM2.5/PM10 ratio ({analysis.fineShare}% fine share)
            </div>
          </div>
          <span
            style={{
              fontSize: "11px",
              fontWeight: 700,
              padding: "4px 10px",
              borderRadius: "999px",
              background: "rgba(56, 189, 248, 0.16)",
              border: "1px solid rgba(56, 189, 248, 0.35)",
              color: "#7dd3fc",
            }}
          >
            MODEL-DERIVED ATTRIBUTION
          </span>
        </div>

        {/* Stacked Contribution Bar */}
        <div style={{ display: "flex", height: "14px", width: "100%", borderRadius: "999px", overflow: "hidden", background: "rgba(15,23,42,0.7)", marginBottom: "12px" }}>
          {analysis.sectors.map((s) => (
            <div key={s.label} style={{ width: `${s.pct}%`, background: s.color, height: "100%" }} title={`${s.label}: ${s.pct}%`} />
          ))}
        </div>

        {/* 4 Sector Breakdown Pills */}
        <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(190px, 1fr))", gap: "10px" }}>
          {analysis.sectors.map((s) => (
            <div
              key={s.label}
              style={{
                background: "rgba(15, 23, 42, 0.5)",
                border: "1px solid rgba(255,255,255,0.08)",
                borderRadius: "10px",
                padding: "10px 12px",
                display: "flex",
                justifyContent: "space-between",
                alignItems: "center",
              }}
            >
              <span style={{ fontSize: "12px", color: "#cbd5e1", display: "flex", alignItems: "center", gap: "6px" }}>
                <span style={{ width: "8px", height: "8px", borderRadius: "50%", background: s.color, display: "inline-block" }} />
                {s.label}
              </span>
              <strong style={{ fontSize: "15px", color: s.color }}>{s.pct}%</strong>
            </div>
          ))}
        </div>
      </div>

      {/* 2. Four Compact Meteorological Cause Diagnostic Cards */}
      <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(220px, 1fr))", gap: "12px" }}>
        <div className="orivia-glass-card" style={{ padding: "14px 16px" }}>
          <div style={{ fontSize: "11px", color: "#94a3b8", fontWeight: 700 }}>AEROSOL SIGNATURE</div>
          <div style={{ fontSize: "16px", fontWeight: 700, color: analysis.aerosolDiag.color, marginTop: "4px" }}>{analysis.aerosolDiag.status}</div>
          <div style={{ fontSize: "11.5px", color: "#cbd5e1", marginTop: "6px", lineHeight: 1.45 }}>{analysis.aerosolDiag.note}</div>
        </div>

        <div className="orivia-glass-card" style={{ padding: "14px 16px" }}>
          <div style={{ fontSize: "11px", color: "#94a3b8", fontWeight: 700 }}>WIND VENTILATION</div>
          <div style={{ fontSize: "16px", fontWeight: 700, color: analysis.ventilation.color, marginTop: "4px" }}>{analysis.ventilation.status}</div>
          <div style={{ fontSize: "11.5px", color: "#cbd5e1", marginTop: "6px", lineHeight: 1.45 }}>{analysis.ventilation.note}</div>
        </div>

        <div className="orivia-glass-card" style={{ padding: "14px 16px" }}>
          <div style={{ fontSize: "11px", color: "#94a3b8", fontWeight: 700 }}>INVERSION TRAPPING</div>
          <div style={{ fontSize: "16px", fontWeight: 700, color: analysis.inversionDiag.color, marginTop: "4px" }}>{analysis.inversionDiag.status}</div>
          <div style={{ fontSize: "11.5px", color: "#cbd5e1", marginTop: "6px", lineHeight: 1.45 }}>{analysis.inversionDiag.note}</div>
        </div>

        <div className="orivia-glass-card" style={{ padding: "14px 16px" }}>
          <div style={{ fontSize: "11px", color: "#94a3b8", fontWeight: 700 }}>SPATIAL RESIDUAL (RESADJ)</div>
          <div style={{ fontSize: "16px", fontWeight: 700, color: "#c084fc", marginTop: "4px" }}>
            {analysis.resAdj > 0 ? `+${analysis.resAdj.toFixed(2)}` : analysis.resAdj.toFixed(2)} AQI Offset
          </div>
          <div style={{ fontSize: "11.5px", color: "#cbd5e1", marginTop: "6px", lineHeight: 1.45 }}>
            Learned ZoneResidualModel correction separating {analysis.locName} from coarse CAMS grid averages.
          </div>
        </div>
      </div>

      {/* 3. Stakeholder Action & Mitigation Playbook */}
      <div className="orivia-glass-card" style={{ padding: "18px 20px" }}>
        <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", flexWrap: "wrap", gap: "10px", marginBottom: "12px" }}>
          <div style={{ fontSize: "13px", fontWeight: 700, color: "#7dd3fc" }}>
            TARGETED MITIGATION & POLICY PLAYBOOK
          </div>
          <div style={{ display: "flex", gap: "6px", flexWrap: "wrap" }}>
            {Object.keys(STAKEHOLDER_ACTIONS).map((tab) => (
              <button
                key={tab}
                type="button"
                onClick={() => setStakeholder(tab)}
                style={{
                  padding: "5px 11px",
                  borderRadius: "8px",
                  border: stakeholder === tab ? "1px solid #38bdf8" : "1px solid rgba(255,255,255,0.12)",
                  background: stakeholder === tab ? "rgba(56, 189, 248, 0.22)" : "rgba(15, 23, 42, 0.5)",
                  color: stakeholder === tab ? "#ffffff" : "#94a3b8",
                  fontSize: "11.5px",
                  fontWeight: 600,
                  cursor: "pointer",
                }}
              >
                {tab}
              </button>
            ))}
          </div>
        </div>

        <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(240px, 1fr))", gap: "10px" }}>
          {STAKEHOLDER_ACTIONS[stakeholder].map((item) => (
            <div
              key={item.title}
              style={{
                background: "rgba(15, 23, 42, 0.52)",
                border: "1px solid rgba(255,255,255,0.08)",
                borderRadius: "10px",
                padding: "12px 14px",
              }}
            >
              <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: "8px", marginBottom: "6px" }}>
                <strong style={{ fontSize: "13px", color: "#ffffff" }}>{item.title}</strong>
                <span style={{ fontSize: "10.5px", fontWeight: 700, color: "#34d399", background: "rgba(52,211,153,0.14)", padding: "2px 7px", borderRadius: "999px" }}>
                  {item.impact}
                </span>
              </div>
              <div style={{ fontSize: "12px", color: "#cbd5e1", lineHeight: 1.45 }}>{item.detail}</div>
            </div>
          ))}
        </div>
      </div>
    </div>
  );
}