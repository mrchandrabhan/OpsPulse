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
    assert "Asset inventory" in r.text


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
