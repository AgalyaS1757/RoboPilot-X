# Stage 2 pre-registration (written before any Stage 2 episode is run)

**Status:** fixed before running. Any later change is a reported deviation.

## Question

Stages 1 and 1b (two independent held-out test sets, seeds 60000-60299 and 61000-61299) found that at
sensor-noise scale 2.0 an offline policy that looks again when the learned and the rule-based monitor
disagree has lower expected cost than looking at random times, than looking when two learned
detectors disagree (also at a matched look rate), and than the learned detector alone. At noise 0.5
and 1.0 there was no such advantage. The earlier closed-loop evaluation ran at noise 1.0, where the
offline analysis also found no advantage, and found no difference in task success between monitor
choices. This stage asks whether the offline advantage at noise 2.0 shows up as higher closed-loop
task success.

## Protocol

| Item | Choice |
|---|---|
| Code | `src/closed_loop_day9.py` exactly as in the committed repository (no changes) |
| Sensor noise | `--noise 2.0` (detector also trained at noise 2.0 from `datasets/episodes.csv`) |
| Attempts | 2 recovery attempts |
| Seeds | 70000-70599 (600 scenarios), never used before |
| Systems | A (blind), B2 (verified retry that re-observes first), E_A (learned monitor only), E_B (rule monitor only), E_nomem (look again on disagreement) |
| Not included | E_full and the memory (not part of this question), B, E_2look |

Command: `python src/closed_loop_day9.py --mode eval --noise 2.0 --n 600 --seed0 70000 --systems A B2 E_A E_B E_nomem --out results/stage2_noise2.csv`

## Hypotheses and decision rules

- **C1 (primary).** Final task success of E_nomem is higher than that of E_A. Supported only if the
  paired 95% bootstrap interval over scenarios of the success difference excludes zero.
- **C2.** Same rule for E_nomem against E_B.
- **Descriptive (no test).** Success, steps per episode, aborts, looks per episode, and the share of
  the blind robot's successful scenarios each system keeps, for every system. E_nomem against B2
  success. The by-fault recovery table.

## Power and expectations

With 600 paired scenarios the interval on a success difference is roughly plus or minus 1.5 to 2.5
points. The offline differences correspond to small changes in miss and false-alarm counts, so a
closed-loop difference below about 2 points would not be detectable. A null result is a real
possibility and will be reported as "not detectable at this sample size", not as evidence of no effect.

## Reporting

Everything above is reported whatever the outcome, together with the closed-loop noise-1.0 results
from the final evaluation. Closed-loop success uses the simulator's own success definition; faults
are injected and transient; the second look costs no simulation time. These limits are unchanged.
