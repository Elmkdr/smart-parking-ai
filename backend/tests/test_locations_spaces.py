"""Parking locations and spaces: CRUD, validation, search, availability."""

BASE = {
    "name": "Lot",
    "address": "Somewhere 1",
    "city": "Sousse",
    "latitude": 35.83,
    "longitude": 10.64,
    "hourly_rate": "1.50",
}


def test_create_location_validation(client, admin_headers):
    bad = [
        {**BASE, "latitude": 91},
        {**BASE, "hourly_rate": "-1"},
        {**BASE, "is_24h": False},  # hours missing
        {**BASE, "opening_time": "20:00", "closing_time": "08:00"},  # closes before it opens
        {**BASE, "name": "x"},
    ]
    for payload in bad:
        r = client.post("/api/v1/locations", json=payload, headers=admin_headers)
        assert r.status_code == 422, (payload, r.text)


def test_location_crud(client, admin_headers):
    r = client.post("/api/v1/locations", json={**BASE, "opening_time": "08:00", "closing_time": "20:00"}, headers=admin_headers)
    assert r.status_code == 201, r.text
    loc_id = r.json()["id"]
    assert client.post("/api/v1/locations", json={**BASE, "is_24h": True}, headers=admin_headers).status_code == 409

    r = client.patch(f"/api/v1/locations/{loc_id}", json={"hourly_rate": "3.00", "is_24h": True}, headers=admin_headers)
    assert r.status_code == 200
    assert r.json()["hourly_rate"] == "3.00" and r.json()["opening_time"] is None

    r = client.patch(f"/api/v1/locations/{loc_id}", json={"is_24h": False}, headers=admin_headers)
    assert r.status_code == 422  # would leave the location without opening hours

    assert client.delete(f"/api/v1/locations/{loc_id}", headers=admin_headers).status_code == 204
    assert client.get(f"/api/v1/locations/{loc_id}").status_code == 404


def test_inactive_location_hidden_from_public_list(client, admin_headers, location):
    client.patch(f"/api/v1/locations/{location['id']}", json={"is_active": False}, headers=admin_headers)
    assert client.get("/api/v1/locations").json() == []
    r = client.get("/api/v1/locations", params={"include_inactive": True})
    assert len(r.json()) == 1


def test_search_and_distance_sorting(client, admin_headers, location):
    client.post("/api/v1/locations", json={**BASE, "name": "Far Away Lot", "is_24h": True}, headers=admin_headers)
    assert [l["name"] for l in client.get("/api/v1/locations", params={"q": "far"}).json()] == ["Far Away Lot"]
    assert [l["name"] for l in client.get("/api/v1/locations", params={"q": "monastir"}).json()] == ["Test Parking"]

    # user standing next to the Sousse lot
    r = client.get("/api/v1/locations", params={"lat": 35.83, "lng": 10.64}).json()
    assert [l["name"] for l in r] == ["Far Away Lot", "Test Parking"]
    assert r[0]["distance_km"] < 0.1 and 15 < r[1]["distance_km"] < 25
    r = client.get("/api/v1/locations", params={"lat": 35.83, "lng": 10.64, "max_distance_km": 5}).json()
    assert len(r) == 1


def test_availability_counts(client, admin_headers, location):
    s1, s2, s3 = location["spaces"]
    client.patch(f"/api/v1/spaces/{s1['id']}", json={"status": "OCCUPIED"}, headers=admin_headers)
    client.patch(f"/api/v1/spaces/{s2['id']}", json={"status": "OUT_OF_SERVICE"}, headers=admin_headers)
    a = client.get(f"/api/v1/locations/{location['id']}").json()["availability"]
    assert a == {
        "total_spaces": 2,  # out-of-service spaces are not counted as capacity
        "free_spaces": 1,
        "occupied_spaces": 1,
        "reserved_spaces": 0,
        "out_of_service": 1,
        "occupancy_rate": 0.5,
    }


def test_spaces_bulk_codes_and_duplicates(client, admin_headers, location):
    assert [s["code"] for s in location["spaces"]] == ["S-01", "S-02", "S-03"]
    r = client.post(f"/api/v1/locations/{location['id']}/spaces", json={"code": "S-01"}, headers=admin_headers)
    assert r.status_code == 409
    r = client.post(
        f"/api/v1/locations/{location['id']}/spaces",
        json={"code": "EV-1", "space_type": "EV", "polygon": [[0.1, 0.1], [0.2, 0.1], [0.2, 0.3]]},
        headers=admin_headers,
    )
    assert r.status_code == 201 and r.json()["space_type"] == "EV"
    r = client.post(
        f"/api/v1/locations/{location['id']}/spaces",
        json={"code": "BAD", "polygon": [[0.1, 0.1], [2, 0.1], [0.2, 0.3]]},
        headers=admin_headers,
    )
    assert r.status_code == 422  # polygon must be normalised


def test_space_update_and_delete(client, admin_headers, location):
    sid = location["spaces"][0]["id"]
    r = client.patch(f"/api/v1/spaces/{sid}", json={"status": "OCCUPIED", "level": 1}, headers=admin_headers)
    assert r.status_code == 200 and r.json()["status"] == "OCCUPIED" and r.json()["level"] == 1
    r = client.patch(f"/api/v1/spaces/{sid}", json={"code": "S-02"}, headers=admin_headers)
    assert r.status_code == 409
    assert client.delete(f"/api/v1/spaces/{sid}", headers=admin_headers).status_code == 204
    assert client.get(f"/api/v1/spaces/{sid}").status_code == 404
