"""Patch preprocessing (PIL + numpy only; the same code is used for training and inference).

eval : decode → RGB → resize to size×size → float32 CHW, ImageNet mean/std
train: + random horizontal flip, small rotation (±10°), random crop (85-100 %
       of the side) and brightness / contrast jitter (±25 %) — mimics the
       viewpoint jitter and lighting / weather changes between days.
"""
from __future__ import annotations

import io

import numpy as np
from PIL import Image, ImageEnhance

MEAN = np.array([0.485, 0.456, 0.406], dtype=np.float32)
STD = np.array([0.229, 0.224, 0.225], dtype=np.float32)


def decode(data: bytes) -> Image.Image:
    with Image.open(io.BytesIO(data)) as im:
        return im.convert("RGB")


def to_array(img: Image.Image) -> np.ndarray:
    a = np.asarray(img, dtype=np.float32) / 255.0
    return ((a - MEAN) / STD).transpose(2, 0, 1).copy()


class Preprocess:
    def __init__(self, size: int = 128, train: bool = False):
        self.size, self.train = size, train

    def __call__(self, data: bytes, rng: np.random.Generator | None = None) -> np.ndarray:
        img = decode(data)
        if self.train:
            rng = rng or np.random.default_rng()
            img = self._augment(img, rng)
        return to_array(img.resize((self.size, self.size), Image.BILINEAR))

    @staticmethod
    def _augment(img: Image.Image, rng: np.random.Generator) -> Image.Image:
        if rng.random() < 0.5:
            img = img.transpose(Image.FLIP_LEFT_RIGHT)
        angle = float(rng.uniform(-10, 10))
        img = img.rotate(angle, resample=Image.BILINEAR, fillcolor=(124, 116, 104))  # ~ImageNet mean colour
        w, h = img.size
        s = float(rng.uniform(0.85, 1.0))
        cw, ch = max(1, int(w * s)), max(1, int(h * s))
        x, y = int(rng.integers(0, w - cw + 1)), int(rng.integers(0, h - ch + 1))
        img = img.crop((x, y, x + cw, y + ch))
        img = ImageEnhance.Brightness(img).enhance(float(rng.uniform(0.75, 1.25)))
        img = ImageEnhance.Contrast(img).enhance(float(rng.uniform(0.75, 1.25)))
        return img
