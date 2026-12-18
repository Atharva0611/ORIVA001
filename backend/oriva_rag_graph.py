import json
import os
import re
import sqlite3
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, TypedDict

DB_PATH = Path(__file__).resolve().parent.parent / "data" / "oriva_8092.sqlite3"

def _num_val(v, default="--"):
    if isinstance(v, dict):
        v = v.get("value", default)
    if v is None:
        return default
    try:
        return round(float(v), 1)
    except Exception:
        return v

def _load_local_dotenv() -> None:
    env_p = Path(__file__).resolve().parent.parent / ".env"
    if not env_p.exists():
        return
    for raw in env_p.read_text(encoding="utf-8", errors="replace").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        k, val = line.split("=", 1)
        k = k.strip()
        val = val.strip().strip('"').strip("'")
        if k and k not in os.environ:
            os.environ[k] = val

_load_local_dotenv()


DEFAULT_DOCS = [
    (
        "cpcb_about",
        "Central Pollution Control Board (CPCB)",
        "CPCB (Central Pollution Control Board) is India's statutory apex organization under the Ministry of Environment, Forest and Climate Change (MoEFCC), constituted under the Water Act (1974) and Air Act (1981). CPCB defines India's National Ambient Air Quality Standards (NAAQS) and the 6-category National Air Quality Index (Good 0-50, Satisfactory 51-100, Moderate 101-200, Poor 201-300, Very Poor 301-400, Severe 401-500).",
    ),
    (
        "cpcb_bands",
        "CPCB National AQI Scale",
        "CPCB AQI categories: Good (0-50, minimal impact), Satisfactory (51-100, minor breathing discomfort to sensitive people), Moderate (101-200, breathing discomfort to people with lung/heart disease, children, older adults), Poor (201-300, breathing discomfort to most people on prolonged exposure), Very Poor (301-400, respiratory illness on prolonged exposure), Severe (401-500, affects healthy people and seriously impacts those with existing disease).",
    ),
    (
        "naaqs_limits",
        "Indian CPCB NAAQS 24h & 8h Standards",
        "Indian NAAQS limits for industrial, residential, rural & other areas: PM2.5 = 60 ug/m3 (24h) / 40 ug/m3 (annual), PM10 = 100 ug/m3 (24h) / 60 ug/m3 (annual), NO2 = 80 ug/m3 (24h) / 40 ug/m3 (annual), SO2 = 80 ug/m3 (24h) / 50 ug/m3 (annual), O3 = 100 ug/m3 (8h) / 180 ug/m3 (1h), CO = 2.0 mg/m3 (8h) / 4.0 mg/m3 (1h).",
    ),
    (
        "pune_meteorology",
        "Pune & PCMC Boundary-Layer Dispersion",
        "In Pune and Pimpri-Chinchwad (PCMC), low wind speeds (< 6 km/h) and nocturnal cooling create shallow mixing layers that trap PM2.5 and PM10 along arterial corridors (Katraj, Shivajinagar, Hadapsar, Pimpri-Chinchwad). Afternoon solar heating and 10+ km/h winds deepen the boundary layer and improve pollutant dispersion.",
    ),
    (
        "health_guidance",
        "Health & Protective Mask Guidance",
        "When AQI > 100, sensitive groups (asthma, COPD, cardiac conditions, children, elderly) should avoid prolonged outdoor exertion during peak morning/evening hours and wear a certified N95/FFP2 respirator near heavy traffic. When AQI > 200, shift workouts indoors and run HEPA filtration.",
    ),
    (
        "ml_shap_methodology",
        "ORIVA 001 XGBoost Residual & SHAP Architecture",
        "ORIVA 001 combines multi-source station/open telemetry and Pune spatial IDW calibration with a per-zone XGBOOST_RESIDUAL model trained on SQLite historical snapshots. SHAP TreeExplainer decomposes each next-hour PM2.5 residual prediction into feature attributions (lagged PM2.5, wind speed, temperature, humidity, and diurnal rush-hour cycles).",
    ),
]


def init_rag_tables() -> None:
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    with sqlite3.connect(str(DB_PATH)) as conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS oriva_rag_docs (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                doc_key TEXT UNIQUE NOT NULL,
                title TEXT NOT NULL,
                content TEXT NOT NULL,
                updated_at TEXT NOT NULL
            )
            """
        )
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS oriva_chat_history (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                location TEXT NOT NULL,
                intent TEXT NOT NULL DEFAULT 'live_aqi_status',
                user_message TEXT NOT NULL,
                assistant_reply TEXT NOT NULL,
                retrieved_keys TEXT NOT NULL,
                telemetry_json TEXT NOT NULL,
                created_at TEXT NOT NULL
            )
            """
        )
        cols = {r[1] for r in conn.execute("PRAGMA table_info(oriva_chat_history)").fetchall()}
        if "intent" not in cols:
            conn.execute("ALTER TABLE oriva_chat_history ADD COLUMN intent TEXT NOT NULL DEFAULT 'live_aqi_status'")
        now_iso = datetime.now().isoformat(timespec="seconds")
        for key, title, content in DEFAULT_DOCS:
            conn.execute(
                """
                INSERT INTO oriva_rag_docs (doc_key, title, content, updated_at)
                VALUES (?, ?, ?, ?)
                ON CONFLICT(doc_key) DO UPDATE SET
                    title = excluded.title,
                    content = excluded.content,
                    updated_at = excluded.updated_at
                """,
                (key, title, content, now_iso),
            )
        conn.commit()


def index_live_telemetry(location: str, snap: Dict[str, Any]) -> None:
    init_rag_tables()
    loc_name = (location or "Katraj Dairy").strip()
    aqi = snap.get("cpcb_aqi", "--")
    cat = snap.get("cpcb_category") or snap.get("category") or ""
    dom = snap.get("dominant_pollutant") or snap.get("dominant") or "PM2.5"
    temp_c = snap.get("temperature_c", snap.get("temp_c", "--"))
    wind_kph = snap.get("wind_kph", "--")
    hum = snap.get("humidity", "--")
    pols = snap.get("pollutants") or {}
    pm25 = _num_val(pols.get("PM2.5", pols.get("pm25", "--")))
    pm10 = _num_val(pols.get("PM10", pols.get("pm10", "--")))
    no2 = _num_val(pols.get("NO2", pols.get("no2", "--")))
    o3 = _num_val(pols.get("O3", pols.get("o3", "--")))
    content = (
        f"Live Telemetry for {loc_name}: CPCB AQI {aqi} ({cat}), prominent pollutant {dom}, "
        f"PM2.5 {pm25} ug/m3, PM10 {pm10} ug/m3, NO2 {no2} ug/m3, O3 {o3} ug/m3, "
        f"temperature {temp_c} C, wind {wind_kph} km/h, humidity {hum}%."
    )
    doc_key = f"live:{loc_name.lower()}"
    now_iso = datetime.now().isoformat(timespec="seconds")
    with sqlite3.connect(str(DB_PATH)) as conn:
        conn.execute(
            """
            INSERT INTO oriva_rag_docs (doc_key, title, content, updated_at)
            VALUES (?, ?, ?, ?)
            ON CONFLICT(doc_key) DO UPDATE SET
                title = excluded.title,
                content = excluded.content,
                updated_at = excluded.updated_at
            """,
            (doc_key, f"Live Telemetry - {loc_name}", content, now_iso),
        )
        conn.commit()


INTENT_PATTERNS = [
    ("shap_ml_explainability", re.compile(r"\b(shap|xgboost|model|residual|feature|driver|attribution|explain|ml|accuracy|rmse|mae)\b", re.I)),
    ("naaqs_compliance", re.compile(r"\b(naaqs|standard|limit|compliance|policy|mitigation|exceed|violation|cpcb rule|dust|industrial|action plan)\b", re.I)),
    ("health_safety", re.compile(r"\b(health|mask|n95|ffp2|asthma|copd|safe|safety|outdoor|jog|run|exercise|children|elderly|breathing|risk)\b", re.I)),
    ("forecast_24h", re.compile(r"\b(forecast|24h|24-hour|next hour|tomorrow|tonight|peak|cleanest|worst hour|best time|trend|trajectory|predict)\b", re.I)),
    ("weather_meteorology", re.compile(r"\b(temp|temperature|wind|humidity|rain|weather|uv|dispersion|inversion|boundary layer|heat|cold|breeze)\b", re.I)),
    ("locality_comparison", re.compile(r"\b(compare|versus|vs|better than|worse than|cleanest city|most polluted|between)\b", re.I)),
    ("live_aqi_status", re.compile(r"\b(aqi|pm2\.?5|pm10|no2|o3|so2|co|pollutant|air quality|current|live|status|reading|level|now)\b", re.I)),
]


def classify_intent(question: str) -> str:
    q = (question or "").strip()
    if not q:
        return "live_aqi_status"
    for intent_name, rx in INTENT_PATTERNS:
        if rx.search(q):
            return intent_name
    return "general_air"


def _retrieve_docs(question: str, location: str, intent: str) -> List[Dict[str, str]]:
    init_rag_tables()
    q_low = (question or "").lower()
    loc_key = f"live:{(location or '').strip().lower()}"
    with sqlite3.connect(str(DB_PATH)) as conn:
        rows = conn.execute("SELECT doc_key, title, content FROM oriva_rag_docs").fetchall()

    intent_boost = {
        "live_aqi_status": {"cpcb_bands": 8, "naaqs_limits": 4},
        "weather_meteorology": {"pune_meteorology": 9, "cpcb_bands": 3},
        "forecast_24h": {"pune_meteorology": 7, "ml_shap_methodology": 6},
        "shap_ml_explainability": {"ml_shap_methodology": 11, "pune_meteorology": 4},
        "naaqs_compliance": {"naaqs_limits": 11, "cpcb_bands": 6},
        "health_safety": {"health_guidance": 11, "cpcb_bands": 7},
        "locality_comparison": {"cpcb_bands": 7, "pune_meteorology": 5},
        "general_air": {"pune_meteorology": 6, "cpcb_bands": 6},
    }.get(intent, {})

    scored: List[tuple[int, Dict[str, str]]] = []
    for doc_key, title, content in rows:
        score = 0
        if doc_key == loc_key:
            score += 15
        elif doc_key.startswith("live:"):
            if any(part in q_low for part in doc_key.replace("live:", "").split() if len(part) > 3):
                score += 10
            else:
                continue
        if doc_key == "cpcb_about" and any(w in q_low for w in ("cpcb", "central pollution", "board", "what is", "define")):
            score += 16
        score += intent_boost.get(doc_key, 0)
        for tok in q_low.split():
            if len(tok) > 3 and tok in content.lower():
                score += 1
        scored.append((score, {"key": doc_key, "title": title, "content": content}))
    scored.sort(key=lambda x: x[0], reverse=True)
    return [item for _, item in scored[:4]]


def _analyze_24h(hourly: List[Dict[str, Any]]) -> Dict[str, Any]:
    if not hourly:
        return {"min_aqi": "--", "max_aqi": "--", "cleanest_hour": "15:00", "peak_hour": "20:00", "min_temp": "--", "max_temp": "--"}
    aqis = [(h.get("hour", "--"), int(h.get("cpcb_aqi", 0))) for h in hourly if h.get("cpcb_aqi") is not None]
    temps = [float(h.get("temp_c", h.get("temperature_c"))) for h in hourly if h.get("temp_c") is not None or h.get("temperature_c") is not None]
    if not aqis:
        return {"min_aqi": "--", "max_aqi": "--", "cleanest_hour": "15:00", "peak_hour": "20:00", "min_temp": "--", "max_temp": "--"}
    peak_h, peak_v = max(aqis, key=lambda x: x[1])
    clean_h, clean_v = min(aqis, key=lambda x: x[1])
    return {
        "min_aqi": clean_v,
        "max_aqi": peak_v,
        "cleanest_hour": clean_h,
        "peak_hour": peak_h,
        "min_temp": round(min(temps), 1) if temps else "--",
        "max_temp": round(max(temps), 1) if temps else "--",
    }


def _try_langchain_groq(intent: str, prompt_text: str) -> tuple[str | None, str]:
    api_key = (os.getenv("GROQ_API_KEY") or "").strip()
    if not api_key:
        return None, "grounded_rag_fallback"
    candidates = []
    env_m = (os.getenv("GROQ_MODEL") or "").strip()
    if env_m:
        candidates.append(env_m)
    for m in ("llama-3.3-70b-versatile", "llama-3.1-8b-instant", "qwen/qwen3.8-27b"):
        if m not in candidates:
            candidates.append(m)
    try:
        from langchain_core.output_parsers import StrOutputParser  # type: ignore
        from langchain_core.prompts import ChatPromptTemplate  # type: ignore
        from langchain_groq import ChatGroq  # type: ignore

        prompt = ChatPromptTemplate.from_messages([
            (
                "system",
                "You are ORIVA 001's flagship voice-ready AI analyst for Pune, PCMC, and Indian air quality. "
                "Answer the user's exact question directly first (including definitions like CPCB, NAAQS, AQI, or SHAP), "
                "and connect it briefly to the active location's live telemetry and RAG context in 2-4 clear sentences.",
            ),
            ("human", "Intent: {intent}\n{context}"),
        ])
        for model_name in candidates:
            try:
                llm = ChatGroq(model=model_name, api_key=api_key, temperature=0.15, max_tokens=240)
                chain = prompt | llm | StrOutputParser()
                out = (chain.invoke({"intent": intent, "context": prompt_text}) or "").strip()
                if out:
                    return out, f"langchain_groq:{model_name}"
            except Exception:
                continue
    except Exception:
        pass
    return None, "grounded_rag_fallback"


class GraphState(TypedDict):
    question: str
    location: str
    intent: str
    snap: Dict[str, Any]
    ml: Dict[str, Any]
    docs: List[Dict[str, str]]
    answer: str
    engine_used: str


def _node_intent_router(state: GraphState) -> GraphState:
    return {**state, "intent": classify_intent(state["question"])}


def _node_rag_retrieve(state: GraphState) -> GraphState:
    docs = _retrieve_docs(state["question"], state["location"], state["intent"])
    return {**state, "docs": docs}


def _node_synthesize(state: GraphState, allow_llm: bool = True) -> GraphState:
    snap = state.get("snap") or {}
    ml = state.get("ml") or {}
    loc = state.get("location") or "Katraj Dairy"
    intent = state.get("intent") or "live_aqi_status"

    aqi = snap.get("cpcb_aqi", "--")
    cat = snap.get("cpcb_category") or snap.get("category") or "Satisfactory"
    dom = snap.get("dominant_pollutant") or snap.get("dominant") or "PM2.5"
    temp_c = snap.get("temperature_c", snap.get("temp_c", "--"))
    wind_kph = snap.get("wind_kph", "--")
    hum = snap.get("humidity", "--")
    pols = snap.get("pollutants") or {}
    pm25 = _num_val(pols.get("PM2.5", pols.get("pm25", "--")))
    pm10 = _num_val(pols.get("PM10", pols.get("pm10", "--")))
    no2 = _num_val(pols.get("NO2", pols.get("no2", "--")))
    o3 = _num_val(pols.get("O3", pols.get("o3", "--")))

    stats24 = _analyze_24h(snap.get("hourly_24h") or [])
    sh = ml.get("shap_explainability") or {}
    ml_st = ml.get("ml_status") or {}
    pred_pm = sh.get("predicted_pm25_ugm3", "--")
    pred_res = sh.get("predicted_residual_ugm3", "--")
    top_drivers = sh.get("top_drivers") or []
    driver_str = ", ".join(f"{d.get('feature')} ({d.get('shap_ugm3'):+.2f})" for d in top_drivers[:3] if isinstance(d, dict) and d.get("shap_ugm3") is not None) or "lagged PM2.5, wind speed, and diurnal cycle"
    rag_notes = " | ".join(d["content"] for d in (state.get("docs") or []))

    if allow_llm:
        context_blob = (
            f"Question: {state['question']}\n"
            f"Location: {loc} | CPCB AQI: {aqi} ({cat}) | Dominant: {dom}\n"
            f"Pollutants: PM2.5={pm25} ug/m3, PM10={pm10} ug/m3, NO2={no2} ug/m3, O3={o3} ug/m3\n"
            f"Weather: Temp={temp_c} C, Wind={wind_kph} km/h, Humidity={hum}%\n"
            f"24h Forecast: Range {stats24['min_aqi']} to {stats24['max_aqi']} AQI; cleanest at {stats24['cleanest_hour']}, peak at {stats24['peak_hour']}; Temp {stats24['min_temp']}C to {stats24['max_temp']}C\n"
            f"ML/SHAP: Next-hour PM2.5={pred_pm} ug/m3, residual={pred_res} ug/m3, drivers={driver_str}\n"
            f"RAG Context: {rag_notes}"
        )
        llm_reply, engine_used = _try_langchain_groq(intent, context_blob)
        if llm_reply:
            return {**state, "answer": llm_reply, "engine_used": engine_used}

    # Intent-tailored deterministic grounded synthesizer
    if intent == "weather_meteorology":
        reply = (
            f"In {loc}, current temperature is {temp_c}°C with wind speed at {wind_kph} km/h and relative humidity at {hum}%. "
            f"Over the next 24 hours, temperature spans {stats24['min_temp']}°C to {stats24['max_temp']}°C; "
            f"stronger afternoon winds around {stats24['cleanest_hour']} aid dispersion while cooler, calmer air near {stats24['peak_hour']} traps particulates."
        )
    elif intent == "forecast_24h":
        reply = (
            f"For {loc}, the 24-hour CPCB AQI forecast ranges from {stats24['min_aqi']} (cleanest window around {stats24['cleanest_hour']}) "
            f"to {stats24['max_aqi']} (peak window around {stats24['peak_hour']}). "
            f"Next-hour predicted PM2.5 is {pred_pm} ug/m3 against a live reading of {pm25} ug/m3."
        )
    elif intent == "shap_ml_explainability":
        reply = (
            f"ORIVA's {ml_st.get('model_type', 'XGBOOST_RESIDUAL')} model predicts next-hour PM2.5 at {pred_pm} ug/m3 "
            f"(residual {pred_res} ug/m3) for {loc}. "
            f"Top SHAP TreeExplainer attributions driving this forecast are {driver_str}."
        )
    elif intent == "naaqs_compliance":
        try:
            pm25_status = "exceeds" if float(pm25) > 60.0 else "is within"
        except Exception:
            pm25_status = "is tracked against"
        reply = (
            f"In {loc}, PM2.5 is {pm25} ug/m3, which {pm25_status} India's 24-hour CPCB NAAQS limit of 60 ug/m3 "
            f"(PM10 is {pm10} ug/m3 vs. 100 ug/m3 limit; NO2 is {no2} ug/m3 vs. 80 ug/m3 limit). "
            f"Recommended policy actions target peak-hour traffic flow, road-dust suppression, and open-burning enforcement."
        )
    elif intent == "health_safety":
        try:
            aqi_n = int(float(aqi))
        except Exception:
            aqi_n = 95
        advice = (
            "Air quality is safe for normal outdoor activity, though sensitive individuals should watch peak traffic hours."
            if aqi_n <= 100 else
            "Sensitive groups (asthma, cardiac conditions, children, older adults) should limit prolonged outdoor exertion and wear an N95 mask near traffic."
        )
        reply = (
            f"{loc} is currently at {aqi} CPCB AQI ({cat}) with {dom} prominent and temperature at {temp_c}°C. "
            f"{advice} Best outdoor window is around {stats24['cleanest_hour']} (AQI ~{stats24['min_aqi']})."
        )
    elif intent == "locality_comparison":
        reply = (
            f"{loc} currently stands at {aqi} CPCB AQI ({cat}) with PM2.5 at {pm25} ug/m3, temperature {temp_c}°C, and wind {wind_kph} km/h. "
            f"Across Pune/PCMC, high-traffic basins like Katraj and Hadapsar typically run higher than breezy hilltop/campus zones—open Live Pollution Map to compare all hotspots side-by-side."
        )
    else:
        q_low = (state.get("question") or "").lower()
        if "cpcb" in q_low:
            reply = (
                f"CPCB (Central Pollution Control Board) is India's statutory apex body under MoEFCC that sets National Ambient Air Quality Standards (NAAQS) "
                f"and the 6-band National AQI scale (Good 0-50 to Severe 401-500). Using CPCB's sub-index formula, {loc} currently records {aqi} CPCB AQI ({cat}) with {dom} prominent."
            )
        elif any(w in q_low for w in ("what is", "define", "explain", "how does")):
            top_doc = (state.get("docs") or [{}])[0].get("content", "")
            reply = f"{top_doc} For {loc} right now, CPCB AQI is {aqi} ({cat}), PM2.5 is {pm25} ug/m3, and temperature is {temp_c}°C."
        else:
            reply = (
                f"{loc} currently records {aqi} CPCB AQI ({cat}) driven by {dom}, with PM2.5 at {pm25} ug/m3, "
                f"PM10 at {pm10} ug/m3, temperature at {temp_c}°C, and wind at {wind_kph} km/h. "
                f"24-hour AQI ranges from {stats24['min_aqi']} ({stats24['cleanest_hour']}) to {stats24['max_aqi']} ({stats24['peak_hour']})."
            )
    return {**state, "answer": reply, "engine_used": "grounded_rag_router"}


def _build_compiled_graph():
    try:
        from langgraph.graph import END, StateGraph  # type: ignore

        g = StateGraph(GraphState)
        g.add_node("intent_router", _node_intent_router)
        g.add_node("rag_retrieve", _node_rag_retrieve)
        g.add_node("synthesize", _node_synthesize)
        g.set_entry_point("intent_router")
        g.add_edge("intent_router", "rag_retrieve")
        g.add_edge("rag_retrieve", "synthesize")
        g.add_edge("synthesize", END)
        return g.compile()
    except Exception:
        return None


_COMPILED_GRAPH = _build_compiled_graph()


def run_oriva_rag_graph(
    question: str,
    location: str,
    snap: Dict[str, Any],
    ml: Dict[str, Any] | None = None,
    persist: bool = True,
    allow_llm: bool = True,
) -> Dict[str, Any]:
    loc = (location or "Katraj Dairy").strip()
    q = (question or "").strip() or "Give live AQI, temperature, and 24h forecast summary."
    if persist:
        index_live_telemetry(loc, snap)

    init_state: GraphState = {
        "question": q,
        "location": loc,
        "intent": "live_aqi_status",
        "snap": snap or {},
        "ml": ml or {},
        "docs": [],
        "answer": "",
        "engine_used": "langgraph+sqlite_rag",
    }

    if _COMPILED_GRAPH is not None and allow_llm:
        final_state = _COMPILED_GRAPH.invoke(init_state)
        graph_prefix = f"langgraph({final_state.get('engine_used', 'rag')})"
    else:
        s1 = _node_intent_router(init_state)
        s2 = _node_rag_retrieve(s1)
        final_state = _node_synthesize(s2, allow_llm=allow_llm)
        graph_prefix = f"langgraph_router({final_state.get('engine_used', 'rag')})"

    retrieved_keys = [d["key"] for d in (final_state.get("docs") or [])]
    compact_snap = {
        "cpcb_aqi": (snap or {}).get("cpcb_aqi"),
        "temperature_c": (snap or {}).get("temperature_c"),
        "pm25": ((snap or {}).get("pollutants") or {}).get("PM2.5"),
        "wind_kph": (snap or {}).get("wind_kph"),
    }

    if persist:
        now_iso = datetime.now().isoformat(timespec="seconds")
        with sqlite3.connect(str(DB_PATH)) as conn:
            conn.execute(
                """
                INSERT INTO oriva_chat_history
                    (location, intent, user_message, assistant_reply, retrieved_keys, telemetry_json, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    loc,
                    final_state.get("intent", "live_aqi_status"),
                    q,
                    final_state["answer"],
                    json.dumps(retrieved_keys),
                    json.dumps(compact_snap),
                    now_iso,
                ),
            )
            conn.commit()

    return {
        "ok": True,
        "engine": graph_prefix,
        "intent": final_state.get("intent", "live_aqi_status"),
        "location": loc,
        "reply": final_state["answer"],
        "retrieved_sources": retrieved_keys,
        "telemetry": compact_snap,
    }


def get_chat_history(location: str | None = None, limit: int = 12) -> List[Dict[str, Any]]:
    init_rag_tables()
    with sqlite3.connect(str(DB_PATH)) as conn:
        if location and location.strip():
            rows = conn.execute(
                """
                SELECT id, location, intent, user_message, assistant_reply, retrieved_keys, telemetry_json, created_at
                FROM oriva_chat_history
                WHERE lower(location) = lower(?)
                ORDER BY id DESC LIMIT ?
                """,
                (location.strip(), int(limit)),
            ).fetchall()
        else:
            rows = conn.execute(
                """
                SELECT id, location, intent, user_message, assistant_reply, retrieved_keys, telemetry_json, created_at
                FROM oriva_chat_history
                ORDER BY id DESC LIMIT ?
                """,
                (int(limit),),
            ).fetchall()
    return [
        {
            "id": r[0],
            "location": r[1],
            "intent": r[2],
            "user_message": r[3],
            "assistant_reply": r[4],
            "retrieved_sources": json.loads(r[5] or "[]"),
            "telemetry": json.loads(r[6] or "{}"),
            "created_at": r[7],
        }
        for r in reversed(rows)
    ]
