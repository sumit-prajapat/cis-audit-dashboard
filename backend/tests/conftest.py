"""Pytest configuration and fixtures"""
import os

# Must be set before the app is imported. Setting DATABASE_URL here also keeps the
# tests away from whatever database the developer's .env points at.
os.environ["APP_ENV"] = "test"
os.environ["SECRET_KEY"] = "test-secret-key-for-testing-only-0123456789"
os.environ["DATABASE_URL"] = os.getenv("TEST_DATABASE_URL", "sqlite://")
os.environ["ENFORCE_DEVICE_LIMITS"] = "true"
os.environ["CLIENT_IP_HEADER"] = ""
os.environ["COOKIE_SECURE"] = "true"
for name in ("RESEND_API_KEY", "STRIPE_SECRET_KEY", "STRIPE_WEBHOOK_SECRET"):
    os.environ[name] = ""

import pytest
from fastapi.testclient import TestClient
from passlib.context import CryptContext
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

import services.auth_service as auth_service
from database import Base, get_db, normalize_database_url
from main import app
from middleware.rate_limiter import rate_limiter
from models import Organization, OrgMember, User

# Production-strength hashing takes about 250 ms per call. The cheapest setting keeps tests fast.
auth_service.pwd_context = CryptContext(schemes=["bcrypt"], bcrypt__rounds=4)
auth_service._DUMMY_HASH = auth_service.pwd_context.hash("unused")

PASSWORD = "Str0ng!Passw0rd"

if os.environ["DATABASE_URL"].startswith("sqlite"):
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
else:
    engine = create_engine(normalize_database_url(os.environ["DATABASE_URL"]))
TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)


@pytest.fixture
def db_session():
    """Fresh tables for each test"""
    Base.metadata.create_all(bind=engine)
    db = TestingSessionLocal()
    try:
        yield db
    finally:
        db.rollback()
        db.close()
        Base.metadata.drop_all(bind=engine)


@pytest.fixture
def client(db_session, monkeypatch):
    """Test client that talks to the test database"""
    # db_session has just created the newest tables. test_migrations.py covers the migrations.
    monkeypatch.setattr("main.run_migrations", lambda: None)
    def override_get_db():
        db = TestingSessionLocal()
        try:
            yield db
        finally:
            db.close()

    rate_limiter.reset()
    app.dependency_overrides[get_db] = override_get_db
    with TestClient(app, base_url="http://testserver") as test_client:
        yield test_client
    app.dependency_overrides.clear()


class Account:
    """A signed-in user with shortcuts for making requests"""

    def __init__(self, client, data):
        self.client, self.data = client, data
        self.org_id, self.user_id, self.email = data["org_id"], data["user_id"], data["email"]
        self.headers = {"Authorization": f"Bearer {data['access_token']}"}

    def request(self, method, url, **kwargs):
        return self.client.request(method, url, headers=self.headers, **kwargs)

    def get(self, url, **kwargs):
        return self.request("GET", url, **kwargs)

    def post(self, url, **kwargs):
        return self.request("POST", url, **kwargs)


@pytest.fixture
def register(client):
    def _register(email="owner@acme.example.com", org_name="Acme"):
        response = client.post(
            "/auth/register",
            json={"email": email, "password": PASSWORD, "full_name": "Test User", "org_name": org_name},
        )
        assert response.status_code == 200, response.text
        client.cookies.clear()
        return Account(client, response.json())
    return _register


@pytest.fixture
def login(client):
    def _login(email, password=PASSWORD):
        response = client.post("/auth/login", data={"username": email, "password": password})
        client.cookies.clear()
        return response
    return _login


@pytest.fixture
def add_member(client, db_session, login):
    """Put a second user straight into an organization"""
    def _add(account, email, role):
        user = User(
            email=email, hashed_password=auth_service.AuthService.hash_password(PASSWORD),
            org_id=account.org_id, role=role,
        )
        db_session.add(user)
        db_session.flush()
        db_session.add(OrgMember(org_id=account.org_id, user_id=user.id, role=role))
        db_session.commit()
        return Account(client, login(email).json())
    return _add


@pytest.fixture
def set_plan(db_session):
    def _set(account, plan, device_limit):
        db_session.query(Organization).filter(Organization.id == account.org_id).update(
            {"plan": plan, "device_limit": device_limit}
        )
        db_session.commit()
    return _set


def scan_payload(hostname="PC-1", os_type="windows", **statuses):
    """scan_payload(WIN_FW_001="FAIL") -> a one-check scan. Severity defaults to high."""
    results = []
    for name, value in (statuses or {"WIN_FW_001": "PASS"}).items():
        status, _, severity = value.partition(":")
        check_id = name.replace("_", "-")
        results.append({
            "check_id": check_id, "title": f"Check {check_id}", "status": status,
            "severity": severity or "high", "remediation": "Fix <it> & rescan",
        })
    return {"device": {"hostname": hostname, "os_type": os_type, "ip_address": "10.0.0.1"}, "results": results}
