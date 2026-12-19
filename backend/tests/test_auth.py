import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

import app.models  # Ensures all models are registered in Base.metadata
from app.main import app
from app.database.base import Base
from app.database.session import get_db
from app.core.security import verify_password, get_password_hash, create_access_token, decode_access_token

# Use an in-memory SQLite database for isolated fast tests
TEST_DATABASE_URL = "sqlite:///:memory:"

engine = create_engine(
    TEST_DATABASE_URL,
    connect_args={"check_same_thread": False},
    poolclass=StaticPool,
)
TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)


def override_get_db():
    db = TestingSessionLocal()
    try:
        yield db
    finally:
        db.close()


app.dependency_overrides[get_db] = override_get_db

# Create test tables once
Base.metadata.create_all(bind=engine)

client = TestClient(app)


def test_security_utilities():
    """Verify password hashing and JWT token encode/decode operations."""
    password = "SuperSecretPassword123!"
    hashed = get_password_hash(password)
    assert hashed != password
    assert verify_password(password, hashed) is True
    assert verify_password("WrongPassword", hashed) is False

    token = create_access_token(subject="user-12345")
    decoded = decode_access_token(token)
    assert decoded is not None
    assert decoded["sub"] == "user-12345"


def test_user_registration_and_workspace_provisioning():
    """Test user registration flow and verify automatic default workspace creation."""
    payload = {
        "email": "sarah.connor@example.com",
        "password": "Password123!",
        "full_name": "Sarah Connor"
    }
    response = client.post("/api/v1/auth/register", json=payload)
    assert response.status_code == 201
    data = response.json()
    assert data["email"] == "sarah.connor@example.com"
    assert data["full_name"] == "Sarah Connor"
    assert "id" in data
    assert len(data["workspaces"]) == 1
    assert data["workspaces"][0]["role"] == "owner"
    assert data["workspaces"][0]["name"] == "Personal Knowledge Base"


def test_duplicate_user_registration_fails():
    """Test that registering with an already existing email returns 400 Bad Request."""
    payload = {
        "email": "sarah.connor@example.com",
        "password": "Password123!",
        "full_name": "Sarah Connor Duplicate"
    }
    response = client.post("/api/v1/auth/register", json=payload)
    assert response.status_code == 400
    assert "already exists" in response.json()["detail"]


def test_user_login_success():
    """Test authenticating with valid credentials and obtaining JWT token."""
    login_payload = {
        "email": "sarah.connor@example.com",
        "password": "Password123!"
    }
    response = client.post("/api/v1/auth/login", json=login_payload)
    assert response.status_code == 200
    token_data = response.json()
    assert "access_token" in token_data
    assert token_data["token_type"] == "bearer"
    assert token_data["user"]["email"] == "sarah.connor@example.com"


def test_user_login_invalid_password():
    """Test authenticating with wrong password returns 401 Unauthorized."""
    login_payload = {
        "email": "sarah.connor@example.com",
        "password": "IncorrectPassword"
    }
    response = client.post("/api/v1/auth/login", json=login_payload)
    assert response.status_code == 401
    assert "Incorrect email or password" in response.json()["detail"]


def test_get_current_user_profile():
    """Test fetching /me endpoint with valid Bearer token."""
    # 1. Login to get token
    login_resp = client.post(
        "/api/v1/auth/login",
        json={"email": "sarah.connor@example.com", "password": "Password123!"}
    )
    token = login_resp.json()["access_token"]

    # 2. Query /me with Authorization header
    headers = {"Authorization": f"Bearer {token}"}
    me_resp = client.get("/api/v1/auth/me", headers=headers)
    assert me_resp.status_code == 200
    me_data = me_resp.json()
    assert me_data["email"] == "sarah.connor@example.com"
    assert len(me_data["workspaces"]) >= 1


def test_unauthorized_access_fails():
    """Test that querying protected endpoint without token returns 401."""
    response = client.get("/api/v1/auth/me")
    assert response.status_code == 401


def test_list_and_create_workspace():
    """Test creating and listing workspaces under authenticated user."""
    # 1. Login
    login_resp = client.post(
        "/api/v1/auth/login",
        json={"email": "sarah.connor@example.com", "password": "Password123!"}
    )
    token = login_resp.json()["access_token"]
    headers = {"Authorization": f"Bearer {token}"}

    # 2. Create second workspace
    create_payload = {
        "name": "Legal Case Research",
        "description": "Documents and contracts related to patent review"
    }
    create_resp = client.post("/api/v1/workspaces/", json=create_payload, headers=headers)
    assert create_resp.status_code == 201
    ws_data = create_resp.json()
    assert ws_data["name"] == "Legal Case Research"
    assert ws_data["role"] == "owner"

    # 3. List workspaces
    list_resp = client.get("/api/v1/workspaces/", headers=headers)
    assert list_resp.status_code == 200
    workspaces = list_resp.json()
    assert len(workspaces) == 2  # Personal + Legal Case Research
