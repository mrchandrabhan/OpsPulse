import os

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Asset, Service

_FIELDS = ("hostname", "asset_type", "os", "ip_address", "owner", "location", "status")
DEMO_ASSETS = [
    dict(zip(_FIELDS, row, strict=True))
    for row in [
        ("web-01.corp.local", "server", "Ubuntu 24.04 LTS", "10.0.1.10", "Platform Team", "AWS us-east-1", "active"),
        ("db-01.corp.local", "server", "Rocky Linux 9", "10.0.2.20", "DBA Team", "AWS us-east-1", "active"),
        ("dc-01.corp.local", "server", "Windows Server 2022", "10.0.0.5", "IT Ops", "HQ Datacenter", "active"),
        ("fw-edge-01", "network", "pfSense 2.7", "10.0.0.1", "Network Team", "HQ Datacenter", "active"),
        ("k8s-node-01", "vm", "Ubuntu 24.04 LTS", "10.0.3.11", "Platform Team", "AWS us-east-1", "active"),
        ("lt-fin-0042", "workstation", "Windows 11 Pro", "10.10.4.42", "Finance", "HQ Floor 3", "active"),
        ("backup-01.corp.local", "server", "Debian 12", "10.0.2.30", "IT Ops", "DR Site", "maintenance"),
    ]
]

DEMO_SERVICES = [
    dict(name="GitHub", url="https://github.com"),
    dict(name="Cloudflare DNS", url="https://1.1.1.1"),
    dict(name="OpsPulse API (self)", url=f"http://localhost:{os.environ.get('PORT', '8000')}/healthz"),
    dict(name="Legacy Intranet", url="http://intranet.invalid"),  # intentionally down -> incident demo
]


def seed(db: Session) -> None:
    if db.scalar(select(Asset).limit(1)) is not None:
        return
    assets = [Asset(**a) for a in DEMO_ASSETS]
    db.add_all(assets)
    db.flush()
    for svc in DEMO_SERVICES:
        db.add(Service(**svc, asset_id=assets[0].id if "self" in svc["name"] else None))
    db.commit()
