"""RoboPilot-X Phase 8 (step 1): diagnose, verify, remember.

  diagnose()         rule violations -> failure type
  verify_release()   independent camera check of the final cube position (after release)
  ExperienceMemory   SQLite store of past recovery attempts; ranks actions by their success
                     on the most similar past failures (falls back to a fixed prior when the
                     memory has too little evidence)

  python recovery_day8.py --data datasets/episodes.csv --preds results/monitor_predictions.csv
Needs monitors_day6.py and arbitration_day7.py in the same folder.
"""
import argparse
import json
import math
import sqlite3
import time

import numpy as np
import pandas as pd

import arbitration_day7 as ar
import monitors_day6 as m

TRAY_XY = (0.5, 0.25)            # true tray centre in the simulator (used only to simulate the camera)
STAGE_TO_TYPE = {"grasp": "missed_grasp", "lift": "missed_grasp", "carry": "slip_drop", "place": "bad_place"}
PRIOR_ACTIONS = {                # candidate recoveries per failure type, in default order
    "missed_grasp": ["reposition_and_regrasp", "reobserve_then_regrasp"],
    "slip_drop": ["reobserve_then_regrasp", "reposition_and_regrasp"],
    "bad_place": ["replace_at_tray", "reobserve_then_regrasp"],
    "post_release_miss": ["reobserve_then_regrasp", "reposition_and_regrasp"],   # found only by the verifier
    "motion_timeout": ["reobserve_then_regrasp", "reposition_and_regrasp"],
    "unknown": ["reobserve_then_regrasp", "reposition_and_regrasp"],
}
SCALES = {"ee_cube_dist_mm": 20.0, "ee_tray_dist_mm": 30.0, "slip_mm": 20.0}   # for "similar case"


# ---------------------------------------------------------------- diagnosis
def diagnose(violated):
    """Earliest-stage rule wins: grasp problems, then carry problems, then placement."""
    v = set(violated)
    if v & {"gripper_empty", "grasp_misaligned", "cube_not_lifted"}:
        return "missed_grasp"
    if v & {"cube_dropped", "cube_slipping"}:
        return "slip_drop"
    if "off_target" in v:
        return "bad_place"
    if "timeout" in v:
        return "motion_timeout"
    return "unknown"


# ---------------------------------------------------------------- verifier
def verify_release(final_xy, tray_xy, tol=0.07):
    """Top-down camera check: is the cube inside the tray region? (cannot see height)"""
    return math.dist(final_xy, tray_xy) < tol


# ---------------------------------------------------------------- experience memory
class ExperienceMemory:
    def __init__(self, path=":memory:"):
        self.db = sqlite3.connect(path)
        self.db.execute("""CREATE TABLE IF NOT EXISTS experiences (
            id INTEGER PRIMARY KEY AUTOINCREMENT, ts REAL, failure_type TEXT,
            features TEXT, action TEXT, success INTEGER, steps INTEGER)""")
        self.db.commit()

    def add(self, failure_type, features, action, success, steps=0):
        self.db.execute("INSERT INTO experiences (ts, failure_type, features, action, success, steps) "
                        "VALUES (?,?,?,?,?,?)",
                        (time.time(), failure_type, json.dumps(features), action, int(success), int(steps)))
        self.db.commit()

    @staticmethod
    def _dist(a, b):
        keys = [k for k in SCALES if k in a and k in b]
        if not keys:
            return float("inf")
        return math.sqrt(sum(((a[k] - b[k]) / SCALES[k]) ** 2 for k in keys))

    def retrieve(self, failure_type, features, k=10):
        """The k most similar past cases of this failure type: (distance, action, success)."""
        rows = self.db.execute("SELECT features, action, success FROM experiences WHERE failure_type=?",
                               (failure_type,)).fetchall()
        return sorted(((self._dist(features, json.loads(f)), a, s) for f, a, s in rows),
                      key=lambda t: t[0])[:k]

    def rank_actions(self, failure_type, features, k=10, min_evidence=3):
        """[(action, smoothed success rate or None, n_cases)] best first.
        Actions with at least `min_evidence` similar past cases are ranked by their
        (successes+1)/(cases+2); the rest keep the default prior order, after them."""
        prior = PRIOR_ACTIONS.get(failure_type, ["safe_stop"])
        stats = {a: [0, 0] for a in prior}
        for _, act, s in self.retrieve(failure_type, features, k):
            if act in stats:
                stats[act][0] += s
                stats[act][1] += 1
        ranked = []
        for i, a in enumerate(prior):
            succ, n = stats[a]
            ranked.append((a, (succ + 1) / (n + 2) if n >= min_evidence else None, n, i))
        ranked.sort(key=lambda t: (t[1] is None, -(t[1] or 0), t[3]))
        return [(a, score, n) for a, score, n, _ in ranked]


def self_test():
    mem = ExperienceMemory()
    ft = "missed_grasp"
    prior_order = [a for a, _, _ in mem.rank_actions(ft, {"ee_cube_dist_mm": 10})]
    assert prior_order == PRIOR_ACTIONS[ft], "empty memory must follow the prior order"
    rng = np.random.default_rng(0)
    for _ in range(40):                                      # synthetic history
        small = {"ee_cube_dist_mm": float(rng.uniform(0, 15))}
        large = {"ee_cube_dist_mm": float(rng.uniform(60, 90))}
        mem.add(ft, small, "reposition_and_regrasp", rng.random() < 0.9)
        mem.add(ft, small, "reobserve_then_regrasp", rng.random() < 0.3)
        mem.add(ft, large, "reposition_and_regrasp", rng.random() < 0.2)
        mem.add(ft, large, "reobserve_then_regrasp", rng.random() < 0.85)
    best_small = mem.rank_actions(ft, {"ee_cube_dist_mm": 8})[0][0]
    best_large = mem.rank_actions(ft, {"ee_cube_dist_mm": 75})[0][0]
    assert best_small == "reposition_and_regrasp", best_small
    assert best_large == "reobserve_then_regrasp", best_large
    print("Memory self-test PASSED (empty -> prior order; retrieval prefers the action that "
          "worked on similar cases)")


# ---------------------------------------------------------------- evaluation
if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", default="datasets/episodes.csv")
    ap.add_argument("--preds", default=None, help="results/monitor_predictions.csv (optional)")
    ap.add_argument("--noise", type=float, default=1.0)
    args = ap.parse_args()

    self_test()
    raw = pd.read_csv(args.data)
    y = 1 - raw["success"].to_numpy(int)
    rng = np.random.default_rng(0)

    # --- diagnosis from one noisy observation ---
    obs = ar.observe(raw, rng, args.noise)
    _, violated = m.constraint_monitor(obs)
    diag = np.array([diagnose(v) for v in violated])
    truth = raw["failure_stage"].map(STAGE_TO_TYPE).fillna("none").to_numpy()
    fail = y == 1
    print(f"\n=== Diagnosis on the {fail.sum()} failed episodes (noise scale {args.noise}) ===")
    print(pd.crosstab(pd.Series(truth[fail], name="true type"), pd.Series(diag[fail], name="diagnosed")))
    correct = (diag[fail] == truth[fail]).mean()
    print(f"Correct: {100 * correct:.0f}%   unknown (no rule fired): {100 * (diag[fail] == 'unknown').mean():.0f}%")

    # --- post-release verifier (camera only) ---
    fx = raw["final_x"].to_numpy() + rng.normal(0, 0.004 * args.noise, len(raw))
    fy = raw["final_y"].to_numpy() + rng.normal(0, 0.004 * args.noise, len(raw))
    tx = TRAY_XY[0] + rng.normal(0, 0.003 * args.noise, len(raw))
    ty = TRAY_XY[1] + rng.normal(0, 0.003 * args.noise, len(raw))
    says_fail = np.hypot(fx - tx, fy - ty) >= 0.07
    mt = m.metrics(y, says_fail)
    print(f"\n=== Post-release verifier (camera view of the cube, after release) ===")
    print(f"F1 {mt['f1']:.2f}  recall {mt['recall']:.2f}  false-alarm {mt['false_alarm_rate']:.2f}  "
          f"(missed failures {mt['fn']}, false alarms {mt['fp']})")
    if args.preds:
        p = pd.read_csv(args.preds)[["seed", "alarm_A", "alarm_B"]]
        d = raw.assign(says_fail=says_fail).merge(p, on="seed")
        blind = d[(d.success == 0) & (d.alarm_A == 0) & (d.alarm_B == 0)]
        print(f"Failures neither monitor flagged before release: {len(blind)}; "
              f"verifier catches {int(blind.says_fail.sum())} of them after release.")
    print("\nNote: this success definition is nearly the verifier's own rule, so its accuracy is "
          "optimistic in simulation; report it as an upper bound.")
