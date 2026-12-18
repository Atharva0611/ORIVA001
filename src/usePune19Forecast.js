import { useEffect, useState, useCallback } from "react";

const API_BASE = "http://127.0.0.1:8086";

export function usePune19Forecast(initialLocality = "Kothrud") {
  const [allLocalities, setAllLocalities] = useState({});
  const [selectedLocality, setSelectedLocality] = useState(initialLocality);
  const [hourlyForecast, setHourlyForecast] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  const refreshAll = useCallback(async () => {
    setLoading(true);
    setError("");
    try {
      const res = await fetch(`${API_BASE}/api/aqi/all`, { cache: "no-store" });
      if (!res.ok) throw new Error(`Backend /api/aqi/all failed (HTTP ${res.status})`);
      const data = await res.json();
      const clean = data && typeof data === "object" ? data : {};
      setAllLocalities(clean);
      const keys = Object.keys(clean);
      if (keys.length && !clean[selectedLocality]) {
        setSelectedLocality(keys.includes("Pune") ? "Pune" : keys[0]);
      }
    } catch (err) {
      setError(err.message || "Unable to reach http://127.0.0.1:8086");
    } finally {
      setLoading(false);
    }
  }, [selectedLocality]);

  const refreshHourly = useCallback(async (locName) => {
    if (!locName) return;
    try {
      const res = await fetch(
        `${API_BASE}/api/aqi/hourly?locality=${encodeURIComponent(locName)}`,
        { cache: "no-store" }
      );
      if (!res.ok) return;
      const payload = await res.json();
      setHourlyForecast(payload);
    } catch {
      // Handled by refreshAll error state
    }
  }, []);

  useEffect(() => {
    refreshAll();
  }, []);

  useEffect(() => {
    refreshHourly(selectedLocality);
  }, [selectedLocality, refreshHourly]);

  return {
    apiBase: API_BASE,
    allLocalities,
    localityNames: Object.keys(allLocalities),
    selectedLocality,
    setSelectedLocality,
    hourlyForecast,
    loading,
    error,
    refreshAll,
  };
}