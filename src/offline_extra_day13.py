"""RoboPilot-X Stage 1: is it the heterogeneity of the monitors that makes disagreement useful?

Trains on the development episodes and evaluates on a FRESH test set. Reuses arbitration_day7.py
unchanged (noise model, policies 0-7, scoring) and adds two policies:

  8  two-detector disagreement (RESETTLE-style): look again when two independently trained
     learned detectors disagree (threshold = a percentile of their disagreement on the
     calibration split of the training data)
  9  random looks at the same rate as policy 6 (control: is it just "more looks"?)
  8m two-detector disagreement whose threshold is set so that it looks exactly as often as
     policy 6 (label-free: uses only the detectors' disagreement on the test inputs). Added for
     Stage 1b; it does not change any other policy's numbers.

  python offline_extra_day13.py --train-data datasets/episodes.csv --test-data datasets/test_new.csv
See docs/preregistration_stage1.md for the hypotheses and decision rules fixed in advance.
"""
import argparse
import os

import numpy as np
import pandas as pd
from scipy import stats
from sklearn.model_selection import train_test_split

import arbitration_day7 as ar
import monitors_day6 as m


def prob(det, T, obs):
    return m.sigmoid(m.predict_logits(det, obs[m.FEATURES_A].to_numpy(float)) / T)


def run_repeat(train_raw, test_raw, scale, rep, percentiles, costs):
    rng = np.random.default_rng(900000 + int(scale * 100) * 1000 + rep)
    ytr, yte = 1 - train_raw["success"].to_numpy(int), 1 - test_raw["success"].to_numpy(int)
    otr = ar.observe(train_raw, rng, scale)                    # noisy training inputs, one look
    o1, o2 = ar.observe(test_raw, rng, scale), ar.observe(test_raw, rng, scale)
    Xtr = otr[m.FEATURES_A].to_numpy(float)
    fit, cal = train_test_split(np.arange(len(ytr)), test_size=0.25, stratify=ytr, random_state=rep)

    d1 = m.train_mlp(Xtr[fit], ytr[fit], seed=rep)             # detector 1
    T1 = m.fit_temperature(m.predict_logits(d1, Xtr[cal]), ytr[cal])
    boot = np.random.default_rng(777 + rep).choice(fit, size=len(fit), replace=True)
    d2 = m.train_mlp(Xtr[boot], ytr[boot], seed=rep + 1000)    # detector 2: bootstrap + new seed
    T2 = m.fit_temperature(m.predict_logits(d2, Xtr[cal]), ytr[cal])

    p1a, p2a = prob(d1, T1, o1), prob(d1, T1, o2)              # detector 1 on look 1 / look 2
    p1b, p2b = prob(d2, T2, o1), prob(d2, T2, o2)              # detector 2 on look 1 / look 2
    dcal = np.abs(prob(d1, T1, otr.iloc[cal]) - prob(d2, T2, otr.iloc[cal]))   # calibration spread

    pol = ar.build_policies(o1, o2, p1a, p2a)                  # policies 0-7, exactly as before
    mean2, mean4 = (p1a + p1b) / 2, (p1a + p2a + p1b + p2b) / 4
    for q in percentiles:
        trig = np.abs(p1a - p1b) > np.percentile(dcal, q)
        pol[f"8 two-detector disagreement (P{q})"] = (np.where(trig, mean4 >= 0.5, mean2 >= 0.5),
                                                      trig.astype(float))
    rate6 = pol["6 observe on disagreement"][1].mean()
    spread = np.abs(p1a - p1b)                                 # rate-matched two-detector trigger
    k = int(round(rate6 * len(spread)))
    trigm = spread >= np.sort(spread)[::-1][k - 1] if k > 0 else np.zeros(len(spread), bool)
    pol["8m two-detector disagreement (rate-matched)"] = (
        np.where(trigm, mean4 >= 0.5, mean2 >= 0.5), trigm.astype(float))
    rtrig = np.random.default_rng(555 + rep).random(len(yte)) < rate6
    pol["9 random looks (rate of policy 6)"] = (np.where(rtrig, (p1a + p2a) / 2 >= 0.5, p1a >= 0.5),
                                                rtrig.astype(float))
    return {name: ar.score(yte, alarm, extra, *costs) for name, (alarm, extra) in pol.items()}


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--train-data", default="datasets/episodes.csv")
    ap.add_argument("--test-data", default="datasets/test_new.csv")
    ap.add_argument("--noise", type=float, nargs="+", default=[0.5, 1.0, 2.0])
    ap.add_argument("--repeats", type=int, default=10)
    ap.add_argument("--percentiles", type=int, nargs="+", default=[85, 95])
    ap.add_argument("--c_miss", type=float, default=10.0)
    ap.add_argument("--c_fa", type=float, default=2.0)
    ap.add_argument("--c_obs", type=float, default=0.2)
    ap.add_argument("--outdir", default="results/stage1")
    args = ap.parse_args()

    train, test = pd.read_csv(args.train_data), pd.read_csv(args.test_data)
    costs = (args.c_miss, args.c_fa, args.c_obs)
    yte = 1 - test["success"].to_numpy(int)
    print(f"train: {len(train)} episodes   test: {len(test)} episodes, {yte.sum()} failures "
          f"({100 * yte.mean():.0f}%)   costs: miss={costs[0]} false-alarm={costs[1]} look={costs[2]}")
    os.makedirs(args.outdir, exist_ok=True)
    ref = "6 observe on disagreement"
    rows, paired = [], []
    for scale in args.noise:
        acc = {}
        for rep in range(args.repeats):
            for name, sc in run_repeat(train, test, scale, rep, args.percentiles, costs).items():
                acc.setdefault(name, []).append(sc)
        print(f"\n=== noise scale {scale} (mean +- std over {args.repeats} noise draws; test set fixed) ===")
        print(f"{'policy':38s} {'F1':>5s} {'recall':>7s} {'false-alarm':>11s} {'looks/ep':>9s} {'cost/ep':>13s}")
        for name, runs in acc.items():
            g = lambda k: (np.mean([r[k] for r in runs]), np.std([r[k] for r in runs]))
            f1, rc, fa, ob, co = g("f1"), g("recall"), g("false_alarm"), g("obs_per_episode"), g("cost")
            print(f"{name:38s} {f1[0]:5.2f} {rc[0]:7.2f} {fa[0]:11.2f} {ob[0]:9.2f} {co[0]:6.2f}+-{co[1]:.2f}")
            rows.append({"noise": scale, "policy": name, "f1": f1[0], "recall": rc[0], "false_alarm": fa[0],
                         "looks_per_episode": ob[0], "cost": co[0], "cost_std": co[1]})
        print("  cost(policy 6) minus cost(other); mean and 95% CI over noise draws "
              "(negative = policy 6 cheaper; CI excluding 0 = clear):")
        for name, runs in acc.items():
            if name == ref or name.startswith("0"):
                continue
            diff = np.array([a["cost"] - b["cost"] for a, b in zip(acc[ref], runs)])
            half = stats.t.ppf(0.975, len(diff) - 1) * diff.std(ddof=1) / np.sqrt(len(diff))
            clear = "clear" if abs(diff.mean()) > half else "not clear"
            print(f"    vs {name:36s} {diff.mean():+.3f} +- {half:.3f}  {clear}")
            paired.append({"noise": scale, "other": name, "diff": diff.mean(), "ci_half": half, "clear": clear})
    pd.DataFrame(rows).to_csv(f"{args.outdir}/stage1_policies.csv", index=False)
    pd.DataFrame(paired).to_csv(f"{args.outdir}/stage1_paired.csv", index=False)
    print(f"\nSaved {args.outdir}/stage1_policies.csv and stage1_paired.csv")
