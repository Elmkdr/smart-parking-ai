"""Map-style dataset over a split manifest (framework-agnostic; works as a torch Dataset).

Images are read on demand from the pack files (seek + read), so RAM use does
not depend on the dataset size. Augmentation is reproducible: the random
generator of item i in epoch e is seeded with (seed, e, i).
"""
from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd

from .. import config as C
from .pack import PackReader
from .transforms import Preprocess


class PatchDataset:
    def __init__(self, manifest: str | Path | pd.DataFrame, size: int = 128, train: bool = False,
                 root: Path = C.INTERIM, seed: int = C.SEED):
        df = manifest if isinstance(manifest, pd.DataFrame) else pd.read_csv(manifest)
        # keep only compact arrays: no per-row Python objects in the workers
        self.pack = df["pack"].astype(str).to_numpy()
        self.offset = df["offset"].to_numpy(np.int64)
        self.nbytes = df["nbytes"].to_numpy(np.int64)
        self.labels = df["label"].to_numpy(np.int64)
        self.reader = PackReader(root)
        self.pre = Preprocess(size, train)
        self.seed, self.epoch = seed, 0

    def set_epoch(self, epoch: int):
        self.epoch = epoch

    def __len__(self):
        return len(self.labels)

    def raw(self, i: int) -> bytes:
        return self.reader.read(self.pack[i], self.offset[i], self.nbytes[i])

    def __getitem__(self, i):
        # `i` may be (epoch, index): lets persistent loader workers know the epoch
        epoch, i = (int(i[0]), int(i[1])) if isinstance(i, tuple) else (self.epoch, int(i))
        rng = np.random.default_rng((self.seed, epoch, i)) if self.pre.train else None
        return self.pre(self.raw(i), rng), int(self.labels[i])
