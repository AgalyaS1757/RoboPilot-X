# Original plan against what exists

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
