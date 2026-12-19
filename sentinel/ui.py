import os

import httpx
import streamlit as st

api = os.getenv("API_URL", "http://127.0.0.1:8000")
st.set_page_config(page_title="SentinelOps", layout="wide")
st.title("SentinelOps · Investigation queue")
st.caption("Advisory only · All event text is untrusted")
st.sidebar.button("Refresh")
queue = httpx.get(api + "/incidents").raise_for_status().json()
if not queue:
    st.info("No incidents yet. Run make demo.")
    st.stop()
item = st.sidebar.radio(
    "Incidents",
    queue,
    format_func=lambda x: f"{x['service']} · {x['time']} · {x['route']}",
)
url = api + "/incidents/" + item["id"]
data = httpx.get(url).raise_for_status().json()
d = data["diagnosis"]
st.subheader(d["cause"] or "Human investigation needed")
st.text(d["check"] or d["reason"])
st.line_chart(data["timeline"], x="time", y="p95")
st.dataframe([{k: v for k, v in w.items() if k != "ids"} for w in data["timeline"]])
with st.expander("Evidence and routing", expanded=True):
    st.json(d)
with st.expander("Untrusted events"):
    st.json(data["events"])
st.subheader("Review")
st.json(data["reviews"])
correction = st.text_input("Corrected diagnosis")
a, b = st.columns(2)
accept = a.button("Accept", disabled=not d["cause"])
if accept or b.button("Correct", disabled=not correction.strip()):
    httpx.post(
        url + "/reviews",
        json=dict(decision="accept" if accept else "correct", correction=correction),
    ).raise_for_status()
    st.rerun()
