"""The trained occupancy classifier (Phase 5) applied to parking-space crops."""
from __future__ import annotations

import json
from pathlib import Path

import cv2
import numpy as np
import torch
from PIL import Image

from ..data.transforms import to_array
from ..models import build_model


class OccupancyClassifier:
    """Loads a Phase 5 checkpoint (best.pt format) and classifies BGR crops."""

    def __init__(self, checkpoint: Path, card: Path | None = None, threads: int = 2):
        ck = torch.load(checkpoint, map_location="cpu", weights_only=True)
        self.model_name, self.size = ck["model_name"], int(ck["size"])
        self.model = build_model(self.model_name, self.size, pretrained=False)
        self.model.load_state_dict(ck["model"])
        self.model.eval()
        self.threads = threads
        self.card = json.loads(card.read_text()) if card and card.exists() else {}
        self.version = self.card.get("version", Path(checkpoint).stem)

    def _tensor(self, crops_bgr: list[np.ndarray]) -> torch.Tensor:
        # same path as training: RGB PIL image -> bilinear resize -> ImageNet normalisation
        arrs = [to_array(Image.fromarray(cv2.cvtColor(c, cv2.COLOR_BGR2RGB)).resize((self.size, self.size),
                                                                                    Image.BILINEAR))
                for c in crops_bgr]
        return torch.from_numpy(np.stack(arrs))

    @torch.no_grad()
    def predict_proba(self, crops_bgr: list[np.ndarray], batch_size: int = 64) -> np.ndarray:
        """Probability of 'occupied' for each crop."""
        if not crops_bgr:
            return np.zeros(0, dtype=np.float32)
        torch.set_num_threads(self.threads)
        out = []
        for i in range(0, len(crops_bgr), batch_size):
            logits = self.model(self._tensor(crops_bgr[i:i + batch_size]))
            out.append(torch.softmax(logits, 1)[:, 1].numpy())
        return np.concatenate(out)
