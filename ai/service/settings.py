"""AI service settings: environment variables, or ai/.env (never committed; see .env.example)."""
from __future__ import annotations

import json
import os
from dataclasses import dataclass, field
from pathlib import Path

AI_ROOT = Path(__file__).resolve().parents[1]
MODELS = AI_ROOT / "models"
ASSETS = Path(__file__).resolve().parent / "assets"


def _read_env_file(path: Path) -> dict[str, str]:
    out = {}
    if path.exists():
        for line in path.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                k, v = line.split("=", 1)
                out[k.strip()] = v.strip().strip('"').strip("'")
    return out


def _yolo_defaults() -> dict:
    """The configuration chosen on validation days (Phase 6), if that evaluation was run."""
    p = MODELS / "yolo_config.json"
    if p.exists():
        return json.loads(p.read_text())
    return {"weights": "yolo11n.pt", "imgsz": 640, "conf": 0.25, "min_coverage": 0.3,
            "selected_on": "library defaults — not validated"}


@dataclass
class Settings:
    api_key: str
    classifier_path: Path = MODELS / "occupancy_mobilenet_v3_small.pt"
    classifier_card: Path = MODELS / "occupancy_mobilenet_v3_small.json"
    yolo: dict = field(default_factory=_yolo_defaults)
    threads: int = 2
    max_image_mb: float = 10
    max_video_mb: float = 50
    video_frames: int = 6

    @classmethod
    def load(cls) -> "Settings":
        env = {**_read_env_file(AI_ROOT / ".env"), **os.environ}
        key = env.get("AI_SERVICE_API_KEY", "")
        if len(key) < 24 or key == "CHANGE_ME":
            raise RuntimeError("AI_SERVICE_API_KEY is missing or too short (set it in ai/.env, min. 24 characters)")
        return cls(api_key=key, threads=int(env.get("AI_THREADS", 2)),
                   max_image_mb=float(env.get("AI_MAX_IMAGE_MB", 10)),
                   max_video_mb=float(env.get("AI_MAX_VIDEO_MB", 50)))
