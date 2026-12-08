# RoboPilot-X: results summary

All results are from simulation. Numbers are computed from the files in `results/`; confidence intervals are 95% bootstrap intervals over scenarios.

## Closed-loop evaluation, 2 attempts (300 held-out scenarios)

### Systems (2 attempts)

| system | description | success % | 95% CI low | 95% CI high | recovered of A's failures % | kept of A's successes % | steps per episode | looks per episode | aborts | pushed out of reach |
|---|---|---|---|---|---|---|---|---|---|---|
| A | blind (no monitoring, no recovery) | 59.3 | 54.0 | 65.0 | 0.0 | 100.0 | 2460.0 | 0.0 | 0 | 0 |
| B | verified retry from the old cube position | 59.7 | 54.3 | 65.3 | 0.8 | 100.0 | 4370.0 | 0.0 | 0 | 0 |
| B2 | verified retry that re-observes first | 84.3 | 80.0 | 88.0 | 61.5 | 100.0 | 3649.4 | 0.0 | 0 | 3 |
| E_A | RoboPilot-X, learned monitor only | 84.0 | 79.7 | 88.0 | 61.5 | 99.4 | 3187.2 | 0.0 | 101 | 3 |
| E_B | RoboPilot-X, rule monitor only | 83.7 | 79.3 | 87.7 | 61.5 | 98.9 | 3272.6 | 0.0 | 132 | 3 |
| E_2look | RoboPilot-X, always looks twice | 83.7 | 79.3 | 87.7 | 60.7 | 99.4 | 3168.4 | 1.0 | 102 | 3 |
| E_nomem | RoboPilot-X, observe on disagreement | 84.0 | 79.7 | 88.0 | 61.5 | 99.4 | 3173.2 | 0.1 | 102 | 3 |
| E_full | RoboPilot-X, + experience memory | 84.0 | 79.7 | 88.0 | 61.5 | 99.4 | 3090.8 | 0.1 | 102 | 3 |

### Paired differences (2 attempts)

| comparison | success diff (pts) | CI low | CI high | clear (CI excludes 0) | steps diff | steps CI low | steps CI high | steps clear |
|---|---|---|---|---|---|---|---|---|
| E_nomem minus B | 24.3 | 19.7 | 29.0 | yes | -1196.8 | -1474.8 | -925.4 | yes |
| E_nomem minus B2 | -0.3 | -2.7 | 2.0 | no | -476.2 | -624.0 | -338.2 | yes |
| E_nomem minus E_A | 0.0 | 0.0 | 0.0 | no | -14.0 | -42.0 | 0.0 | no |
| E_nomem minus E_B | 0.3 | 0.0 | 1.0 | no | -99.4 | -160.6 | -42.0 | yes |
| E_nomem minus E_2look | 0.3 | 0.0 | 1.0 | no | 4.8 | -9.6 | 24.0 | no |
| E_full minus E_nomem | 0.0 | -1.0 | 1.0 | no | -82.4 | -156.2 | -8.8 | yes |
| E_full minus B2 | -0.3 | -2.7 | 1.7 | no | -558.6 | -697.8 | -421.0 | yes |
| E_full minus B | 24.3 | 19.3 | 29.0 | yes | -1279.2 | -1574.6 | -999.2 | yes |
| E_full minus A | 24.7 | 19.7 | 29.7 | yes | 630.8 | 501.2 | 761.2 | yes |

CI = 95% bootstrap interval over scenarios. 'clear' means the interval excludes zero. These are many unadjusted comparisons: treat small effects as descriptive.

### What happened to the blind robot's 122 failures (E_full, 2 attempts)

| outcome | count | share of A's failures % |
|---|---|---|
| recovered | 75 | 61.5 |
| cube already out of reach before recovery | 38 | 31.1 |
| pushed out of reach by a recovery action | 3 | 2.5 |
| other | 6 | 4.9 |

### Recovery rate (%) on the blind robot's failures, by injected fault (2 attempts)

| injected fault | n failures | B | B2 | E_A | E_B | E_2look | E_nomem | E_full |
|---|---|---|---|---|---|---|---|---|
| bad_place | 50 | 0.0 | 90.0 | 96.0 | 96.0 | 94.0 | 96.0 | 96.0 |
| missed_grasp | 29 | 3.4 | 48.3 | 41.4 | 41.4 | 41.4 | 41.4 | 41.4 |
| none | 11 | 0.0 | 81.8 | 72.7 | 72.7 | 72.7 | 72.7 | 72.7 |
| slip | 32 | 0.0 | 21.9 | 21.9 | 21.9 | 21.9 | 21.9 | 21.9 |

## Closed-loop evaluation, 1 attempt (300 held-out scenarios)

### Systems (1 attempt)

| system | description | success % | 95% CI low | 95% CI high | recovered of A's failures % | kept of A's successes % | steps per episode | looks per episode | aborts | pushed out of reach |
|---|---|---|---|---|---|---|---|---|---|---|
| A | blind (no monitoring, no recovery) | 59.3 | 54.0 | 65.0 | 0.0 | 100.0 | 2460.0 | 0.0 | 0 | 0 |
| B | verified retry from the old cube position | 59.7 | 54.3 | 65.3 | 0.8 | 100.0 | 3569.6 | 0.0 | 0 | 0 |
| B2 | verified retry that re-observes first | 81.7 | 77.3 | 86.0 | 54.9 | 100.0 | 3561.2 | 0.0 | 0 | 3 |
| E_nomem | RoboPilot-X, observe on disagreement | 79.3 | 75.0 | 84.0 | 50.8 | 98.9 | 2952.6 | 0.1 | 102 | 1 |
| E_full | RoboPilot-X, + experience memory | 81.3 | 77.0 | 85.7 | 55.7 | 98.9 | 2943.6 | 0.1 | 102 | 1 |

### Paired differences (1 attempt)

| comparison | success diff (pts) | CI low | CI high | clear (CI excludes 0) | steps diff | steps CI low | steps CI high | steps clear |
|---|---|---|---|---|---|---|---|---|
| E_nomem minus B | 19.7 | 15.0 | 24.0 | yes | -617.0 | -767.2 | -470.0 | yes |
| E_nomem minus B2 | -2.3 | -5.7 | 0.7 | no | -608.6 | -739.0 | -489.8 | yes |
| E_full minus E_nomem | 2.0 | 0.3 | 3.7 | yes | -9.0 | -77.4 | 53.6 | no |
| E_full minus B2 | -0.3 | -3.3 | 2.3 | no | -617.6 | -728.6 | -507.4 | yes |
| E_full minus B | 21.7 | 17.0 | 26.3 | yes | -626.0 | -791.2 | -470.0 | yes |
| E_full minus A | 22.0 | 17.3 | 26.7 | yes | 483.6 | 384.8 | 577.6 | yes |

CI = 95% bootstrap interval over scenarios. 'clear' means the interval excludes zero. These are many unadjusted comparisons: treat small effects as descriptive.

### What happened to the blind robot's 122 failures (E_full, 1 attempt)

| outcome | count | share of A's failures % |
|---|---|---|
| recovered | 68 | 55.7 |
| cube already out of reach before recovery | 38 | 31.1 |
| pushed out of reach by a recovery action | 1 | 0.8 |
| other | 15 | 12.3 |

### Recovery rate (%) on the blind robot's failures, by injected fault (1 attempt)

| injected fault | n failures | B | B2 | E_nomem | E_full |
|---|---|---|---|---|---|
| bad_place | 50 | 0.0 | 80.0 | 86.0 | 88.0 |
| missed_grasp | 29 | 3.4 | 44.8 | 13.8 | 31.0 |
| none | 11 | 0.0 | 72.7 | 72.7 | 72.7 |
| slip | 32 | 0.0 | 18.8 | 21.9 | 21.9 |

## Failure monitors (development set, out-of-fold)

### Detection quality

| channel | F1 | precision | recall | false-alarm rate | F1 CI low | F1 CI high |
|---|---|---|---|---|---|---|
| A: learned MLP | 0.9 | 1.0 | 0.8 | 0.0 | 0.9 | 0.9 |
| B: constraint rules | 0.8 | 0.8 | 0.9 | 0.1 | 0.8 | 0.9 |

Calibration error of channel A: 0.032 before, 0.021 after temperature scaling. Rule thresholds were tuned on this development set (slip rule).

### Do the channels disagree, and does it mean anything?

| case | n | failures | p_fail |
|---|---|---|---|
| both alarm | 186 | 181 | 1.0 |
| only A (learned) | 0 | 0 |  |
| only B (rules) | 40 | 5 | 0.1 |
| neither alarm | 274 | 27 | 0.1 |
| A uncertain (0.3-0.7) | 34 | 9 | 0.3 |

## Offline policy comparison (assumed sensor noise and assumed costs)

### Expected cost per episode by policy and noise

| noise | policy | f1 | f1_std | recall | false_alarm | looks_per_episode | cost | cost_std |
|---|---|---|---|---|---|---|---|---|
| 0.5 | 0 never alarm (blind) | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 4.3 | 0.0 |
| 0.5 | 1 learned only (A) | 0.9 | 0.0 | 0.8 | 0.0 | 0.0 | 0.7 | 0.0 |
| 0.5 | 2 rules only (B) | 0.8 | 0.0 | 0.9 | 0.1 | 0.0 | 0.7 | 0.0 |
| 0.5 | 3 either alarms (A or B) | 0.8 | 0.0 | 0.9 | 0.1 | 0.0 | 0.7 | 0.0 |
| 0.5 | 4 both alarm (A and B) | 0.9 | 0.0 | 0.8 | 0.0 | 0.0 | 0.7 | 0.0 |
| 0.5 | 5 always observe twice | 0.9 | 0.0 | 0.8 | 0.0 | 1.0 | 0.9 | 0.0 |
| 0.5 | 6 observe on disagreement | 0.9 | 0.0 | 0.8 | 0.0 | 0.1 | 0.7 | 0.0 |
| 0.5 | 7 observe on disagree/uncertain | 0.9 | 0.0 | 0.8 | 0.0 | 0.1 | 0.7 | 0.0 |
| 1.0 | 0 never alarm (blind) | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 4.3 | 0.0 |
| 1.0 | 1 learned only (A) | 0.9 | 0.0 | 0.8 | 0.0 | 0.0 | 0.7 | 0.1 |
| 1.0 | 2 rules only (B) | 0.8 | 0.0 | 0.9 | 0.2 | 0.0 | 0.7 | 0.0 |
| 1.0 | 3 either alarms (A or B) | 0.8 | 0.0 | 0.9 | 0.2 | 0.0 | 0.7 | 0.0 |
| 1.0 | 4 both alarm (A and B) | 0.9 | 0.0 | 0.8 | 0.0 | 0.0 | 0.7 | 0.1 |
| 1.0 | 5 always observe twice | 0.9 | 0.0 | 0.8 | 0.0 | 1.0 | 0.9 | 0.0 |
| 1.0 | 6 observe on disagreement | 0.9 | 0.0 | 0.8 | 0.0 | 0.1 | 0.7 | 0.0 |
| 1.0 | 7 observe on disagree/uncertain | 0.9 | 0.0 | 0.8 | 0.0 | 0.2 | 0.7 | 0.0 |
| 2.0 | 0 never alarm (blind) | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 4.3 | 0.0 |
| 2.0 | 1 learned only (A) | 0.8 | 0.0 | 0.8 | 0.1 | 0.0 | 0.9 | 0.1 |
| 2.0 | 2 rules only (B) | 0.7 | 0.0 | 0.9 | 0.4 | 0.0 | 0.8 | 0.1 |
| 2.0 | 3 either alarms (A or B) | 0.7 | 0.0 | 0.9 | 0.4 | 0.0 | 0.8 | 0.1 |
| 2.0 | 4 both alarm (A and B) | 0.9 | 0.0 | 0.8 | 0.0 | 0.0 | 0.9 | 0.0 |
| 2.0 | 5 always observe twice | 0.9 | 0.0 | 0.8 | 0.1 | 1.0 | 1.0 | 0.0 |
| 2.0 | 6 observe on disagreement | 0.9 | 0.0 | 0.8 | 0.1 | 0.3 | 0.8 | 0.0 |
| 2.0 | 7 observe on disagree/uncertain | 0.9 | 0.0 | 0.8 | 0.1 | 0.4 | 0.8 | 0.0 |

## Experience memory (warm-up, random action order)

### Success rate of each recovery action in the memory

| failure_type | action | n | success_pct |
|---|---|---|---|
| bad_place | replace_at_tray | 11 | 91.0 |
| bad_place | reobserve_then_regrasp | 14 | 79.0 |
| missed_grasp | reobserve_then_regrasp | 25 | 40.0 |
| missed_grasp | reposition_and_regrasp | 20 | 0.0 |
| post_release_miss | reobserve_then_regrasp | 15 | 87.0 |
| post_release_miss | reposition_and_regrasp | 10 | 0.0 |
| slip_drop | reobserve_then_regrasp | 28 | 29.0 |
| slip_drop | reposition_and_regrasp | 20 | 5.0 |

## Limitations to carry into the report

- Simulation only: no physical robot was used.
- Sensor-noise levels and offline cost weights are assumptions, not measurements.
- Faults are injected and transient (they affect the first attempt only).
- The containment rim exists only in the closed-loop world; the monitor training data came from the world without it.
- The slip-rule threshold (25 mm) was tuned on the development set.
- The reachability gate is conservative (any grid cell touching a measured hole is treated as unreachable), so the 'out of reach' share is an upper bound.
- The post-release verifier is nearly the success definition itself, so its accuracy is an upper bound.
- A second observation costs nothing in the closed-loop simulator, so always-looking-twice cannot be penalised there.
- Many paired comparisons are reported without adjustment; small differences are descriptive.
