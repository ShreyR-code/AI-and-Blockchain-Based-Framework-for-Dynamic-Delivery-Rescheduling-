from fastapi.testclient import TestClient
from api.app import app, LEDGER
c = TestClient(app)
F = {"distance_km": 12, "traffic_idx": 0.9, "rain_mm": 3, "hour": 18, "weekday": 2, "temp_c": 27, "stops_left": 4}

def test_on_time_needs_no_reschedule():
    r = c.post("/predict", json={"now": 825, "window_start": 840, "window_end": 1200, "features": F}).json()
    assert r["reschedule"] is False

def test_delay_gives_ranked_slots():
    r = c.post("/predict", json={"now": 825, "window_start": 840, "window_end": 870, "features": F}).json()
    assert r["reschedule"] and r["slots"][0]["score"] <= r["slots"][-1]["score"]

def test_ledger_detects_tampering():
    LEDGER.clear()
    for i in range(2): c.post("/accept", json={"delivery_id": f"D{i}", "orig": [840, 870], "rev": [900, 930]})
    assert c.get("/ledger/verify").json()["valid"]
    LEDGER[0]["rev"] = [1, 2]
    assert not c.get("/ledger/verify").json()["valid"]
