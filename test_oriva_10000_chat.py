import random
import sqlite3
import time
from collections import Counter
from backend.oriva_rag_graph import DB_PATH, run_oriva_rag_graph

LOCALITIES = [
    "Katraj Dairy", "Shivaji Nagar", "Lohgaon", "Wagholi", "Hadapsar",
    "Kothrud", "Hinjewadi", "Wakad", "Baner", "Pimpri", "Chinchwad",
    "Nigdi", "Bhosari", "Aundh", "Viman Nagar", "Kharadi", "Swargate",
    "Karve Road", "Balewadi", "Mumbai", "Delhi", "Bengaluru", "Nagpur", "Nashik"
]

TEMPLATES = [
    ("live_aqi_status", [
        "What is the current live AQI in {loc}?",
        "Give me the PM2.5 and PM10 pollutant reading right now for {loc}.",
        "What is the air quality status and dominant pollutant in {loc}?",
        "Show live CPCB AQI level for {loc} now.",
    ]),
    ("weather_meteorology", [
        "What is the temperature and wind speed in {loc}?",
        "How are humidity and dispersion conditions affecting {loc}?",
        "Tell me the weather and boundary layer wind breeze in {loc}.",
        "Is low wind or temperature inversion trapping pollution in {loc}?",
    ]),
    ("forecast_24h", [
        "What is the 24-hour AQI forecast for {loc}?",
        "When is the cleanest hour and peak hour in {loc} over the next 24h?",
        "Predict the pollution trajectory tonight and tomorrow in {loc}.",
        "What is the worst hour for air quality in {loc}?",
    ]),
    ("shap_ml_explainability", [
        "Explain the XGBoost residual model prediction for {loc}.",
        "Which SHAP feature drivers are pushing PM2.5 up or down in {loc}?",
        "Show ML model attribution and residual delta for {loc}.",
        "How does SHAP explain the next-hour forecast in {loc}?",
    ]),
    ("naaqs_compliance", [
        "Does {loc} exceed Indian CPCB NAAQS limits for PM2.5 and PM10?",
        "Check NAAQS compliance standards and policy actions needed in {loc}.",
        "What mitigation policy rules apply to dust and traffic in {loc}?",
        "Are NO2 and PM2.5 within CPCB NAAQS standards in {loc}?",
    ]),
    ("health_safety", [
        "Is outdoor exercise or jogging safe right now in {loc}?",
        "Should children or elderly wear an N95 mask in {loc} today?",
        "Give health risk and breathing safety advice for {loc}.",
        "Is it safe for asthma patients to go outside in {loc}?",
    ]),
    ("locality_comparison", [
        "Compare {loc} air quality versus other Pune and PCMC localities.",
        "Is {loc} cleaner or more polluted compared to nearby stations?",
        "How does {loc} rank between clean and polluted zones?",
    ]),
    ("general_air", [
        "Give me a complete briefing on {loc}.",
        "Summarize everything you know about {loc} right now.",
        "Brief overview of {loc} conditions.",
    ]),
]

random.seed(42)
questions = []
for i in range(10_000):
    expected_intent, tpl_list = TEMPLATES[i % len(TEMPLATES)]
    loc = LOCALITIES[i % len(LOCALITIES)]
    tpl = tpl_list[(i // len(TEMPLATES)) % len(tpl_list)]
    q_text = tpl.format(loc=loc)
    snap = {
        "location": {"name": loc},
        "cpcb_aqi": 68 + (i % 165),
        "cpcb_category": "Satisfactory" if (68 + (i % 165)) <= 100 else "Moderate",
        "dominant_pollutant": "PM2.5" if i % 3 != 0 else "PM10",
        "temperature_c": round(21.5 + (i % 14) * 0.7, 1),
        "wind_kph": round(3.2 + (i % 11) * 0.9, 1),
        "humidity": 42 + (i % 38),
        "pollutants": {
            "PM2.5": round(28.0 + (i % 85) * 0.8, 1),
            "PM10": round(55.0 + (i % 110) * 0.9, 1),
            "NO2": round(18.0 + (i % 45) * 0.6, 1),
            "O3": round(22.0 + (i % 40) * 0.5, 1),
        },
        "hourly_24h": [
            {"hour": f"{h:02d}:00", "cpcb_aqi": 60 + ((i + h * 7) % 150), "pm25": 30.0 + h, "temp_c": 20.0 + (h % 10), "wind_kph": 4.0 + (h % 8)}
            for h in range(24)
        ],
    }
    ml = {
        "ml_status": {"model_type": "XGBOOST_RESIDUAL"},
        "shap_explainability": {
            "predicted_pm25_ugm3": round(snap["pollutants"]["PM2.5"] + 2.4, 1),
            "predicted_residual_ugm3": 2.4,
            "top_drivers": [
                {"feature": "pm25_lag1", "shap_ugm3": 3.1},
                {"feature": "wind_kph", "shap_ugm3": -1.4},
                {"feature": "rush_hour", "shap_ugm3": 0.9},
            ],
        },
    }
    questions.append((expected_intent, loc, q_text, snap, ml))

t0 = time.perf_counter()
intent_counts = Counter()
matched = 0
non_empty_grounded = 0

for idx, (exp_intent, loc, q_text, snap, ml) in enumerate(questions):
    # Persist first 25 real sample turns into SQLite so history is immediately inspectable
    do_persist = idx < 25
    res = run_oriva_rag_graph(q_text, loc, snap, ml=ml, persist=do_persist, allow_llm=False)
    got_intent = res["intent"]
    intent_counts[got_intent] += 1
    if got_intent == exp_intent:
        matched += 1
    if res["ok"] and loc in res["reply"] and len(res["reply"]) > 40:
        non_empty_grounded += 1

elapsed = time.perf_counter() - t0
with sqlite3.connect(str(DB_PATH)) as conn:
    saved_rows = conn.execute("SELECT COUNT(*) FROM oriva_chat_history").fetchone()[0]

print(f"=== ORIVA 001 CHATBOT 10,000-QUESTION BENCHMARK ===")
print(f"Total Questions Tested : {len(questions):,}")
print(f"Intent Router Accuracy : {matched:,} / {len(questions):,} ({matched / len(questions) * 100:.2f}%)")
print(f"Grounded Reply Rate    : {non_empty_grounded:,} / {len(questions):,} ({non_empty_grounded / len(questions) * 100:.2f}%)")
print(f"Total Execution Time   : {elapsed:.2f} s ({len(questions) / elapsed:,.0f} queries/sec)")
print(f"SQLite Chat Rows Stored: {saved_rows}")
print("Intent Distribution    :", dict(intent_counts))
