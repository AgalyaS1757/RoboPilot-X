"""RoboPilot-X Phase 4: language -> vision -> action.
Needs robopilot_day1.py, perception_day2.py and instruction_parser.py in the same folder.

  python language_day3.py "Move the red cube into the blue box" --headless
  python language_day3.py "Put the green cube in the blue tray" --headless
"""
import argparse
import math

import pybullet as p

import instruction_parser as ip
import perception_day2 as pc
import robopilot_day1 as rp

# What each detected colour means in this scene (will come from perception later)
SCENE_NAMES = {"red": "red_cube", "green": "green_cube", "blue": "blue_tray"}

if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("instruction", nargs="?",
                    default="Pick up the red cube and place it inside the blue container.")
    ap.add_argument("--headless", action="store_true")
    args = ap.parse_args()
    rp.GUI = not args.headless

    robot, cubes, tray = rp.setup()
    for _ in range(120):
        p.stepSimulation()
    img = rp.capture("scene.png")

    # 1. Perception: what can the robot see?
    dets = pc.detect_objects(img)
    visible = {SCENE_NAMES[c]: d for c, d in dets.items()}
    rp.log("scene_understood", visible=sorted(visible))

    # 2. Language: what is it being asked to do?
    rp.log("instruction", text=args.instruction)
    task, err = ip.parse_instruction(args.instruction)
    if task:
        err = ip.validate_task(task, set(visible))
    if err:
        rp.log("task_rejected", reason=err)
        raise SystemExit(f"Robot says: {err}")
    rp.log("task_parsed", **task)

    # 3. Action: execute using camera positions
    pick_xy = visible[task["object"]]["xy"]
    target_xy = visible[task["destination"]]["xy"]
    obj_id = cubes[task["object"]]
    pc.pick_and_place_at(robot, obj_id, pick_xy, target_xy, place_z=0.07)

    # 4. Check result against the simulator
    final = p.getBasePositionAndOrientation(obj_id)[0]
    tx, ty = p.getBasePositionAndOrientation(tray)[0][:2]
    ok = math.dist(final[:2], (tx, ty)) < 0.07
    rp.log("task_result", success=ok, final_pos=[round(v, 3) for v in final])
