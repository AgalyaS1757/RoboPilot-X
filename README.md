# RoboPilot-X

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
