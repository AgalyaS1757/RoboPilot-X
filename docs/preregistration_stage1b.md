# Stage 1b pre-registration (written before the Stage 1b test set exists)

**Status:** fixed before generating `datasets/test_new2.csv`. Any later change is a reported deviation.

## Why a follow-up

Stage 1 (commit `04c4b2a`, test seeds 60000-60299) supported H2 at noise 2.0: looking again at
disagreements beat random looks at the same rate. It could not settle H1, because the fixed
percentile thresholds gave the two-detector policies a different look rate from policy 6 (at noise
2.0, policy 6 looked about 29% of the time, the two-detector policies 15% and 6%). The Stage 1
protocol said to interpret costs only at comparable look rates, so H1 is re-tested here with the
look rates matched.

## Data and protocol

Same as Stage 1 unless stated: training data `datasets/episodes.csv`; **new test set
`datasets/test_new2.csv`, 300 episodes, seeds 61000-61299, generated once**; noise levels 0.5, 1.0,
2.0; 10 noise draws; costs miss 10, false alarm 2 (primary) and 5 (sensitivity), look 0.2.

New policy **8m**: two-detector disagreement whose trigger threshold is chosen so that it looks
exactly as often as policy 6 in the same noise draw. The threshold uses only the two detectors'
disagreement on the unlabelled test inputs (no outcomes), so it is label-free but not inductive.
After the second look it decides on the average of both detectors over both looks, as in policy 8.

## Hypotheses and decision rules

- **H1b (primary).** At noise 1.0 and 2.0, policy 6 has lower expected cost than policy 8m. Supported
  at a noise level only if the 95% interval of the paired cost difference over noise draws excludes
  zero in policy 6's favour at that level.
- **H2b (replication).** At noise 2.0, policy 6 has lower expected cost than policy 9 (random looks at
  the same rate), same decision rule. Noise 1.0 is reported but not a hypothesis.
- **Descriptive.** The cost difference between policy 6 and policy 4 (both monitors must alarm, no
  second look) at every noise level. Stage 1 suggests policy 4 is as good or better below noise 2.0.

## Reporting

All noise levels, both cost settings, and the look rates are reported whether or not they support
the hypotheses. If Stage 1b and Stage 1 disagree, both are reported. Neither stage tests
closed-loop task success; offline policy cost uses assumed costs and assumed sensor noise.
