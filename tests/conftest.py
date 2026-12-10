import os

os.environ["OPSPULSE_DATABASE_URL"] = "sqlite:///./test_opspulse.db"
os.environ["OPSPULSE_ENABLE_MONITOR"] = "false"
os.environ["OPSPULSE_API_KEY"] = "test-key"

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from app.database import Base, engine  # noqa: E402
from app.main import app  # noqa: E402


@pytest.fixture()
def client():
    Base.metadata.drop_all(engine)
    with TestClient(app) as c:
        yield c
    Base.metadata.drop_all(engine)


@pytest.fixture()
def auth():
    return {"X-API-Key": "test-key"}
