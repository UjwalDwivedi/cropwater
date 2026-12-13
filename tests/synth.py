"""Build a fake dataset with the same layout/format as AgriFieldNet for testing."""
from pathlib import Path
import numpy as np, rasterio
from rasterio.transform import from_origin
from pyproj import Transformer

REGIONS = {  # name: (lon, lat, crop probabilities)
    "A": (82.0, 26.5, {1: .5, 2: .25, 9: .1, 6: .05, 4: .05, 3: .05}),
    "B": (85.5, 25.5, {1: .4, 9: .25, 2: .15, 6: .1, 4: .05, 5: .05}),
    "C": (84.5, 20.5, {36: .4, 4: .2, 13: .15, 1: .15, 2: .1}),
}


def make(root: Path, chips_per_side=5, seed=0):
    rng = np.random.default_rng(seed)
    fid_counter = 1
    for name, (lon, lat, probs) in REGIONS.items():
        zone = int((lon + 180) // 6) + 1
        epsg = 32600 + zone
        x0, y0 = Transformer.from_crs(4326, epsg, always_xy=True).transform(lon, lat)
        crops, p = list(probs), np.array(list(probs.values())); p = p / p.sum()
        for ci in range(chips_per_side):
            for cj in range(chips_per_side):
                is_test = rng.random() < 0.2
                fid = np.zeros((256, 256), dtype="uint32"); lab = np.zeros((256, 256), dtype="uint8")
                for bi in range(8):
                    for bj in range(8):
                        if rng.random() < 0.2:
                            continue
                        sl = (slice(bi * 32 + 2, bi * 32 + 30), slice(bj * 32 + 2, bj * 32 + 30))
                        fid[sl] = fid_counter
                        lab[sl] = rng.choice(crops, p=p)
                        fid_counter += 1
                tr = from_origin(x0 + ci * 2560, y0 + cj * 2560 + 2560, 10, 10)
                chip = f"{name}{ci}{cj}"
                sub = "test_labels" if is_test else "train_labels"
                d = root / sub / f"ref_agrifieldnet_competition_v1_labels_{'test' if is_test else 'train'}_{chip}"
                d.mkdir(parents=True, exist_ok=True)
                prof = dict(driver="GTiff", height=256, width=256, count=1, crs=f"EPSG:{epsg}", transform=tr)
                with rasterio.open(d / "field_ids.tif", "w", dtype="uint32", **prof) as s: s.write(fid, 1)
                if not is_test:
                    with rasterio.open(d / "raster_labels.tif", "w", dtype="uint8", **prof) as s: s.write(lab, 1)
    return root
