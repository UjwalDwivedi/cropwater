"""Random Forest, XGBoost and LSTM wrappers. All return class probabilities of shape (n, K)."""
from __future__ import annotations
import numpy as np
from sklearn.ensemble import RandomForestClassifier
from sklearn.utils.class_weight import compute_sample_weight


def _full_proba(p, classes, K):
    out = np.zeros((p.shape[0], K), dtype=np.float32); out[:, np.asarray(classes, int)] = p
    return out


def fit_predict_rf(Xtr, ytr, Xva, K, cfg, seed=42):
    m = RandomForestClassifier(class_weight="balanced_subsample", n_jobs=-1, random_state=seed, **cfg).fit(Xtr, ytr)
    return _full_proba(m.predict_proba(Xva), m.classes_, K), m.feature_importances_


def fit_predict_xgb(Xtr, ytr, Xva, K, cfg, seed=42, device="cpu", weighting="balanced"):
    from xgboost import XGBClassifier
    classes = np.unique(ytr); remap = {c: i for i, c in enumerate(classes)}
    m = XGBClassifier(objective="multi:softprob", tree_method="hist", device=device, n_jobs=-1, random_state=seed, eval_metric="mlogloss", **cfg)
    if weighting == "sqrt":      # same weighting as the deep models: sqrt of inverse class frequency
        cnt = np.bincount(ytr); sw = ((len(ytr) / (len(classes) * np.maximum(cnt, 1))) ** 0.5)[ytr]
    else:
        sw = compute_sample_weight("balanced", ytr)
    m.fit(Xtr, np.array([remap[c] for c in ytr]), sample_weight=sw)
    return _full_proba(m.predict_proba(Xva), classes, K), m.feature_importances_


# ---------------- LSTM ----------------
def _torch():
    import torch, torch.nn as nn
    return torch, nn


def make_lstm(n_in, K, cfg):
    torch, nn = _torch()

    class SeqClassifier(nn.Module):
        def __init__(self):
            super().__init__()
            self.lstm = nn.LSTM(n_in, cfg["hidden"], cfg["layers"], batch_first=True,
                                dropout=cfg["dropout"] if cfg["layers"] > 1 else 0.0, bidirectional=cfg["bidirectional"])
            d = cfg["hidden"] * (2 if cfg["bidirectional"] else 1)
            self.head = nn.Sequential(nn.Dropout(cfg["dropout"]), nn.Linear(2 * d, K))

        def forward(self, x):
            h, _ = self.lstm(x)                                   # (B, T, d)
            return self.head(torch.cat([h.mean(1), h.max(1).values], 1))   # mean + max pooling over time
    return SeqClassifier()


def fit_predict_lstm(Xtr, ytr, Xva, K, cfg, seed=0, device=None):
    """Xtr/Xva: normalised (n,T,C) float32 without NaN. Fixed epoch budget, cosine LR, class-weighted loss."""
    torch, nn = _torch()
    device = device or ("cuda" if torch.cuda.is_available() else "cpu")
    torch.manual_seed(seed); np.random.seed(seed)
    model = make_lstm(Xtr.shape[2], K, cfg).to(device)
    cnt = np.bincount(ytr, minlength=K).astype(float)
    w = torch.tensor((len(ytr) / (K * np.maximum(cnt, 1))) ** 0.5, dtype=torch.float32, device=device)   # sqrt inverse frequency
    lossf = nn.CrossEntropyLoss(weight=w, label_smoothing=cfg["label_smoothing"])
    opt = torch.optim.AdamW(model.parameters(), lr=cfg["lr"], weight_decay=cfg["weight_decay"])
    steps = cfg["epochs"] * int(np.ceil(len(Xtr) / cfg["batch_size"]))
    sched = torch.optim.lr_scheduler.OneCycleLR(opt, max_lr=cfg["lr"], total_steps=steps)
    xt = torch.tensor(Xtr, device=device); yt = torch.tensor(ytr, dtype=torch.long, device=device)
    for _ in range(cfg["epochs"]):
        model.train(); perm = torch.randperm(len(xt), device=device)
        for i in range(0, len(xt), cfg["batch_size"]):
            b = perm[i:i + cfg["batch_size"]]
            xb = xt[b] + cfg["noise"] * torch.randn_like(xt[b])
            opt.zero_grad(); lossf(model(xb), yt[b]).backward(); opt.step(); sched.step()
    model.eval()
    with torch.no_grad():
        p = torch.softmax(model(torch.tensor(Xva, device=device)), 1).cpu().numpy()
    return p.astype(np.float32)
