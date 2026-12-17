"""Authentication, password hashing, JWT and brute-force protection."""
import jwt

from app.core.config import get_settings
from app.models import User
from tests.conftest import PASSWORD, login, make_user

REGISTER = {"email": "New.User@Example.com", "password": "Passw0rd!", "full_name": "  New   User ", "phone": "+216 20 123 456"}


def test_register_creates_client_and_returns_token(client, db):
    r = client.post("/api/v1/auth/register", json=REGISTER)
    assert r.status_code == 201, r.text
    body = r.json()
    assert body["token_type"] == "bearer" and body["access_token"]
    assert body["user"]["email"] == "new.user@example.com"  # normalised
    assert body["user"]["full_name"] == "New User"
    assert body["user"]["role"] == "CLIENT"
    assert "password" not in str(body).lower()

    stored = db.query(User).filter_by(email="new.user@example.com").one()
    assert stored.password_hash.startswith("$2b$")  # bcrypt hash, never the plain text
    assert REGISTER["password"] not in stored.password_hash


def test_register_cannot_choose_admin_role(client):
    r = client.post("/api/v1/auth/register", json={**REGISTER, "role": "ADMIN"})
    assert r.status_code == 201
    assert r.json()["user"]["role"] == "CLIENT"


def test_register_duplicate_email_case_insensitive(client):
    assert client.post("/api/v1/auth/register", json=REGISTER).status_code == 201
    r = client.post("/api/v1/auth/register", json={**REGISTER, "email": "NEW.USER@example.com"})
    assert r.status_code == 409


def test_register_validation(client):
    cases = [
        {**REGISTER, "password": "short1"},
        {**REGISTER, "password": "onlyletters"},
        {**REGISTER, "password": "12345678"},
        {**REGISTER, "password": "a1" + "x" * 80},  # > 72 bytes (bcrypt limit)
        {**REGISTER, "email": "not-an-email"},
        {**REGISTER, "full_name": " "},
        {**REGISTER, "phone": "call me"},
    ]
    for payload in cases:
        r = client.post("/api/v1/auth/register", json=payload)
        assert r.status_code == 422, (payload, r.text)
        assert r.json()["detail"]


def test_login_success_and_me(client):
    make_user("john@example.com")
    headers = login(client, "JOHN@example.com")  # e-mail is case-insensitive
    r = client.get("/api/v1/auth/me", headers=headers)
    assert r.status_code == 200
    assert r.json()["email"] == "john@example.com"


def test_login_wrong_password_and_unknown_email_same_error(client):
    make_user("john@example.com")
    r1 = client.post("/api/v1/auth/login", json={"email": "john@example.com", "password": "Wrong123"})
    r2 = client.post("/api/v1/auth/login", json={"email": "ghost@example.com", "password": "Wrong123"})
    assert r1.status_code == r2.status_code == 401
    assert r1.json()["detail"] == r2.json()["detail"]  # no user enumeration


def test_login_throttled_after_5_failures(client):
    make_user("john@example.com")
    for _ in range(5):
        assert client.post("/api/v1/auth/login", json={"email": "john@example.com", "password": "bad"}).status_code == 401
    r = client.post("/api/v1/auth/login", json={"email": "john@example.com", "password": PASSWORD})
    assert r.status_code == 429  # even the right password is refused while blocked
    assert "Retry-After" in r.headers


def test_oauth2_form_login_for_swagger(client):
    make_user("john@example.com")
    r = client.post("/api/v1/auth/token", data={"username": "john@example.com", "password": PASSWORD})
    assert r.status_code == 200 and r.json()["access_token"]


def test_protected_route_requires_valid_token(client):
    assert client.get("/api/v1/auth/me").status_code == 401
    assert client.get("/api/v1/auth/me", headers={"Authorization": "Bearer garbage"}).status_code == 401
    forged = jwt.encode({"sub": "1", "role": "ADMIN", "type": "access", "exp": 9999999999}, "x" * 40, algorithm="HS256")
    assert client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {forged}"}).status_code == 401


def test_expired_token_rejected(client):
    user = make_user("john@example.com")
    expired = jwt.encode(
        {"sub": str(user.id), "role": "CLIENT", "type": "access", "exp": 1},
        get_settings().jwt_secret_key,
        algorithm="HS256",
    )
    assert client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {expired}"}).status_code == 401


def test_deactivated_user_token_stops_working(client, db):
    make_user("john@example.com")
    headers = login(client, "john@example.com")
    db.query(User).filter_by(email="john@example.com").update({"is_active": False})
    db.commit()
    assert client.get("/api/v1/auth/me", headers=headers).status_code == 401
    r = client.post("/api/v1/auth/login", json={"email": "john@example.com", "password": PASSWORD})
    assert r.status_code == 403


def test_profile_update_and_password_change(client, client_headers):
    r = client.patch("/api/v1/users/me", json={"full_name": "Renamed Client", "phone": "+216 99 000 111"}, headers=client_headers)
    assert r.status_code == 200 and r.json()["full_name"] == "Renamed Client"

    r = client.put("/api/v1/users/me/password", json={"current_password": "nope", "new_password": "NewPass123"}, headers=client_headers)
    assert r.status_code == 400
    r = client.put("/api/v1/users/me/password", json={"current_password": PASSWORD, "new_password": "NewPass123"}, headers=client_headers)
    assert r.status_code == 204
    login(client, "client@example.com", "NewPass123")
