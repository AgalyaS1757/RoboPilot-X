"""RoboPilot-X Phase 6b: the two failure-monitoring channels, and how often they disagree.

Channel A  learned detector : MLP on robot-known features, probabilities calibrated by
                              temperature scaling (fit on held-out data).
Channel B  constraint monitor: hand-written geometric rules (thresholds fixed in advance,
                              NOT tuned on test data).

Out-of-fold evaluation: 5-fold cross-fitting, so every one of the episodes is scored by a
model that never saw it. Needs: pandas, numpy, scipy, scikit-learn, torch.

  python monitors_day6.py --data datasets/episodes.csv
"""
import argparse
import json
import os

import numpy as np
import pandas as pd
from scipy.optimize import minimize_scalar
from sklearn.model_selection import StratifiedKFold, train_test_split

FEATURES_A = ["q_grasp", "q_lift", "q_carry", "dq", "ee_cube_dist_mm", "ee_tray_dist_mm", "n_timeouts"]
NEEDED = FEATURES_A[:3] + ["ee_cube_dist_mm", "ee_tray_dist_mm", "n_timeouts", "cube_z_lift",
                           "cube_z_carry", "slip_mm", "success", "seed"]


# ---------------------------------------------------------------- data
def clean(df):
    d = df.copy()
    for c in ("q_grasp", "q_lift", "q_carry"):     # very weak grips fling the fingers away
        d[c] = d[c].clip(-0.005, 0.05)             # (non-physical values), so clip them
    d["dq"] = d["q_carry"] - d["q_grasp"]
    return d


# ---------------------------------------------------------------- channel B
RULES = {
    "gripper_empty":   lambda r: r.q_grasp > 0.025,          # fingers closed on nothing
    "grasp_misaligned": lambda r: r.ee_cube_dist_mm > 20,    # gripper not over the cube
    "cube_not_lifted": lambda r: r.cube_z_lift < 0.10,
    "cube_dropped":    lambda r: r.cube_z_carry < 0.10,
    # 25 mm, tuned on the development set: normal successful carries shift the cube 10-14 mm
    # (max 27), so the original 15 mm guess sat inside normal operation. Report as "tuned".
    "cube_slipping":   lambda r: r.slip_mm > 25,             # cube moved inside the gripper
    "off_target":      lambda r: r.ee_tray_dist_mm > 40,     # not above the tray (half-width 70)
    "timeout":         lambda r: r.n_timeouts > 0,
}


def constraint_monitor(df):
    """Returns (alarm array, list of violated-rule names per episode)."""
    violated = [[name for name, rule in RULES.items() if rule(r)] for r in df.itertuples()]
    return np.array([len(v) > 0 for v in violated]), violated


# ---------------------------------------------------------------- channel A (torch lives here)
def train_mlp(X, y, seed=0, epochs=200):
    import torch
    import torch.nn as nn
    torch.manual_seed(seed)
    mean, std = X.mean(0), X.std(0) + 1e-6
    Xt = torch.tensor((X - mean) / std, dtype=torch.float32)
    yt = torch.tensor(y, dtype=torch.float32).unsqueeze(1)
    model = nn.Sequential(nn.Linear(X.shape[1], 32), nn.ReLU(),
                          nn.Linear(32, 16), nn.ReLU(), nn.Linear(16, 1))
    opt = torch.optim.Adam(model.parameters(), lr=5e-3, weight_decay=1e-4)
    loss_fn = nn.BCEWithLogitsLoss()
    for _ in range(epochs):
        opt.zero_grad()
        loss_fn(model(Xt), yt).backward()
        opt.step()
    return {"model": model, "mean": mean, "std": std}


def predict_logits(det, X):
    import torch
    with torch.no_grad():
        Xt = torch.tensor((X - det["mean"]) / det["std"], dtype=torch.float32)
        return det["model"](Xt).squeeze(1).numpy()


def save_detector(det, T, path):
    import torch
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    torch.save({"state_dict": det["model"].state_dict(), "mean": det["mean"], "std": det["std"],
                "temperature": T, "features": FEATURES_A}, path)


# ---------------------------------------------------------------- calibration & metrics
def sigmoid(z):
    return 1 / (1 + np.exp(-z))


def fit_temperature(z, y):
    def nll(T):
        p = np.clip(sigmoid(z / T), 1e-7, 1 - 1e-7)
        return -np.mean(y * np.log(p) + (1 - y) * np.log(1 - p))
    return float(minimize_scalar(nll, bounds=(0.05, 20), method="bounded").x)


def ece(p, y, bins=10):
    idx = np.minimum((p * bins).astype(int), bins - 1)
    return float(sum((idx == b).mean() * abs(p[idx == b].mean() - y[idx == b].mean())
                     for b in range(bins) if (idx == b).any()))


def brier(p, y):
    return float(np.mean((p - y) ** 2))


def metrics(y, alarm):
    y, alarm = np.asarray(y).astype(bool), np.asarray(alarm).astype(bool)
    tp, fp = int((y & alarm).sum()), int((~y & alarm).sum())
    fn, tn = int((y & ~alarm).sum()), int((~y & ~alarm).sum())
    prec = tp / (tp + fp) if tp + fp else 0.0
    rec = tp / (tp + fn) if tp + fn else 0.0
    f1 = 2 * prec * rec / (prec + rec) if prec + rec else 0.0
    return {"tp": tp, "fp": fp, "fn": fn, "tn": tn, "precision": prec, "recall": rec,
            "f1": f1, "false_alarm_rate": fp / (fp + tn) if fp + tn else 0.0}


def bootstrap_f1_ci(y, alarm, n=1000, seed=0):
    rng = np.random.default_rng(seed)
    y, alarm = np.asarray(y), np.asarray(alarm)
    vals = []
    for _ in range(n):
        i = rng.integers(0, len(y), len(y))
        vals.append(metrics(y[i], alarm[i])["f1"])
    return float(np.percentile(vals, 2.5)), float(np.percentile(vals, 97.5))


# ---------------------------------------------------------------- cross-fitting
def crossfit_detector(d, y, folds=5, seed=0):
    X = d[FEATURES_A].to_numpy(float)
    z_all, p_cal, temps = np.zeros(len(d)), np.zeros(len(d)), []
    for k, (tr, te) in enumerate(StratifiedKFold(folds, shuffle=True, random_state=seed).split(X, y)):
        tr_fit, tr_cal = train_test_split(tr, test_size=0.25, stratify=y[tr], random_state=seed + k)
        det = train_mlp(X[tr_fit], y[tr_fit], seed=seed + k)
        T = fit_temperature(predict_logits(det, X[tr_cal]), y[tr_cal])
        z = predict_logits(det, X[te])
        z_all[te], p_cal[te] = z, sigmoid(z / T)
        temps.append(T)
    return z_all, p_cal, temps


def disagreement_table(y, alarm_a, alarm_b, p_a):
    y = np.asarray(y).astype(bool)
    rows = []
    for label, m in [("both alarm", alarm_a & alarm_b), ("only A (learned)", alarm_a & ~alarm_b),
                     ("only B (rules)", ~alarm_a & alarm_b), ("neither alarm", ~alarm_a & ~alarm_b),
                     ("A uncertain (0.3-0.7)", (p_a >= 0.3) & (p_a <= 0.7))]:
        n = int(m.sum())
        rows.append({"case": label, "n": n, "failures": int(y[m].sum()),
                     "p_fail": float(y[m].mean()) if n else float("nan")})
    return rows


# ---------------------------------------------------------------- main
if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", default="datasets/episodes.csv")
    ap.add_argument("--outdir", default="results")
    args = ap.parse_args()

    raw = pd.read_csv(args.data)
    missing = [c for c in NEEDED if c not in raw.columns]
    if missing:
        raise SystemExit(f"{args.data} lacks columns {missing}. Regenerate it with the latest "
                         f"episodes_day5.py (it adds ee_cube_dist_mm / ee_tray_dist_mm).")
    d = clean(raw)
    y = 1 - d["success"].to_numpy(int)            # 1 = the episode fails
    print(f"{len(d)} episodes, {y.sum()} failures ({100 * y.mean():.0f}%)")

    # Channel A
    z, p_cal, temps = crossfit_detector(d, y)
    p_raw = sigmoid(z)
    alarm_a = p_cal >= 0.5
    # Channel B
    alarm_b, violated = constraint_monitor(d)

    ma, mb = metrics(y, alarm_a), metrics(y, alarm_b)
    ci_a, ci_b = bootstrap_f1_ci(y, alarm_a), bootstrap_f1_ci(y, alarm_b)
    print("\n=== Detection quality (out-of-fold, all episodes) ===")
    print(f"{'channel':22s} {'F1':>5s} {'95% CI':>13s} {'precision':>10s} {'recall':>7s} {'false-alarm':>12s}")
    for name, m, ci in [("A learned MLP", ma, ci_a), ("B constraint rules", mb, ci_b)]:
        print(f"{name:22s} {m['f1']:5.2f} [{ci[0]:.2f},{ci[1]:.2f}] {m['precision']:10.2f} "
              f"{m['recall']:7.2f} {m['false_alarm_rate']:12.2f}")

    print("\n=== Calibration of channel A (lower is better) ===")
    print(f"ECE   before {ece(p_raw, y):.3f}  after {ece(p_cal, y):.3f}")
    print(f"Brier before {brier(p_raw, y):.3f}  after {brier(p_cal, y):.3f}   "
          f"(temperatures per fold: {[round(t, 2) for t in temps]})")

    print(f"\n=== Do the channels disagree, and does it mean something? "
          f"(base failure rate {100 * y.mean():.0f}%) ===")
    rows = disagreement_table(y, alarm_a, alarm_b, p_cal)
    print(f"{'case':24s} {'episodes':>8s} {'failures':>9s} {'P(fail)':>8s}")
    for r in rows:
        print(f"{r['case']:24s} {r['n']:8d} {r['failures']:9d} {r['p_fail']:8.2f}")
    n_dis = rows[1]["n"] + rows[2]["n"]
    print(f"\nChannels disagree on {n_dis}/{len(d)} episodes ({100 * n_dis / len(d):.0f}%).")

    # Save outputs
    os.makedirs(args.outdir, exist_ok=True)
    out = pd.DataFrame({"seed": d["seed"], "fault": raw.get("fault"), "failed": y,
                        "p_fail_A": p_cal.round(4), "alarm_A": alarm_a.astype(int),
                        "alarm_B": alarm_b.astype(int),
                        "violated_rules": [";".join(v) for v in violated]})
    out.to_csv(os.path.join(args.outdir, "monitor_predictions.csv"), index=False)
    with open(os.path.join(args.outdir, "monitor_summary.json"), "w") as fh:
        json.dump({"A": ma, "B": mb, "f1_ci_A": ci_a, "f1_ci_B": ci_b, "disagreement": rows,
                   "ece_before": ece(p_raw, y), "ece_after": ece(p_cal, y)}, fh, indent=1)

    # Final detector on all data, for later online use (Phase 7)
    X = d[FEATURES_A].to_numpy(float)
    fit, cal = train_test_split(np.arange(len(d)), test_size=0.25, stratify=y, random_state=0)
    det = train_mlp(X[fit], y[fit])
    T = fit_temperature(predict_logits(det, X[cal]), y[cal])
    save_detector(det, T, os.path.join(args.outdir, "detector.pt"))
    print(f"\nSaved: {args.outdir}/monitor_predictions.csv, monitor_summary.json, detector.pt")
