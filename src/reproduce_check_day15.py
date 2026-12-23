"""RoboPilot-X: does a fresh clone reproduce the stored results?

Re-runs a SAMPLE from scratch and compares it with the stored files:
  1. the first N episodes of datasets/episodes.csv (seeds 0..N-1)
  2. the first M scenarios of the final closed-loop evaluation (seeds 40000..40000+M-1) for systems
     A, B2, E_nomem and E_full, against results/final_2attempts.csv
  3. the report-number checker (src/check_report_numbers_day14.py)

  python src/reproduce_check_day15.py                (about 2-3 minutes)
  python src/reproduce_check_day15.py --episodes 40 --scenarios 30

Run from the repository root, ideally in a fresh clone. Exit code 1 on any mismatch.
"""
import argparse
import math
import subprocess
import sys

import pandas as pd

FLOAT_COLS = ["q_grasp", "q_carry", "cube_z_carry", "slip_mm", "ee_cube_dist_mm", "ee_tray_dist_mm",
              "final_x", "final_y"]
EXACT_COLS = ["fault", "success", "failure_stage"]
LOOP_COLS = ["final_success", "aborted", "steps", "n_recovery", "actions"]


def norm(v):
    return "" if (isinstance(v, float) and math.isnan(v)) or v is None else str(v)


def compare(stored, fresh, key, exact_cols, float_cols=(), tol=1e-3):
    """Compare fresh rows (list of dicts) with the stored DataFrame. Returns (n_ok, mismatches)."""
    stored = stored.set_index(key)
    bad, ok = [], 0
    for row in fresh:
        k = tuple(row[c] for c in key) if isinstance(key, list) else row[key]
        if k not in stored.index:
            bad.append((k, "missing from stored file", None, None))
            continue
        s = stored.loc[k]
        diffs = [(c, norm(s[c]), norm(row[c])) for c in exact_cols if norm(s[c]) != norm(row[c])]
        diffs += [(c, s[c], row[c]) for c in float_cols if abs(float(s[c]) - float(row[c])) > tol]
        if diffs:
            bad.append((k, *diffs[0], len(diffs)))
        else:
            ok += 1
    return ok, bad


def report(title, ok, bad, total):
    print(f"{title}: {ok}/{total} identical")
    for b in bad[:5]:
        print("   MISMATCH", b)
    return not bad


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--episodes", type=int, default=20)
    ap.add_argument("--scenarios", type=int, default=15)
    args = ap.parse_args()

    import closed_loop_day9 as cl      # imports the other modules; run from the repo root
    import episodes_day5 as ep
    import recovery_day8 as rc

    all_ok = True

    # 1. episode generator
    stored = pd.read_csv("datasets/episodes.csv")
    fresh = [r for r in (ep.run_episode(s) for s in range(args.episodes)) if r is not None]
    ok, bad = compare(stored, fresh, "seed", EXACT_COLS, FLOAT_COLS)
    all_ok &= report("1. episode generator (seeds 0..%d)" % (args.episodes - 1), ok, bad, len(fresh))

    # 2. closed loop (final evaluation, 2 attempts, noise 1.0)
    stored = pd.read_csv("results/final_2attempts.csv")
    detector = cl.train_detector("datasets/episodes.csv", 1.0)
    mem = rc.ExperienceMemory("results/memory.db")
    fresh = []
    for i in range(args.scenarios):
        sc = cl.make_scenario(40000 + i)
        for system in ["A", "B2", "E_nomem", "E_full"]:
            row = cl.run_episode(sc, system, detector, mem, "eval", 1.0)
            if row is not None:
                fresh.append(row)
    ok, bad = compare(stored, fresh, ["seed", "system"], LOOP_COLS)
    all_ok &= report("2. closed loop (seeds 40000..%d, 4 systems)" % (40000 + args.scenarios - 1), ok, bad, len(fresh))

    # 3. report numbers
    r = subprocess.run([sys.executable, "src/check_report_numbers_day14.py"], capture_output=True, text=True)
    tail = [ln for ln in r.stdout.strip().splitlines() if ln.strip()][-1:]
    print("3. report numbers:", tail[0] if tail else "(no output)", f"(exit code {r.returncode})")
    all_ok &= r.returncode == 0

    print("\nREPRODUCED" if all_ok else "\nNOT REPRODUCED: see the mismatches above")
    sys.exit(0 if all_ok else 1)
