import io

import numpy as np
import pandas as pd
from PIL import Image

from smartpark_ai.data.dataset import PatchDataset
from smartpark_ai.data.pack import PackWriter
from smartpark_ai.data.transforms import MEAN, STD, Preprocess


def jpeg(color, size=(40, 30)):
    b = io.BytesIO()
    Image.new("RGB", size, color).save(b, "JPEG", quality=95)
    return b.getvalue()


def test_eval_preprocess_shape_and_normalisation():
    x = Preprocess(64)(jpeg((255, 255, 255)))
    assert x.shape == (3, 64, 64) and x.dtype == np.float32
    np.testing.assert_allclose(x[:, 10, 10], (1 - MEAN) / STD, atol=0.03)


def test_grayscale_input_becomes_rgb():
    b = io.BytesIO()
    Image.new("L", (20, 20), 128).save(b, "JPEG")
    assert Preprocess(32)(b.getvalue()).shape == (3, 32, 32)


def test_train_augmentation_is_random_but_reproducible():
    data = jpeg((200, 50, 50))
    p = Preprocess(48, train=True)
    a = p(data, np.random.default_rng(1))
    b = p(data, np.random.default_rng(1))
    c = p(data, np.random.default_rng(2))
    assert a.shape == (3, 48, 48)
    np.testing.assert_array_equal(a, b)
    assert not np.array_equal(a, c)


def test_patch_dataset_reads_from_pack(tmp_path):
    blobs = [jpeg((i * 40, 0, 0)) for i in range(4)]
    with PackWriter(tmp_path / "p.pack") as w:
        offs = [w.add(b) for b in blobs]
    df = pd.DataFrame({"pack": "p.pack", "offset": offs, "nbytes": [len(b) for b in blobs], "label": [0, 1, 0, 1]})
    ds = PatchDataset(df, size=32, root=tmp_path)
    assert len(ds) == 4 and ds.raw(2) == blobs[2]
    x, y = ds[3]
    assert x.shape == (3, 32, 32) and y == 1
    tr = PatchDataset(df, size=32, root=tmp_path, train=True)
    a, _ = tr[1]
    tr.set_epoch(1)
    b, _ = tr[1]
    assert not np.array_equal(a, b)  # new augmentation each epoch
    tr.set_epoch(0)
    np.testing.assert_array_equal(tr[1][0], a)  # ...but reproducible
