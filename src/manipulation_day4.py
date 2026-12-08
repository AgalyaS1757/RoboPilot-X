"""RoboPilot-X Phase 5: real gripper, safety checks, sorting.
Needs robopilot_day1.py, perception_day2.py, instruction_parser.py in the same folder.

  python manipulation_day4.py "Move the red cube into the blue box" --headless
  python manipulation_day4.py --sort --headless      (red + green cube -> blue tray)
"""
import argparse
import json
import math
import time

import pybullet as p

import instruction_parser as ip
import perception_day2 as pc
import robopilot_day1 as rp

# --- gripper / motion constants (metres) ---
FINGER_OPEN, FINGER_CLOSED, GRIP_FORCE = 0.0, 0.03, 30
APPROACH_Z = 0.35      # link-6 height while travelling
GRASP_Z = 0.16         # fingertips end up ~1 cm above the table
PLACE_Z = 0.175        # cube bottom ~5 mm above the tray
RETREAT = [0.5, 0.45, 0.35]   # park the arm out of the camera's way
WORKSPACE = {"x": (0.25, 0.8), "y": (-0.4, 0.4)}
SCENE_NAMES = {"red": "red_cube", "green": "green_cube", "blue": "blue_tray"}


def step(n=1):
    for _ in range(n):
        p.stepSimulation()
        if rp.GUI:
            time.sleep(1 / 240)


def build_gripper(robot):
    """Palm + two sliding fingers, attached to the KUKA flange."""
    ee = p.getLinkState(robot, rp.EE_LINK)
    link_pos, link_orn = ee[4], ee[5]          # URDF link frame
    palm_half = [0.03, 0.065, 0.01]
    palm_col = p.createCollisionShape(p.GEOM_BOX, halfExtents=palm_half,
                                      collisionFramePosition=[0, 0, 0.06])
    palm_vis = p.createVisualShape(p.GEOM_BOX, halfExtents=palm_half,
                                   visualFramePosition=[0, 0, 0.06], rgbaColor=[0.2, 0.2, 0.2, 1])
    f_half = [0.008, 0.008, 0.04]
    f_col = p.createCollisionShape(p.GEOM_BOX, halfExtents=f_half)
    f_vis = p.createVisualShape(p.GEOM_BOX, halfExtents=f_half, rgbaColor=[0.9, 0.6, 0.1, 1])
    ident = [0, 0, 0, 1]
    gid = p.createMultiBody(
        baseMass=0.2, baseCollisionShapeIndex=palm_col, baseVisualShapeIndex=palm_vis,
        basePosition=link_pos, baseOrientation=link_orn,
        linkMasses=[0.05, 0.05],
        linkCollisionShapeIndices=[f_col, f_col], linkVisualShapeIndices=[f_vis, f_vis],
        linkPositions=[[0, 0.05, 0.11], [0, -0.05, 0.11]],   # fingers end 15 cm below the flange
        linkOrientations=[ident, ident],
        linkInertialFramePositions=[[0, 0, 0], [0, 0, 0]],
        linkInertialFrameOrientations=[ident, ident],
        linkParentIndices=[0, 0],
        linkJointTypes=[p.JOINT_PRISMATIC, p.JOINT_PRISMATIC],
        linkJointAxis=[[0, -1, 0], [0, 1, 0]])               # both slide inwards for q > 0
    # fixed joint, expressed relative to the flange's centre-of-mass frame
    inv = p.invertTransform(ee[0], ee[1])
    rel = p.multiplyTransforms(inv[0], inv[1], link_pos, link_orn)
    p.createConstraint(robot, rp.EE_LINK, gid, -1, p.JOINT_FIXED,
                       [0, 0, 0], rel[0], [0, 0, 0], parentFrameOrientation=rel[1])
    for j in range(-1, 7):                    # gripper must not collide with its own arm
        for g in (-1, 0, 1):
            p.setCollisionFilterPair(robot, gid, j, g, 0)
    for j in (0, 1):
        p.changeDynamics(gid, j, lateralFriction=1.5)
    rp.log("gripper_built")
    return gid


def set_gripper(gid, q, steps=120):
    for j in (0, 1):
        p.setJointMotorControl2(gid, j, p.POSITION_CONTROL, targetPosition=q, force=GRIP_FORCE)
    step(steps)


def finger_q(gid):
    """Average finger travel. ~0.017 = holding a 5 cm cube; ~0.03 = closed on nothing."""
    return sum(p.getJointState(gid, j)[0] for j in (0, 1)) / 2


def move(robot, pos, steps=300, tol=0.015):
    """Move the flange to pos. Returns False (and logs) if it did not arrive in time."""
    joints = p.calculateInverseKinematics(robot, rp.EE_LINK, pos, rp.DOWN, maxNumIterations=100)
    for _ in range(steps):
        for j in range(7):
            p.setJointMotorControl2(robot, j, p.POSITION_CONTROL, joints[j], force=300)
        step()
    err = math.dist(p.getLinkState(robot, rp.EE_LINK)[4], pos)
    if err > tol:
        rp.log("move_timeout", target=[round(v, 3) for v in pos], error_m=round(err, 4))
        return False
    return True


def in_workspace(xy):
    return (WORKSPACE["x"][0] <= xy[0] <= WORKSPACE["x"][1]
            and WORKSPACE["y"][0] <= xy[1] <= WORKSPACE["y"][1])


def pick(robot, gid, cube, xy):
    if not in_workspace(xy):
        rp.log("unsafe_target", xy=[round(v, 3) for v in xy])
        return False
    x, y = xy
    set_gripper(gid, FINGER_OPEN, steps=60)
    if not (move(robot, [x, y, APPROACH_Z]) and move(robot, [x, y, GRASP_Z])):
        return False
    set_gripper(gid, FINGER_CLOSED)
    q = finger_q(gid)
    if q > 0.025:                              # closed on nothing
        rp.log("grasp_failed", reason="fingers_closed_fully", finger_q=round(q, 4))
        return False
    rp.log("grasped", finger_q=round(q, 4))
    move(robot, [x, y, APPROACH_Z])            # lift
    z = p.getBasePositionAndOrientation(cube)[0][2]
    if z < 0.1:
        rp.log("grasp_failed", reason="cube_not_lifted", cube_z=round(z, 3))
        return False
    rp.log("lift_ok", cube_z=round(z, 3))
    return True


def place(robot, gid, xy):
    x, y = xy
    ok = move(robot, [x, y, APPROACH_Z])
    ok = move(robot, [x, y, PLACE_Z]) and ok
    set_gripper(gid, FINGER_OPEN)
    rp.log("released", at=[round(x, 3), round(y, 3)])
    move(robot, [x, y, APPROACH_Z])
    step(60)
    return ok


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("instruction", nargs="?", default=None)
    ap.add_argument("--sort", action="store_true", help="put red and green cubes in the blue tray")
    ap.add_argument("--headless", action="store_true")
    args = ap.parse_args()
    rp.GUI = not args.headless

    robot, cubes, tray = rp.setup()
    for c in cubes.values():
        p.changeDynamics(c, -1, lateralFriction=1.5)
    gid = build_gripper(robot)
    step(120)

    # Look at the scene BEFORE the arm moves: the tray never moves, and the parked arm
    # would hide part of it and shift its detected centre.
    dets = pc.detect_objects(rp.capture("scene_start.png"))
    visible = {SCENE_NAMES[c] for c in dets}
    if "blue" not in dets:
        raise SystemExit("Robot says: I can't see the blue tray.")
    if dets["blue"]["area"] < 1500:    # a clear view is ~1800 px
        raise SystemExit(f"Robot says: the tray looks partly hidden "
                         f"(area {dets['blue']['area']:.0f}px), so I won't trust its position.")
    tray_xy = dets["blue"]["xy"]
    move(robot, RETREAT)

    # Build the job list: (object name, offset inside the tray)
    if args.sort:
        jobs = [("red_cube", (-0.035, 0.0)), ("green_cube", (0.035, 0.0))]
    else:
        text = args.instruction or "Pick up the red cube and place it inside the blue container."
        rp.log("instruction", text=text)
        task, err = ip.parse_instruction(text)
        if task:
            err = ip.validate_task(task, visible)
        if err:
            rp.log("task_rejected", reason=err)
            raise SystemExit(f"Robot says: {err}")
        rp.log("task_parsed", **task)
        jobs = [(task["object"], (0.0, 0.0))]

    tx, ty = p.getBasePositionAndOrientation(tray)[0][:2]   # ground truth, for scoring only
    results = {}
    for i, (name, slot) in enumerate(jobs):
        rp.log("job_start", object=name)
        move(robot, RETREAT)                                  # keep the arm out of the image
        dets = pc.detect_objects(rp.capture(f"scene_{i}.png"))
        colour = name.split("_")[0]
        if colour not in dets:
            rp.log("object_not_visible", object=name)
            results[name] = False
            continue
        target = (tray_xy[0] + slot[0], tray_xy[1] + slot[1])
        if not pick(robot, gid, cubes[name], dets[colour]["xy"]):
            results[name] = False
            continue
        place(robot, gid, target)
        f = p.getBasePositionAndOrientation(cubes[name])[0]
        results[name] = abs(f[0] - tx) < 0.07 and abs(f[1] - ty) < 0.07 and f[2] < 0.06
        rp.log("job_result", object=name, success=results[name], final_pos=[round(v, 3) for v in f])

    n_ok = sum(results.values())
    rp.log("summary", succeeded=n_ok, total=len(results))
    with open("episode_log.json", "w") as fh:
        json.dump(rp.LOG, fh, indent=1, default=str)
    print(f"\nSUMMARY: {n_ok}/{len(results)} objects placed in the tray. Log saved to episode_log.json")
