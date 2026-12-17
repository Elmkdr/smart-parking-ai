"""Role-based access control and user administration."""
import pytest

from tests.conftest import login, make_user

ADMIN_ONLY = [
    ("get", "/api/v1/users"),
    ("get", "/api/v1/reservations"),
    ("get", "/api/v1/stats/overview"),
    ("get", "/api/v1/stats/revenue"),
    ("get", "/api/v1/stats/locations"),
    ("get", "/api/v1/stats/occupancy"),
    ("get", "/api/v1/stats/activity"),
    ("post", "/api/v1/locations"),
    ("patch", "/api/v1/locations/1"),
    ("delete", "/api/v1/locations/1"),
    ("post", "/api/v1/locations/1/spaces"),
    ("patch", "/api/v1/spaces/1"),
    ("delete", "/api/v1/spaces/1"),
    ("patch", "/api/v1/users/1"),
    ("patch", "/api/v1/reservations/1/status"),
]


@pytest.mark.parametrize("method,url", ADMIN_ONLY)
def test_client_forbidden_on_admin_endpoints(client, client_headers, method, url):
    r = client.request(method, url, headers=client_headers, json={})
    assert r.status_code == 403, (method, url, r.status_code)


@pytest.mark.parametrize("method,url", ADMIN_ONLY)
def test_anonymous_unauthorized_on_admin_endpoints(client, method, url):
    r = client.request(method, url, json={})
    assert r.status_code == 401, (method, url, r.status_code)


def test_public_endpoints_need_no_token(client, location):
    assert client.get("/api/v1/locations").status_code == 200
    assert client.get(f"/api/v1/locations/{location['id']}").status_code == 200
    assert client.get(f"/api/v1/locations/{location['id']}/spaces").status_code == 200
    assert client.get("/health").json() == {"status": "ok", "database": "ok"}


def test_admin_lists_and_searches_users(client, admin_headers, client_headers, other_client_headers):
    r = client.get("/api/v1/users", headers=admin_headers)
    assert r.status_code == 200
    assert r.json()["total"] == 3
    r = client.get("/api/v1/users", params={"q": "two"}, headers=admin_headers)
    assert [u["email"] for u in r.json()["items"]] == ["other@example.com"]
    r = client.get("/api/v1/users", params={"role": "ADMIN"}, headers=admin_headers)
    assert r.json()["total"] == 1


def test_admin_promotes_client_role_takes_effect_immediately(client, admin_headers, db):
    user = make_user("promo@example.com")
    headers = login(client, "promo@example.com")
    assert client.get("/api/v1/stats/overview", headers=headers).status_code == 403
    r = client.patch(f"/api/v1/users/{user.id}", json={"role": "ADMIN"}, headers=admin_headers)
    assert r.status_code == 200 and r.json()["role"] == "ADMIN"
    # same token, role re-read from the database
    assert client.get("/api/v1/stats/overview", headers=headers).status_code == 200


def test_admin_cannot_lock_themselves_out(client, admin_headers):
    me = client.get("/api/v1/auth/me", headers=admin_headers).json()
    assert client.patch(f"/api/v1/users/{me['id']}", json={"role": "CLIENT"}, headers=admin_headers).status_code == 409
    assert client.patch(f"/api/v1/users/{me['id']}", json={"is_active": False}, headers=admin_headers).status_code == 409
    assert client.delete(f"/api/v1/users/{me['id']}", headers=admin_headers).status_code == 409


def test_admin_deletes_user_without_reservations(client, admin_headers):
    user = make_user("bye@example.com")
    assert client.delete(f"/api/v1/users/{user.id}", headers=admin_headers).status_code == 204
    assert client.get(f"/api/v1/users/{user.id}", headers=admin_headers).status_code == 404
