"""MODIS MOD16A2GF 8-day ET helpers (pure python; the Earth Engine call lives in scripts/33_extract_modis_et.py).
MOD16 composites start on day-of-year 1, 9, 17, ... of each calendar year, so they do NOT line up with our windows
(which start on the first day of the season). Each of our windows is matched to the composite that overlaps it most.
The last composite of a year is only 5 (or 6) days long; its value is scaled to an 8-day equivalent."""
from __future__ import annotations
import datetime as dt


def composites_for_year(year: int):
    d = dt.date(year, 1, 1); nxt = dt.date(year + 1, 1, 1)
    while d < nxt:
        yield d, min(8, (nxt - d).days); d += dt.timedelta(days=8)


def best_composite(win_start: dt.date, win_end: dt.date):
    """(composite_start, composite_days, overlap_days) with the largest overlap with [win_start, win_end).
    Ties go to the earlier composite."""
    best = None
    for y in {win_start.year - 1, win_start.year, win_end.year}:
        for s, n in composites_for_year(y):
            ov = (min(win_end, s + dt.timedelta(days=n)) - max(win_start, s)).days
            if ov > 0 and (best is None or ov > best[2] or (ov == best[2] and s < best[0])): best = (s, n, ov)
    return best


def to_eight_day_mm(raw_et, comp_days: int):
    """MOD16 ET band: scale factor 0.1 (kg/m2 = mm per composite); fill values above 32700. Short composites scaled to 8 days."""
    import numpy as np
    a = np.asarray(raw_et, float); a = np.where((a < 0) | (a > 32700), np.nan, a * 0.1)
    return a * 8.0 / comp_days
