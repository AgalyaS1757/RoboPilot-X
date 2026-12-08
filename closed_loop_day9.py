"""RoboPilot-X Phase 8 (step 2): closed-loop recovery in the simulator.

Every system gets the SAME scenario for the same seed (same cube position, same injected
fault), so results are paired. Faults are transient: they affect the first attempt only.

  A        blind: no monitoring, no verification, no recovery
  B        verified fixed retry: check the result after release; if it failed, repeat the
           pick-and-place from the ORIGINAL detected cube position (no diagnosis)
  E_nomem  RoboPilot-X without memory: noisy dual monitors, observe-on-disagreement,
           diagnosis, recovery actions in the default prior order, post-release verification
  E_full   as E_nomem, but recovery actions ranked by the SQLite experience memory

Protocol (keep seed ranges separate!):
  dev data for the detector : datasets/episodes.csv   (seeds 0-499)
  memory warm-up            : --mode warmup  seeds 20000+  (E_full explores, memory fills)
  final scoring             : --mode eval    seeds 30000+  (memory is read-only; seeds 10000-10011
                              were used for debugging, so they are NOT a clean test)

  python closed_loop_day9.py --mode eval --n 12 --out results/cl_test.csv       (quick check)
  python closed_loop_day9.py --mode warmup --n 200 --seed0 20000
  python closed_loop_day9.py --mode eval   --n 300 --seed0 30000 --out results/eval_2attempts.csv
  python closed_loop_day9.py --mode eval   --n 300 --seed0 30000 --attempts 1 --out results/eval_1attempt.csv
"""
import argparse
import math
import os
import time

import numpy as np
import pandas as pd
import pybullet as p
from sklearn.model_selection import train_test_split

import arbitration_day7 as ar
import episodes_day5 as ep
import manipulation_day4 as mp
import monitors_day6 as m
import perception_day2 as pc
import recovery_day8 as rc
import robopilot_day1 as rp

MAX_ATTEMPTS = 2
STEPS = [0]                                   # simulation-step counter = our time measure
_orig_step = mp.step


def _counted_step(n=1):
    STEPS[0] += n
    _orig_step(n)


mp.step = _counted_step


# ---------------------------------------------------------------- scenario & world
def make_scenario(seed):
    rng = np.random.default_rng(seed)
    fault = str(rng.choice(ep.FAULTS, p=ep.P_FAULT))
    sc = {"seed": seed, "fault": fault,
          "cube_xy": (float(rng.uniform(0.38, 0.68)), float(rng.uniform(-0.30, -0.12))),
          "offset": np.zeros(2), "slip_force": None}
    if fault == "missed_grasp":
        sc["offset"] = ep.random_offset(rng, 0.0, 0.05)
    elif fault == "bad_place":
        sc["offset"] = ep.random_offset(rng, 0.01, 0.15)
    elif fault == "slip":
        sc["slip_force"] = float(np.exp(rng.uniform(np.log(8), np.log(40))))
    sc["noise_seed"] = int(rng.integers(0, 2 ** 31 - 1))
    return sc


def add_rim(height=0.4):
    """Invisible walls on three table edges so a thrown cube stays on the table (recoverable).
    Closed-loop world only; the datasets were generated without it."""
    def wall(half, pos):
        p.createMultiBody(0, p.createCollisionShape(p.GEOM_BOX, halfExtents=half), -1, pos)
    wall([0.4, 0.01, height / 2], [0.5, 0.51, height / 2])
    wall([0.4, 0.01, height / 2], [0.5, -0.51, height / 2])
    wall([0.01, 0.52, height / 2], [0.91, 0.0, height / 2])


def new_world(sc):
    rp.GUI = False
    robot, cubes, tray = rp.setup()
    add_rim()
    for c in cubes.values():
        p.changeDynamics(c, -1, lateralFriction=1.5)
    red = cubes["red_cube"]
    gid = mp.build_gripper(robot)
    p.resetBasePositionAndOrientation(red, [sc["cube_xy"][0], sc["cube_xy"][1], 0.025], [0, 0, 0, 1])
    mp.step(120)
    return robot, gid, red, tray


def ee_xy(robot):
    return p.getLinkState(robot, rp.EE_LINK)[4][:2]


def cube_z(red):
    return p.getBasePositionAndOrientation(red)[0][2]


def truth_success(red, tray):
    f = p.getBasePositionAndOrientation(red)[0]
    t = p.getBasePositionAndOrientation(tray)[0]
    return bool(math.dist(f[:2], t[:2]) < 0.07 and f[2] < 0.06)


# ---------------------------------------------------------------- motion building blocks
def grasp_and_lift(robot, gid, red, pick_xy, det_cube_xy):
    x, y = pick_xy
    mp.set_gripper(gid, mp.FINGER_OPEN, steps=60)
    mp.move(robot, [x, y, mp.APPROACH_Z])
    mp.move(robot, [x, y, mp.GRASP_Z])
    mp.set_gripper(gid, mp.FINGER_CLOSED)
    f = {"q_grasp": mp.finger_q(gid), "ee_cube_dist_mm": 1000 * math.dist(ee_xy(robot), det_cube_xy)}
    rel_g = ep.rel_cube(gid, red)
    mp.move(robot, [x, y, mp.APPROACH_Z])
    f["q_lift"], f["cube_z_lift"] = mp.finger_q(gid), cube_z(red)
    return f, rel_g


def carry(robot, gid, red, target_xy, det_tray_xy, rel_g, slip_force):
    if slip_force is not None:
        for j in (0, 1):
            p.setJointMotorControl2(gid, j, p.POSITION_CONTROL, targetPosition=mp.FINGER_CLOSED,
                                    force=slip_force)
    tx, ty = target_xy
    mp.move(robot, [tx, ty, mp.APPROACH_Z])
    return {"q_carry": mp.finger_q(gid), "cube_z_carry": cube_z(red),
            "ee_tray_dist_mm": 1000 * math.dist(ee_xy(robot), det_tray_xy),
            "slip_mm": 1000 * float(np.linalg.norm(ep.rel_cube(gid, red) - rel_g))}


def place_at(robot, gid, xy):
    x, y = xy
    mp.move(robot, [x, y, mp.APPROACH_Z])
    mp.move(robot, [x, y, mp.PLACE_Z])
    mp.set_gripper(gid, mp.FINGER_OPEN)
    mp.move(robot, [x, y, mp.APPROACH_Z])
    mp.step(60)


def park(robot, steps=300):
    """Arm straight up, out of the camera's way (the same pose as the initial photo)."""
    for _ in range(steps):
        for j in range(7):
            p.setJointMotorControl2(robot, j, p.POSITION_CONTROL, 0.0, force=300)
        mp.step()


def verify(robot, tray_xy):
    """Independent camera check after release: is the red cube inside the tray region?"""
    park(robot)
    dets = pc.detect_objects(ep.snapshot())
    return bool("red" in dets and math.dist(dets["red"]["xy"], tray_xy) < 0.07)


# Reachability comes from the grid measured by reachability_day10.py (run WITH the containment rim):
# a target counts as reachable only if all four corners of its 5 cm grid cell were reached from the
# parked pose. The interior of the workspace has scattered unreachable cells, so no rectangle fits.
# Fallback (map file missing) = the largest fully reachable rectangle of that measurement.
FALLBACK_X, FALLBACK_Y = (0.55, 0.75), (-0.30, 0.30)
_REACH = None


def _reach_map(path="results/reachability.csv"):
    global _REACH
    if _REACH is None:
        _REACH = {}
        if os.path.exists(path):
            df = pd.read_csv(path)
            _REACH = {(round(r.x, 3), round(r.y, 3)): bool(r.ok) for r in df.itertuples()}
        else:
            print(f"WARNING: {path} not found; using the conservative fallback rectangle")
    return _REACH


def reachable(xy, step=0.05):
    R = _reach_map()
    if not R:
        return FALLBACK_X[0] <= xy[0] <= FALLBACK_X[1] and FALLBACK_Y[0] <= xy[1] <= FALLBACK_Y[1]
    i = math.floor(round((xy[0] - 0.20) / step, 6))
    j = math.floor(round((xy[1] + 0.45) / step, 6))
    x0, y0 = 0.20 + i * step, -0.45 + j * step
    return all(R.get((round(x0 + a * step, 3), round(y0 + b * step, 3)), False)
               for a in (0, 1) for b in (0, 1))


def regrasp_and_place(robot, gid, pick_xy, tray_xy, park_first=False):
    if not reachable(pick_xy):
        return "unreachable"
    x, y = pick_xy
    mp.set_gripper(gid, mp.FINGER_OPEN, steps=60)
    if park_first:                    # the reachability map was measured from the parked pose
        park(robot)
    if not (mp.move(robot, [x, y, mp.APPROACH_Z]) and mp.move(robot, [x, y, mp.GRASP_Z])):
        return "arm_timeout"
    mp.set_gripper(gid, mp.FINGER_CLOSED)
    mp.move(robot, [x, y, mp.APPROACH_Z])
    place_at(robot, gid, tray_xy)
    return "done"


def run_action(action, robot, gid, stale_xy, tray_xy):
    """Returns a status: done / unreachable / arm_timeout / not_seen."""
    if action == "reposition_and_regrasp":          # trusts the old cube position
        return regrasp_and_place(robot, gid, stale_xy, tray_xy, park_first=True)
    if action == "reobserve_then_regrasp":          # looks again, finds the cube wherever it is
        mp.set_gripper(gid, mp.FINGER_OPEN, steps=60)
        park(robot)
        dets = pc.detect_objects(ep.snapshot())
        if "red" not in dets:
            return "not_seen"
        return regrasp_and_place(robot, gid, dets["red"]["xy"], tray_xy)
    if action == "replace_at_tray":                 # only works if the cube is still in the gripper
        place_at(robot, gid, tray_xy)
        return "done"
    return "no_action"


# ---------------------------------------------------------------- monitoring (system E)
def train_detector(csv_path, scale, seed=0):
    raw = pd.read_csv(csv_path)
    y = 1 - raw["success"].to_numpy(int)
    o = ar.observe(raw, np.random.default_rng(seed), scale)
    X = o[m.FEATURES_A].to_numpy(float)
    fit, cal = train_test_split(np.arange(len(y)), test_size=0.25, stratify=y, random_state=seed)
    det = m.train_mlp(X[fit], y[fit], seed=seed)
    T = m.fit_temperature(m.predict_logits(det, X[cal]), y[cal])
    return det, T


def prob_fail(detector, obs):
    det, T = detector
    return float(m.sigmoid(m.predict_logits(det, obs[m.FEATURES_A].to_numpy(float)) / T)[0])


SYSTEM_POLICY = {"E_nomem": "disagree", "E_full": "disagree",    # look again when A and B disagree
                 "E_A": "A", "E_B": "B", "E_2look": "always2"}   # learned only / rules only / always twice


def monitor_decision(feat, rng, scale, detector, policy="disagree"):
    """policy: 'disagree' = look once, look again if the channels disagree and decide on the average;
    'A' = learned detector only; 'B' = rules only; 'always2' = always look twice."""
    df = pd.DataFrame([feat])
    o1 = ar.observe(df, rng, scale)
    p1 = prob_fail(detector, o1)
    a1, b1 = p1 >= 0.5, bool(m.constraint_monitor(o1)[0][0])
    looks, final = 0, o1
    if policy == "A":
        alarm = a1
    elif policy == "B":
        alarm = b1
    elif policy == "always2" or a1 != b1:
        o2 = ar.observe(df, rng, scale)
        final = ar.average(o1, o2)
        alarm, looks = (p1 + prob_fail(detector, o2)) / 2 >= 0.5, 1
    else:
        alarm = a1 and b1
    violated = m.constraint_monitor(final)[1][0]
    feats = {k: float(final[k].iloc[0]) for k in ("ee_cube_dist_mm", "ee_tray_dist_mm", "slip_mm")}
    return bool(alarm), violated, feats, looks


def plan_actions(system, diag, feats, mem, mode, rng):
    if system == "B":
        ranked = ["reposition_and_regrasp"]
    elif system == "B2":                            # verified retry that always looks again first
        ranked = ["reobserve_then_regrasp"]
    else:
        prior = rc.PRIOR_ACTIONS[diag]
        if mode == "warmup":
            ranked = [prior[i] for i in rng.permutation(len(prior))]       # explore
        elif system == "E_full":
            ranked = [a for a, _, _ in mem.rank_actions(diag, feats)]
        else:
            ranked = list(prior)
    return (ranked * MAX_ATTEMPTS)[:MAX_ATTEMPTS] if len(ranked) == 1 else (ranked + ranked)[:MAX_ATTEMPTS]


# ---------------------------------------------------------------- one episode
def run_episode(sc, system, detector, mem, mode, scale):
    ep.EVENTS.clear()
    STEPS[0] = 0
    rng = np.random.default_rng(sc["noise_seed"])
    robot, gid, red, tray = new_world(sc)
    try:
        dets = pc.detect_objects(ep.snapshot())
        if "red" not in dets or "blue" not in dets:
            return None
        cube0, tray_xy = np.array(dets["red"]["xy"]), np.array(dets["blue"]["xy"])
        t0 = STEPS[0]

        pick_xy = cube0 + (sc["offset"] if sc["fault"] == "missed_grasp" else 0)
        target = tray_xy.copy()
        if sc["fault"] == "bad_place":
            target = np.clip(tray_xy + sc["offset"], [0.3, -0.35], [0.75, 0.38])

        f1, rel_g = grasp_and_lift(robot, gid, red, pick_xy, cube0)
        f2 = carry(robot, gid, red, target, tray_xy, rel_g, sc["slip_force"])
        feat = {**f1, **f2, "n_timeouts": ep.EVENTS.count("move_timeout")}

        alarm, violated, feats, looks, diag = False, [], None, 0, None
        if system in SYSTEM_POLICY:
            alarm, violated, feats, looks = monitor_decision(feat, rng, scale, detector,
                                                             SYSTEM_POLICY[system])
            diag = rc.diagnose(violated)
            if diag == "unknown":
                diag = "post_release_miss"
        if not alarm:
            place_at(robot, gid, target)                      # normal release
        verified = None if system == "A" else (False if alarm else verify(robot, tray_xy))

        pos_pre = p.getBasePositionAndOrientation(red)[0]      # cube just before any recovery
        actions, statuses, t_rec = [], [], STEPS[0]
        if system != "A" and not verified:
            diag = diag or "post_release_miss"
            plan = plan_actions(system, diag, feats, mem, mode, rng)
            for act in plan:
                t_a = STEPS[0]
                status = run_action(act, robot, gid, cube0, tray_xy)
                ok = False if status in ("unreachable", "not_seen") else verify(robot, tray_xy)
                actions.append(act)
                statuses.append(status)
                if mode == "warmup" and system == "E_full":
                    mem.add(diag, feats, act, ok, steps=STEPS[0] - t_a)
                if ok:
                    break
                if act == "reobserve_then_regrasp" and status in ("unreachable", "not_seen"):
                    statuses.append("safe_stop")      # cube location known (or lost) and out of
                    break                              # reach: no other action can help, ask for help
        pos_post = p.getBasePositionAndOrientation(red)[0]
        lying_pre = pos_pre[2] < 0.06                           # on the table, not held or in the tray
        reach_pre, reach_post = reachable(pos_pre[:2]), reachable(pos_post[:2])
        return {"seed": sc["seed"], "system": system, "fault": sc["fault"],
                "final_success": int(truth_success(red, tray)), "aborted": int(alarm),
                "verified_first": "" if verified is None else int(verified), "looks": looks,
                "diagnosis": diag or "", "n_recovery": len(actions), "actions": ";".join(actions),
                "notes": ";".join(statuses),
                "lying_pre": int(lying_pre), "reach_pre": int(reach_pre), "reach_post": int(reach_post),
                "pushed_out": int(bool(actions) and lying_pre and reach_pre and not reach_post),
                "steps": STEPS[0] - t0, "steps_recovery": (STEPS[0] - t_rec) if actions else 0}
    finally:
        p.disconnect()


# ---------------------------------------------------------------- summary
def paired_ci(a, b, n=2000, seed=0):
    d = np.asarray(a, float) - np.asarray(b, float)
    rng = np.random.default_rng(seed)
    means = [d[rng.integers(0, len(d), len(d))].mean() for _ in range(n)]
    return d.mean(), np.percentile(means, 2.5), np.percentile(means, 97.5)


def summarise(path):
    d = pd.read_csv(path)
    print(f"\n{d.seed.nunique()} scenarios x {d.system.nunique()} systems in {path}")
    piv = d.pivot(index="seed", columns="system", values="final_success").dropna()
    a_fail = piv.index[piv["A"] == 0] if "A" in piv else []
    a_ok = piv.index[piv["A"] == 1] if "A" in piv else []
    print(f"{'system':8s} {'success':>8s} {'on A-failures':>14s} {'on A-successes':>15s} "
          f"{'steps/ep':>9s} {'looks/ep':>9s} {'aborts':>7s} {'pushed':>7s}")
    for s, g in d.groupby("system", sort=False):
        gi = g.set_index("seed")
        rec = gi.loc[gi.index.intersection(a_fail), "final_success"].mean() if len(a_fail) else float("nan")
        keep = gi.loc[gi.index.intersection(a_ok), "final_success"].mean() if len(a_ok) else float("nan")
        print(f"{s:8s} {100 * g.final_success.mean():7.1f}% {100 * rec:13.1f}% {100 * keep:14.1f}% "
              f"{g.steps.mean():9.0f} {g.looks.mean():9.2f} {g.aborted.sum():7d} "
              f"{int(g['pushed_out'].sum()) if 'pushed_out' in g else 0:7d}")
    steps = d.pivot(index="seed", columns="system", values="steps").dropna()
    print("\nPaired differences over scenarios (mean, 95% bootstrap CI):")
    pairs = [("E_nomem", "B"), ("E_nomem", "B2"), ("E_nomem", "E_A"), ("E_nomem", "E_B"),
             ("E_nomem", "E_2look"), ("E_full", "E_nomem"), ("E_full", "B2"), ("E_full", "B"),
             ("E_full", "A")]
    for x, y in pairs:
        if x in piv and y in piv:
            m1, lo, hi = paired_ci(piv[x], piv[y])
            s1, slo, shi = paired_ci(steps[x], steps[y])
            print(f"  {x:8s} minus {y:8s} success {100 * m1:+5.1f} pts [{100 * lo:+.1f}, {100 * hi:+.1f}]"
                  f"    steps {s1:+7.0f} [{slo:+.0f}, {shi:+.0f}]")
    if "pushed_out" in d and "E_full" in piv and "A" in piv:
        e = d[d.system == "E_full"].set_index("seed")
        lost = e[(e.final_success == 0) & e.index.isin(a_fail)]
        if len(lost):
            hopeless = int(((lost.lying_pre == 1) & (lost.reach_pre == 0)).sum())
            pushed = int(lost.pushed_out.sum())
            print(f"\nE_full: {len(lost)} of A's {len(a_fail)} failures not recovered: {hopeless} had the cube "
                  f"already out of reach before recovery, {pushed} were pushed out of reach by a recovery "
                  f"action, {len(lost) - hopeless - pushed} other.")


# ---------------------------------------------------------------- main
if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--mode", choices=["warmup", "eval"], default="eval")
    ap.add_argument("--n", type=int, default=12)
    ap.add_argument("--seed0", type=int, default=None)
    ap.add_argument("--systems", nargs="+", default=None)
    ap.add_argument("--noise", type=float, default=1.0)
    ap.add_argument("--attempts", type=int, default=2,
                    help="recovery attempts allowed per episode (1 = ranking decides everything)")
    ap.add_argument("--train-data", default="datasets/episodes.csv")
    ap.add_argument("--memory", default="results/memory.db")
    ap.add_argument("--out", default=None)
    args = ap.parse_args()

    MAX_ATTEMPTS = args.attempts
    seed0 = args.seed0 if args.seed0 is not None else (20000 if args.mode == "warmup" else 30000)
    systems = args.systems or (["E_full"] if args.mode == "warmup" else ["A", "B", "B2", "E_A", "E_B", "E_2look", "E_nomem", "E_full"])
    out = args.out or f"results/closed_loop_{args.mode}.csv"
    os.makedirs("results", exist_ok=True)
    os.makedirs(os.path.dirname(out) or ".", exist_ok=True)

    detector = train_detector(args.train_data, args.noise) if any(s.startswith("E") for s in systems) else None
    mem = rc.ExperienceMemory(args.memory)
    n_mem = mem.db.execute("SELECT COUNT(*) FROM experiences").fetchone()[0]
    print(f"mode={args.mode} systems={systems} seeds {seed0}..{seed0 + args.n - 1}  "
          f"memory rows: {n_mem}")

    done = set()
    if os.path.exists(out):
        prev = pd.read_csv(out)
        done = set(zip(prev.seed, prev.system))
    t0 = time.time()
    for i in range(args.n):
        seed = seed0 + i
        sc = make_scenario(seed)
        for system in systems:
            if (seed, system) in done:
                continue
            row = run_episode(sc, system, detector, mem, args.mode, args.noise)
            if row is None:
                print(f"[{i + 1}/{args.n}] seed={seed} {system}: object not detected, skipped")
                continue
            pd.DataFrame([row]).to_csv(out, mode="a", header=not os.path.exists(out), index=False)
            print(f"[{i + 1}/{args.n}] seed={seed} {system:8s} fault={row['fault']:12s} "
                  f"success={row['final_success']} aborted={row['aborted']} "
                  f"actions={row['actions'] or '-'}  ({time.time() - t0:.0f}s)")
    if os.path.exists(out):
        summarise(out)
    n_mem = mem.db.execute("SELECT COUNT(*) FROM experiences").fetchone()[0]
    print(f"\nmemory rows now: {n_mem} ({args.memory})")
