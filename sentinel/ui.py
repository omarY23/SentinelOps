import os

import httpx
import streamlit as st

api = os.getenv("API_URL", "http://127.0.0.1:8000")
st.set_page_config(page_title="SentinelOps", layout="wide")
st.sidebar.title("SentinelOps")
st.sidebar.caption("Investigation queue · UTC")
st.sidebar.button("Refresh")
try:
    queue = httpx.get(api + "/incidents").raise_for_status().json()
except httpx.HTTPError:
    st.error("Cannot load the queue. Check the API connection and refresh.")
    st.stop()
queue.sort(key=lambda x: x["time"], reverse=True)
route = st.sidebar.selectbox("Route", ["All", "human", "rule", "small", "large"])
queue = [item for item in queue if route in ("All", item["route"])]
if not queue:
    st.info("No incidents in this view. Check the route filter or run make demo.")
    st.stop()
item = st.sidebar.radio(
    "Incidents",
    queue,
    format_func=lambda x: (
        f"{x['service']} · {x['time'][:16].replace('T', ' ')} · {x['route']}"
    ),
)
url = api + "/incidents/" + item["id"]
data = httpx.get(url).raise_for_status().json()
d = data["diagnosis"]
rows = data["timeline"]
st.caption(
    "INCIDENT INVESTIGATION   /   " + item["time"][:16].replace("T", " ") + " UTC"
)
st.title(item["service"])
st.caption("Advisory only. Review source events before acting.")
cols = st.columns(4)
cols[0].metric("Peak p95", f"{max(w['p95'] for w in rows):,.0f} ms")
cols[1].metric(
    "5xx share",
    f"{sum(w['errors'] * w['rpm'] for w in rows) / sum(w['rpm'] for w in rows):.1%}",
)
cols[2].metric("Flagged minutes", len(rows))
cols[3].metric("Route", d["route"].title())
if d["cause"]:
    st.subheader("Suggested diagnosis")
    st.text(d["check"])
else:
    st.warning("Human investigation needed")
    st.text(d["reason"])
timeline, evidence, trace = st.tabs(["Timeline", "Evidence", "Trace"])
with timeline:
    st.caption("Request latency · p95 in milliseconds")
    st.line_chart(
        [dict(utc=w["time"][11:16], p95=w["p95"]) for w in rows],
        x="utc",
        y="p95",
        color="#008c87",
    )
    st.dataframe(
        [
            {
                k: v
                for k, v in w.items()
                if k not in ("ids", "peaks", "flagged", "service")
            }
            for w in rows
        ],
        hide_index=True,
    )
with evidence:
    st.caption("Cited events · untrusted text")
    st.json([e for e in data["events"] if e["id"] in d["event_ids"]])
    st.caption("Retrieved runbooks")
    st.dataframe(
        [dict(**h, cited=h["id"] in d["runbook_ids"]) for h in d["hits"]],
        hide_index=True,
    )
    with st.expander("All source events"):
        st.json(data["events"])
with trace:
    st.json(d)
st.subheader("Review")
if data["reviews"]:
    st.json(data["reviews"])
correction = st.text_input("Corrected diagnosis", key=item["id"], max_chars=1000)
a, b = st.columns(2)
accept = a.button("Accept", disabled=not d["cause"])
if accept or b.button("Correct", disabled=not correction.strip()):
    httpx.post(
        url + "/reviews",
        json=dict(
            decision="accept" if accept else "correct",
            correction="" if accept else correction,
        ),
    ).raise_for_status()
    st.rerun()
