# Architecture

## Components

```mermaid
flowchart TB
  subgraph Client [Browser]
    UI["React SPA (Vite)<br/>pages · components · route guards<br/>Axios client (JWT) · Recharts · Leaflet"]
  end
  subgraph Backend ["backend/ — FastAPI :8000"]
    R["Routers /api/v1<br/>auth · users · vehicles · locations · spaces<br/>reservations · stats · detections · predictions"]
    D["Dependencies<br/>JWT → current user · require_admin"]
    S["Services<br/>reservations · availability · ai_client · forecast"]
    M["SQLAlchemy models · Pydantic schemas"]
    R --> D --> S --> M
  end
  subgraph Data ["PostgreSQL"]
    T[(8 tables)]
    V["views · function · triggers"]
  end
  subgraph AI ["ai/ — AI service :8001 (separate process)"]
    E["FastAPI endpoints<br/>/detect · /cameras · /samples · /forecast"]
    P["inference pipeline<br/>OpenCV crops → classifier<br/>or YOLO boxes → coverage"]
    F["Forecaster"]
    E --> P
    E --> F
  end
  UI -- "HTTPS/JSON, Bearer token" --> R
  M -- "role smart_parking_app" --> T
  S -- "HTTP + X-API-Key" --> E
```

| Component | Responsibility | Does not |
|---|---|---|
| **Frontend** (`frontend/`) | Screens for clients and administrators; form validation for quick feedback; charts and maps | decide anything: every rule is enforced again by the API |
| **Backend** (`backend/`) | Authentication, authorisation, validation, booking rules, statistics, storage of AI results, recommendations | run AI models |
| **Database** | Storage, and the integrity rules no client can bypass: constraints, exclusion constraint, triggers; availability and revenue views | — |
| **AI service** (`ai/service/`) | Runs the models: space occupancy from images or videos, day forecasts | keep state about the application. It only knows camera layouts, sample images and its models |
| **AI module** (`ai/smartpark_ai/`) | Offline: dataset preparation, training, evaluation, reports, packaging of the models used by the service | — |

### Why the AI service is separate

* **Separate dependencies.** PyTorch, OpenCV and Ultralytics (about 1.2 GB) stay
  out of the web backend.
* **Isolated failures.** A crashed or slow model never takes the booking system
  down: the backend reports *AI service offline*, and every other feature keeps
  working.
* **Bounded resources.** The service runs one inference at a time (a lock) and
  limits upload sizes. On a small machine, RAM use stays predictable.
* **Explicit trust.** The backend authenticates to it with a shared secret
  (`X-API-Key`). The browser never talks to it, so model endpoints cannot be
  called from outside.

## Main flows

### Booking

```mermaid
sequenceDiagram
  participant U as Client (browser)
  participant API as Backend
  participant DB as PostgreSQL
  U->>API: GET /locations/{id}/spaces?start&end
  API->>DB: fn_refresh_reservation_statuses(); spaces + overlapping bookings
  API-->>U: each space with is_available
  U->>API: POST /reservations {space, start, end} + JWT
  API->>API: rules: window, opening hours, 15 min–24 h, ≤ 30 days ahead, vehicle
  API->>DB: INSERT reservation (status CONFIRMED, price fixed)
  DB->>DB: trigger: space bookable? · exclusion constraint: no overlap
  DB->>DB: trigger: occupancy snapshot
  alt another booking won the race
    DB-->>API: exclusion violation
    API-->>U: 409 already reserved during that period
  else
    API-->>U: 201 reservation
  end
```

Statuses change lazily. Before reading reservations, the API calls
`fn_refresh_reservation_statuses()`, which turns CONFIRMED into ACTIVE and then
COMPLETED according to the clock. No background scheduler is needed.

### AI detection

1. An administrator chooses a car park and either a real test-day sample image
   from its camera, or an uploaded image or video.
2. **Backend:** it sends the file and the outlines of the car park's in-service
   spaces to `POST /detect` on the AI service.
3. **AI service, method `classifier`:** each space is cut out of the image (an
   OpenCV perspective warp following PKLot's own patch rule) and classified by the
   MobileNetV3-Small trained in this project.
4. **AI service, method `yolo`:** COCO-pretrained YOLO11 finds the vehicles, and a
   space is occupied when one vehicle box covers enough of it. For a video,
   evenly spaced frames are analysed.
5. **Result:** the service returns the counts, the per-space results and an
   annotated image.
6. **Backend:** it stores the run (`detection_runs`) and the images (`backend/media/`).
   On a sample image, it compares the result with the official labels. If asked,
   it updates the live status of each space and records an occupancy snapshot
   (source `AI_DETECTION`).

### Forecast and recommendation

* **Forecasts:**
  * `GET /locations/{id}/forecast?date=` asks the AI service for the day profile,
    but only when the car park's `camera_id` is one of the forecaster's recorded
    car parks.
  * It converts the predicted rates into predicted free spaces, using the car
    park's current capacity.
  * It stores the result in `ai_predictions`, one row per car park, slot and model
    version, updated on repeat.
* **Recommendations (`GET /recommendations`):**
  * Candidates are the active car parks that are open at the arrival time.
  * Each candidate gets 4 components in [0, 1]: distance, free spaces now, price
    relative to the cheapest, and 1 − the predicted occupancy at that time.
  * The score is the weighted mean over the components that are available.
  * The response includes every component, its detail and the weights used, which
    the UI shows under "Why?".

## Backend structure

```
app/
  main.py          FastAPI app, CORS, uniform error handlers ({"detail": ...}), /health
  api/v1/          one router per resource: HTTP only (parse, authorise, call services, shape the response)
  core/            config (pydantic-settings, reads .env), security (bcrypt, JWT), deps (current user, require_admin), login throttle
  services/        business rules: reservations (pricing, validation, life cycle), availability (views, haversine, opening hours),
                   ai_client (the only code that talks to the AI service), forecast (series mapping, storage)
  models/          SQLAlchemy 2 typed models — the source of the migrations
  schemas/         Pydantic models: every request body and response, with validation
  db/              engine and session (one session per request, via a dependency)
```

* **Errors.** Services raise domain errors (`NotFound`, `Conflict`, `Forbidden`,
  `BusinessRuleViolation`). One handler turns them into 404, 409, 403 or 422 with
  a readable message. Database integrity errors become 409, and an unreachable
  database becomes 503.
* **Authentication.** JWT (HS256) carrying the user id and role. On every request
  the user is reloaded from the database, so a deactivated account or a demoted
  administrator loses access at once, even with a token that has not expired.

## Frontend structure

```
src/
  api/          client.js (Axios: base URL, attaches the token, readable error messages, "auth:expired" on 401)
                endpoints.js (one function per API endpoint)
  context/      AuthContext (session, token in localStorage), ToastContext
  routes/       guards: ProtectedRoute, AdminRoute, GuestRoute
  pages/        public/ (landing, login, register), client/ (find, detail+booking, current, history, profile),
                admin/ (dashboard, live monitor, locations, spaces, reservations, users, AI detection, predictions)
  components/   ui/ (buttons, fields, cards, modal, states), layout/, parking/ (map, cards, space grid, forecast,
                recommendations), booking/, charts/ (Recharts wrappers with table views), ai/, admin/
  hooks/        useAsync (loading / error / reload, no stale responses), useDebounced, useInterval, useBlobUrl
  utils/        format (money, distance), datetime (time zone aware: opening hours are in Africa/Tunis), forecast
```

* Heavier pages (map, admin) are code-split with `React.lazy`.
* Every data view has loading, empty and error states.
* Live views refresh every 30 seconds without blanking the page.
* **Charts** use one colour per meaning, validated for colour-vision deficiency.
  Each has a hover tooltip and a table view.
* **Responsive.** The end-to-end test checks the landing, find-parking, admin
  dashboard, reservations, AI detection and predictions pages at 390 px wide: no
  horizontal overflow.

## Deployment notes

The three programs are ordinary processes:

* **Frontend:** a static build (`npm run build`), served by any web server.
* **Backend:** uvicorn behind a reverse proxy with HTTPS, configured by
  `backend/.env`.
* **AI service:** uvicorn on a private address only reachable from the backend.

PostgreSQL needs the `btree_gist` extension, which the setup script enables.
Uploaded and annotated images go to `backend/media/`; back that folder up with
the database.
