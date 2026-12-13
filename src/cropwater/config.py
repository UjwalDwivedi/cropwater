from __future__ import annotations
import datetime as dt
from pathlib import Path
import yaml


def load_config(root: str | Path = ".") -> dict:
    root = Path(root)
    with open(root / "configs" / "project.yaml") as f:
        cfg = yaml.safe_load(f)
    cfg["_root"] = root
    return cfg


def path(cfg: dict, key: str) -> Path:
    p = cfg["_root"] / cfg["paths"][key]
    p.mkdir(parents=True, exist_ok=True) if key != "raw_labels" else None
    return p


def season_windows(cfg: dict) -> list[tuple[dt.date, dt.date]]:
    """Return [(start, end_exclusive), ...] for fixed-length windows."""
    s = dt.date.fromisoformat(str(cfg["season"]["start"]))
    e = dt.date.fromisoformat(str(cfg["season"]["end"]))
    step = int(cfg["season"]["window_days"])
    n_days = (e - s).days + 1
    if n_days % step:
        raise ValueError(f"Season length {n_days} d is not a multiple of {step} d")
    return [
        (s + dt.timedelta(days=i * step), s + dt.timedelta(days=(i + 1) * step))
        for i in range(n_days // step)
    ]
