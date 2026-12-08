"""RoboPilot-X Phase 7: does looking again when the monitors disagree help?

At the carry checkpoint the robot must decide: continue (place) or raise an alarm (abort).
Both monitors see NOISY observations (simulated sensor noise added to the stored
measurements). Asking for a second observation costs something but averages the noise.

Policies compared (all out-of-fold; noise redrawn for every repeat):
  0 never alarm (blind)              4 both alarm (A and B)
  1 learned only (A)                 5 ALWAYS observe twice, decide with A on the average
  2 rules only (B)                   6 observe only when A and B DISAGREE
  3 either alarms (A or B)           7 observe on disagreement OR when A is uncertain

Cost per episode = c_miss * missed failures + c_fa * false alarms + c_obs * extra looks.

  python arbitration_day7.py --data datasets/episodes.csv --noise 0.5 1 2 --repeats 3
Needs monitors_day6.py in the same folder (and torch, via that file).
"""
import argparse
import os

import numpy as np
import pandas as pd
from sklearn.model_selection import StratifiedKFold, train_test_split

import monitors_day6 as m

# Sensor noise standard deviations at noise scale 1.0
SIGMA = {"q": 0.002, "dist_mm": 6.0, "slip_mm": 8.0, "z": 0.015}
NUMERIC = ["q_grasp", "q_lift", "q_carry", "ee_cube_dist_mm", "ee_tray_dist_mm",
           "slip_mm", "cube_z_lift", "cube_z_carry"]


def observe(raw, rng, scale):
    """One noisy observation of the checkpoint measurements."""
    d = raw.copy()
    n = len(d)
    for c in ("q_grasp", "q_lift", "q_carry"):
        d[c] = d[c] + rng.normal(0, SIGMA["q"] * scale, n)
    for c in ("ee_cube_dist_mm", "ee_tray_dist_mm"):
        d[c] = (d[c] + rng.normal(0, SIGMA["dist_mm"] * scale, n)).abs()
    d["slip_mm"] = (d["slip_mm"] + rng.normal(0, SIGMA["slip_mm"] * scale, n)).abs()
    for c in ("cube_z_lift", "cube_z_carry"):
        d[c] = d[c] + rng.normal(0, SIGMA["z"] * scale, n)
    return m.clean(d)


def average(o1, o2):
    a = o1.copy()
    for c in NUMERIC:
        a[c] = (o1[c] + o2[c]) / 2
    a["dq"] = a["q_carry"] - a["q_grasp"]
    return a


def crossfit_two_obs(o1, o2, y, folds=5, seed=0):
    """Train/calibrate channel A on first observations; predict both observations."""
    X1, X2 = o1[m.FEATURES_A].to_numpy(float), o2[m.FEATURES_A].to_numpy(float)
    p1, p2 = np.zeros(len(y)), np.zeros(len(y))
    for k, (tr, te) in enumerate(StratifiedKFold(folds, shuffle=True, random_state=seed).split(X1, y)):
        fit, cal = train_test_split(tr, test_size=0.25, stratify=y[tr], random_state=seed + k)
        det = m.train_mlp(X1[fit], y[fit], seed=seed + k)
        T = m.fit_temperature(m.predict_logits(det, X1[cal]), y[cal])
        p1[te] = m.sigmoid(m.predict_logits(det, X1[te]) / T)
        p2[te] = m.sigmoid(m.predict_logits(det, X2[te]) / T)
    return p1, p2


def build_policies(o1, o2, p1, p2):
    n = len(p1)
    a1 = p1 >= 0.5                                   # channel A, first look
    b1, _ = m.constraint_monitor(o1)                 # channel B, first look
    af = (p1 + p2) / 2 >= 0.5                        # channel A on the two looks combined
    disagree = a1 != b1
    uncertain = disagree | ((p1 >= 0.3) & (p1 <= 0.7))
    zeros, ones = np.zeros(n), np.ones(n)
    return {
        "0 never alarm (blind)":                 (np.zeros(n, bool), zeros),
        "1 learned only (A)":                    (a1, zeros),
        "2 rules only (B)":                      (b1, zeros),
        "3 either alarms (A or B)":              (a1 | b1, zeros),
        "4 both alarm (A and B)":                (a1 & b1, zeros),
        "5 always observe twice":                (af, ones),
        "6 observe on disagreement":             (np.where(disagree, af, a1 & b1), disagree.astype(float)),
        "7 observe on disagree/uncertain":       (np.where(uncertain, af, a1 & b1), uncertain.astype(float)),
    }


def score(y, alarm, extra_obs, c_miss, c_fa, c_obs):
    y, alarm = y.astype(bool), alarm.astype(bool)
    mt = m.metrics(y, alarm)
    cost = (c_miss * (y & ~alarm) + c_fa * (~y & alarm) + c_obs * extra_obs).mean()
    return {"f1": mt["f1"], "recall": mt["recall"], "false_alarm": mt["false_alarm_rate"],
            "obs_per_episode": float(np.mean(extra_obs)), "cost": float(cost)}


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", default="datasets/episodes.csv")
    ap.add_argument("--noise", type=float, nargs="+", default=[0.5, 1.0, 2.0])
    ap.add_argument("--repeats", type=int, default=3)
    ap.add_argument("--c_miss", type=float, default=10.0)
    ap.add_argument("--c_fa", type=float, default=2.0)
    ap.add_argument("--c_obs", type=float, default=0.2)
    ap.add_argument("--outdir", default="results")
    args = ap.parse_args()

    raw = pd.read_csv(args.data)
    y = 1 - raw["success"].to_numpy(int)
    print(f"{len(raw)} episodes, {y.sum()} failures ({100 * y.mean():.0f}%).  "
          f"costs: miss={args.c_miss} false-alarm={args.c_fa} extra-look={args.c_obs}")

    records = []
    for scale in args.noise:
        acc = {}
        for rep in range(args.repeats):
            rng = np.random.default_rng(int(scale * 100) * 1000 + rep)
            o1, o2 = observe(raw, rng, scale), observe(raw, rng, scale)
            p1, p2 = crossfit_two_obs(o1, o2, y, seed=rep)
            for name, (alarm, extra) in build_policies(o1, o2, p1, p2).items():
                acc.setdefault(name, []).append(score(y, alarm, extra, args.c_miss, args.c_fa, args.c_obs))

        print(f"\n=== noise scale {scale} (mean +- std over {args.repeats} noise draws) ===")
        print(f"{'policy':34s} {'F1':>11s} {'recall':>7s} {'false-alarm':>11s} {'looks/ep':>9s} {'cost/ep':>13s}")
        for name, runs in acc.items():
            f = lambda k: (np.mean([r[k] for r in runs]), np.std([r[k] for r in runs]))
            f1, rc, fa, ob, co = f("f1"), f("recall"), f("false_alarm"), f("obs_per_episode"), f("cost")
            print(f"{name:34s} {f1[0]:5.2f}+-{f1[1]:.2f} {rc[0]:7.2f} {fa[0]:11.2f} {ob[0]:9.2f} "
                  f"{co[0]:6.2f}+-{co[1]:.2f}")
            records.append({"noise": scale, "policy": name, "f1": f1[0], "f1_std": f1[1],
                            "recall": rc[0], "false_alarm": fa[0], "looks_per_episode": ob[0],
                            "cost": co[0], "cost_std": co[1]})

        # Paired cost difference vs policy 6 (same noise draw and folds for every policy).
        # NB: draws vary measurement noise and fold split, not the 500 episodes themselves.
        from scipy import stats
        ref = "6 observe on disagreement"
        print("  cost(policy 6) minus cost(other), mean and 95% CI over noise draws "
              "(negative = policy 6 cheaper; CI excluding 0 = clear difference):")
        for name, runs in acc.items():
            if name == ref or name.startswith("0"):
                continue
            diff = np.array([a["cost"] - b["cost"] for a, b in zip(acc[ref], runs)])
            half = (stats.t.ppf(0.975, len(diff) - 1) * diff.std(ddof=1) / np.sqrt(len(diff))
                    if len(diff) > 1 else float("nan"))
            print(f"    vs {name:34s} {diff.mean():+.3f} +- {half:.3f}")

    os.makedirs(args.outdir, exist_ok=True)
    pd.DataFrame(records).to_csv(os.path.join(args.outdir, "arbitration_results.csv"), index=False)
    print(f"\nSaved {args.outdir}/arbitration_results.csv")
