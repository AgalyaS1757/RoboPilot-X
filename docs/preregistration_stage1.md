# Stage 1 pre-registration (written before any Stage 1 result exists)

**Date:** December 2026. **Status:** fixed before the first run. Changes after seeing results must be
listed as deviations in the report.

## Question

Is it the *heterogeneity* of the two monitors (a learned detector against hand-written rules) that
makes disagreement a useful trigger for a second look, or would disagreement between two copies of
the same kind of learned detector (the RESETTLE-style trigger) do as well, or would looking at
random times do as well?

## Data and protocol

| Item | Choice |
|---|---|
| Training data | `datasets/episodes.csv` (seeds 0-499), unchanged |
| Test data | `datasets/test_new.csv`: 300 new episodes, seeds 60000-60299, generated once, never used for training or tuning |
| Detector 1 | The existing MLP (same architecture, calibration as in `monitors_day6.py`) |
| Detector 2 | Same architecture, trained on a bootstrap resample of the same training rows, different seed |
| Trigger for the RESETTLE-style policies | Absolute difference between the two detectors' probabilities exceeds the P85 (or P95) of that difference on the calibration split of the training data. Percentiles are fixed here and not tuned. |
| Noise levels | 0.5, 1.0, 2.0 (sensor-noise scale, as in `arbitration_day7.py`) |
| Repeats | 10 noise draws per level |
| Costs | miss 10, false alarm 2, extra look 0.2 (primary); false alarm 5 as a sensitivity run |

## Policies compared

Policies 0-7 are the existing ones from `arbitration_day7.py`. New: **8** two-detector disagreement
(P85 and P95 variants), which looks again when the detectors disagree and decides on the average of
both detectors over both looks; **9** random looks at the same rate as policy 6, deciding with the
learned detector on the two looks combined.

## Hypotheses and decision rules

- **H1 (primary).** At noise 1.0 and 2.0, policy 6 (heterogeneous disagreement) has lower expected
  cost than policy 8 (two-detector disagreement), for both percentiles. Supported only if the 95%
  interval of the paired cost difference over noise draws excludes zero in policy 6's favour at that
  noise level.
- **H2 (control).** At noise 1.0 and 2.0, policy 6 has lower expected cost than policy 9 (random
  looks at the same rate). Same decision rule.
- **Context, not a hypothesis.** Policy 6 against rules-only (policy 2) and learned-only (policy 1).
  Earlier development runs suggest policy 6 and rules-only are close, which would mean any advantage
  comes from the rule monitor's information, not from the disagreement trigger itself.

## What will be reported regardless of outcome

All three noise levels, both cost settings, the look rate of every policy, and every comparison
above, including those that are not significant. Interpretation of the policies is only valid at
comparable look rates; look rates are printed beside each cost.

## Known limits of this stage

- Only measurement noise varies between draws; the 300 test episodes are fixed, so intervals do not
  capture episode-sampling uncertainty.
- A second look is free of time in this offline analysis (only the assumed 0.2 cost applies).
- Costs and noise levels are assumptions, not measurements.
- Offline policy cost is not the same as closed-loop task success.
