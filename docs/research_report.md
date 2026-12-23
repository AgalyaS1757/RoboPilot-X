# RoboPilot-X: Disagreement-Aware Failure Monitoring and Recovery for Simulated Pick-and-Place

*Draft. Author and affiliation: to be added. All results are from simulation.*

Numbers in this draft come from the generated files named in square brackets (`results/report/...`).
Before submission, re-check each against `results/report/results_summary.md`.

## Abstract

A robot that monitors its own execution can use two kinds of failure monitors: a learned detector and
hand-written rules. We built a simulated pick-and-place system (PyBullet, KUKA iiwa, two-finger
gripper, colour-based vision) with a learned monitor, a rule-based monitor, a rule for looking again
when they disagree, failure diagnosis, three recovery actions, a post-release camera verifier, and a
SQLite memory of past recoveries. We asked whether disagreement between the two monitors is a useful
trigger for a second observation and whether the full system recovers more failures than simpler
baselines. On 300 held-out scenarios with injected faults, diagnosis-guided recovery fixed about 61%
of the failures a blind robot suffers, against under 1% for a retry from the old object position, and
matched a retry that re-observes first on success while using about 13% fewer simulation steps.
Offline, at high sensor noise, looking again when the two monitors disagree cost less than looking at
random times and less than looking when two learned detectors disagree, including at a matched look
rate, on two independent test sets. In closed loop at the same noise, the difference did not appear
as higher task success (+0.2 points, 95% CI 0.0 to +0.5, 600 scenarios). Experience memory helped only
when recovery attempts were limited. The work is a small simulation study with assumed sensor noise
and costs; it provides no evidence about real robots.

## 1. Introduction

Robot manipulation fails in ways that are hard to predict, and a robot that notices and repairs its
own failures needs a monitor, a decision about what to do, and a way to confirm the repair. Recent
work covers each piece: failure detectors for vision-language-action policies, constraint monitors
written as code, recovery skills, and disagreement-triggered retrieval (Section 2). Less is known about
a simple question: when a learned monitor and a rule-based monitor disagree, is that disagreement
informative, and is it worth spending a second observation on?

**Research question.** Can a robot make better decisions when its failure monitors disagree or are
uncertain? We split this into three tests, each fixed in advance (Appendix B): (1) does disagreement
between a learned and a rule-based monitor identify failures; (2) does using it to trigger a second
look reduce expected cost, compared with looking at random times or with disagreement between two
learned detectors; (3) does this raise closed-loop task success.

**Contributions** (stated modestly; see Section 2 for what is not new). A fully reproducible
simulation study that (a) compares heterogeneous-monitor disagreement with homogeneous disagreement
and random looks at matched look rates, (b) separates the effects of re-observation, early abort with
diagnosis, and experience memory using matched baselines, and (c) measures where recovery stops: the
share of failures where the object is already out of the arm's reach, and the share that recovery
itself causes.

## 2. Related work

See `docs/literature_review.md`. In short: SAFE learns a failure detector from VLA internals with
conformal prediction; Code-as-Monitor casts detection as constraint satisfaction evaluated by
VLM-generated code; FLARE and an OMRON SINIC X insertion paper pair failure detection with learned or
VLM-selected recovery. RESETTLE triggers recovery when two samples from one policy disagree and
TRIAGE re-observes under sensor-noise uncertainty. Using disagreement as a trigger and averaging
repeated observations are therefore **not new**. What differs here is the source of disagreement
(two different monitors), the matched-baseline closed-loop evaluation, and a measured account of
unrecoverable failures. The review is not systematic, and several references need verifying (its
Section 4).

## 3. System and method

**Simulation.** PyBullet, a KUKA iiwa arm with a custom two-finger gripper (friction grasp), a table,
a red and a green cube and a blue tray. A top-down camera and HSV colour thresholds locate objects
(detection error 1.5 to 3 mm at scene start). A rule-based parser turns an instruction into a task
dictionary. Motion is inverse kinematics only; there is no collision-aware planner.

**Fault injection.** Each episode picks the red cube from a random position and injects one fault with
probability 0.4 none, 0.2 each for: missed grasp (gripper aimed 0 to 5 cm off), slip (grip force
dropped after lifting, log-uniform 8 to 40 N) and bad placement (target 1 to 15 cm off the tray).
Faults are transient: they affect the first attempt only. Fault ranges were widened so that a fraction
of faults are harmless (Appendix A).

**Monitors.** Channel A is a 7-32-16-1 PyTorch MLP on finger positions, gripper-to-object distances
and timeouts, with temperature scaling. Channel B is seven fixed rules (gripper empty, grasp
misaligned, cube not lifted, cube dropped, cube slipping, off target, timeout). The slip threshold
(25 mm) was tuned on the development set (Appendix A). Rule inputs use the simulator's object pose as
a stand-in for a vision tracker.

**Sensor noise and arbitration.** Offline and in closed loop, monitor inputs carry Gaussian noise
(scale 1.0: 2 mm on finger positions, 6 mm on distances, 8 mm on slip, 15 mm on height). A second
look draws independent noise and the two are averaged. Policy 6 ("observe on disagreement") looks
again only when the learned and rule monitors disagree and then decides on channel A's average.

**Diagnosis, recovery, verification, memory.** Rule violations map to a failure type. Three recovery
actions exist: re-position (grasp again at the old position), re-observe (take a new image, find the
object, grasp again) and replace (put a held object on the tray). After release, a camera check
verifies the cube is inside the tray region. A SQLite memory stores each attempt's outcome by failure
type; it ranks actions by smoothed success among the ten most similar past cases. A recovery target
is attempted only if it lies in a measured reachable cell (Section 5).

## 4. Experimental protocol

| Seeds | Use |
|---|---|
| 0-499 | Development episodes for the monitors |
| 20000-20199 | Memory warm-up |
| 30000-30299 | Development closed-loop evaluation (used while building) |
| 40000-40299 | Final held-out closed-loop evaluation |
| 60000-60299, 61000-61299 | Offline Stage 1 and 1b test sets |
| 70000-70599 | Stage 2 closed-loop evaluation at noise 2.0 |

Systems: A blind; B verified retry from the old object position; B2 verified retry that re-observes
first; E_A learned monitor only; E_B rule monitor only; E_2look always looks twice; E_nomem looks
again on disagreement; E_full adds the memory. All systems use the same motion primitives and the
same scenarios per seed, so comparisons are paired. Intervals are 95% bootstrap intervals over
scenarios; offline intervals are over noise draws with the test set fixed, and so understate
uncertainty. Stage 1, 1b and 2 hypotheses and decision rules were committed before their data existed
(`docs/preregistration_stage*.md`). Cost weights (miss 10, false alarm 2, extra look 0.2) are assumed;
false alarm 5 is a sensitivity check.

## 5. Results

**5.1 Monitors (development set, out-of-fold)** [`tables/monitors.csv`]. Of 500 episodes, 213 fail.
The learned monitor reached F1 0.91 (95% CI 0.87 to 0.94, false-alarm rate 0.02); the rules reached
0.85 (0.81 to 0.88, false-alarm rate 0.14). The monitors disagreed on 8% of episodes; in those, the
rules alarmed alone and 12% failed, almost the failure rate when neither alarmed (10%). Disagreement
therefore did **not** identify failures. [`tables/disagreement.csv`]. Diagnosis was correct for 83% of
failures; the rest were chiefly bad placements that no pre-release signal reveals. The post-release
verifier caught nearly all failures (recall 0.99), but its rule nearly matches the success definition,
so this is an upper bound.

**5.2 Closed loop at noise 1.0, 300 held-out scenarios** [`tables/systems_2attempt.csv`,
`tables/paired_2attempt.csv`]. Success: A 59.3%, B 59.7%, B2 84.3%, E_A 84.0%, E_B 83.7%, E_2look
83.7%, E_nomem 84.0%, E_full 84.0%. E_nomem exceeded B by 24.3 points (CI 19.7 to 29.0). Against B2 it
differed by -0.3 points (CI -2.7 to +2.0) but used 476 fewer steps per episode (CI -624 to -338). The
monitor variants and the memory tied on success. With one attempt [`tables/systems_1attempt.csv`],
E_full beat E_nomem by 2.0 points (CI +0.3 to +3.7), the only memory effect found; E_full matched B2
(-0.3, CI -3.3 to +2.3) with 618 fewer steps.

**5.3 Where recovery stops** [`tables/failure_accounting_2attempt.csv`]. Of the blind robot's 122
failures, E_full recovered 75, 38 had the object already beyond the arm's measured reach, recovery
pushed 3 out of reach, and 6 were unexplained. Slips were recovered in only 7 of 32
scenarios by every system except B, which recovered none [`tables/recovery_by_fault_2attempt.csv`];
they make up 25 of the 47 failures E_full left unrecovered. In the earlier development evaluation
(seeds 30000-30299), 21 of the 22 unrecovered slips ended with the object beyond the arm's reach. Recovery lost 1 of 178 working runs. Bad placements were
recovered most (96% against 90% for B2), missed grasps and clean-run failures slightly less than B2.
These per-fault counts are small and descriptive.

**5.4 Offline arbitration** [`tables/offline_policies.csv`, `tables/stage1_hypotheses.csv`,
`figures/offline_forest_noise2.png`]. At noise 2.0, policy 6 cost less than looking at random times at
the same rate (Stage 1: -0.108, CI half-width 0.039; Stage 1b: -0.131, 0.046), less than two-detector
disagreement (Stage 1b, rate-matched: -0.073, 0.044) and less than the learned detector alone. At noise
0.5 and 1.0 there was no clear advantage, and the rule with no second look (both monitors must
alarm) was as cheap or slightly cheaper. Against the
rule monitor alone, Stage 1 and 1b disagreed at false-alarm cost 2, showing that the test-set sample
matters beyond what the intervals capture.

**5.5 Closed loop at noise 2.0, 600 scenarios** [`tables/stage2_systems.csv`,
`tables/stage2_paired.csv`]. E_nomem against E_A: +0.2 points (CI 0.0 to +0.5), not supported by the
pre-registered rule. Against E_B: +1.0 (CI -0.3 to +2.3), not supported. Against B2: -0.3 (CI -1.8
to +1.2) with 242 fewer steps. The rule monitor alone aborted in 58% of scenarios and kept 96.9% of
the blind robot's successes.

## 6. Discussion

*Supported by the data.* Recovery that diagnoses and re-observes recovers most recoverable failures;
fixed retry from a stale position does not. Looking again at disagreements between heterogeneous
monitors was cheaper than looking at random times, offline at high noise, in two independent test
sets. Memory helped when attempts were few.

*Not supported.* That disagreement marks failures (5.1); that the offline cost advantage becomes
closed-loop success (5.5); that the monitor design changes closed-loop success at all (5.2).

*A possible reason for the gap between 5.4 and 5.5, untested.* The offline cost charges a missed
failure heavily, while in the closed loop a missed failure is still caught after release by the
verifier and repaired. The advantage may shrink whenever a late safety net exists.

*Relation to prior work.* The disagreement-triggered recovery in RESETTLE and the observation recovery
in TRIAGE are the closest. Our contribution is a comparison, not the mechanism.

## 7. Limitations

See `docs/limitations.md`. Chiefly: simulation only; assumed sensor noise and costs; transient
injected faults; a containment rim present only in the closed-loop world; a rule threshold tuned on
development data; a conservative reachability gate; a near-perfect verifier; free second looks in
the simulator; many unadjusted comparisons; per-fault results based on few scenarios; and part of the
natural failure rate unexplained.

## 8. Conclusion and future work

In simulation, diagnosis-guided recovery with re-observation fixes most recoverable failures, and
disagreement between a learned and a rule-based monitor is a useful second-look trigger when sensing
is poor, but this did not change task success here. Next steps, in order of value: monitoring during
the carry (slips are the largest unrecovered category); a real time cost for looking again and
occlusion in the noise model; generalisation to new objects and layouts; and any real-robot test.

## 9. Reproducibility

Code at the repository tag `final-eval-results` produced `results/final_*.csv`; later commits add
Stages 1, 1b and 2 and the report generator. Commands and seeds are in `README.md`. Regenerate every
table and figure with `python src/report_assets_day11.py`.

## Appendix A: decisions made after seeing results

| Decision | Made after | Effect |
|---|---|---|
| Widened fault ranges so some faults are harmless; log-scale slip force | Early runs where every fault failed | Dataset has realistic ambiguity |
| Slip-rule threshold 15 mm to 25 mm | Seeing ordinary carries shift the cube 10-14 mm | Tuned on development data only |
| Containment rim around the table | Cubes thrown off the table were unrecoverable | Closed-loop world differs from the monitor-training world |
| Recovery stops when re-observation finds the object unreachable | A wasted second action | Applies to all recovery systems alike |
| Reachability gate from a measured map, not a guessed rectangle | Trace of a failed recovery | Measured with the rim, from the parked pose |
| Closed-loop seeds moved 10000, then 30000, then 40000 | Debugging on earlier seeds | Final results use seeds never used to change code |
| Ablation systems B2, E_A, E_B, E_2look added | Seeing B was a weak baseline | Tests what the gain comes from |
| Stage 1b rate-matched policy | A look-rate confound found in Stage 1 | Pre-registered before its test set |

Hypothesis tested and not supported: that natural failures in clean runs come from arm timeouts
(173 clean episodes had none).

## Appendix B: pre-registrations

`docs/preregistration_stage1.md`, `..._stage1b.md`, `..._stage2.md`, each committed before its data
(commits `bff24e4`, `a580208` and the Stage 2 commit; verify the last hash with `git log`).

## Checklist before submission

- [ ] Re-check every number against `results/report/results_summary.md`
- [ ] Verify references and venues (literature review, Section 4)
- [ ] Add author, affiliation, figures with captions
- [ ] Run the clean-clone reproducibility test and add its result to Section 9
- [ ] State clearly that nothing here was tested on a physical robot
