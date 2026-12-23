"""Tests for health check, registration, login, JWT validation, and profile."""

from backend.tests.conftest import auth_headers, register_and_token


def test_health_check(client):
    r = client.get("/health")
    assert r.status_code == 200
    assert r.json()["status"] == "healthy"


def test_register_login_and_me(client):
    token, user = register_and_token(
        client,
        full_name="Dr. Kavitha Nair",
        email="kavitha@college.edu",
        role="teacher",
    )
    assert "password_hash" not in user
    assert user["role"] == "teacher"

    me = client.get("/me", headers=auth_headers(token))
    assert me.status_code == 200
    assert me.json()["email"] == "kavitha@college.edu"

    login = client.post(
        "/login",
        json={"email": "kavitha@college.edu", "password": "StrongPass@123"},
    )
    assert login.status_code == 200
    assert login.json()["access_token"]


def test_duplicate_registration_rejected(client):
    register_and_token(client, full_name="User A", email="dup@college.edu", role="student")
    resp = client.post(
        "/register",
        json={
            "full_name": "User B",
            "email": "DUP@college.edu",
            "password": "StrongPass@123",
            "role": "student",
            "institution": "CSE",
        },
    )
    assert resp.status_code == 409


def test_invalid_login_and_protected_routes(client):
    register_and_token(client, full_name="Stu", email="stu@college.edu", role="student")
    bad = client.post("/login", json={"email": "stu@college.edu", "password": "wrong"})
    assert bad.status_code == 401

    no_tok = client.get("/me")
    assert no_tok.status_code == 401

    bad_tok = client.get("/me", headers={"Authorization": "Bearer not-a-real-jwt"})
    assert bad_tok.status_code == 401


def test_invalid_role_rejected(client):
    resp = client.post(
        "/register",
        json={
            "full_name": "Admin",
            "email": "admin@college.edu",
            "password": "StrongPass@123",
            "role": "superadmin",
            "institution": "CSE",
        },
    )
    assert resp.status_code == 400


def test_expired_jwt_rejected(client):
    from backend.utils.security import create_access_token

    _, user = register_and_token(client, full_name="Expiry Test", email="exp@college.edu", role="student")
    expired_token = create_access_token(user_id=user["id"], role=user["role"], expires_minutes=-5)
    resp = client.get("/me", headers=auth_headers(expired_token))
    assert resp.status_code == 401
    assert "expired" in resp.json()["detail"].lower()
