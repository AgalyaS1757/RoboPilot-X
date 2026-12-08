"""RoboPilot-X Phase 3: the robot finds objects from the camera image.
Needs robopilot_day1.py in the same folder.
Run:  python perception_day2.py             (laptop, with 3D window)
      python perception_day2.py --headless  (Colab)
"""
import argparse
import math

import cv2
import numpy as np
import pybullet as p

import robopilot_day1 as rp

# Camera used in rp.capture(): eye (0.5, 0, 0.9), looking straight down, FOV 60, 320x320
EYE = (0.5, 0.0, 0.9)
FOV = 60
SIZE = 320

# HSV ranges (OpenCV: H 0-179, S 0-255, V 0-255)
COLOURS = {
    "red": [((0, 150, 60), (8, 255, 255)), ((172, 150, 60), (179, 255, 255))],
    "green": [((40, 120, 40), (85, 255, 255))],
    "blue": [((100, 120, 40), (130, 255, 255))],
}
# Height of the top surface of each object (metres); needed for correct scaling
TOP_Z = {"red": 0.05, "green": 0.05, "blue": 0.01}
MIN_AREA = 30  # pixels; smaller blobs are ignored


def pixel_to_world(u, v, top_z):
    """Top-down camera: image up = +x, image right = -y."""
    half = (EYE[2] - top_z) * math.tan(math.radians(FOV / 2))
    c = SIZE / 2
    x = EYE[0] + (c - (v + 0.5)) / c * half
    y = EYE[1] - ((u + 0.5) - c) / c * half
    return x, y


def detect_objects(img_rgb):
    """Return {colour: {'xy': (x, y), 'area': pixels}} for each colour found."""
    hsv = cv2.cvtColor(img_rgb, cv2.COLOR_RGB2HSV)
    found = {}
    for name, ranges in COLOURS.items():
        mask = np.zeros(hsv.shape[:2], np.uint8)
        for lo, hi in ranges:
            mask |= cv2.inRange(hsv, np.array(lo), np.array(hi))
        contours = cv2.findContours(mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)[-2]
        if not contours:
            continue
        biggest = max(contours, key=cv2.contourArea)
        area = cv2.contourArea(biggest)
        if area < MIN_AREA:
            continue
        m = cv2.moments(biggest)
        u, v = m["m10"] / m["m00"], m["m01"] / m["m00"]
        x, y = pixel_to_world(u, v, TOP_Z[name])
        found[name] = {"xy": (x, y), "area": area}
    return found


def pick_and_place_at(robot, obj, pick_xy, target_xy, place_z):
    """Same motion as day 1, but the pick position comes from vision."""
    x, y = pick_xy
    rp.move_to(robot, [x, y, 0.25])
    rp.move_to(robot, [x, y, 0.06])
    cid = rp.grasp(robot, obj)
    rp.move_to(robot, [x, y, 0.25])
    rp.move_to(robot, [target_xy[0], target_xy[1], 0.25])
    rp.move_to(robot, [target_xy[0], target_xy[1], place_z])
    p.removeConstraint(cid)
    rp.log("released")
    rp.move_to(robot, [target_xy[0], target_xy[1], 0.25])


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--headless", action="store_true")
    rp.GUI = not ap.parse_args().headless

    robot, cubes, tray = rp.setup()
    for _ in range(120):
        p.stepSimulation()
    img = rp.capture("scene.png")

    dets = detect_objects(img)
    truth = {
        "red": p.getBasePositionAndOrientation(cubes["red_cube"])[0],
        "green": p.getBasePositionAndOrientation(cubes["green_cube"])[0],
        "blue": p.getBasePositionAndOrientation(tray)[0],
    }
    print("\n--- detection check (error vs simulator ground truth) ---")
    for name, d in dets.items():
        err_mm = 1000 * math.dist(d["xy"], truth[name][:2])
        print(f"{name:6s} detected=({d['xy'][0]:.3f}, {d['xy'][1]:.3f}) "
              f"true=({truth[name][0]:.3f}, {truth[name][1]:.3f}) "
              f"error={err_mm:.1f} mm  area={d['area']:.0f}px")
    missing = [c for c in COLOURS if c not in dets]
    if missing:
        raise SystemExit(f"Not detected: {missing} - check scene.png and HSV ranges")

    # Task: "Pick up the red cube and place it inside the blue container."
    # Pick and target positions come from the camera, not from the simulator.
    pick_and_place_at(robot, cubes["red_cube"], dets["red"]["xy"], dets["blue"]["xy"], place_z=0.07)

    final = p.getBasePositionAndOrientation(cubes["red_cube"])[0]
    bx, by = truth["blue"][:2]
    ok = abs(final[0] - bx) < 0.07 and abs(final[1] - by) < 0.07
    rp.log("task_result", success=ok, final_pos=[round(v, 3) for v in final])
