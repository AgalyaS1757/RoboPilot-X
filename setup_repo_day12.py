"""RoboPilot-X: one-time repository organiser.

Moves the validated scripts into src/ WITHOUT editing them (every reported result came from this
exact code), fixes .gitignore so the report figures are tracked, and writes README.md,
requirements.txt, docs/module_map.md and docs/limitations.md. Then checks that every script still
compiles and that the command-line scripts still start from the repository root.

  python setup_repo_day12.py            (run from the repository root)
  python setup_repo_day12.py --no-run-check
"""
import argparse
import glob
import os
import shutil
import subprocess
import sys

ME = os.path.basename(__file__)
CLI_SCRIPTS = ["episodes_day5", "monitors_day6", "arbitration_day7", "reachability_day10",
               "closed_loop_day9", "report_assets_day11", "manipulation_day4", "language_day3",
               "perception_day2", "recovery_day8"]

README = """# RoboPilot-X

A simulated robot arm (PyBullet, KUKA iiwa) that picks a cube, watches its own execution with two
independent failure monitors, decides what to do when they disagree, recovers from failures, and
verifies the result. **Everything here is simulation. No physical robot was used.**

The research question: does a robot make better decisions when its failure monitors disagree?
The honest answer from this repository's experiments is in `results/report/results_summary.md`
and the limitations are in `docs/limitations.md`.

## Layout

| Folder | Contents |
|---|---|
| `src/` | All code (validated scripts, unchanged). Run them from the repository root. |
| `datasets/` | Generated episodes: `episodes.csv` (development data), `test_final.csv` |
| `results/` | Raw outputs: closed-loop evaluations, monitor results, reachability map, memory database |
| `results/report/` | Generated tables (`tables/`), figures (`figures/`) and `results_summary.md` |
| `docs/` | `module_map.md` (original plan against what exists) and `limitations.md` |

## Setup

Tested with Python 3.13 on Google Colab (pybullet 3.2.7, opencv-python-headless 5.1.0.95,
numpy 2.4.6). Other packages are unpinned.

    pip install -r requirements.txt

## Reproduce the results

Run every command from the repository root. Seed ranges are kept separate on purpose.

| Seeds | Used for |
|---|---|
| 0-499 | Development episodes for the monitors (`datasets/episodes.csv`) |
| 10000+ | Held-out episode file used for early checks (`datasets/test_final.csv`) |
| 20000-20199 | Experience-memory warm-up |
| 30000-30299 | Development evaluation (used while building; not the final numbers) |
| 40000-40299 | Final held-out evaluation |
| 50000+ | Debugging and smoke tests |

    python src/episodes_day5.py --n 500 --out datasets/episodes.csv
    python src/monitors_day6.py --data datasets/episodes.csv
    python src/arbitration_day7.py --data datasets/episodes.csv --noise 0.5 1 2 --repeats 10
    python src/reachability_day10.py
    python src/closed_loop_day9.py --mode warmup --n 200 --seed0 20000
    python src/closed_loop_day9.py --mode eval --n 300 --seed0 40000 --out results/final_2attempts.csv
    python src/closed_loop_day9.py --mode eval --n 300 --seed0 40000 --attempts 1 --systems A B B2 E_nomem E_full --out results/final_1attempt.csv
    python src/report_assets_day11.py

The closed-loop evaluation is long (tens of minutes). It saves after every episode and resumes
if re-run with the same command. The first scripts to try: `python src/robopilot_day1.py`
(one pick-and-place with the 3D window) and `python src/closed_loop_day9.py --help`.

## Systems compared in the closed loop

A blind robot; B verified retry from the old cube position; B2 verified retry that re-observes
first; E_A / E_B / E_2look / E_nomem / E_full are RoboPilot-X variants (learned monitor only, rule
monitor only, always look twice, observe on disagreement, plus experience memory).
"""

REQUIREMENTS = """pybullet==3.2.7
numpy
opencv-python-headless
pandas
scikit-learn
scipy
torch
matplotlib
"""

MODULE_MAP = """# Original plan against what exists

| Planned module | Where it lives now |
|---|---|
| simulation/environment.py, robot_arm.py, objects.py, camera.py | `src/robopilot_day1.py` (scene, camera capture, IK motion); `src/manipulation_day4.py` (two-finger gripper, moves, sorting) |
| perception/object_detection.py, scene_understanding.py | `src/perception_day2.py` (HSV colour detection, pixel-to-world conversion) |
| perception/object_tracking.py | Not a separate module: objects are re-detected from a fresh image when needed |
| language/instruction_parser.py, task_representation.py | `src/instruction_parser.py` (rule-based parser; the task is a small dictionary) |
| planning/task_planner.py, grasp_planner.py | `src/language_day3.py` (language to action), `src/manipulation_day4.py` (top-down grasp) |
| planning/motion_planner.py | **Not implemented.** Motion is inverse kinematics only, with no collision-aware planning |
| monitoring/failure_detector.py, confidence_estimator.py | `src/monitors_day6.py` (PyTorch MLP, temperature-scaled probabilities) |
| monitoring/constraint_monitor.py | `src/monitors_day6.py` (`RULES`) |
| monitoring/risk_arbitrator.py | `src/arbitration_day7.py` (offline policy comparison); `monitor_decision` in `src/closed_loop_day9.py` |
| recovery/diagnosis.py, experience_memory.py | `src/recovery_day8.py` |
| recovery/recovery_selector.py, recovery_verifier.py | `plan_actions` and `verify` in `src/closed_loop_day9.py` |
| experiments/baselines.py, ablation.py | System definitions in `src/closed_loop_day9.py` (A, B, B2, E_*) |
| experiments/evaluation.py | `summarise` in `src/closed_loop_day9.py`; `src/report_assets_day11.py` |
| dashboard/app.py | **Not implemented** |

Also not implemented from the original plan: a formal (Bayesian or POMDP) arbitration rule,
conformal prediction, occlusion in the sensor-noise model, generalisation tests (new object shapes
and layouts), and any real-robot validation.
"""

LIMITATIONS = """# Limitations

- Simulation only. No physical robot was used, so nothing here is evidence about real hardware.
- Sensor-noise levels and the offline cost weights are assumptions, not measurements.
- Faults are injected and transient: they affect the first attempt only.
- The containment rim around the table exists only in the closed-loop world. The monitors were
  trained on data generated without it.
- The slip-rule threshold (25 mm) was tuned on the development set.
- The reachability gate is conservative: any 5 cm grid cell touching a measured unreachable point
  counts as unreachable, so the "already out of reach" share is an upper bound.
- The post-release verifier is nearly the success definition itself, so its accuracy is an upper
  bound.
- A second observation costs nothing in the closed-loop simulator, so always-looking-twice cannot
  be penalised there. The offline analysis uses an assumed cost per look.
- Many paired comparisons are reported without correction for multiple testing. Large effects
  (against the blind and fixed-retry baselines) are far outside their intervals; small differences
  between the RoboPilot-X variants are descriptive.
- Part of the natural failure rate (failures with no injected fault) is unexplained.
- Per-fault differences between systems rest on a handful of scenarios each.
"""

GITIGNORE = """__pycache__/
*.png
!results/report/figures/*.png
*.pt
*.zip
.ipynb_checkpoints/
sample_data/
"""


def run(cmd, **kw):
    return subprocess.run(cmd, capture_output=True, text=True, **kw)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--no-run-check", action="store_true")
    args = ap.parse_args()

    in_src = os.path.isdir("src") and os.path.exists("src/closed_loop_day9.py")
    if not in_src and not os.path.exists("closed_loop_day9.py"):
        sys.exit("Run this from the repository root (closed_loop_day9.py was not found).")
    os.makedirs("src", exist_ok=True)
    os.makedirs("docs", exist_ok=True)

    is_git = run(["git", "rev-parse", "--is-inside-work-tree"]).returncode == 0
    moved = []
    for f in sorted(glob.glob("*.py")):
        if f == ME:
            continue
        if is_git and run(["git", "ls-files", "--error-unmatch", f]).returncode == 0:
            run(["git", "mv", f, f"src/{f}"])
        else:
            shutil.move(f, f"src/{f}")
        moved.append(f)
    print(f"Moved {len(moved)} scripts into src/ unchanged: {', '.join(moved) or '(none, already there)'}")

    for path, text in [("README.md", README), ("requirements.txt", REQUIREMENTS),
                       ("docs/module_map.md", MODULE_MAP), ("docs/limitations.md", LIMITATIONS),
                       (".gitignore", GITIGNORE)]:
        with open(path, "w") as fh:
            fh.write(text)
    print("Wrote README.md, requirements.txt, .gitignore, docs/module_map.md, docs/limitations.md")

    problems = []
    for f in sorted(glob.glob("src/*.py")):
        r = run([sys.executable, "-m", "py_compile", f])
        if r.returncode:
            problems.append(f"{f} does not compile: {r.stderr.strip()[-200:]}")
    print(f"Compile check: {'all scripts compile' if not problems else 'PROBLEMS'}")

    if not args.no_run_check:
        for name in CLI_SCRIPTS:
            r = run([sys.executable, f"src/{name}.py", "--help"])
            ok = r.returncode == 0 and "usage" in (r.stdout + r.stderr).lower()
            print(f"  src/{name}.py --help: {'ok' if ok else 'FAILED'}")
            if not ok:
                problems.append(f"src/{name}.py --help failed: {(r.stderr or r.stdout).strip()[-300:]}")
    for pr in problems:
        print("PROBLEM:", pr)
    print("\nDone." if not problems else "\nDone, with problems above.")
    print("Next: git add -A && git commit, then tag the commit that produced the final results.")


if __name__ == "__main__":
    main()
