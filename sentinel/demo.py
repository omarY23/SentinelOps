import os

import httpx

from sentinel.data import episode


def demo():
    with httpx.Client(
        base_url=os.getenv("API_URL", "http://127.0.0.1:8000"), timeout=420
    ) as client:
        client.get("/ready").raise_for_status()
        for seed, missing in ((2000, False), (2001, True)):
            rows = [e.model_dump(mode="json") for e in episode(seed, 0, missing)[0]]
            print(client.post("/events", json=rows).raise_for_status().json())
            assert (
                client.post("/events", json=rows).raise_for_status().json()["inserted"]
                == 0
            )
        diagnoses = []
        for item in client.get("/incidents").raise_for_status().json():
            record = client.get("/incidents/" + item["id"]).raise_for_status().json()
            if any(e["id"].startswith(("2000-", "2001-")) for e in record["events"]):
                d = record["diagnosis"]
                diagnoses.append(d["cause"])
                print(item["id"], d["route"], d["cause"], d["trace_id"])
        assert "pool" in diagnoses and None in diagnoses


if __name__ == "__main__":
    demo()
