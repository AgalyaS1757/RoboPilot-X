# RoboPilot-X: results summary

All results are from simulation. Numbers are computed from the files in `results/`; confidence intervals are 95% bootstrap intervals over scenarios.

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
