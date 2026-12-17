# REST API: conventions and examples

This page explains how to use the API. The complete list of endpoints, with
every parameter, body and response schema, is generated from the code in
[API_REFERENCE.md](API_REFERENCE.md). The raw OpenAPI 3 schemas are in
[`api/`](api/). A running backend also serves the API interactively:

* Swagger UI: http://localhost:8000/docs (log in with the **Authorize** button: e-mail as username)
* ReDoc: http://localhost:8000/redoc
* AI service, for development only: http://localhost:8001/docs

The example responses below were recorded from the running application, then shortened.

## Basics

| | |
|---|---|
| Base URL | `http://localhost:8000/api/v1`. In development, the frontend calls `/api/v1` on its own origin and Vite forwards it |
| Format | JSON in and out (UTF-8); image uploads use `multipart/form-data` |
| Authentication | `Authorization: Bearer <access_token>`, from `POST /auth/login` or `POST /auth/register`; tokens last 60 minutes |
| Roles | `CLIENT` (self-registered) and `ADMIN`. The reference marks each endpoint **public**, **signed in** or **ADMIN** |
| Dates and times | ISO 8601 **with an offset** (`2026-12-18T10:00:00+01:00` or `…Z`). Times without an offset are rejected (422). Responses use the application time zone (`APP_TIMEZONE`, Africa/Tunis). Opening hours, the booking day and forecast slots are local clock times in that zone |
| Money | decimal strings with 2 decimals (`"5.00"`), in the local currency (TND) |
| Pagination | list endpoints that can grow return `{"items": [...], "total", "limit", "offset"}`; `limit` is 1–100 (default 20) |
| Health | `GET /health` (outside `/api/v1`): `{"status": "ok", "database": "ok"}`, or 503 when the database is unreachable |

## Errors

Every error has the same shape: a `detail` message for people, plus a per-field
list for validation errors.

```json
{ "detail": "this parking space is already reserved during that period" }
```

```json
{
  "detail": "Invalid input",
  "errors": [
    { "field": "start_time", "message": "Input should have timezone info" },
    { "field": "end_time", "message": "Input should be a valid datetime or date, input is too short" }
  ]
}
```

| Status | Meaning in this API |
|---|---|
| 400 | wrong current password (password change) |
| 401 | missing, invalid or expired token; wrong e-mail or password. The AI service also returns 401 for a wrong key |
| 403 | authenticated but not allowed: not an administrator, account deactivated, or a client cancelling a reservation that has already started |
| 404 | not found. This includes **someone else's** reservation or vehicle, so they are not revealed |
| 409 | conflicts with existing data: duplicate e-mail, plate, name or space code; overlapping booking; deleting something that has reservations; a forbidden status change |
| 413 / 415 | upload too large / unsupported file type |
| 422 | invalid input (see `errors`), or a booking rule broken: in the past, more than 30 days ahead, under 15 minutes, over 24 hours, outside opening hours, space out of service |
| 429 | too many failed logins (5 within 15 minutes for the same address and e-mail); see the `Retry-After` header |
| 502 / 503 / 504 | the AI service failed, is unreachable or not configured, or did not answer in time. The message says which. No AI result is ever invented |

## Examples

The examples use `curl`; in PowerShell, type `curl.exe`. `$TOKEN` stands for an
access token.

### Register or log in

```bash
curl -X POST http://localhost:8000/api/v1/auth/register \
  -H "Content-Type: application/json" \
  -d '{"email": "driver@example.com", "password": "Secret123", "full_name": "A Driver"}'
```

`201`:

```json
{
  "access_token": "eyJhbGciOi…",
  "token_type": "bearer",
  "expires_in": 3600,
  "user": { "id": 37, "email": "driver@example.com", "full_name": "A Driver", "phone": null,
            "role": "CLIENT", "is_active": true, "created_at": "2026-12-16T21:44:20.644698+01:00" }
}
```

`POST /auth/login` takes `{"email", "password"}` and returns the same shape. A
wrong password gives `401 {"detail": "Incorrect email or password"}`. Passwords
need at least 8 characters, with a letter and a digit.

### Find car parks near a position

```bash
curl "http://localhost:8000/api/v1/locations?lat=35.77&lng=10.82&only_available=true"
```

The list is sorted by distance. Each item carries live availability:

```json
{
  "id": 1, "name": "Parking Centre-Ville", "city": "Monastir", "hourly_rate": "1.50",
  "is_24h": false, "opening_time": "07:00:00", "closing_time": "22:00:00", "camera_id": null,
  "availability": { "total_spaces": 40, "free_spaces": 38, "occupied_spaces": 0,
                    "reserved_spaces": 2, "out_of_service": 0, "occupancy_rate": 0.05 },
  "distance_km": 0.65,
  "is_open_now": true
}
```

### Book a space

1. See which spaces are free for the period:

   ```bash
   curl "http://localhost:8000/api/v1/locations/2/spaces?start=2026-12-18T10:00:00%2B01:00&end=2026-12-18T12:00:00%2B01:00"
   ```

   You get every space with `is_available` for that window. Write `+` as `%2B`
   in a query string.

2. Get the price, if you want it. Every started hour is billed:
   `GET /locations/2/quote?start=…&end=…` →
   `{"hours": 2.0, "billed_hours": 2, "hourly_rate": "2.50", "total_price": "5.00"}`.

3. Reserve:

   ```bash
   curl -X POST http://localhost:8000/api/v1/reservations \
     -H "Authorization: Bearer $TOKEN" -H "Content-Type: application/json" \
     -d '{"space_id": 41, "start_time": "2026-12-18T10:00:00+01:00", "end_time": "2026-12-18T12:00:00+01:00"}'
   ```

   `201`:

   ```json
   {
     "id": 2839, "status": "CONFIRMED", "total_price": "5.00",
     "start_time": "2026-12-18T10:00:00+01:00", "end_time": "2026-12-18T12:00:00+01:00",
     "space": { "id": 41, "code": "M-01", "level": 0, "space_type": "STANDARD" },
     "location": { "id": 2, "name": "Parking Marina", "city": "Monastir", "latitude": 35.779, "longitude": 10.833 }
   }
   ```

   Booking the same space for an overlapping period gives
   `409 {"detail": "this parking space is already reserved during that period"}`.
   A PostgreSQL exclusion constraint enforces this, so it holds even for
   simultaneous requests.

4. Follow and cancel the booking:
   * `GET /reservations/me/current` returns the booking in progress, or else the next one (`null` if none).
   * `GET /reservations/me` returns your history (paginated).
   * `POST /reservations/2839/cancel` returns `{"status": "CANCELLED", "cancelled_at": "…"}`.

A reservation's status moves from CONFIRMED to ACTIVE when it starts, and to
COMPLETED when it ends. The database function `fn_refresh_reservation_statuses()`
makes these changes before the API reads reservations.

### Get recommendations

```bash
curl "http://localhost:8000/api/v1/recommendations?lat=35.77&lng=10.82&limit=1"
```

```json
{
  "at": "2026-12-16T20:44:21.556808Z",
  "weights_requested": { "distance": 0.4, "free_now": 0.3, "price": 0.15, "predicted": 0.15 },
  "formula": "score = Σ weight × component / Σ weights of the components available for that car park; …",
  "items": [{
    "rank": 1, "location_id": 3, "name": "Parking Gare", "score": 0.8386,
    "distance_km": 0.75, "free_spaces": 29, "total_spaces": 32, "hourly_rate": "1.00", "predicted_rate": null,
    "components": {
      "distance":  { "value": 0.7273, "weight": 0.4706, "detail": "0.75 km away" },
      "free_now":  { "value": 0.9062, "weight": 0.3529, "detail": "29 of 32 spaces free now" },
      "price":     { "value": 1.0,    "weight": 0.1765, "detail": "1.00 per hour" },
      "predicted": { "value": null,   "weight": 0.0,    "detail": "no prediction for this car park at that time" }
    },
    "missing": ["predicted"]
  }]
}
```

* **Score:** `score = Σ weight × value`, using the weights actually applied. Here
  0.4706 × 0.7273 + 0.3529 × 0.9062 + 0.1765 × 1.0 = 0.8386.
* **Missing parts:** this car park has no forecast, so `predicted` is missing.
  The requested weights of the other three (0.4, 0.3, 0.15) were divided by their
  sum (0.85).
* **Parameters:** change the priorities with `w_distance`, `w_free_now`,
  `w_price` and `w_predicted` (each 0–1, at least one above 0). Ask for a later
  arrival with `at`. Without `lat`/`lng`, distance is left out.

### Get an occupancy forecast

```bash
curl "http://localhost:8000/api/v1/locations/14/forecast?date=2026-12-17"
```

```json
{
  "location_id": 14, "date": "2026-12-17", "available": true,
  "series": "pklot-ufpr05", "day_type": "weekday",
  "model": "B1 car park × day type × slot", "model_version": "phase7-v1", "total_spaces": 40,
  "points": [
    { "time": "10:00", "target_time": "2026-12-17T10:00:00+01:00", "predicted_rate": 0.9878, "predicted_free": 0 },
    { "time": "10:30", "target_time": "2026-12-17T10:30:00+01:00", "predicted_rate": 0.9838, "predicted_free": 1 }
  ]
}
```

A car park without recorded history answers `200` with `"available": false` and
a `reason`; it never returns an invented curve.

### Run an AI detection (administrator)

```bash
# on a real test-day sample of the location's camera (ids from GET /ai/samples?location_id=14)
curl -X POST http://localhost:8000/api/v1/ai/detections -H "Authorization: Bearer $ADMIN_TOKEN" \
  -F location_id=14 -F method=classifier -F sample_id=pklot-ufpr05/2013-03-13_07_05_01 -F apply_to_spaces=true

# on your own image or video
curl -X POST http://localhost:8000/api/v1/ai/detections -H "Authorization: Bearer $ADMIN_TOKEN" \
  -F location_id=14 -F method=yolo -F "file=@lot.jpg;type=image/jpeg"
```

**Response (`201`):** the stored run, with:
* `total_spaces`, `occupied_count`, `free_count` and `occupancy_rate`;
* the model name and version, and `inference_ms`;
* `results.spaces[]`: one entry per space, with its code, `occupied` and `score`;
* `results.agreement`, on a sample only: the comparison with the official labels.

**Annotated image:** `GET /ai/detections/{id}/image?kind=annotated`.

`method=classifier` uses the model trained in this project; `method=yolo` uses
COCO-pretrained YOLO11, which is reported as `"trained_by_us": false`.

## The AI service (internal)

The backend talks to the AI service on port 8001; browsers never reach it. Its
endpoints are listed at the end of [API_REFERENCE.md](API_REFERENCE.md). Every
call except `/health` must send `X-API-Key`, whose value is `AI_SERVICE_API_KEY`,
identical in `backend/.env` and `ai/.env`. The client is
`backend/app/services/ai_client.py`.

## Keeping the reference up to date

`API_REFERENCE.md`, `api/backend-openapi.json` and `api/ai-service-openapi.json`
are generated:

```bash
python docs/tools/build_api_docs.py
```

`backend/tests/test_api_docs.py` and `ai/tests/test_api_docs.py` fail when an
endpoint changes without the reference being regenerated, or when an endpoint
has no description.
