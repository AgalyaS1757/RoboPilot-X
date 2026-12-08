"""RoboPilot-X: measure where the arm can really pick things up.

For every grid point the arm must (1) reach approach height above it, (2) descend to grasp
height, (3) come back up, each within 15 mm of the target. '#' = all three worked.

  python reachability_day10.py
Needs the other project scripts in the same folder.
"""
import argparse
import os

import numpy as np
import pandas as pd
import pybullet as p

import closed_loop_day9 as cl
import episodes_day5 as ep
import manipulation_day4 as mp
import robopilot_day1 as rp

def largest_rectangle(ok):
    """Largest all-True block of a 2-D boolean array: (area, row0, row1, col0, col1)."""
    best = (0, 0, 0, 0, 0)
    nx, ny = ok.shape
    for i0 in range(nx):
        for i1 in range(i0, nx):
            col_ok = ok[i0:i1 + 1].all(axis=0)
            j = 0
            while j < ny:
                if col_ok[j]:
                    k = j
                    while k + 1 < ny and col_ok[k + 1]:
                        k += 1
                    area = (i1 - i0 + 1) * (k - j + 1)
                    if area > best[0]:
                        best = (area, i0, i1, j, k)
                    j = k + 1
                else:
                    j += 1
    return best


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--step", type=float, default=0.05)
    ap.add_argument("--out", default="results/reachability.csv")
    args = ap.parse_args()

    rp.GUI = False
    robot, cubes, tray = rp.setup()
    cl.add_rim()                                   # same containment walls as the closed-loop world
    for c in cubes.values():                       # clear the table so nothing is in the way
        p.resetBasePositionAndOrientation(c, [3, 3, 0.025], [0, 0, 0, 1])
    p.resetBasePositionAndOrientation(tray, [3, 3, 0.005], [0, 0, 0, 1])
    mp.build_gripper(robot)
    mp.step(60)

    xs = np.round(np.arange(0.20, 0.85 + 1e-9, args.step), 3)
    ys = np.round(np.arange(-0.45, 0.45 + 1e-9, args.step), 3)
    rows = []
    for x in xs:
        for y in ys:
            cl.park(robot, 200)
            ep.EVENTS.clear()
            a = mp.move(robot, [x, y, mp.APPROACH_Z])
            g = a and mp.move(robot, [x, y, mp.GRASP_Z])
            u = g and mp.move(robot, [x, y, mp.APPROACH_Z])
            rows.append({"x": x, "y": y, "approach": int(a), "grasp": int(bool(g)), "ok": int(bool(u))})
    df = pd.DataFrame(rows)
    os.makedirs(os.path.dirname(args.out) or ".", exist_ok=True)
    df.to_csv(args.out, index=False)

    grid = df.pivot(index="x", columns="y", values="ok")
    print(f"Reachable map ('#' = reach, descend and return all succeeded; rows x, columns y)")
    print("        " + " ".join(f"{y:+.2f}"[1:].rjust(4) if y >= 0 else f"{y:+.2f}".rjust(4) for y in grid.columns))
    for x, r in grid.iterrows():
        print(f"x={x:.2f}  " + " ".join("   #" if v else "   ." for v in r))
    print(f"\n{int(df.ok.sum())} of {len(df)} grid points reachable.")
    area, i0, i1, j0, j1 = largest_rectangle(grid.to_numpy(bool))
    print(f"Largest fully reachable rectangle: x {grid.index[i0]:.2f} to {grid.index[i1]:.2f}, "
          f"y {grid.columns[j0]:+.2f} to {grid.columns[j1]:+.2f}  ({area} grid points)")
    print("Region used by recovery so far: x 0.38-0.72, y -0.32..0.32 (a guess).")
