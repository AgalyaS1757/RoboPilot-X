"""RoboPilot-X Phase 6a: generate labelled pick-and-place episodes with injected faults.

Each episode = one run of "pick the red cube, place it in the blue tray" with a random
cube position and (maybe) one injected fault. The robot executes BLIND (no recovery),
and we record checkpoint features plus the true outcome. These rows are the training
data for the learning detector and the test data for the constraint monitor.

  python episodes_day5.py --n 8   --out datasets/test.csv        (quick test)
  python episodes_day5.py --n 300 --out datasets/episodes.csv    (resumable)

Needs: robopilot_day1.py, perception_day2.py, manipulation_day4.py in the same folder.
"""
import argparse
import csv
import math
import os
import time
from collections import Counter, defaultdict

import numpy as np
import pybullet as p

import manipulation_day4 as mp
import perception_day2 as pc
import robopilot_day1 as rp

FAULTS = ["none", "missed_grasp", "slip", "bad_place"]
P_FAULT = [0.4, 0.2, 0.2, 0.2]

EVENTS = []
rp.log = lambda event, **info: EVENTS.append(event)   # quiet: just count events


def snapshot():
    view = p.computeViewMatrix([0.5, 0, 0.9], [0.5, 0, 0], [1, 0, 0])
    proj = p.computeProjectionMatrixFOV(60, 1.0, 0.05, 2.0)
    _, _, rgb, _, _ = p.getCameraImage(320, 320, view, proj)
    return np.reshape(rgb, (320, 320, 4))[:, :, :3].astype(np.uint8)


def rel_cube(gid, cube):
    """Cube position expressed in the gripper's own frame (changes if the cube slips)."""
    gp, go = p.getBasePositionAndOrientation(gid)
    inv = p.invertTransform(gp, go)
    cp, co = p.getBasePositionAndOrientation(cube)
    return np.array(p.multiplyTransforms(inv[0], inv[1], cp, co)[0])


def random_offset(rng, lo, hi):
    ang, mag = rng.uniform(0, 2 * math.pi), rng.uniform(lo, hi)
    return np.array([mag * math.cos(ang), mag * math.sin(ang)])


def run_episode(seed):
    rng = np.random.default_rng(seed)
    fault = str(rng.choice(FAULTS, p=P_FAULT))
    EVENTS.clear()
    rp.GUI = False

    robot, cubes, tray = rp.setup()
    for c in cubes.values():
        p.changeDynamics(c, -1, lateralFriction=1.5)
    red = cubes["red_cube"]
    gid = mp.build_gripper(robot)
    rx, ry = rng.uniform(0.38, 0.68), rng.uniform(-0.30, -0.12)
    p.resetBasePositionAndOrientation(red, [rx, ry, 0.025], [0, 0, 0, 1])
    mp.step(120)

    # --- perception (before the arm moves) ---
    dets = pc.detect_objects(snapshot())
    if "red" not in dets or "blue" not in dets:
        p.disconnect()
        return None
    pick_xy = np.array(dets["red"]["xy"])
    tray_xy = np.array(dets["blue"]["xy"])
    det_cube_xy, det_tray_xy = pick_xy.copy(), tray_xy.copy()   # what the camera saw
    detect_err_mm = 1000 * math.dist(pick_xy, (rx, ry))

    # --- fault injection ---
    fault_param = 0.0
    slip_force = None
    if fault == "missed_grasp":
        off = random_offset(rng, 0.0, 0.05)
        pick_xy = pick_xy + off
        fault_param = float(np.linalg.norm(off))
    elif fault == "bad_place":
        off = random_offset(rng, 0.01, 0.15)
        tray_xy = np.clip(tray_xy + off, [0.3, -0.35], [0.75, 0.38])
        fault_param = float(np.linalg.norm(off))
    elif fault == "slip":
        slip_force = float(np.exp(rng.uniform(np.log(8), np.log(40))))  # weak grip, log scale
        fault_param = slip_force

    # --- blind execution, recording checkpoints ---
    x, y = pick_xy
    mp.set_gripper(gid, mp.FINGER_OPEN, steps=60)
    mp.move(robot, [x, y, mp.APPROACH_Z])
    mp.move(robot, [x, y, mp.GRASP_Z])
    mp.set_gripper(gid, mp.FINGER_CLOSED)
    q_grasp, rel_g = mp.finger_q(gid), rel_cube(gid, red)
    ee_cube_dist_mm = 1000 * math.dist(p.getLinkState(robot, rp.EE_LINK)[4][:2], det_cube_xy)
    cube_z_grasp = p.getBasePositionAndOrientation(red)[0][2]

    mp.move(robot, [x, y, mp.APPROACH_Z])                       # lift
    q_lift, z_lift = mp.finger_q(gid), p.getBasePositionAndOrientation(red)[0][2]
    if slip_force is not None:                                  # grip weakens while carrying
        for j in (0, 1):
            p.setJointMotorControl2(gid, j, p.POSITION_CONTROL,
                                    targetPosition=mp.FINGER_CLOSED, force=slip_force)

    tx, ty = tray_xy
    mp.move(robot, [tx, ty, mp.APPROACH_Z])                     # carry
    q_carry, rel_c = mp.finger_q(gid), rel_cube(gid, red)
    ee_tray_dist_mm = 1000 * math.dist(p.getLinkState(robot, rp.EE_LINK)[4][:2], det_tray_xy)
    z_carry = p.getBasePositionAndOrientation(red)[0][2]

    mp.move(robot, [tx, ty, mp.PLACE_Z])
    mp.set_gripper(gid, mp.FINGER_OPEN)
    mp.move(robot, [tx, ty, mp.APPROACH_Z])
    mp.step(60)

    # --- outcome (ground truth, from the simulator) ---
    f = p.getBasePositionAndOrientation(red)[0]
    true_tray = p.getBasePositionAndOrientation(tray)[0]
    dist_tray = math.dist(f[:2], true_tray[:2])
    success = dist_tray < 0.07 and f[2] < 0.06
    if success:
        stage = "none"
    elif q_grasp > 0.025:
        stage = "grasp"
    elif z_lift < 0.1:
        stage = "lift"
    elif z_carry < 0.1:
        stage = "carry"
    else:
        stage = "place"
    p.disconnect()

    d = rel_c - rel_g
    return {
        "seed": seed, "fault": fault, "fault_param": round(fault_param, 4),
        "cube_x": round(rx, 4), "cube_y": round(ry, 4), "detect_err_mm": round(detect_err_mm, 2),
        "q_grasp": round(q_grasp, 4), "q_lift": round(q_lift, 4), "q_carry": round(q_carry, 4),
        "cube_z_grasp": round(cube_z_grasp, 4), "cube_z_lift": round(z_lift, 4),
        "cube_z_carry": round(z_carry, 4),
        "rel_dx": round(d[0], 4), "rel_dy": round(d[1], 4), "rel_dz": round(d[2], 4),
        "slip_mm": round(1000 * float(np.linalg.norm(d)), 2),
        "ee_cube_dist_mm": round(ee_cube_dist_mm, 2), "ee_tray_dist_mm": round(ee_tray_dist_mm, 2),
        "n_timeouts": EVENTS.count("move_timeout"),
        "success": int(success), "failure_stage": stage,
        "final_x": round(f[0], 4), "final_y": round(f[1], 4), "final_z": round(f[2], 4),
        "dist_to_tray": round(dist_tray, 4),
    }


def summarise(path):
    with open(path) as fh:
        rows = list(csv.DictReader(fh))
    by = defaultdict(Counter)
    for r in rows:
        by[r["fault"]]["n"] += 1
        by[r["fault"]]["fail"] += 1 - int(r["success"])
    print(f"\n{len(rows)} episodes in {path}")
    print(f"{'injected fault':14s} {'episodes':>8s} {'failed':>7s} {'fail rate':>10s}")
    for fault in FAULTS:
        if by[fault]["n"]:
            n, bad = by[fault]["n"], by[fault]["fail"]
            print(f"{fault:14s} {n:8d} {bad:7d} {100 * bad / n:9.0f}%")
    print("failure stages:", dict(Counter(r["failure_stage"] for r in rows)))


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--n", type=int, default=8)
    ap.add_argument("--seed0", type=int, default=0)
    ap.add_argument("--out", default="datasets/episodes.csv")
    args = ap.parse_args()

    os.makedirs(os.path.dirname(args.out) or ".", exist_ok=True)
    done = set()
    if os.path.exists(args.out):                       # resume after a Colab disconnect
        with open(args.out) as fh:
            done = {int(r["seed"]) for r in csv.DictReader(fh)}
        print(f"Resuming: {len(done)} episodes already done")

    t0, skipped = time.time(), 0
    for i in range(args.n):
        seed = args.seed0 + i
        if seed in done:
            continue
        row = run_episode(seed)
        if row is None:
            skipped += 1
            continue
        new_file = not os.path.exists(args.out)
        with open(args.out, "a", newline="") as fh:
            w = csv.DictWriter(fh, fieldnames=list(row))
            if new_file:
                w.writeheader()
            w.writerow(row)
        print(f"[{i + 1}/{args.n}] seed={seed} fault={row['fault']:12s} "
              f"success={row['success']} stage={row['failure_stage']}  "
              f"({time.time() - t0:.0f}s)")
    if skipped:
        print(f"Skipped {skipped} episodes (object not detected)")
    summarise(args.out)
