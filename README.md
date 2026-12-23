# RoboPilot-X

A simulated robot arm (PyBullet, KUKA iiwa) that picks a cube, watches its own execution with two
independent failure monitors, decides what to do when they disagree, recovers from failures, and
verifies the result. **Everything here is simulation. No physical robot was used.**

The research question: when a robot's failure monitors disagree, is that worth a second look?
The findings, with every number traced to a generated file, are in
[`results/report/results_summary.md`](results/report/results_summary.md); the write-up is
[`docs/research_report.md`](docs/research_report.md); the limitations are in
[`docs/limitations.md`](docs/limitations.md). Read the limitations before citing any result.

## Layout

| Path | Contents |
|---|---|
| `src/` | All code. Run every script from the repository root, as `python src/NAME.py` |
| `datasets/` | Generated episodes: development data (`episodes.csv`) and fresh test sets |
| `results/` | Raw outputs of every experiment, the measured reachability map, the memory database |
| `results/report/` | Generated tables, figures and `results_summary.md` (rebuilt by `report_assets_day11.py`) |
| `docs/` | Research report, literature review, limitations, module map, and the pre-registrations |

## Setup

Tested with Python 3.13 on Google Colab (pybullet 3.2.7, opencv-python-headless 5.1.0.95,
numpy 2.4.6; other packages unpinned).

    pip install -r requirements.txt

PyBullet has no prebuilt package for Python 3.13 and compiles from source, which takes several
minutes. If you rebuild often, keep the compiled `.whl` file and install that instead.

## Verify (a few minutes)

    python src/check_report_numbers_day14.py    # every headline number in the report against the result files
    python src/reproduce_check_day15.py         # re-runs a sample from scratch and compares it to the stored results
    python src/report_assets_day11.py           # rebuilds all tables and figures from results/

The first two print PASS or FAIL per check and exit with code 1 on any failure. A missing input file
gives SKIP, never PASS.

## Reproduce the full results

Long runs save after every episode and resume if re-run with the same command.

    python src/episodes_day5.py --n 500 --out datasets/episodes.csv
    python src/monitors_day6.py --data datasets/episodes.csv
    python src/arbitration_day7.py --data datasets/episodes.csv --noise 0.5 1 2 --repeats 10
    python src/reachability_day10.py
    python src/closed_loop_day9.py --mode warmup --n 200 --seed0 20000
    python src/closed_loop_day9.py --mode eval --n 300 --seed0 40000 --out results/final_2attempts.csv
    python src/closed_loop_day9.py --mode eval --n 300 --seed0 40000 --attempts 1 --systems A B B2 E_nomem E_full --out results/final_1attempt.csv

Offline stages (no simulator needed once the test sets exist):

    python src/episodes_day5.py --n 300 --seed0 60000 --out datasets/test_new.csv
    python src/offline_extra_day13.py --train-data datasets/episodes.csv --test-data datasets/test_new.csv
    python src/episodes_day5.py --n 300 --seed0 61000 --out datasets/test_new2.csv
    python src/offline_extra_day13.py --test-data datasets/test_new2.csv --outdir results/stage1b

Closed loop at sensor-noise scale 2.0:

    python src/closed_loop_day9.py --mode eval --noise 2.0 --n 600 --seed0 70000 --systems A B2 E_A E_B E_nomem --out results/stage2_noise2.csv

Demo video (headless, writes `results/demo/demo.mp4`): `python src/demo_day16.py`

## Seed ranges

Ranges are kept separate on purpose, so no result is tested on data used to build or tune it.

| Seeds | Used for |
|---|---|
| 0-499 | Development episodes for the monitors (`datasets/episodes.csv`) |
| 10000-10299 | Early held-out file (`datasets/test_final.csv`); the first dozen seeds were used for debugging |
| 20000-20199 | Experience-memory warm-up |
| 30000-30299 | Development closed-loop evaluation (used while building; not the final numbers) |
| 40000-40299 | Final held-out closed-loop evaluation |
| 50000+ | Debugging and smoke tests |
| 60000-60299 | Offline Stage 1 test set |
| 61000-61299 | Offline Stage 1b test set |
| 70000-70599 | Closed-loop Stage 2 (noise 2.0) |

## Systems compared in the closed loop

A blind robot; B verified retry from the old cube position; B2 verified retry that re-observes
first; E_A learned monitor only; E_B rule monitor only; E_2look always looks twice; E_nomem looks
again when the two monitors disagree; E_full adds the experience memory. Every system sees the same
scenario for the same seed, so comparisons are paired.

## Pre-registration

Hypotheses and decision rules for the offline Stage 1, Stage 1b and the closed-loop Stage 2 were
committed before their data existed: `docs/preregistration_stage1.md`, `..._stage1b.md`,
`..._stage2.md`. `docs/research_report.md`, Appendix A, lists the decisions made after seeing
results. The code that produced `results/final_*.csv` is the repository tag `final-eval-results`.

## License

MIT (see `LICENSE`).
