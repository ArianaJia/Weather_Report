import json
import time
from datetime import datetime
from collections import deque

import pandas as pd
import streamlit as st
import paho.mqtt.client as mqtt


BROKER = "broker.emqx.io"
PORT = 1883
TOPIC = "greenhouse/stm32/prediction"

messages = deque(maxlen=500)


def on_connect(client, userdata, flags, rc):
    print("MQTT connected, rc =", rc)
    client.subscribe(TOPIC)


def on_message(client, userdata, msg):
    try:
        payload = json.loads(msg.payload.decode())
        payload["recv_time"] = datetime.now()
        messages.append(payload)
        print("Dashboard received:", payload)
    except Exception as e:
        print("Parse error:", e)


@st.cache_resource
def start_mqtt_client():
    client = mqtt.Client(
        client_id=f"streamlit_greenhouse_uv_vpd_dashboard_{int(time.time())}"
    )
    client.on_connect = on_connect
    client.on_message = on_message
    client.connect(BROKER, PORT, 60)
    client.loop_start()
    return client


def status_text(v):
    return "ON" if int(v) == 1 else "OFF"


def uv_level_text(uv):
    uv = float(uv)

    if uv < 3:
        return "Low"
    if uv < 6:
        return "Moderate"
    if uv < 8:
        return "High"
    if uv < 11:
        return "Very High"

    return "Extreme"


def vpd_level_text(vpd):
    vpd = float(vpd)

    if vpd < 0.4:
        return "Too Low / Humid"
    if vpd < 0.8:
        return "Low"
    if vpd <= 1.2:
        return "Optimal"
    if vpd <= 1.5:
        return "High"
    return "Too High / Dry"


start_mqtt_client()

st.set_page_config(
    page_title="Greenhouse UV + VPD AI Dashboard",
    layout="wide"
)

st.title("🌱 STM32 Greenhouse UV + VPD AI Dashboard")
st.caption(
    "Real-time MQTT visualization for future 5-minute greenhouse risk prediction "
    "based on T/H/UV/VPD + 1D-CNN"
)

placeholder = st.empty()

while True:
    with placeholder.container():
        data = list(messages)

        if len(data) == 0:
            st.info("Waiting for MQTT messages...")
            st.code(f"Subscribed topic: {TOPIC}")

        else:
            df = pd.DataFrame(data)
            latest = df.iloc[-1]

            col1, col2, col3, col4, col5, col6 = st.columns(6)

            col1.metric("Temperature (°C)", latest["T"])
            col2.metric("Humidity (%RH)", latest["H"])
            col3.metric("UV Index", latest["UV"])
            col4.metric("UV Level", uv_level_text(latest["UV"]))
            col5.metric("VPD (kPa)", latest["VPD"])
            col6.metric("Future Risk", latest["state"])

            st.subheader("VPD Status")
            st.write(
                f"Current VPD status: **{vpd_level_text(latest['VPD'])}**"
            )

            st.subheader("AI Confidence")
            st.progress(float(latest["p_max"]))
            st.write(
                f"Maximum probability: **{float(latest['p_max']):.2%}**"
            )

            prob_df = pd.DataFrame({
                "Class": ["Optimal", "HumidRisk", "DryHeatRisk"],
                "Probability": latest["p"]
            }).set_index("Class")

            st.bar_chart(prob_df)

            st.subheader("Control Output")

            c1, c2, c3, c4 = st.columns(4)

            c1.metric("LED", latest["LED"])
            c2.metric("FAN", status_text(latest["FAN"]))
            c3.metric("SHADE", status_text(latest["SHADE"]))
            c4.metric("BUZZER", status_text(latest["BUZZER"]))

            st.subheader("History Curves")

            df["recv_time"] = pd.to_datetime(df["recv_time"])

            st.line_chart(
                df.set_index("recv_time")[["T", "H", "UV", "VPD"]]
            )

            st.subheader("Risk Probability Trend")

            st.line_chart(
                df.set_index("recv_time")[["p_max"]]
            )

            st.subheader("Latest MQTT Message")

            st.json(latest.to_dict())

    time.sleep(1)