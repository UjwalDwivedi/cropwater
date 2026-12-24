from __future__ import annotations
import numpy as np
from sklearn.metrics import accuracy_score, balanced_accuracy_score, f1_score


def summarize(y, p) -> dict:
    """macro-F1 is taken over the classes that actually occur in y (a region may lack some classes)."""
    present = np.unique(y)
    return {"accuracy": accuracy_score(y, p), "balanced_acc": balanced_accuracy_score(y, p),
            "macro_F1": f1_score(y, p, labels=present, average="macro", zero_division=0)}


def per_class_f1(y, p, K) -> np.ndarray:
    return f1_score(y, p, labels=list(range(K)), average=None, zero_division=0)


def region_prior_oof(y, region, folds_tr_va) -> np.ndarray:
    """Predict the commonest crop of the field's region, learned from the training folds only."""
    pred = np.full(len(y), -1)
    for tr, va in folds_tr_va:
        glob = np.bincount(y[tr]).argmax()
        prior = {r: np.bincount(y[tr][region[tr] == r]).argmax() for r in np.unique(region[tr])}
        pred[va] = [prior.get(r, glob) for r in region[va]]
    return pred


def weighted_macro_f1(y, pred, w, K, labels) -> float:
    """Macro-F1 over `labels` with sample weights, from a weighted confusion matrix (fast enough for thousands of bootstrap draws)."""
    cm = np.bincount(np.asarray(y) * K + np.asarray(pred), weights=w, minlength=K * K).reshape(K, K)
    tp = np.diag(cm); den = 2 * tp + (cm.sum(0) - tp) + (cm.sum(1) - tp)
    f1 = np.divide(2 * tp, den, out=np.zeros(K), where=den > 0)
    return float(f1[list(labels)].mean())


def weighted_accuracy(y, pred, w) -> float:
    return float((np.asarray(w) * (np.asarray(y) == np.asarray(pred))).sum() / np.sum(w))
