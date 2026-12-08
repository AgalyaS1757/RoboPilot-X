"""RoboPilot-X: first milestone - KUKA picks red cube, places in blue tray.
Run: python robopilot_day1.py
"""
import math
import time

import cv2
import numpy as np
import pybullet as p
import pybullet_data

GUI = True
EE_LINK = 6
DOWN = p.getQuaternionFromEuler([math.pi, 0, 0])  # gripper pointing down
LOG = []  # event log, reused later by the monitors


def log(event, **info):
    LOG.append({"t": round(time.time(), 3), "event": event, **info})
    print(event, info)


def make_box(half, pos, rgba, mass=0.0):
    col = p.createCollisionShape(p.GEOM_BOX, halfExtents=half)
    vis = p.createVisualShape(p.GEOM_BOX, halfExtents=half, rgbaColor=rgba)
    return p.createMultiBody(mass, col, vis, pos)


def setup():
    p.connect(p.GUI if GUI else p.DIRECT)
    p.setAdditionalSearchPath(pybullet_data.getDataPath())
    p.setGravity(0, 0, -9.81)
    p.loadURDF("plane.urdf", [0, 0, -0.05])
    make_box([0.4, 0.5, 0.025], [0.5, 0, -0.025], [0.6, 0.45, 0.3, 1])  # table top at z=0
    robot = p.loadURDF("kuka_iiwa/model.urdf", [0, 0, 0], useFixedBase=True)
    cubes = {
        "red_cube": make_box([0.025] * 3, [0.5, -0.15, 0.025], [1, 0, 0, 1], 0.1),
        "green_cube": make_box([0.025] * 3, [0.6, 0.0, 0.025], [0, 1, 0, 1], 0.1),
    }
    tray = make_box([0.07, 0.07, 0.005], [0.5, 0.25, 0.005], [0, 0, 1, 1])
    log("scene_ready", objects=list(cubes) + ["blue_tray"])
    return robot, cubes, tray


def capture(path="scene.png"):
    view = p.computeViewMatrix([0.5, 0, 0.9], [0.5, 0, 0], [1, 0, 0])
    proj = p.computeProjectionMatrixFOV(60, 1.0, 0.05, 2.0)
    _, _, rgb, _, _ = p.getCameraImage(320, 320, view, proj)
    img = np.reshape(rgb, (320, 320, 4))[:, :, :3].astype(np.uint8)
    cv2.imwrite(path, cv2.cvtColor(img, cv2.COLOR_RGB2BGR))
    log("image_captured", path=path)
    return img


def move_to(robot, pos, steps=240):
    joints = p.calculateInverseKinematics(robot, EE_LINK, pos, DOWN, maxNumIterations=100)
    for _ in range(steps):
        for j in range(7):
            p.setJointMotorControl2(robot, j, p.POSITION_CONTROL, joints[j], force=300)
        p.stepSimulation()
        if GUI:
            time.sleep(1 / 240)
    log("moved", target=[round(x, 3) for x in pos])


def grasp(robot, obj):
    ee = p.getLinkState(robot, EE_LINK)
    inv = p.invertTransform(ee[4], ee[5])
    cpos, corn = p.getBasePositionAndOrientation(obj)
    rel = p.multiplyTransforms(inv[0], inv[1], cpos, corn)
    cid = p.createConstraint(robot, EE_LINK, obj, -1, p.JOINT_FIXED,
                             [0, 0, 0], rel[0], [0, 0, 0], parentFrameOrientation=rel[1])
    log("grasped")
    return cid


def pick_and_place(robot, obj, target_xy, place_z):
    x, y, _ = p.getBasePositionAndOrientation(obj)[0]
    move_to(robot, [x, y, 0.25])        # above object
    move_to(robot, [x, y, 0.06])        # descend
    cid = grasp(robot, obj)
    move_to(robot, [x, y, 0.25])        # lift
    move_to(robot, [target_xy[0], target_xy[1], 0.25])
    move_to(robot, [target_xy[0], target_xy[1], place_z])
    p.removeConstraint(cid)
    log("released")
    move_to(robot, [target_xy[0], target_xy[1], 0.25])


if __name__ == "__main__":
    robot, cubes, tray = setup()
    for _ in range(120):
        p.stepSimulation()
    capture()
    # Task: "Pick up the red cube and place it inside the blue container."
    pick_and_place(robot, cubes["red_cube"], target_xy=(0.5, 0.25), place_z=0.07)
    final = p.getBasePositionAndOrientation(cubes["red_cube"])[0]
    ok = abs(final[0] - 0.5) < 0.07 and abs(final[1] - 0.25) < 0.07
    log("task_result", success=ok, final_pos=[round(v, 3) for v in final])
    time.sleep(2)
