from __future__ import annotations

import math
from typing import Dict, List, Optional

import numpy as np
from sklearn.linear_model import Ridge

MIDC_COORD = (18.6299, 73.8470)
CORE_COORD = (18.5204, 73.8567)


def _haversine_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    r = 6371.0
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp = math.radians(lat2 - lat1)
    dl = math.radians(lon2 - lon1)
    a = math.sin(dp / 2.0) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2.0) ** 2
    return 2.0 * r * math.asin(min(1.0, math.sqrt(a)))


def build_feature_vector(
    lat: float,
    lon: float,
    hour_ist: int,
    temp_c: Optional[float],
    wind_kmh: Optional[float],
    humidity_pct: Optional[float],
    base_aqi: float,
) -> List[float]:
    dist_midc = _haversine_km(lat, lon, MIDC_COORD[0], MIDC_COORD[1])
    dist_core = _haversine_km(lat, lon, CORE_COORD[0], CORE_COORD[1])
    t_val = float(temp_c) if temp_c is not None else 24.0
    w_val = max(0.0, float(wind_kmh) if wind_kmh is not None else 6.0)
    h_val = float(humidity_pct) if humidity_pct is not None else 55.0
    h_sin = math.sin(2.0 * math.pi * (hour_ist % 24) / 24.0)
    h_cos = math.cos(2.0 * math.pi * (hour_ist % 24) / 24.0)
    return [
        float(base_aqi),
        dist_midc,
        dist_core,
        t_val,
        w_val,
        h_val,
        h_sin,
        h_cos,
    ]


class ZoneResidualModel:
    def __init__(self) -> None:
        self.model = Ridge(alpha=1.5)
        self.is_fitted = False

    def fit_from_series(self, locality_rows: List[Dict[str, object]]) -> bool:
        x_list: List[List[float]] = []
        y_res: List[float] = []
        for r in locality_rows:
            if r.get("feat") is not None and r.get("target_res") is not None:
                x_list.append(list(r["feat"]))  # type: ignore[arg-type]
                y_res.append(float(r["target_res"]))  # type: ignore[arg-type]
        if len(x_list) < 12:
            self.is_fitted = False
            return False
        x_arr = np.asarray(x_list, dtype=float)
        y_arr = np.asarray(y_res, dtype=float)
        self.model.fit(x_arr, y_arr)
        self.is_fitted = True
        return True

    def predict_adjustment(
        self,
        lat: float,
        lon: float,
        hour_ist: int,
        temp_c: Optional[float],
        wind_kmh: Optional[float],
        humidity_pct: Optional[float],
        base_aqi: float,
    ) -> float:
        feats = build_feature_vector(lat, lon, hour_ist, temp_c, wind_kmh, humidity_pct, base_aqi)
        if self.is_fitted:
            pred = float(self.model.predict(np.asarray([feats], dtype=float))[0])
            return round(max(-8.0, min(8.0, pred)), 2)

        _, dist_midc, dist_core, t_val, w_val, h_val, h_sin, h_cos = feats
        calm_factor = max(0.0, (8.0 - w_val) / 8.0) * 1.8
        cool_factor = max(0.0, (26.0 - t_val) / 12.0) * 1.6
        midc_proximity = max(0.0, (18.0 - dist_midc) / 18.0) * 1.5
        core_proximity = max(0.0, (14.0 - dist_core) / 14.0) * 1.2
        diurnal_term = (-1.1 * h_sin) + (1.2 * h_cos)
        humid_term = ((h_val - 50.0) / 40.0) * 0.9

        adj = calm_factor + cool_factor + midc_proximity + core_proximity + diurnal_term + humid_term - 1.5
        return round(max(-7.5, min(7.5, adj)), 2)