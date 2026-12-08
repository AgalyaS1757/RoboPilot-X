# Limitations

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
