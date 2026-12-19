import io
import uuid
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

import app.models
from app.main import app
from app.database.base import Base
from app.database.session import get_db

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
Base.metadata.create_all(bind=engine)
client = TestClient(app)


def create_user_and_token(email: str, name: str):
    """Helper to register and login a test user."""
    client.post("/api/v1/auth/register", json={
        "email": email,
        "password": "Password123!",
        "full_name": name
    })
    login_res = client.post("/api/v1/auth/login", json={
        "email": email,
        "password": "Password123!"
    })
    token = login_res.json()["access_token"]
    user = login_res.json()["user"]
    return token, user, {"Authorization": f"Bearer {token}"}


def test_workspace_creation_and_ownership():
    """Validates workspace creation, owner assignment, and detail retrieval."""
    token, user, headers = create_user_and_token(f"owner_{uuid.uuid4().hex[:6]}@docmind.ai", "Owner User")

    create_res = client.post("/api/v1/workspaces/", json={
        "name": "Acme Engineering",
        "description": "Primary engineering docs"
    }, headers=headers)
    assert create_res.status_code == 201
    ws_data = create_res.json()
    assert ws_data["name"] == "Acme Engineering"
    assert ws_data["role"] == "owner"
    ws_id = ws_data["id"]

    # Verify detail endpoint
    detail_res = client.get(f"/api/v1/workspaces/{ws_id}", headers=headers)
    assert detail_res.status_code == 200
    detail = detail_res.json()
    assert len(detail["members"]) == 1
    assert detail["members"][0]["role"] == "owner"
    assert detail["members"][0]["email"] == user["email"]


def test_workspace_member_invitation_and_role_assignment():
    """Validates member invitations, role levels (owner, admin, member), and constraints."""
    # 1. Create owner and two team members
    _, owner, owner_hdrs = create_user_and_token(f"alice_{uuid.uuid4().hex[:6]}@docmind.ai", "Alice Owner")
    _, bob, bob_hdrs = create_user_and_token(f"bob_{uuid.uuid4().hex[:6]}@docmind.ai", "Bob Admin")
    _, charlie, charlie_hdrs = create_user_and_token(f"charlie_{uuid.uuid4().hex[:6]}@docmind.ai", "Charlie Member")

    # 2. Alice creates workspace
    ws_res = client.post("/api/v1/workspaces/", json={
        "name": "Product Design",
        "description": "Figma & Design specs"
    }, headers=owner_hdrs)
    ws_id = ws_res.json()["id"]

    # 3. Alice invites Bob as admin
    invite_bob = client.post(f"/api/v1/workspaces/{ws_id}/members", json={
        "email": bob["email"],
        "role": "admin"
    }, headers=owner_hdrs)
    assert invite_bob.status_code == 201
    assert invite_bob.json()["role"] == "admin"
    assert invite_bob.json()["email"] == bob["email"]

    # 4. Bob (Admin) invites Charlie as regular member
    invite_charlie = client.post(f"/api/v1/workspaces/{ws_id}/members", json={
        "email": charlie["email"],
        "role": "member"
    }, headers=bob_hdrs)
    assert invite_charlie.status_code == 201
    assert invite_charlie.json()["role"] == "member"

    # 5. Bob (Admin) attempts to invite someone as admin -> Rejected (403 Forbidden)
    _, dave, _ = create_user_and_token(f"dave_{uuid.uuid4().hex[:6]}@docmind.ai", "Dave Admin")
    dave_admin_attempt = client.post(f"/api/v1/workspaces/{ws_id}/members", json={
        "email": dave["email"],
        "role": "admin"
    }, headers=bob_hdrs)
    assert dave_admin_attempt.status_code == 403

    # 6. Verify duplicate member invitation is rejected
    dup_attempt = client.post(f"/api/v1/workspaces/{ws_id}/members", json={
        "email": bob["email"],
        "role": "member"
    }, headers=owner_hdrs)
    assert dup_attempt.status_code == 400


def test_role_based_permission_boundaries():
    """Validates that actions strictly respect role-based access control (RBAC)."""
    # 1. Setup users and workspace
    _, owner, owner_hdrs = create_user_and_token(f"ws_own_{uuid.uuid4().hex[:6]}@docmind.ai", "Workspace Owner")
    _, admin, admin_hdrs = create_user_and_token(f"ws_adm_{uuid.uuid4().hex[:6]}@docmind.ai", "Workspace Admin")
    _, member, member_hdrs = create_user_and_token(f"ws_mem_{uuid.uuid4().hex[:6]}@docmind.ai", "Workspace Member")
    _, outsider, outsider_hdrs = create_user_and_token(f"ws_out_{uuid.uuid4().hex[:6]}@docmind.ai", "Outsider")

    ws_id = client.post("/api/v1/workspaces/", json={"name": "Strict Security WS"}, headers=owner_hdrs).json()["id"]
    client.post(f"/api/v1/workspaces/{ws_id}/members", json={"email": admin["email"], "role": "admin"}, headers=owner_hdrs)
    client.post(f"/api/v1/workspaces/{ws_id}/members", json={"email": member["email"], "role": "member"}, headers=owner_hdrs)

    # 2. Member attempts to invite user -> 403 Forbidden
    mem_invite = client.post(f"/api/v1/workspaces/{ws_id}/members", json={"email": outsider["email"], "role": "member"}, headers=member_hdrs)
    assert mem_invite.status_code == 403

    # 3. Member attempts to update workspace name -> 403 Forbidden
    mem_update = client.put(f"/api/v1/workspaces/{ws_id}", json={"name": "Hacked Name"}, headers=member_hdrs)
    assert mem_update.status_code == 403

    # 4. Admin renames workspace -> 200 OK
    adm_update = client.put(f"/api/v1/workspaces/{ws_id}", json={"name": "Official Team Specs"}, headers=admin_hdrs)
    assert adm_update.status_code == 200
    assert adm_update.json()["name"] == "Official Team Specs"

    # 5. Admin attempts to delete workspace -> 403 Forbidden (Only Owner can delete)
    adm_del_ws = client.delete(f"/api/v1/workspaces/{ws_id}", headers=admin_hdrs)
    assert adm_del_ws.status_code == 403

    # 6. Upload document as Owner
    doc_content = b"Confidential workspace architectural roadmap."
    upload_res = client.post(
        "/api/v1/documents/upload",
        data={"workspace_id": ws_id},
        headers=owner_hdrs,
        files={"file": ("roadmap.txt", io.BytesIO(doc_content), "text/plain")}
    )
    assert upload_res.status_code == 201
    doc_id = upload_res.json()["document"]["id"]

    # 7. Member attempts to delete document -> 403 Forbidden
    mem_del_doc = client.delete(f"/api/v1/documents/{doc_id}", headers=member_hdrs)
    assert mem_del_doc.status_code == 403

    # 8. Admin deletes document -> 200 OK
    adm_del_doc = client.delete(f"/api/v1/documents/{doc_id}", headers=admin_hdrs)
    assert adm_del_doc.status_code == 200

    # 9. Outsider attempts to access workspace -> 403 Forbidden
    out_access = client.get(f"/api/v1/workspaces/{ws_id}", headers=outsider_hdrs)
    assert out_access.status_code == 403


def test_workspace_member_update_and_removal():
    """Validates member role promotion, demotion, leaving, and removal."""
    _, owner, owner_hdrs = create_user_and_token(f"lead_{uuid.uuid4().hex[:6]}@docmind.ai", "Team Lead")
    _, dev1, dev1_hdrs = create_user_and_token(f"dev1_{uuid.uuid4().hex[:6]}@docmind.ai", "Developer 1")
    _, dev2, dev2_hdrs = create_user_and_token(f"dev2_{uuid.uuid4().hex[:6]}@docmind.ai", "Developer 2")

    ws_id = client.post("/api/v1/workspaces/", json={"name": "Backend Team"}, headers=owner_hdrs).json()["id"]
    client.post(f"/api/v1/workspaces/{ws_id}/members", json={"email": dev1["email"], "role": "member"}, headers=owner_hdrs)
    client.post(f"/api/v1/workspaces/{ws_id}/members", json={"email": dev2["email"], "role": "member"}, headers=owner_hdrs)

    # 1. Owner promotes Dev1 to admin
    promote_res = client.put(f"/api/v1/workspaces/{ws_id}/members/{dev1['id']}", json={"role": "admin"}, headers=owner_hdrs)
    assert promote_res.status_code == 200
    assert promote_res.json()["role"] == "admin"

    # 2. Dev1 (Admin) attempts to demote owner -> 403 Forbidden
    admin_demote_owner = client.put(f"/api/v1/workspaces/{ws_id}/members/{owner['id']}", json={"role": "member"}, headers=dev1_hdrs)
    assert admin_demote_owner.status_code == 403

    # 3. Dev1 (Admin) removes Dev2 (Member) -> 200 OK
    remove_dev2 = client.delete(f"/api/v1/workspaces/{ws_id}/members/{dev2['id']}", headers=dev1_hdrs)
    assert remove_dev2.status_code == 200

    # 4. Dev1 (Admin) leaves workspace voluntarily -> 200 OK
    dev1_leaves = client.delete(f"/api/v1/workspaces/{ws_id}/members/{dev1['id']}", headers=dev1_hdrs)
    assert dev1_leaves.status_code == 200

    # 5. Owner attempts to remove themselves -> 400 Bad Request
    owner_leave = client.delete(f"/api/v1/workspaces/{ws_id}/members/{owner['id']}", headers=owner_hdrs)
    assert owner_leave.status_code == 400

    # 6. Owner deletes workspace -> 200 OK
    del_ws = client.delete(f"/api/v1/workspaces/{ws_id}", headers=owner_hdrs)
    assert del_ws.status_code == 200
