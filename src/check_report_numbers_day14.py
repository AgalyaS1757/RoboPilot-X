"""RoboPilot-X: check that the numbers in the report match the result files.

  python src/check_report_numbers_day14.py

For every headline number it recomputes the value from results/ and compares it with the value
written in the report draft (hard check, PASS/FAIL), and checks that the number still appears in
docs/research_report.md (soft check, WARN if you reworded it). Exit code 1 if any hard check fails.
A missing input file gives SKIP, not PASS.
"""
import argparse
import json
import os
import sys

import pandas as pd

import report_assets_day11 as ra

PTS = 0.0501        # values printed with one decimal
THREE = 0.00051     # values printed with three decimals
TWO = 0.0051


def load(path):
    return pd.read_csv(path) if os.path.exists(path) else None


def build_checks(R):
    """(name, file, function(data) -> computed value, expected, tolerance, text to find in the report)"""
    f2, f1, s2 = f"{R}/final_2attempts.csv", f"{R}/final_1attempt.csv", f"{R}/stage2_noise2.csv"
    S = lambda d, sy, col: ra.system_table(d).set_index("system").loc[sy, col]
    P = lambda d, x, y, col: ra.paired_table(d, [(x, y)]).iloc[0][col]
    ACC = lambda d, k: ra.accounting(d)[0].set_index("outcome").loc[k, "count"]
    FAULT = lambda d, fault, sy: ra.by_fault(d).set_index("injected fault").loc[fault, sy]
    OTHER = {"P85": "8 two-detector disagreement (P85)", "P95": "8 two-detector disagreement (P95)",
             "8m": "8m two-detector disagreement (rate-matched)", "rnd": "9 random looks (rate of policy 6)"}
    def ST(folder, noise, key, col):
        t = pd.read_csv(f"{R}/{folder}/stage1_paired.csv")
        return float(t[(t.noise == noise) & (t.other == OTHER[key])][col].iloc[0])
    C = []
    add = lambda name, path, fn, exp, tol, text="": C.append((name, path, fn, exp, tol, text))

    # --- final closed-loop evaluation, 2 attempts (noise 1.0)
    for sy, v in [("A", 59.3), ("B", 59.7), ("B2", 84.3), ("E_A", 84.0), ("E_B", 83.7),
                  ("E_2look", 83.7), ("E_nomem", 84.0), ("E_full", 84.0)]:
        add(f"2 attempts: success of {sy} (%)", f2, lambda d, sy=sy: S(d, sy, "success %"), v, PTS, f"{v}%")
    add("2 attempts: E_nomem minus B, success (pts)", f2, lambda d: P(d, "E_nomem", "B", "success diff (pts)"), 24.3, PTS, "24.3")
    add("2 attempts: E_nomem minus B, CI low", f2, lambda d: P(d, "E_nomem", "B", "CI low"), 19.7, PTS, "19.7")
    add("2 attempts: E_nomem minus B, CI high", f2, lambda d: P(d, "E_nomem", "B", "CI high"), 29.0, PTS, "29.0")
    add("2 attempts: E_nomem minus B2, success (pts)", f2, lambda d: P(d, "E_nomem", "B2", "success diff (pts)"), -0.3, PTS, "-0.3")
    add("2 attempts: E_nomem minus B2, steps", f2, lambda d: P(d, "E_nomem", "B2", "steps diff"), -476, 0.51, "476")
    add("2 attempts: failures recovered by E_full", f2, lambda d: ACC(d, "recovered"), 75, 0, "75")
    add("2 attempts: failures already out of reach", f2, lambda d: ACC(d, "cube already out of reach before recovery"), 38, 0, "38")
    add("2 attempts: failures pushed out of reach", f2, lambda d: ACC(d, "pushed out of reach by a recovery action"), 3, 0, "")
    add("2 attempts: other unrecovered failures", f2, lambda d: ACC(d, "other"), 6, 0, "")
    add("2 attempts: blind robot failures (n)", f2, lambda d: ra.accounting(d)[1], 122, 0, "122")
    add("2 attempts: E_full kept A's successes (%)", f2, lambda d: S(d, "E_full", "kept of A's successes %"), 99.4, PTS, "")
    add("2 attempts: slip recovery by E_full (%)", f2, lambda d: FAULT(d, "slip", "E_full"), 21.9, PTS, "")
    add("2 attempts: bad_place recovery by E_full (%)", f2, lambda d: FAULT(d, "bad_place", "E_full"), 96.0, PTS, "96%")
    add("2 attempts: bad_place recovery by B2 (%)", f2, lambda d: FAULT(d, "bad_place", "B2"), 90.0, PTS, "90%")
    # --- final closed-loop evaluation, 1 attempt
    for sy, v in [("A", 59.3), ("B", 59.7), ("B2", 81.7), ("E_nomem", 79.3), ("E_full", 81.3)]:
        add(f"1 attempt: success of {sy} (%)", f1, lambda d, sy=sy: S(d, sy, "success %"), v, PTS)
    add("1 attempt: E_full minus E_nomem, success (pts)", f1, lambda d: P(d, "E_full", "E_nomem", "success diff (pts)"), 2.0, PTS, "2.0")
    add("1 attempt: E_full minus E_nomem, CI low", f1, lambda d: P(d, "E_full", "E_nomem", "CI low"), 0.3, PTS, "+0.3")
    add("1 attempt: E_full minus B2, steps", f1, lambda d: P(d, "E_full", "B2", "steps diff"), -618, 0.51, "618")
    # --- Stage 2 (closed loop, noise 2.0)
    for sy, v in [("A", 59.8), ("B2", 84.7), ("E_A", 84.2), ("E_B", 83.3), ("E_nomem", 84.3)]:
        add(f"Stage 2: success of {sy} (%)", s2, lambda d, sy=sy: S(d, sy, "success %"), v, PTS)
    add("Stage 2: E_nomem minus E_A, success (pts)", s2, lambda d: P(d, "E_nomem", "E_A", "success diff (pts)"), 0.2, PTS, "+0.2")
    add("Stage 2: E_nomem minus E_A, CI low", s2, lambda d: P(d, "E_nomem", "E_A", "CI low"), 0.0, PTS)
    add("Stage 2: E_nomem minus E_B, success (pts)", s2, lambda d: P(d, "E_nomem", "E_B", "success diff (pts)"), 1.0, PTS, "+1.0")
    add("Stage 2: E_nomem minus B2, steps", s2, lambda d: P(d, "E_nomem", "B2", "steps diff"), -242, 0.51, "242")
    add("Stage 2: E_B aborts (count)", s2, lambda d: S(d, "E_B", "aborts"), 350, 0, "")
    add("Stage 2: E_B kept A's successes (%)", s2, lambda d: S(d, "E_B", "kept of A's successes %"), 96.9, PTS, "96.9%")
    # --- offline Stage 1 and 1b (noise 2.0, false alarm 2)
    st = [("stage1", "rnd", -0.108, 0.039), ("stage1", "P85", -0.069, 0.062), ("stage1", "P95", -0.058, 0.053),
          ("stage1b", "rnd", -0.131, 0.046), ("stage1b", "P95", -0.096, 0.047), ("stage1b", "8m", -0.073, 0.044),
          ("stage1b", "P85", -0.068, 0.052)]
    for folder, key, diff, half in st:
        p = f"{R}/{folder}/stage1_paired.csv"
        add(f"{folder} noise 2.0 vs {key}: cost difference", p, lambda _, f=folder, k=key: ST(f, 2.0, k, "diff"), diff, THREE,
            f"{diff:.3f}" if key in ("rnd", "8m") else "")
        add(f"{folder} noise 2.0 vs {key}: CI half-width", p, lambda _, f=folder, k=key: ST(f, 2.0, k, "ci_half"), half, THREE)
    return C


def json_checks(R):
    p = f"{R}/monitor_summary.json"
    if not os.path.exists(p):
        return []
    j = json.load(open(p))
    dis = {r["case"]: r for r in j["disagreement"]}
    return [("Monitors: F1 of learned channel", j["A"]["f1"], 0.91, TWO, "0.91"),
            ("Monitors: F1 of rule channel", j["B"]["f1"], 0.85, TWO, "0.85"),
            ("Monitors: false-alarm rate, learned", j["A"]["false_alarm_rate"], 0.02, TWO, ""),
            ("Monitors: episodes where only rules alarm", dis["only B (rules)"]["n"], 40, 0, ""),
            ("Monitors: failures among them", dis["only B (rules)"]["failures"], 5, 0, ""),
            ("Monitors: failures when neither alarms", dis["neither alarm"]["failures"], 27, 0, "")]


def count_checks(base):
    out = []
    for path, n, f in [("episodes.csv", 500, 213), ("test_new.csv", 300, 108), ("test_new2.csv", 300, 112)]:
        d = load(f"{base}/datasets/{path}")
        out.append((f"{path}: episodes", None if d is None else len(d), n, 0, ""))
        out.append((f"{path}: failures", None if d is None else int((d.success == 0).sum()), f, 0, ""))
    r = load(f"{base}/results/reachability.csv")
    out.append(("Reachability: grid points reached", None if r is None else int(r.ok.sum()), 155, 0, ""))
    return out


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--results", default="results")
    ap.add_argument("--report", default="docs/research_report.md")
    args = ap.parse_args()
    R = args.results
    base = os.path.dirname(os.path.abspath(R)) if os.path.basename(os.path.abspath(R)) == "results" else "."
    text = open(args.report).read() if os.path.exists(args.report) else None
    rows, cache = [], {}

    def record(name, value, exp, tol, find):
        status = "SKIP" if value is None else ("PASS" if abs(value - exp) <= tol else "FAIL")
        warn = "" if (not find or text is None or find in text) else f"  (WARN: '{find}' not found in the report text)"
        rows.append((status, name, value, exp, warn))

    for name, path, fn, exp, tol, find in build_checks(R):
        if not os.path.exists(path):
            record(name, None, exp, tol, find)
            continue
        d = cache.setdefault(path, load(path))
        try:
            record(name, float(fn(d)), exp, tol, find)
        except Exception as e:                               # a changed file layout must not look like a pass
            rows.append(("FAIL", name, None, exp, f"  (error: {type(e).__name__}: {e})"))
    for name, value, exp, tol, find in json_checks(R):
        record(name, float(value), exp, tol, find)
    for name, value, exp, tol, find in count_checks(base):
        record(name, None if value is None else float(value), exp, tol, find)

    for status, name, value, exp, warn in rows:
        shown = "missing" if value is None else f"{value:.4g}"
        print(f"{status:4s}  {name:58s} computed {shown:>9s}  report {exp:g}{warn}")
    n = {k: sum(1 for r in rows if r[0] == k) for k in ("PASS", "FAIL", "SKIP")}
    warns = sum(1 for r in rows if "WARN" in r[4])
    print(f"\n{n['PASS']} passed, {n['FAIL']} failed, {n['SKIP']} skipped (input file missing), {warns} wording warnings")
    sys.exit(1 if n["FAIL"] else 0)
