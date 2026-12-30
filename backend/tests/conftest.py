import pyotp
import pytest
from fastapi.testclient import TestClient

from app.config import get_settings
from app.db import engine
from app.main import app
from app.migrate import reset_schema
from app.services.bootstrap import ensure_demo

R = "00000000000000000000000000000a01"
R2 = "00000000000000000000000000000a02"
DISH = {
    "Dana Qovurma": "0000000000000000000000000000d001",
    "Shah Plov": "0000000000000000000000000000d007",
    "Mushroom Soup": "0000000000000000000000000000d006",
    "Qovurma Sauce": "0000000000000000000000000000d010",
}
ING = {
    "Beef": "0000000000000000000000000000c001",
    "Eggs": "0000000000000000000000000000c004",
    "Mushrooms": "0000000000000000000000000000c010",
    "Bread": "0000000000000000000000000000c020",
}
ADMIN_TOTP = "JBSWY3DPEHPK3PXP"


@pytest.fixture(scope="module", autouse=True)
def fresh_db():
    reset_schema(engine, get_settings().sql_dir)
    ensure_demo(engine)
    yield


def login(email: str, password: str, totp: str | None = None) -> TestClient:
    client = TestClient(app)
    body = {"email": email, "password": password} | ({"totp_code": totp} if totp else {})
    r = client.post("/api/auth/login", json=body)
    assert r.status_code == 200, r.text
    return client


@pytest.fixture
def owner() -> TestClient:
    return login("owner@kitchencast.test", "Owner123!")


@pytest.fixture
def chef() -> TestClient:
    return login("chef@kitchencast.test", "Chef123!")


@pytest.fixture
def buyer() -> TestClient:
    return login("buyer@kitchencast.test", "Buyer123!")


@pytest.fixture
def cook() -> TestClient:
    return login("cook@kitchencast.test", "Cook123!")


@pytest.fixture
def admin() -> TestClient:
    return login("admin@kitchencast.test", "Admin123!", pyotp.TOTP(ADMIN_TOTP).now())
