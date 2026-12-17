"""Client of the separate AI detection service (ai/service, default :8001).

The backend never runs a model itself: it forwards images and the location's
space outlines, then stores what the service measured. When the service is not
configured or not reachable, callers get AIServiceError — no result is invented.
"""
from __future__ import annotations

import json

import httpx

from app.core.config import get_settings


class AIServiceError(Exception):
    def __init__(self, message: str, status_code: int = 503):
        super().__init__(message)
        self.status_code = status_code


def _client() -> httpx.Client:
    s = get_settings()
    if not s.ai_service_api_key or s.ai_service_api_key == "CHANGE_ME":
        raise AIServiceError("The AI service is not configured (AI_SERVICE_API_KEY in backend/.env)")
    return httpx.Client(base_url=s.ai_service_url, headers={"X-API-Key": s.ai_service_api_key},
                        timeout=s.ai_service_timeout_s)


def _request(method: str, path: str, **kw) -> httpx.Response:
    try:
        with _client() as c:
            r = c.request(method, path, **kw)
    except httpx.TimeoutException:
        raise AIServiceError("The AI service did not answer in time", 504) from None
    except httpx.HTTPError:
        raise AIServiceError("The AI service is not reachable (is it running on "
                             f"{get_settings().ai_service_url}?)") from None
    if r.status_code == 401:
        raise AIServiceError("The AI service rejected the API key (check AI_SERVICE_API_KEY on both sides)")
    if r.status_code >= 400:
        try:
            detail = r.json().get("detail")
        except ValueError:
            detail = None
        # client errors (bad image, bad outline...) are passed on; service failures become 502
        raise AIServiceError(str(detail or f"AI service error {r.status_code}"),
                             r.status_code if r.status_code in (404, 413, 415, 422) else 502)
    return r


def info() -> dict:
    return _request("GET", "/info").json()


def cameras() -> list[dict]:
    return _request("GET", "/cameras").json()


def camera(camera_id: str) -> dict:
    return _request("GET", f"/cameras/{camera_id}").json()


def samples(camera_id: str | None = None) -> list[dict]:
    return _request("GET", "/samples", params={"camera_id": camera_id} if camera_id else None).json()


def sample_image(file: str) -> bytes:
    return _request("GET", f"/samples/{file}").content


def detect(data: bytes, filename: str, content_type: str, spaces: list[dict], method: str) -> dict:
    return _request("POST", "/detect", data={"spaces": json.dumps(spaces), "method": method},
                    files={"file": (filename, data, content_type)}).json()


def forecast_info() -> dict:
    return _request("GET", "/forecast/info").json()


def forecast(series: str, day: str) -> dict:
    return _request("GET", f"/forecast/{series}", params={"date": day}).json()
