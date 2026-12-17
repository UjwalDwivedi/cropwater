"""Phase 4 deep models (PyTorch): TempCNN, two-branch optical/SAR fusion, Transformer (+ masked-window
self-supervised pretraining). Inputs: x (B,T,C) normalised values with missing = 0, obs (B,T,2) observed
flags [optical, SAR]. Everything is trained on the fold's training fields only."""
from __future__ import annotations
import numpy as np
import torch
import torch.nn as nn


class TempCNN(nn.Module):
    def __init__(self, n_in, T, K, channels=64, kernel=5, dropout=0.3, fc=128):
        super().__init__()
        layers, c = [], n_in
        for _ in range(3):
            layers += [nn.Conv1d(c, channels, kernel, padding=kernel // 2), nn.BatchNorm1d(channels), nn.ReLU(), nn.Dropout(dropout)]; c = channels
        self.conv = nn.Sequential(*layers)
        self.fc = nn.Sequential(nn.Flatten(), nn.Linear(channels * T, fc), nn.BatchNorm1d(fc), nn.ReLU(), nn.Dropout(dropout))
        self.out = nn.Linear(fc, K); self.dim = fc

    def embed(self, xo):                       # xo: (B,T,n_in) values with their observation flags
        return self.fc(self.conv(xo.transpose(1, 2)))

    def forward(self, x, obs):
        return self.out(self.embed(torch.cat([x, obs], 2)))


class FusionNet(nn.Module):
    """Separate optical and SAR encoders, fused late. With modality dropout the SAR branch learns to
    stand alone when optical is hidden (cloud/fog)."""
    def __init__(self, opt_idx, sar_idx, T, K, **tcn):
        super().__init__()
        self.register_buffer("oi", torch.as_tensor(opt_idx, dtype=torch.long)); self.register_buffer("si", torch.as_tensor(sar_idx, dtype=torch.long))
        self.b_opt = TempCNN(len(opt_idx) + 1, T, K, **tcn); self.b_sar = TempCNN(len(sar_idx) + 1, T, K, **tcn)
        self.drop = nn.Dropout(tcn.get("dropout", 0.3)); self.out = nn.Linear(2 * self.b_opt.dim, K)

    def forward(self, x, obs):
        zo = self.b_opt.embed(torch.cat([x[:, :, self.oi], obs[:, :, :1]], 2))
        zs = self.b_sar.embed(torch.cat([x[:, :, self.si], obs[:, :, 1:]], 2))
        return self.out(self.drop(torch.cat([zo, zs], 1)))


class TransformerNet(nn.Module):
    def __init__(self, n_in, T, K, n_vals, d_model=64, heads=4, layers=2, ff=128, dropout=0.2):
        super().__init__()
        self.inp = nn.Linear(n_in, d_model); self.pos = nn.Parameter(torch.randn(1, T, d_model) * 0.02)
        block = nn.TransformerEncoderLayer(d_model, heads, ff, dropout, batch_first=True, norm_first=True)
        self.enc = nn.TransformerEncoder(block, layers, enable_nested_tensor=False); self.norm = nn.LayerNorm(d_model)
        self.head = nn.Sequential(nn.Dropout(dropout), nn.Linear(2 * d_model, K)); self.recon = nn.Linear(d_model, n_vals)

    def encode(self, x, obs):
        return self.norm(self.enc(self.inp(torch.cat([x, obs], 2)) + self.pos))

    def forward(self, x, obs):
        h = self.encode(x, obs)
        return self.head(torch.cat([h.mean(1), h.max(1).values], 1))


def build(arch, C, T, K, opt_idx, sar_idx, cfg):
    if arch == "tcn": return TempCNN(C + 2, T, K, channels=cfg["tcn"]["channels"], kernel=cfg["tcn"]["kernel"], dropout=cfg["tcn"]["dropout"], fc=cfg["tcn"]["fc"])
    if arch == "fusion": return FusionNet(opt_idx, sar_idx, T, K, channels=cfg["tcn"]["channels"], kernel=cfg["tcn"]["kernel"], dropout=cfg["tcn"]["dropout"], fc=cfg["tcn"]["fc"])
    if arch == "transformer":
        t = cfg["transformer"]; return TransformerNet(C + 2, T, K, C, t["d_model"], t["heads"], t["layers"], t["ff"], t["dropout"])
    raise ValueError(arch)


def augment(x, obs, cfg, opt_idx, sar_idx, moddrop=0.0):
    """Batch augmentation on tensors already on the device. Shapes are preserved."""
    B, T, C = x.shape; dev = x.device
    if cfg["shift"] > 0:                                           # sowing-date variation: shift the series, replicate the edge
        s = torch.randint(-cfg["shift"], cfg["shift"] + 1, (B, 1), device=dev)
        idx = (torch.arange(T, device=dev)[None, :] - s).clamp(0, T - 1)
        x = torch.gather(x, 1, idx[:, :, None].expand(-1, -1, C)); obs = torch.gather(obs, 1, idx[:, :, None].expand(-1, -1, obs.shape[2]))
    if cfg["tdrop"] > 0:                                           # cloud/fog: hide random optical windows
        keep = (torch.rand(B, T, device=dev) >= cfg["tdrop"]).float()
        x[:, :, opt_idx] = x[:, :, opt_idx] * keep[:, :, None]; obs[:, :, 0] = obs[:, :, 0] * keep
    if moddrop > 0:                                                # hide a whole modality (SAR half as often)
        r = torch.rand(B, device=dev)
        d_opt = (r < moddrop).float()[:, None, None]; d_sar = ((r >= moddrop) & (r < 1.5 * moddrop)).float()[:, None, None]
        x[:, :, opt_idx] = x[:, :, opt_idx] * (1 - d_opt); obs[:, :, 0:1] = obs[:, :, 0:1] * (1 - d_opt)
        x[:, :, sar_idx] = x[:, :, sar_idx] * (1 - d_sar); obs[:, :, 1:2] = obs[:, :, 1:2] * (1 - d_sar)
    return x + cfg["noise"] * torch.randn_like(x) * obs.amax(2, keepdim=True), obs


def pretrain_ssl(model, X, O, cfg, opt_idx, device, seed):
    """Hide ~30% of windows (both sensors) and reconstruct their observed values from the rest."""
    torch.manual_seed(seed)
    C = X.shape[2]; is_opt = torch.zeros(C, dtype=torch.bool, device=device); is_opt[opt_idx] = True
    xt, ot = torch.tensor(X, device=device), torch.tensor(O, device=device)
    opt = torch.optim.AdamW(model.parameters(), lr=cfg["ssl_lr"], weight_decay=cfg["weight_decay"]); losses = []
    for _ in range(cfg["ssl_epochs"]):
        model.train(); perm = torch.randperm(len(xt), device=device); tot = 0.0
        for i in range(0, len(xt), cfg["batch_size"]):
            b = perm[i:i + cfg["batch_size"]]; x, o = xt[b], ot[b]
            hide = (torch.rand(x.shape[0], x.shape[1], device=device) < cfg["ssl_mask"]).float()[:, :, None]
            rec = model.recon(model.encode(x * (1 - hide), o * (1 - hide)))
            ch_obs = torch.where(is_opt[None, None, :], o[:, :, 0:1], o[:, :, 1:2])
            valid = hide * ch_obs
            loss = (((rec - x) ** 2) * valid).sum() / valid.sum().clamp(min=1.0)
            opt.zero_grad(); loss.backward(); opt.step(); tot += loss.item()
        losses.append(tot)
    return losses


def fit_predict_seq(arch, Xtr, Otr, ytr, Xva, Ova, K, cfg, opt_idx, sar_idx, seed=0, device=None, ssl=False, Xssl=None, Ossl=None, moddrop=0.0):
    """Returns (proba, proba_with_optical_removed), both (n_val, K)."""
    device = device or ("cuda" if torch.cuda.is_available() else "cpu")
    torch.manual_seed(seed); np.random.seed(seed)
    T, C = Xtr.shape[1:]
    model = build(arch, C, T, K, opt_idx, sar_idx, cfg).to(device)
    if ssl: pretrain_ssl(model, Xssl, Ossl, cfg, opt_idx, device, seed)
    oi, si = torch.as_tensor(opt_idx, device=device), torch.as_tensor(sar_idx, device=device)
    cnt = np.bincount(ytr, minlength=K).astype(float)
    w = torch.tensor((len(ytr) / (K * np.maximum(cnt, 1))) ** 0.5, dtype=torch.float32, device=device)
    lossf = nn.CrossEntropyLoss(weight=w, label_smoothing=cfg["label_smoothing"])
    opt = torch.optim.AdamW(model.parameters(), lr=cfg["lr"], weight_decay=cfg["weight_decay"])
    bs = cfg["batch_size"]; sched = torch.optim.lr_scheduler.OneCycleLR(opt, max_lr=cfg["lr"], total_steps=cfg["epochs"] * int(np.ceil(len(Xtr) / bs)))
    xt, ot, yt = torch.tensor(Xtr, device=device), torch.tensor(Otr, device=device), torch.tensor(ytr, dtype=torch.long, device=device)
    for _ in range(cfg["epochs"]):
        model.train(); perm = torch.randperm(len(xt), device=device)
        for i in range(0, len(xt), bs):
            b = perm[i:i + bs]
            if len(b) < 2: continue                                   # BatchNorm needs >1 sample
            xb, ob = augment(xt[b].clone(), ot[b].clone(), cfg, oi, si, moddrop)
            opt.zero_grad(); lossf(model(xb, ob), yt[b]).backward()
            nn.utils.clip_grad_norm_(model.parameters(), 1.0); opt.step(); sched.step()
    model.eval()

    def predict(X, O):
        out = []
        with torch.no_grad():
            for i in range(0, len(X), 1024):
                out.append(torch.softmax(model(torch.tensor(X[i:i + 1024], device=device), torch.tensor(O[i:i + 1024], device=device)), 1).cpu().numpy())
        return np.concatenate(out).astype(np.float32)
    X2, O2 = Xva.copy(), Ova.copy(); X2[:, :, opt_idx] = 0.0; O2[:, :, 0] = 0.0     # optical removed at inference
    return predict(Xva, Ova), predict(X2, O2)
