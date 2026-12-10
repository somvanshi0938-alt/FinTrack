"""Authentication, token rotation, RBAC, IDOR isolation, SQLi, and upload security tests."""

from app.core.security import hash_password, sanitize_csv_cell
from app.models.user import User, UserPreference
from tests.conftest import auth_headers, register_user


def test_register_cannot_escalate_role_and_rotates_refresh_tokens(client):
    reg = client.post(
        "/api/v1/auth/register",
        json={
            "email": "attacker@example.com",
            "full_name": "Attacker",
            "password": "Password@123",
            "role": "admin",
        },
    )
    assert reg.status_code == 201
    data = reg.json()
    assert data["user"]["role"] == "standard"

    # Refresh token rotation works once; reusing old refresh token revokes session
    refresh_1 = data["refresh_token"]
    r_ok = client.post("/api/v1/auth/refresh", json={"refresh_token": refresh_1})
    assert r_ok.status_code == 200
    new_access = r_ok.json()["access_token"]

    r_reuse = client.post("/api/v1/auth/refresh", json={"refresh_token": refresh_1})
    assert r_reuse.status_code == 401

    # Session revoked -> access token rejected
    me_resp = client.get("/api/v1/auth/me", headers=auth_headers(new_access))
    assert me_resp.status_code == 401


def test_logout_revokes_session(client):
    data = register_user(client, "logout@example.com")
    headers = auth_headers(data["access_token"])
    out = client.post("/api/v1/auth/logout", json={"refresh_token": data["refresh_token"]}, headers=headers)
    assert out.status_code == 204
    assert client.get("/api/v1/auth/me", headers=headers).status_code == 401


def test_cross_user_isolation_idor(client):
    user_a = register_user(client, "alice@example.com", name="Alice")
    user_b = register_user(client, "bob@example.com", name="Bob")
    h_a = auth_headers(user_a["access_token"])
    h_b = auth_headers(user_b["access_token"])

    acc_a = client.post(
        "/api/v1/accounts",
        json={"name": "Alice HDFC", "account_type": "bank", "currency": "INR", "opening_balance": "10000.00"},
        headers=h_a,
    ).json()

    tx_a = client.post(
        "/api/v1/transactions",
        json={
            "account_id": acc_a["id"],
            "amount": "500.00",
            "transaction_type": "expense",
            "description": "Swiggy lunch",
            "transaction_date": "2026-11-10T10:00:00Z",
        },
        headers=h_a,
    ).json()

    # User B cannot read, mutate, or delete User A's account or transaction
    assert client.get(f"/api/v1/accounts/{acc_a['id']}/statement", headers=h_b).status_code == 404
    assert client.patch(f"/api/v1/accounts/{acc_a['id']}", json={"name": "Hacked"}, headers=h_b).status_code == 404
    assert client.patch(f"/api/v1/transactions/{tx_a['id']}", json={"amount": "1.00"}, headers=h_b).status_code == 404
    assert client.delete(f"/api/v1/transactions/{tx_a['id']}", headers=h_b).status_code == 404
    assert client.get("/api/v1/transactions", headers=h_b).json()["total"] == 0


def test_demo_user_readonly_and_admin_rbac(client, db_session):
    demo = User(
        email="demo_user@example.com",
        full_name="Demo Viewer",
        password_hash=hash_password("DemoPass@123"),
        role="demo",
    )
    admin = User(
        email="admin_user@example.com",
        full_name="Admin",
        password_hash=hash_password("AdminPass@123"),
        role="admin",
    )
    db_session.add_all([demo, admin])
    db_session.flush()
    db_session.add_all([UserPreference(user_id=demo.id), UserPreference(user_id=admin.id)])
    db_session.commit()

    demo_tok = client.post("/api/v1/auth/login", json={"email": "demo_user@example.com", "password": "DemoPass@123"}).json()["access_token"]
    admin_tok = client.post("/api/v1/auth/login", json={"email": "admin_user@example.com", "password": "AdminPass@123"}).json()["access_token"]

    # Demo user can read dashboard, cannot create accounts
    assert client.get("/api/v1/dashboard", headers=auth_headers(demo_tok)).status_code == 200
    assert client.post(
        "/api/v1/accounts",
        json={"name": "Blocked", "account_type": "bank", "opening_balance": "100.00"},
        headers=auth_headers(demo_tok),
    ).status_code == 403

    # Demo user cannot hit admin endpoints
    assert client.get("/api/v1/admin/users", headers=auth_headers(demo_tok)).status_code == 403
    # Admin can inspect system health and users (no private transaction payloads exposed)
    admin_users = client.get("/api/v1/admin/users", headers=auth_headers(admin_tok))
    assert admin_users.status_code == 200
    assert client.get("/api/v1/admin/system-health", headers=auth_headers(admin_tok)).status_code == 200


def test_sql_injection_search_and_malicious_file_upload(client):
    user = register_user(client, "sec@example.com")
    headers = auth_headers(user["access_token"])

    # SQL injection string in search should safely return 200 with 0 results
    sqli = client.get("/api/v1/transactions?search=' OR 1=1; DROP TABLE transactions; --", headers=headers)
    assert sqli.status_code == 200
    assert sqli.json()["total"] == 0

    # Malicious non-CSV extension rejected
    acc = client.post(
        "/api/v1/accounts",
        json={"name": "Bank", "account_type": "bank", "opening_balance": "1000.00"},
        headers=headers,
    ).json()
    bad_upload = client.post(
        "/api/v1/imports",
        data={"account_id": acc["id"], "column_mapping": "{}"},
        files={"file": ("malware.exe", b"MZ\x90\x00", "application/octet-stream")},
        headers=headers,
    )
    assert bad_upload.status_code == 400


def test_csv_formula_injection_neutralization():
    assert sanitize_csv_cell("=CMD('calc')") == "'=CMD('calc')"
    assert sanitize_csv_cell("+1234") == "'+1234"
    assert sanitize_csv_cell("@SUM(A1:A2)") == "'@SUM(A1:A2)"
    assert sanitize_csv_cell("Normal Merchant") == "Normal Merchant"
