from __future__ import annotations
import numpy as np
from scipy.optimize import minimize_scalar


def _temp(p, T):
    z = np.log(np.clip(p, 1e-9, 1)) / T; z -= z.max(1, keepdims=True); e = np.exp(z)
    return e / e.sum(1, keepdims=True)


def nll(p, y): return float(-np.log(np.clip(p[np.arange(len(y)), y], 1e-9, 1)).mean())


def ece(p, y, bins=10) -> float:
    conf, pred = p.max(1), p.argmax(1); edges = np.linspace(0, 1, bins + 1); tot = 0.0
    for lo, hi in zip(edges[:-1], edges[1:]):
        m = (conf > lo) & (conf <= hi)
        if m.any(): tot += m.mean() * abs((pred[m] == y[m]).mean() - conf[m].mean())
    return float(tot)


def fit_temperature(p, y) -> float:
    return float(minimize_scalar(lambda t: nll(_temp(p, t), y), bounds=(0.2, 5.0), method="bounded").x)


def crossfit_temperature(p, y, fold):
    """Temperature for each fold is fitted on the OTHER folds' out-of-fold predictions."""
    out, temps = np.zeros_like(p), {}
    for k in np.unique(fold):
        t = fit_temperature(p[fold != k], y[fold != k]); temps[int(k)] = t; out[fold == k] = _temp(p[fold == k], t)
    return out, temps


def selective_table(p, y, thresholds=(0.0, 0.5, 0.6, 0.7, 0.8, 0.9)):
    conf, pred = p.max(1), p.argmax(1); rows = []
    for t in thresholds:
        m = conf >= t
        rows.append({"min_confidence": t, "coverage": float(m.mean()), "accuracy_on_kept": float((pred[m] == y[m]).mean()) if m.any() else float("nan")})
    return rows
