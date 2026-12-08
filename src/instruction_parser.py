"""RoboPilot-X Phase 4: turn an instruction into a structured task.

"Move the red cube into the blue box."
  -> {"action": "pick_and_place", "object": "red_cube", "destination": "blue_tray"}

Rule-based on purpose: transparent, testable, and no model to train.
"""
import re

COLOURS = {"red", "green", "blue"}
CUBE_NOUNS = {"cube", "block"}
CONTAINER_NOUNS = {"container", "box", "tray", "bin", "plate"}
FILLER = {"the", "a", "an", "that", "this", "one", "small", "big"}
VERBS = r"\b(pick|move|put|place|transfer|take|carry)\b"

PAIR = re.compile(r"\b(\w+)\s+(" + "|".join(sorted(CUBE_NOUNS | CONTAINER_NOUNS)) + r")\b")


def parse_instruction(text):
    """Return (task_dict, None) on success or (None, error_message)."""
    t = text.lower().strip().rstrip(".!?")
    if not re.search(VERBS, t):
        return None, "I couldn't find an action (try 'pick up', 'move', 'put' or 'place')."

    obj = dest = None
    for word, noun in PAIR.findall(t):
        if word in FILLER:
            continue
        if word not in COLOURS:
            return None, f"I don't know the colour '{word}'. Known colours: {sorted(COLOURS)}."
        if noun in CUBE_NOUNS and obj is None:
            obj = f"{word}_cube"
        elif noun in CONTAINER_NOUNS and dest is None:
            dest = f"{word}_tray"

    if obj is None:
        return None, "I couldn't tell which object to pick (e.g. 'the red cube')."
    if dest is None:
        return None, "I couldn't tell where to put it (e.g. 'into the blue container')."
    return {"action": "pick_and_place", "object": obj, "destination": dest}, None


def validate_task(task, scene_objects):
    """Check the task only refers to things the robot can actually see."""
    for key in ("object", "destination"):
        if task[key] not in scene_objects:
            return f"I can't see a {task[key].replace('_', ' ')} in the scene."
    return None


if __name__ == "__main__":
    scene = {"red_cube", "green_cube", "blue_tray"}
    tests = [
        "Pick up the red cube and place it inside the blue container.",
        "Move the red cube into the blue box.",
        "put the green block in the blue tray",
        "Place the blue cube into the blue tray",
        "Move the yellow cube into the blue box",
        "Pick up the red cube",
        "Dance for me",
    ]
    for s in tests:
        task, err = parse_instruction(s)
        if task:
            err = validate_task(task, scene)
        print(f"{s!r}\n   -> {task if not err else 'REJECTED: ' + err}")
