"""Paths and constants of the AI module (kept separate from the web backend)."""
from pathlib import Path

AI_ROOT = Path(__file__).resolve().parents[1]
DATA = AI_ROOT / "data"
RAW = DATA / "raw"
INTERIM = DATA / "interim"      # packed patches, extracted full images, full manifests
PROCESSED = DATA / "processed"  # split / subset manifests consumed by training
REPORTS = AI_ROOT / "reports"

CNR_PATCHES_ZIP = RAW / "cnrpark" / "CNR-EXT-Patches-150x150.zip"
CNR_SPLITS_ZIP = RAW / "cnrpark" / "splits.zip"
CNR_CSV = RAW / "cnrpark" / "CNRPark+EXT.csv"
PKLOT_TAR = RAW / "pklot" / "PKLot.tar.gz"

CNR_PACK = INTERIM / "cnr_ext_patches.pack"
PKLOT_PACK = INTERIM / "pklot_patches.pack"
PKLOT_FULL_DIR = INTERIM / "pklot_full"
MANIFEST = INTERIM / "patches_manifest.csv.gz"           # every patch of both datasets
FULL_MANIFEST = INTERIM / "pklot_full_images.csv.gz"     # PKLot full images + XML summary

# One vocabulary for both datasets. PKLot "Cloudy" ≈ CNR "OVERCAST".
WEATHER = {"SUNNY": "sunny", "OVERCAST": "overcast", "RAINY": "rainy",
           "Sunny": "sunny", "Cloudy": "overcast", "Rainy": "rainy"}
LABELS = {0: "free", 1: "occupied"}
SEED = 42

MANIFEST_COLUMNS = [
    "uid", "dataset", "lot", "camera", "weather", "date", "time", "slot",
    "label", "width", "height", "nbytes", "md5", "pack", "offset", "ok",
]
