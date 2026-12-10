from app.database import SessionLocal
from app.models import Incident, Service
from app.monitor import record_result


def test_health_and_ready(client):
    assert client.get("/healthz").json()["status"] == "ok"
    assert client.get("/readyz").json()["status"] == "ready"


def test_metrics_exposed(client):
    body = client.get("/metrics").text
    assert "opspulse_assets_total" in body
    assert "opspulse_http_requests_total" in body


def test_dashboard_renders(client):
    r = client.get("/")
    assert r.status_code == 200
    assert "Asset inventory" in r.text and "/api/services" in r.text


def test_seeded_assets(client):
    assets = client.get("/api/assets").json()
    assert len(assets) >= 5
    servers = client.get("/api/assets", params={"asset_type": "server"}).json()
    assert all(a["asset_type"] == "server" for a in servers)


def test_write_requires_api_key(client):
    payload = {"hostname": "new-01", "asset_type": "vm"}
    assert client.post("/api/assets", json=payload).status_code == 401
    assert client.post("/api/assets", json=payload, headers={"X-API-Key": "wrong"}).status_code == 401


def test_asset_crud(client, auth):
    payload = {"hostname": "app-99.corp.local", "asset_type": "server", "os": "Ubuntu 24.04"}
    created = client.post("/api/assets", json=payload, headers=auth)
    assert created.status_code == 201
    asset_id = created.json()["id"]

    assert client.post("/api/assets", json=payload, headers=auth).status_code == 409

    payload["status"] = "maintenance"
    updated = client.put(f"/api/assets/{asset_id}", json=payload, headers=auth)
    assert updated.json()["status"] == "maintenance"

    assert client.delete(f"/api/assets/{asset_id}", headers=auth).status_code == 204
    assert client.get(f"/api/assets/{asset_id}").status_code == 404


def test_asset_validation(client, auth):
    bad = {"hostname": "bad host!", "asset_type": "toaster"}
    assert client.post("/api/assets", json=bad, headers=auth).status_code == 422


def test_incident_lifecycle(client, auth):
    svc_id = client.post("/api/services", json={"name": "Test Svc", "url": "https://example.com"}, headers=auth).json()[
        "id"
    ]
    with SessionLocal() as db:
        svc = db.get(Service, svc_id)
        record_result(db, svc, ok=False, latency=None, detail="ConnectError")
        db.commit()
        record_result(db, svc, ok=False, latency=None, detail="ConnectError")  # no duplicate incident
        db.commit()
    open_incidents = client.get("/api/incidents", params={"open_only": True}).json()
    assert [i["service_id"] for i in open_incidents].count(svc_id) == 1

    with SessionLocal() as db:
        svc = db.get(Service, svc_id)
        record_result(db, svc, ok=True, latency=42.0, detail="HTTP 200")
        db.commit()
        incident = db.query(Incident).filter_by(service_id=svc_id).one()
        assert incident.resolved_at is not None
    assert client.get("/api/services").json()


def test_summary(client):
    s = client.get("/api/summary").json()
    assert s["assets"] >= 5 and s["services"] >= 1 and s["demo_mode"] is False


def test_asset_search_and_status_patch(client, auth):
    hits = client.get("/api/assets", params={"q": "windows"}).json()
    assert hits and all("windows" in a["os"].lower() for a in hits)
    asset_id = hits[0]["id"]
    assert client.patch(f"/api/assets/{asset_id}/status", json={"status": "retired"}).status_code == 401
    r = client.patch(f"/api/assets/{asset_id}/status", json={"status": "retired"}, headers=auth)
    assert r.json()["status"] == "retired"


def test_check_now_records_history_and_incident(client, auth):
    svc = client.post("/api/services", json={"name": "Closed port", "url": "http://127.0.0.1:9/"}, headers=auth).json()
    stats = client.post(f"/api/services/{svc['id']}/check").json()
    assert stats["last_status"] == "down"
    assert stats["uptime_24h"] == 0.0
    assert len(stats["history"]) >= 2  # one on create, one on check
    assert len(client.get(f"/api/services/{svc['id']}/history").json()) == len(stats["history"])

    incident = next(i for i in client.get("/api/incidents").json() if i["service_id"] == svc["id"])
    acked = client.post(f"/api/incidents/{incident['id']}/ack", headers=auth).json()
    assert acked["acknowledged_at"] is not None and acked["resolved_at"] is None

    assert client.delete(f"/api/services/{svc['id']}", headers=auth).status_code == 204
    assert all(i["service_id"] != svc["id"] for i in client.get("/api/incidents").json())


def test_run_all_checks(client):
    rows = client.post("/api/checks/run").json()
    assert rows and all(r["last_status"] in {"up", "down"} for r in rows)


def test_demo_mode_allows_writes_but_blocks_ssrf(client, monkeypatch):
    from app.config import settings

    monkeypatch.setattr(settings, "demo_mode", True)
    assert client.post("/api/assets", json={"hostname": "demo-01", "asset_type": "vm"}).status_code == 201
    for url in ("http://127.0.0.1:8000/", "http://169.254.169.254/latest/meta-data/", "http://10.0.0.5/"):
        r = client.post("/api/services", json={"name": url, "url": url})
        assert r.status_code == 422, url
        assert "non-public" in r.json()["detail"]

    monkeypatch.setattr(settings, "demo_max_assets", 1)
    assert client.post("/api/assets", json={"hostname": "demo-02", "asset_type": "vm"}).status_code == 429


def test_public_address_check():
    from app.security import is_public_address

    assert is_public_address("1.1.1.1")
    assert not any(
        map(is_public_address, ["127.0.0.1", "10.1.2.3", "192.168.1.1", "169.254.169.254", "::1", "fd00::1"])
    )
