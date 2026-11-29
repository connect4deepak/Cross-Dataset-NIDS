import pandas as pd

from nids.settings import ARTIFACT_DIR


def sample_flows(n=5):
    df = pd.read_parquet(ARTIFACT_DIR / "demo" / "demo_normal.parquet").head(n)
    return df.drop(columns=["y", "family"]).astype(float).to_dict(orient="records")


def test_health(client):
    body = client.get("/health").json()
    assert body["status"] == "ok"
    assert body["model"]["version"] == "1.0.0"
    assert set(body["gate"]["limits"]) == {"benign_domain_auc", "uncertain_share"}


def test_security_headers(client):
    response = client.get("/health")
    assert response.headers["X-Content-Type-Options"] == "nosniff"
    assert "default-src 'self'" in response.headers["Content-Security-Policy"]


def test_dashboard_page(client):
    response = client.get("/")
    assert response.status_code == 200
    assert "live drift gate" in response.text


def test_predict(client):
    body = client.post("/predict", json={"flows": sample_flows()}).json()
    assert len(body["scores"]) == 5
    assert set(body["alerts"]) <= {0, 1}


def test_predict_rejects_missing_features(client):
    flows = sample_flows(2)
    for flow in flows:
        flow.pop(next(iter(flow)))
    assert client.post("/predict", json={"flows": flows}).status_code == 422


def test_predict_rejects_empty_and_text(client):
    assert client.post("/predict", json={"flows": []}).status_code == 422
    assert client.post("/predict", json={"flows": [{"Flow Duration": "abc"}]}).status_code == 422


def test_gate_demo(client):
    assert client.post("/gate", json={"demo": "normal"}).json()["verdict"] == "Trusted"
    assert client.post("/gate", json={"demo": "other"}).json()["verdict"] == "Alarm"


def test_gate_needs_enough_flows(client):
    assert client.post("/gate", json={"flows": sample_flows(10)}).status_code == 422
    assert client.post("/gate", json={}).status_code == 422


def test_replay_session(client):
    session = client.post("/api/sessions").json()["session"]
    for _ in range(3):
        snap = client.post(f"/api/sessions/{session}/step", json={"network": "2018", "speed": 400}).json()
    assert snap["flows"] == 1200
    assert len(snap["gate"]) == 1                       # one batch of 1,000 flows checked
    assert snap["pending_for_gate"] == 200
    reset = client.post(f"/api/sessions/{session}/reset").json()
    assert reset["flows"] == 0


def test_replay_rejects_bad_input(client):
    session = client.post("/api/sessions").json()["session"]
    assert client.post(f"/api/sessions/{session}/step", json={"network": "1999"}).status_code == 422
    assert client.post(f"/api/sessions/{session}/step", json={"speed": 100000}).status_code == 422
    assert client.post("/api/sessions/unknown/step", json={}).status_code == 404
