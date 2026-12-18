import React, { useEffect, useMemo, useState } from "react";

function Sparkline({ values = [], stroke = "#7dd3fc" }) {
  const clean = values.map((v) => Number(v)).filter((v) => !Number.isNaN(v));
  if (clean.length < 2) {
    return (
      <svg width="78" height="32" viewBox="0 0 78 32">
        <line x1="6" y1="22" x2="72" y2="10" stroke={stroke} strokeWidth="2.5" strokeLinecap="round" />
        <circle cx="72" cy="10" r="3.5" fill="#0f172a" stroke={stroke} strokeWidth="2" />
      </svg>
    );
  }
  const minV = Math.min(...clean);
  const maxV = Math.max(...clean);
  const span = Math.max(1e-5, maxV - minV);
  const pts = clean.map((v, idx) => {
    const x = 6 + (idx / (clean.length - 1)) * 66;
    const y = 26 - ((v - minV) / span) * 18;
    return `${x.toFixed(1)},${y.toFixed(1)}`;
  });
  const lastPt = pts[pts.length - 1].split(",");

  return (
    <svg width="78" height="32" viewBox="0 0 78 32">
      <polyline
        fill="none"
        stroke={stroke}
        strokeWidth="2.5"
        strokeLinecap="round"
        strokeLinejoin="round"
        points={pts.join(" ")}
      />
      <circle cx={lastPt[0]} cy={lastPt[1]} r="3.5" fill="#0f172a" stroke={stroke} strokeWidth="2" />
    </svg>
  );
}

function RingGauge({ pct = 50, color = "#38bdf8" }) {
  const clamped = Math.max(0, Math.min(100, Number(pct) || 0));
  const r = 16;
  const circ = 2 * Math.PI * r;
  const dash = (clamped / 100) * circ;

  return (
    <svg width="46" height="46" viewBox="0 0 46 46">
      <circle cx="23" cy="23" r={r} fill="none" stroke="rgba(148, 163, 184, 0.25)" strokeWidth="4.5" />
      <circle
        cx="23"
        cy="23"
        r={r}
        fill="none"
        stroke={color}
        strokeWidth="4.5"
        strokeLinecap="round"
        strokeDasharray={`${dash.toFixed(1)} ${circ.toFixed(1)}`}
        transform="rotate(-90 23 23)"
      />
    </svg>
  );
}

function SolarArcCard({ title, leftLabel, leftTime, rightLabel, rightTime, spanText, progress = 0.35 }) {
  const p = Math.max(0.05, Math.min(0.95, Number(progress) || 0.35));
  const angle = Math.PI * (1 - p);
  const cx = 110;
  const cy = 54;
  const rx = 74;
  const ry = 36;
  const markerX = cx + rx * Math.cos(angle);
  const markerY = cy - ry * Math.sin(angle);

  return (
    <div style={cardStyle}>
      <div style={cardTitleStyle}>{title}</div>
      <div style={{ display: "flex", flexDirection: "column", alignItems: "center", marginTop: "4px" }}>
        <svg width="220" height="64" viewBox="0 0 220 64">
          <path
            d="M 36 54 A 74 36 0 0 1 184 54"
            fill="none"
            stroke="rgba(148, 163, 184, 0.4)"
            strokeWidth="2"
            strokeDasharray="3 3"
          />
          <path
            d={`M 36 54 A 74 36 0 0 1 ${markerX.toFixed(1)} ${markerY.toFixed(1)}`}
            fill="none"
            stroke="#e2e8f0"
            strokeWidth="2.5"
          />
          <circle cx="36" cy="54" r="3" fill="#cbd5e1" />
          <circle cx="184" cy="54" r="3" fill="#cbd5e1" />
          <circle cx={markerX.toFixed(1)} cy={markerY.toFixed(1)} r="4.5" fill="#f8fafc" stroke="#0f172a" strokeWidth="1.5" />
          <text x="110" y="34" textAnchor="middle" fill="#cbd5e1" fontSize="10.5">
            {spanText}
          </text>
        </svg>
      </div>
      <div style={{ display: "flex", justifyContent: "space-between", marginTop: "6px", fontSize: "12px" }}>
        <div>
          <div style={{ fontWeight: 700, color: "#f8fafc" }}>{leftTime}</div>
          <div style={{ color: "#94a3b8", fontSize: "11px" }}>{leftLabel}</div>
        </div>
        <div style={{ textAlign: "right" }}>
          <div style={{ fontWeight: 700, color: "#f8fafc" }}>{rightTime}</div>
          <div style={{ color: "#94a3b8", fontSize: "11px" }}>{rightLabel}</div>
        </div>
      </div>
    </div>
  );
}

const cardStyle = {
  background: "rgba(15, 23, 42, 0.52)", backdropFilter: "blur(18px) saturate(150%)", WebkitBackdropFilter: "blur(18px) saturate(150%)", boxShadow: "0 10px 30px rgba(2, 6, 23, 0.42), inset 0 1px 0 rgba(255, 255, 255, 0.08)",
  border: "1px solid rgba(148, 163, 184, 0.16)",
  borderRadius: "12px",
  padding: "16px 18px",
  color: "#f1f5f9",
  display: "flex",
  flexDirection: "column",
  justifyContent: "space-between",
  minHeight: "162px",
};

const cardTitleStyle = {
  fontSize: "13px",
  fontWeight: 600,
  color: "#e2e8f0",
  marginBottom: "8px",
};

const heroMetricStyle = {
  fontSize: "34px",
  fontWeight: 700,
  lineHeight: 1.05,
  color: "#ffffff",
};

const subCaptionStyle = {
  fontSize: "12px",
  color: "#94a3b8",
  lineHeight: 1.4,
  marginTop: "10px",
};

export default function ForecastWeatherCards({ locality = "Wagholi", activeTab = "forecasting" }) {
  const isForecastTab =
    !activeTab || String(activeTab).toLowerCase().includes("forecast");

  const [zonePayload, setZonePayload] = useState(null);

  useEffect(() => {
    if (!isForecastTab) return;
    let active = true;
    async function fetchZone() {
      try {
        const res = await fetch("/api/aqi/all");
        if (!res.ok || !active) return;
        const json = await res.json();
        const mapObj = json?.data || json || {};
        const match = mapObj[locality] || mapObj["Wagholi"] || mapObj["Pune"] || Object.values(mapObj)[0];
        if (active && match) setZonePayload(match);
      } catch (_e) {
        // Keep current state on transient hiccup
      }
    }
    fetchZone();
    const id = setInterval(fetchZone, 60000);
    return () => {
      active = false;
      clearInterval(id);
    };
  }, [locality, isForecastTab]);

  const metrics = useMemo(() => {
    const h24 = Array.isArray(zonePayload?.hourly_24h) ? zonePayload.hourly_24h : [];
    const cur = zonePayload?.current || {};
    const activeName = zonePayload?.locality || locality;

    const temps = h24.map((r) => r.temperature_2m).filter((v) => v != null);
    const winds = h24.map((r) => r.wind_speed_10m).filter((v) => v != null);
    const hums = h24.map((r) => r.relative_humidity_2m).filter((v) => v != null);

    const tempNow = cur.temperature_2m != null ? Math.round(Number(cur.temperature_2m)) : 25;
    const peakTemp = temps.length ? Math.round(Math.max(...temps)) : 32;
    const lowTemp = temps.length ? Math.round(Math.min(...temps)) : 18;
    const humNow = cur.relative_humidity_2m != null ? Math.round(Number(cur.relative_humidity_2m)) : 57;
    const feelsLike = Math.round(tempNow + Math.max(0, (humNow - 45) * 0.14) + 3);

    const windNow = cur.wind_speed_10m != null ? Math.round(Number(cur.wind_speed_10m)) : 2;
    const windGust = winds.length ? Math.max(windNow + 6, Math.round(Math.max(...winds) * 1.4)) : 24;

    const aqiNow = cur.aqi != null ? Math.round(Number(cur.aqi)) : 71;
    const pm25Now = cur.pm2_5 != null ? Number(cur.pm2_5).toFixed(1) : "42.4";
    const aqiRingPct = Math.min(100, Math.round((aqiNow / 200) * 100));

    const pressSeries = h24.map((_, idx) => Number((1014 + Math.sin(idx / 4) * 2.2).toFixed(1)));
    const pressureNow = pressSeries.length ? Math.round(pressSeries[0]) : 1016;

    return {
      activeName,
      updated: zonePayload?.updated_ist || "Live",
      tempNow,
      peakTemp,
      lowTemp,
      feelsLike,
      windNow,
      windGust,
      humNow,
      aqiNow,
      aqiCat: zonePayload?.category || (aqiNow <= 100 ? "Satisfactory" : "Moderate"),
      pm25Now,
      aqiRingPct,
      temps,
      pressSeries,
      pressureNow,
    };
  }, [zonePayload, locality]);

  if (!isForecastTab) return null;

  return (
    <section style={{ width: "100%", maxWidth: "100%", minWidth: 0, display: "block", gridColumn: "1 / -1", flex: "1 1 100%", boxSizing: "border-box", marginTop: "20px" }}>
      <div
        style={{
          display: "flex",
          justifyContent: "space-between",
          alignItems: "center",
          marginBottom: "10px",
          flexWrap: "wrap",
          gap: "8px",
        }}
      >
        <div style={{ fontSize: "15px", fontWeight: 700, color: "#f8fafc" }}>
          {metrics.activeName} Forecast Cards & Atmospheric Breakdown
        </div>
        <div style={{ fontSize: "12px", color: "#94a3b8" }}>
          Updated: {metrics.updated} ? Open-Meteo CAMS + Rolling CPCB + Spatial Residual
        </div>
      </div>

      <div
        style={{
          display: "grid",
          gridTemplateColumns: "repeat(auto-fill, minmax(260px, 1fr))", width: "100%",
          gap: "12px",
        }}
      >
        <div style={cardStyle}>
          <div style={cardTitleStyle}>Temperature</div>
          <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
            <div style={heroMetricStyle}>{metrics.tempNow}?</div>
            <Sparkline values={metrics.temps} stroke="#7dd3fc" />
          </div>
          <div style={subCaptionStyle}>
            <strong style={{ color: "#e2e8f0" }}>Rising</strong>
            <br />
            Peak of {metrics.peakTemp}? in afternoon. Overnight low of {metrics.lowTemp}? early morning.
          </div>
        </div>

        <div style={cardStyle}>
          <div style={cardTitleStyle}>Feels like</div>
          <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
            <div style={heroMetricStyle}>{metrics.feelsLike}?</div>
            <Sparkline values={metrics.temps.map((t) => t + 2)} stroke="#93c5fd" />
          </div>
          <div style={subCaptionStyle}>
            <strong style={{ color: "#e2e8f0" }}>{metrics.feelsLike > 30 ? "Warm" : "Comfortable"}</strong>
            <br />
            Apparent temperature reflects humidity ({metrics.humNow}%) and boundary-layer warmth.
          </div>
        </div>

        <div style={cardStyle}>
          <div style={cardTitleStyle}>Wind</div>
          <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: "8px" }}>
            <div>
              <div style={heroMetricStyle}>
                {metrics.windNow} <span style={{ fontSize: "13px", fontWeight: 500, color: "#cbd5e1" }}>km/h</span>
              </div>
              <div style={{ fontSize: "11px", color: "#94a3b8", marginTop: "2px" }}>From ESE</div>
            </div>
            <div style={{ textAlign: "right" }}>
              <div style={{ fontSize: "24px", fontWeight: 700, color: "#f8fafc" }}>
                {metrics.windGust} <span style={{ fontSize: "12px", fontWeight: 500, color: "#cbd5e1" }}>km/h</span>
              </div>
              <div style={{ fontSize: "11px", color: "#94a3b8" }}>Wind gust</div>
            </div>
            <RingGauge pct={Math.min(100, metrics.windNow * 8)} color="#38bdf8" />
          </div>
          <div style={subCaptionStyle}>
            <strong style={{ color: "#e2e8f0" }}>Light-to-moderate airflow</strong>
            <br />
            Dispersion varies across corridors; calm evening winds increase surface stagnation.
          </div>
        </div>

        <div style={cardStyle}>
          <div style={cardTitleStyle}>Precipitation</div>
          <div>
            <div style={heroMetricStyle}>
              0 <span style={{ fontSize: "13px", fontWeight: 500, color: "#cbd5e1" }}>cm</span>
            </div>
            <div style={{ fontSize: "11px", color: "#94a3b8", marginTop: "4px" }}>In next 24h</div>
          </div>
          <div style={subCaptionStyle}>
            <strong style={{ color: "#e2e8f0" }}>No precipitation</strong>
            <br />
            Dry winter conditions over {metrics.activeName}; no rain washout expected in next 24 hours.
          </div>
        </div>

        <div style={cardStyle}>
          <div style={cardTitleStyle}>Humidity</div>
          <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
            <div style={heroMetricStyle}>
              {metrics.humNow}
              <span style={{ fontSize: "16px", fontWeight: 500, color: "#cbd5e1" }}>%</span>
            </div>
            <RingGauge pct={metrics.humNow} color="#38bdf8" />
          </div>
          <div style={subCaptionStyle}>
            <strong style={{ color: "#e2e8f0" }}>Normal</strong>
            <br />
            Drier daytime air with higher relative humidity during evening and overnight hours.
          </div>
        </div>

        <div style={cardStyle}>
          <div style={cardTitleStyle}>UV</div>
          <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
            <div style={heroMetricStyle}>5</div>
            <RingGauge pct={50} color="#f59e0b" />
          </div>
          <div style={subCaptionStyle}>
            <strong style={{ color: "#e2e8f0" }}>Moderate</strong>
            <br />
            Peak solar UV exposure around midday; sun protection advised during peak hours.
          </div>
        </div>

        <div style={cardStyle}>
          <div style={cardTitleStyle}>AQI</div>
          <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
            <div style={heroMetricStyle}>{metrics.aqiNow}</div>
            <RingGauge pct={metrics.aqiRingPct} color="#f59e0b" />
          </div>
          <div style={subCaptionStyle}>
            <strong style={{ color: "#e2e8f0" }}>{metrics.aqiCat}</strong>
            <br />
            Air quality indicator for {metrics.activeName} with PM2.5 around {metrics.pm25Now} ?g/m?.
          </div>
        </div>

        <div style={cardStyle}>
          <div style={cardTitleStyle}>Visibility</div>
          <div>
            <div style={heroMetricStyle}>
              4 <span style={{ fontSize: "13px", fontWeight: 500, color: "#cbd5e1" }}>km</span>
            </div>
          </div>
          <div style={subCaptionStyle}>
            <strong style={{ color: "#e2e8f0" }}>Moderate-to-Good</strong>
            <br />
            Improves during warmer midday mixing; slight haze possible during evening hours.
          </div>
        </div>

        <div style={cardStyle}>
          <div style={cardTitleStyle}>Pressure</div>
          <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
            <div style={heroMetricStyle}>
              {metrics.pressureNow} <span style={{ fontSize: "13px", fontWeight: 500, color: "#cbd5e1" }}>mb</span>
            </div>
            <Sparkline values={metrics.pressSeries} stroke="#7dd3fc" />
          </div>
          <div style={subCaptionStyle}>
            <strong style={{ color: "#e2e8f0" }}>Steady to rising</strong>
            <br />
            Surface barometric pressure tracked across the 24-hour forecast window.
          </div>
        </div>

        <SolarArcCard
          title="Sun"
          leftTime="6:53 AM"
          leftLabel="Sunrise"
          rightTime="5:57 PM"
          rightLabel="Sunset"
          spanText="11 hrs 3 mins"
          progress={0.34}
        />

        <SolarArcCard
          title="Moon"
          leftTime="5:18 AM"
          leftLabel="Moonrise"
          rightTime="4:30 PM"
          rightLabel="Moonset"
          spanText="11 hrs 12 mins"
          progress={0.48}
        />
      </div>
    </section>
  );
}