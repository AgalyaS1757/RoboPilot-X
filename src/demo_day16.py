"""RoboPilot-X: record the demo video headlessly (no display needed).

Runs four real scenarios from the final held-out evaluation with the full system (E_full), renders
the 3D scene from a side camera, and overlays captions taken from the system's own decisions.
Scenarios are chosen from results/final_2attempts.csv; the closing card's numbers are computed from it.

  python src/demo_day16.py                      (about 4-6 minutes)
  python src/demo_day16.py --every 12           (faster, jerkier)
Output: results/demo/demo_raw.mp4, and results/demo/demo.mp4 (H.264) if ffmpeg is available.
"""
import argparse
import os
import shutil
import subprocess
import textwrap

import cv2
import numpy as np
import pandas as pd

W, H, FPS = 640, 480, 30
FONT = cv2.FONT_HERSHEY_SIMPLEX
ACTION_TEXT = {
    "reposition_and_regrasp": "Recovery: grasp again at the cube's old position",
    "reobserve_then_regrasp": "Recovery: take a new image, find the cube, grasp again",
    "replace_at_tray": "Recovery: put the cube that is still in the gripper back on the tray",
}
STATUS_TEXT = {
    "unreachable": "The cube is out of the arm's reach: stopping safely and asking for help",
    "not_seen": "The cube cannot be seen: stopping safely and asking for help",
    "arm_timeout": "The arm could not reach the cube",
}


# ---------------------------------------------------------------- drawing
def overlay(img, banner, caption, result=None):
    out = img.copy()
    cv2.rectangle(out, (0, 0), (out.shape[1], 30), (30, 30, 30), -1)
    cv2.putText(out, banner, (8, 21), FONT, 0.55, (255, 255, 255), 1, cv2.LINE_AA)
    lines = textwrap.wrap(caption, 62)[:3] or [""]
    h = 14 + 22 * len(lines)
    cv2.rectangle(out, (0, out.shape[0] - h), (out.shape[1], out.shape[0]), (30, 30, 30), -1)
    for i, ln in enumerate(lines):
        cv2.putText(out, ln, (8, out.shape[0] - h + 24 + 22 * i), FONT, 0.6, (255, 255, 255), 1, cv2.LINE_AA)
    if result:
        colour = (60, 180, 60) if result == "SUCCESS" else (60, 60, 220)        # BGR
        cv2.rectangle(out, (out.shape[1] - 200, 36), (out.shape[1] - 6, 78), colour, -1)
        cv2.putText(out, result, (out.shape[1] - 190, 68), FONT, 0.9, (255, 255, 255), 2, cv2.LINE_AA)
    return out


def title_card(lines, seconds=4):
    img = np.full((H, W, 3), 25, np.uint8)
    y = 110
    for i, ln in enumerate(lines):
        for sub in textwrap.wrap(ln, 34 if i == 0 else 54) or [""]:
            cv2.putText(img, sub, (30, y), FONT, 0.95 if i == 0 else 0.62, (255, 255, 255), 1, cv2.LINE_AA)
            y += 40 if i == 0 else 28
        y += 10
    return [img] * int(seconds * FPS)


# ---------------------------------------------------------------- choosing scenarios
def pick_scenarios(d):
    """First matching seed of each kind from the stored final evaluation (system E_full)."""
    e = d[d.system == "E_full"].set_index("seed")
    acts = e.actions.fillna("")
    want = [("Normal run: no fault", (e.fault == "none") & (e.final_success == 1) & (acts == "")),
            ("Bad placement caught before release", (e.fault == "bad_place") & (e.aborted == 1) &
             acts.str.startswith("replace_at_tray") & (e.final_success == 1)),
            ("Missed grasp: look again and retry", (e.fault == "missed_grasp") & (e.aborted == 1) &
             acts.str.contains("reobserve") & (e.final_success == 1)),
            ("Slip: the cube is thrown out of reach (an honest failure)", (e.fault == "slip") &
             (e.aborted == 1) & (e.final_success == 0))]
    out = []
    for label, cond in want:
        idx = e[cond].index
        if len(idx):
            out.append((int(idx[0]), label))
    return out


def closing_lines(d):
    t = d.groupby("system").agg(success=("final_success", "mean"), steps=("steps", "mean"))
    pct = lambda s: f"{100 * t.loc[s, 'success']:.0f}%"
    faster = 100 * (1 - t.loc["E_full", "steps"] / t.loc["B2", "steps"])
    return ["Results", f"{d.seed.nunique()} held-out scenarios, simulation only",
            f"Blind robot: {pct('A')}    Retry from old position: {pct('B')}",
            f"Retry that re-observes: {pct('B2')}    RoboPilot-X: {pct('E_full')}",
            f"RoboPilot-X uses {faster:.0f}% fewer simulation steps than the re-observing retry.",
            "No real-robot validation. See docs/research_report.md for the limitations."]


# ---------------------------------------------------------------- recording hooks
def make_step_hook(orig, capture, every, state):
    """Wrap a step function so that a frame is captured every `every` simulation steps."""
    def step(n=1):
        while n > 0:
            c = min(every - state["tick"], n)
            orig(c)
            n -= c
            state["tick"] += c
            if state["tick"] >= every:
                state["tick"] = 0
                capture()
    return step


def install_hooks(cl, state, hold):
    def wrap(name, before=None, after=None, pause=0.0):
        orig = getattr(cl, name)

        def w(*a, **k):
            if before:
                state["caption"] = before(*a, **k)
            out = orig(*a, **k)
            if after:
                t = after(out, *a, **k)
                if t:
                    state["caption"] = t
                    if pause:
                        hold(pause)
            return out
        setattr(cl, name, w)

    wrap("grasp_and_lift", before=lambda *a, **k: "Picking up the red cube (position found by the camera)")
    wrap("carry", before=lambda *a, **k: "Carrying the cube towards the tray")
    wrap("place_at", before=lambda *a, **k: "Placing the cube on the tray")

    def monitor_after(out, *a, **k):
        alarm, violated, feats, looks = out
        txt = "Monitors: alarm" if alarm else "Monitors: all clear"
        if violated:
            txt += " (" + ", ".join(violated) + ")"
        if looks:
            txt += ". The two monitors disagreed, so the robot looked again."
        return txt + (" Placement aborted." if alarm else "")
    wrap("monitor_decision", before=lambda *a, **k: "Checking the carry with two independent monitors",
         after=monitor_after, pause=2.2)
    wrap("verify", before=lambda *a, **k: "Independent camera check: is the cube in the tray?",
         after=lambda out, *a, **k: "Verified: the cube is in the tray" if out else "Verified: the cube is NOT in the tray",
         pause=1.6)
    wrap("run_action", before=lambda action, *a, **k: ACTION_TEXT.get(action, f"Recovery: {action}"),
         after=lambda out, *a, **k: STATUS_TEXT.get(out), pause=2.2)


def write_video(frames, path):
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    vw = cv2.VideoWriter(path, cv2.VideoWriter_fourcc(*"mp4v"), FPS, (W, H))
    for f in frames:
        vw.write(f)
    vw.release()


# ---------------------------------------------------------------- main
if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--every", type=int, default=6, help="simulation steps per video frame")
    ap.add_argument("--seeds", type=int, nargs="*", help="override the automatic scenario choice")
    ap.add_argument("--out", default="results/demo/demo_raw.mp4")
    args = ap.parse_args()

    import closed_loop_day9 as cl            # run from the repository root
    import manipulation_day4 as mp
    import pybullet as p
    import recovery_day8 as rc

    d = pd.read_csv("results/final_2attempts.csv")
    chosen = [(s, f"Scenario {i + 1}") for i, s in enumerate(args.seeds)] if args.seeds else pick_scenarios(d)
    if not chosen:
        raise SystemExit("No suitable scenarios found in results/final_2attempts.csv")

    state = {"tick": 0, "caption": "", "banner": "", "frames": []}

    def render():
        view = p.computeViewMatrix([1.05, -0.75, 0.75], [0.5, 0.02, 0.12], [0, 0, 1])
        proj = p.computeProjectionMatrixFOV(50, W / H, 0.05, 4.0)
        _, _, rgb, _, _ = p.getCameraImage(W, H, view, proj)
        return cv2.cvtColor(np.reshape(rgb, (H, W, 4))[:, :, :3].astype(np.uint8), cv2.COLOR_RGB2BGR)

    def capture():
        state["frames"].append(overlay(render(), state["banner"], state["caption"]))

    def hold(seconds):
        img = overlay(render(), state["banner"], state["caption"])
        state["frames"].extend([img] * int(seconds * FPS))

    mp.step = make_step_hook(mp.step, capture, args.every, state)
    install_hooks(cl, state, hold)
    detector = cl.train_detector("datasets/episodes.csv", 1.0)
    mem = rc.ExperienceMemory("results/memory.db")

    video = title_card(["RoboPilot-X", "A simulated robot arm that monitors itself, recovers from failures and "
                        "checks its own result.", "Simulation only. No physical robot was used."], 5)
    for i, (seed, label) in enumerate(chosen):
        print(f"recording scenario {i + 1}/{len(chosen)}: seed {seed} ({label})")
        state.update(frames=[], tick=0, caption="Task: pick up the red cube and place it in the blue tray",
                     banner=f"Scenario {i + 1}/{len(chosen)}: {label}")
        row = cl.run_episode(cl.make_scenario(seed), "E_full", mem=mem, detector=detector, mode="eval", scale=1.0)
        frames = state["frames"]
        verdict = "SUCCESS" if row["final_success"] else "FAILURE"
        last = frames[-1]
        frames.extend([overlay(last, state["banner"], "Final outcome (simulator ground truth)", verdict)] * (3 * FPS))
        video += title_card([f"Scenario {i + 1}: {label}", f"Injected fault: {row['fault']}.  Seed {seed}."], 2) + frames
    video += title_card(closing_lines(d), 8)

    write_video(video, args.out)
    print(f"wrote {args.out}: {len(video)} frames, {len(video) / FPS:.0f} seconds")
    if shutil.which("ffmpeg"):
        final = args.out.replace("_raw", "")
        subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", args.out, "-vcodec", "libx264",
                        "-pix_fmt", "yuv420p", final], check=False)
        print(f"re-encoded for playback: {final}")
