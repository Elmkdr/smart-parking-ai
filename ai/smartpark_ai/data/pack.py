"""Append-only "pack" files: many small images concatenated in one file.

The manifest stores (pack, offset, nbytes) for each image, so reading one is a
seek + read. Unlike a zip with ~700k entries there is no central directory to
hold in RAM, and unlike 700k loose files it is fast on Windows. The reader opens
its file lazily, so it can be pickled into data-loader worker processes.
"""
from __future__ import annotations

from pathlib import Path


class PackWriter:
    def __init__(self, path: Path):
        path.parent.mkdir(parents=True, exist_ok=True)
        self.path = path
        self._f = open(path, "wb")
        self.offset = 0

    def add(self, data: bytes) -> int:
        off = self.offset
        self._f.write(data)
        self.offset += len(data)
        return off

    def close(self):
        self._f.close()

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.close()


class PackReader:
    def __init__(self, root: Path):
        self.root = Path(root)
        self._files: dict[str, object] = {}

    def read(self, pack: str, offset: int, nbytes: int) -> bytes:
        f = self._files.get(pack)
        if f is None:
            f = self._files[pack] = open(self.root / pack, "rb")
        f.seek(int(offset))
        data = f.read(int(nbytes))
        if len(data) != int(nbytes):
            raise IOError(f"short read in {pack} at {offset}")
        return data

    def close(self):
        for f in self._files.values():
            f.close()
        self._files.clear()

    # file handles are not picklable: workers reopen lazily
    def __getstate__(self):
        return {"root": self.root}

    def __setstate__(self, state):
        self.__init__(state["root"])
