"""
All-Python Streamlit Cloud Companion App for AeroSense AI:
Smart AQI Monitoring & Pollution Source Detection System.

Run locally:
    streamlit run streamlit_app.py
Deploy on Streamlit Community Cloud (share.streamlit.io) with main file:
    streamlit_app.py
"""

from pathlib import Path
import random

import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

from pollution_analysis.predict import get_model_status_summary, predict_pollution_source
from sensors.aqi_utils import calculate_indian_aqi, classify_indian_aqi, get_aqi_scale_legend

BASE_DIR = Path(__file__).resolve().parent
DATASET_PATH = BASE_DIR / "dataset" / "smart_aqi_pollution_dataset.csv"

st.set_page_config(
    page_title="AeroSense AI | Smart AQI Monitoring & Pollution Detection",
    page_icon="🌬️",
    layout="wide",
    initial_sidebar_state="expanded",
)

# SaaS white + slate styling
st.markdown(
    """
    <style>
    .stApp { background-color: #f4f7fb; }
    .metric-card {
        background: #ffffff;
        border: 1px solid #e2e8f0;
        border-radius: 14px;
        padding: 1rem 1.2rem;
        box-shadow: 0 2px 8px rgba(15,23,42,0.04);
    }
    .demo-banner {
        background: #fef3c7;
        border: 1px solid #fcd34d;
        color: #92400e;
        padding: 0.75rem 1rem;
        border-radius: 10px;
        font-size: 0.9rem;
    }
    </style>
    """,
    unsafe_allow_html=True,
)

if "telemetry" not in st.session_state:
    st.session_state.telemetry = {
        "aqi": 185,
        "pm25": 65.0,
        "pm10": 110.0,
        "temperature": 30.0,
        "humidity": 55.0,
        "co_ppm": 2.4,
        "no2_ppb": 48.0,
        "mq135_ppm": 690.0,
    }
if "purifier_mode" not in st.session_state:
    st.session_state.purifier_mode = "AUTO"
if "purifier_threshold" not in st.session_state:
    st.session_state.purifier_threshold = 150
if "purifier_manual_on" not in st.session_state:
    st.session_state.purifier_manual_on = True

# Sidebar Navigation
with st.sidebar:
    st.markdown("## 🌬️ AeroSense AI")
    st.caption("Smart AQI & Random Forest Pollution Detection")
    page = st.radio(
        "Navigation",
        [
            "Main Dashboard",
            "AI Pollution Source Detection",
            "Air Purifier Control",
            "Health Insights & NAQI Scale",
            "Dataset & Model Metrics",
        ],
    )
    st.divider()
    st.markdown("**Internship Submission**")
    st.caption("Rathod Priya Sheshkumar (2401031000024)\nCSRBOX – IBM SkillBuild")

tel = st.session_state.telemetry
cat = classify_indian_aqi(tel["aqi"])
purifier_on = (
    tel["aqi"] >= st.session_state.purifier_threshold
    if st.session_state.purifier_mode == "AUTO"
    else st.session_state.purifier_manual_on
)

if page == "Main Dashboard":
    st.title("Main Environmental Dashboard")
    st.caption("Indian NAQI Classification · Simulated ESP8266 Node (ESP8266-NODE-01)")

    b1, b2, b3, b4 = st.columns(4)
    if b1.button("🔄 Simulate Organic Drift", use_container_width=True):
        tel["pm25"] = round(max(12.0, min(320.0, tel["pm25"] + random.uniform(-8, 10))), 1)
        tel["pm10"] = round(max(tel["pm25"] + 12.0, tel["pm10"] + random.uniform(-12, 14)), 1)
        tel["aqi"] = max(25, min(480, tel["aqi"] + random.randint(-12, 14)))
        st.rerun()
    if b2.button("📍 Reset Baseline (185)", use_container_width=True):
        st.session_state.telemetry = {
            "aqi": 185, "pm25": 65.0, "pm10": 110.0, "temperature": 30.0,
            "humidity": 55.0, "co_ppm": 2.4, "no2_ppb": 48.0, "mq135_ppm": 690.0,
        }
        st.rerun()
    if b3.button("🚗 Traffic Rush Spike", use_container_width=True):
        st.session_state.telemetry = {
            "aqi": 228, "pm25": 86.0, "pm10": 142.0, "temperature": 31.5,
            "humidity": 50.0, "co_ppm": 7.8, "no2_ppb": 96.0, "mq135_ppm": 790.0,
        }
        st.rerun()
    if b4.button("🔥 Fire Smoke Spike", use_container_width=True):
        st.session_state.telemetry = {
            "aqi": 348, "pm25": 224.0, "pm10": 256.0, "temperature": 39.0,
            "humidity": 27.0, "co_ppm": 14.5, "no2_ppb": 52.0, "mq135_ppm": 1220.0,
        }
        st.rerun()

    c1, c2, c3, c4, c5 = st.columns(5)
    c1.metric("Current AQI", f"{tel['aqi']}", cat.label)
    c2.metric("PM2.5", f"{tel['pm25']} µg/m³")
    c3.metric("PM10", f"{tel['pm10']} µg/m³")
    c4.metric("Temp / Humidity", f"{tel['temperature']}°C / {tel['humidity']}%")
    c5.metric("Air Purifier", "ON" if purifier_on else "OFF", st.session_state.purifier_mode)

    col_left, col_right = st.columns([1, 1.5])
    with col_left:
        gauge = go.Figure(
            go.Indicator(
                mode="gauge+number",
                value=tel["aqi"],
                title={"text": f"Indian NAQI ({cat.label})"},
                gauge={
                    "axis": {"range": [0, 500]},
                    "bar": {"color": cat.color_hex},
                    "steps": [
                        {"range": [0, 50], "color": "#dcfce7"},
                        {"range": [50, 100], "color": "#e0f2fe"},
                        {"range": [100, 200], "color": "#fef9c3"},
                        {"range": [200, 300], "color": "#ffedd5"},
                        {"range": [300, 400], "color": "#fee2e2"},
                        {"range": [400, 500], "color": "#fecaca"},
                    ],
                },
            )
        )
        gauge.update_layout(height=310, margin=dict(t=50, b=10, l=20, r=20), paper_bgcolor="white")
        st.plotly_chart(gauge, use_container_width=True)

    with col_right:
        trend_df = pd.DataFrame(
            {
                "Hour": ["-10h", "-8h", "-6h", "-4h", "-2h", "-1h", "Now"],
                "AQI": [112, 128, 146, 198, 212, 188, tel["aqi"]],
                "PM2.5": [42, 47, 52, 70, 76, 66.5, tel["pm25"]],
                "PM10": [76, 84, 92, 122, 134, 112, tel["pm10"]],
            }
        )
        fig = px.line(
            trend_df,
            x="Hour",
            y=["AQI", "PM2.5", "PM10"],
            markers=True,
            title="Pollution Trend Trajectory",
        )
        fig.update_layout(height=310, paper_bgcolor="white", plot_bgcolor="#f8fafc")
        st.plotly_chart(fig, use_container_width=True)

    ml_res = predict_pollution_source(
        pm25=tel["pm25"],
        pm10=tel["pm10"],
        temperature=tel["temperature"],
        humidity=tel["humidity"],
        co_ppm=tel["co_ppm"],
        no2_ppb=tel["no2_ppb"],
        mq135_ppm=tel["mq135_ppm"],
        is_validated_sensor=False,
        source_type="SIMULATED",
    )
    st.markdown(
        f"<div class='demo-banner'><b>{ml_res['validation_badge']}:</b> "
        f"Estimated source is <b>{ml_res['predicted_source']}</b> ({ml_res['confidence_score']}% confidence). "
        f"{ml_res['validation_note']}</div>",
        unsafe_allow_html=True,
    )

elif page == "AI Pollution Source Detection":
    st.title("AI Pollution Source Detection (Random Forest)")
    st.markdown(
        "<div class='demo-banner'><b>Demo Prediction Mode:</b> Random Forest model trained on synthetic demonstration sensor profiles.</div>",
        unsafe_allow_html=True,
    )
    st.write("")
    with st.form("ml_form"):
        r1, r2, r3, r4 = st.columns(4)
        pm25 = r1.number_input("PM2.5 (µg/m³)", 0.0, 500.0, float(tel["pm25"]))
        pm10 = r2.number_input("PM10 (µg/m³)", 0.0, 600.0, float(tel["pm10"]))
        temp = r3.number_input("Temperature (°C)", 0.0, 60.0, float(tel["temperature"]))
        hum = r4.number_input("Humidity (%)", 5.0, 100.0, float(tel["humidity"]))
        r5, r6, r7 = st.columns(3)
        co = r5.number_input("CO (ppm)", 0.0, 40.0, float(tel["co_ppm"]))
        no2 = r6.number_input("NO₂ (ppb)", 0.0, 400.0, float(tel["no2_ppb"]))
        mq135 = r7.number_input("MQ-135 (ppm)", 100.0, 2500.0, float(tel["mq135_ppm"]))
        submitted = st.form_submit_button("Classify Pollution Source", type="primary")

    res = predict_pollution_source(pm25, pm10, temp, hum, co, no2, mq135, is_validated_sensor=False)
    st.success(f"Predicted Source: **{res['predicted_source']}** ({res['confidence_score']}% confidence)")
    st.info(res["reasoning"])

    prob_df = pd.DataFrame(
        {"Category": list(res["probabilities"].keys()), "Probability (%)": list(res["probabilities"].values())}
    )
    fig = px.bar(prob_df, x="Probability (%)", y="Category", orientation="h", title="Class Probabilities")
    fig.update_layout(height=300, paper_bgcolor="white")
    st.plotly_chart(fig, use_container_width=True)

elif page == "Air Purifier Control":
    st.title("Smart Air Purifier Control (Simulated Relay)")
    c1, c2 = st.columns(2)
    with c1:
        st.session_state.purifier_mode = st.radio(
            "Operating Mode", ["AUTO", "MANUAL"], index=0 if st.session_state.purifier_mode == "AUTO" else 1
        )
        st.session_state.purifier_threshold = st.slider(
            "Auto AQI Activation Threshold", 50, 400, st.session_state.purifier_threshold, step=5
        )
        if st.session_state.purifier_mode == "MANUAL":
            st.session_state.purifier_manual_on = st.toggle("Manual Purifier Power", st.session_state.purifier_manual_on)
    with c2:
        state_now = (
            tel["aqi"] >= st.session_state.purifier_threshold
            if st.session_state.purifier_mode == "AUTO"
            else st.session_state.purifier_manual_on
        )
        st.metric("Current Purifier Relay", "ON" if state_now else "OFF", f"Live AQI: {tel['aqi']}")
        st.write(f"Recommended speed for {cat.label}: **{cat.recommended_purifier_speed}**")

elif page == "Health Insights & NAQI Scale":
    st.title("Health Insights & Indian CPCB NAQI Reference")
    st.warning(f"Current AQI {tel['aqi']} ({cat.label}): {cat.health_summary}")
    st.write(f"**General Advisory:** {cat.advisory_general}")
    st.write(f"**Sensitive Groups:** {cat.advisory_sensitive}")
    legend_df = pd.DataFrame(get_aqi_scale_legend())[
        ["label", "range", "health_summary", "advisory_sensitive"]
    ]
    st.dataframe(legend_df, use_container_width=True, hide_index=True)

elif page == "Dataset & Model Metrics":
    st.title("Training Dataset & Random Forest Evaluation")
    summary = get_model_status_summary()
    eval_m = summary.get("evaluation", {})
    meta = summary.get("metadata", {})
    m1, m2, m3, m4 = st.columns(4)
    m1.metric("Test Accuracy", f"{eval_m.get('accuracy_percent', 0)}%")
    m2.metric("5-Fold CV", f"{meta.get('cv_accuracy_mean', 0)}%")
    m3.metric("Macro Precision", f"{eval_m.get('precision_macro_percent', 0)}%")
    m4.metric("Macro F1", f"{eval_m.get('f1_macro_percent', 0)}%")

    if DATASET_PATH.exists():
        df = pd.read_csv(DATASET_PATH)
        st.subheader(f"Dataset Preview (`{DATASET_PATH.name}` — {len(df)} rows)")
        st.dataframe(df.head(25), use_container_width=True)
