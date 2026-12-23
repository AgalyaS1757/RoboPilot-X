"""RoboPilot-X: turn the result files into the tables and figures for the report.

  python report_assets_day11.py                 (reads results/, writes results/report/)

Reads   results/final_2attempts.csv   (required)   results/final_1attempt.csv (optional)
        results/monitor_summary.json  (optional)   results/arbitration_results.csv (optional)
        results/memory.db             (optional)
Writes  results/report/results_summary.md, tables/*.csv, figures/*.png
Every number is computed from the files; nothing is typed in by hand.
"""
import argparse
import json
import os
import sqlite3

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

ORDER = ["A", "B", "B2", "E_A", "E_B", "E_2look", "E_nomem", "E_full"]
LABEL = {"A": "blind (no monitoring, no recovery)",
         "B": "verified retry from the old cube position",
         "B2": "verified retry that re-observes first",
         "E_A": "RoboPilot-X, learned monitor only",
         "E_B": "RoboPilot-X, rule monitor only",
         "E_2look": "RoboPilot-X, always looks twice",
         "E_nomem": "RoboPilot-X, observe on disagreement",
         "E_full": "RoboPilot-X, + experience memory"}
PAIRS = [("E_nomem", "B"), ("E_nomem", "B2"), ("E_nomem", "E_A"), ("E_nomem", "E_B"),
         ("E_nomem", "E_2look"), ("E_full", "E_nomem"), ("E_full", "B2"), ("E_full", "B"), ("E_full", "A")]


# ---------------------------------------------------------------- helpers
def piv(d, col):
    return d.pivot(index="seed", columns="system", values=col)


def boot_ci(x, n=2000, seed=0):
    x = np.asarray(x, float)
    rng = np.random.default_rng(seed)
    m = [x[rng.integers(0, len(x), len(x))].mean() for _ in range(n)]
    return float(np.percentile(m, 2.5)), float(np.percentile(m, 97.5))


def fmt(v, dec=1):
    if isinstance(v, (float, np.floating)):
        return "" if np.isnan(v) else f"{v:.{dec}f}"
    return str(v)


def md_table(df, dec=1):
    cols = list(df.columns)
    lines = ["| " + " | ".join(cols) + " |", "|" + "|".join("---" for _ in cols) + "|"]
    lines += ["| " + " | ".join(fmt(v, dec) for v in r) + " |" for r in df.itertuples(index=False)]
    return "\n".join(lines)


def save(df, name, outdir, md, title, note="", dec=1):
    os.makedirs(f"{outdir}/tables", exist_ok=True)
    df.to_csv(f"{outdir}/tables/{name}.csv", index=False)
    md.append(f"### {title}\n\n{md_table(df, dec)}\n" + (f"\n{note}\n" if note else ""))


# ---------------------------------------------------------------- tables
def system_table(d):
    P, S = piv(d, "final_success"), piv(d, "steps")
    a_fail, a_ok = P.index[P["A"] == 0], P.index[P["A"] == 1]
    rows = []
    for s in [x for x in ORDER if x in P]:
        g = d[d.system == s]
        lo, hi = boot_ci(P[s].dropna())
        rows.append({"system": s, "description": LABEL[s], "success %": 100 * P[s].mean(),
                     "95% CI low": 100 * lo, "95% CI high": 100 * hi,
                     "recovered of A's failures %": 100 * P.loc[a_fail, s].mean(),
                     "kept of A's successes %": 100 * P.loc[a_ok, s].mean(),
                     "steps per episode": S[s].mean(), "looks per episode": g.looks.mean(),
                     "aborts": int(g.aborted.sum()),
                     "pushed out of reach": int(g.pushed_out.sum()) if "pushed_out" in g else 0})
    return pd.DataFrame(rows)


def paired_table(d, pairs=None):
    P, S = piv(d, "final_success"), piv(d, "steps")
    rows = []
    for x, y in (pairs or PAIRS):
        if x in P and y in P:
            ds, dt = (P[x] - P[y]).dropna(), (S[x] - S[y]).dropna()
            s_lo, s_hi, t_lo, t_hi = *boot_ci(ds), *boot_ci(dt)
            rows.append({"comparison": f"{x} minus {y}", "success diff (pts)": 100 * ds.mean(),
                         "CI low": 100 * s_lo, "CI high": 100 * s_hi,
                         "clear (CI excludes 0)": "yes" if s_lo > 0 or s_hi < 0 else "no",
                         "steps diff": dt.mean(), "steps CI low": t_lo, "steps CI high": t_hi,
                         "steps clear": "yes" if t_lo > 0 or t_hi < 0 else "no"})
    return pd.DataFrame(rows)


def accounting(d, system="E_full"):
    P = piv(d, "final_success")
    a_fail = sorted(P.index[P["A"] == 0])
    e = d[d.system == system].set_index("seed").loc[a_fail]
    rec = e.final_success == 1
    hopeless = ~rec & (e.lying_pre == 1) & (e.reach_pre == 0)
    pushed = ~rec & (e.pushed_out == 1)
    other = ~rec & ~hopeless & ~pushed
    rows = [("recovered", int(rec.sum())), ("cube already out of reach before recovery", int(hopeless.sum())),
            ("pushed out of reach by a recovery action", int(pushed.sum())), ("other", int(other.sum()))]
    out = pd.DataFrame(rows, columns=["outcome", "count"])
    out["share of A's failures %"] = 100 * out["count"] / len(a_fail)
    return out, len(a_fail)


def by_fault(d):
    P = piv(d, "final_success")
    fault = d[d.system == "A"].set_index("seed").fault
    fails = P[P["A"] == 0]
    rate = 100 * fails.drop(columns="A").groupby(fault.loc[fails.index]).mean()
    rate = rate[[s for s in ORDER if s in rate.columns]]
    rate.insert(0, "n failures", fault.loc[fails.index].value_counts())
    return rate.reset_index().rename(columns={"fault": "injected fault"})


# ---------------------------------------------------------------- offline stages (1 and 1b)
STAGES = [("Stage 1", "seeds 60000-60299", "stage1", "stage1_cfa5"),
          ("Stage 1b", "seeds 61000-61299", "stage1b", "stage1b_cfa5")]
KEY_OTHERS = ["8 two-detector disagreement (P85)", "8 two-detector disagreement (P95)",
              "8m two-detector disagreement (rate-matched)", "9 random looks (rate of policy 6)"]


def stage_hypothesis_table(R):
    """Policy 6 against the two-detector and random-look policies, from the saved paired files."""
    rows = []
    for label, seeds, d2, d5 in STAGES:
        for cost_label, folder in [("false alarm 2", d2), ("false alarm 5", d5)]:
            p = f"{R}/{folder}/stage1_paired.csv"
            if not os.path.exists(p):
                continue
            pr = pd.read_csv(p)
            for noise in (1.0, 2.0):
                for other in KEY_OTHERS:
                    r = pr[(pr.noise == noise) & (pr.other == other)]
                    if r.empty:
                        continue
                    r = r.iloc[0]
                    verdict = ("policy 6 cheaper, clear" if r["clear"] == "clear" and r["diff"] < 0 else
                               "policy 6 costlier, clear" if r["clear"] == "clear" else "not clear")
                    rows.append({"stage": label, "cost setting": cost_label, "noise": f"{noise:.1f}",
                                 "compared with": other.split(" ", 1)[1], "cost difference": r["diff"],
                                 "CI half-width": r["ci_half"], "verdict": verdict})
    return pd.DataFrame(rows)


def stage_policy_table(R, folder):
    p = f"{R}/{folder}/stage1_policies.csv"
    if not os.path.exists(p):
        return None
    pol = pd.read_csv(p)
    cost = pol.pivot(index="policy", columns="noise", values="cost").add_prefix("cost @ noise ")
    looks = pol.pivot(index="policy", columns="noise", values="looks_per_episode").add_prefix("looks @ noise ")
    return pd.concat([cost, looks], axis=1).reset_index().round(3)


def fig_forest(R, outdir):
    series = {}
    for label, seeds, d2, d5 in STAGES:
        p = f"{R}/{d2}/stage1_paired.csv"
        if os.path.exists(p):
            pr = pd.read_csv(p)
            series[label] = pr[pr.noise == 2.0].set_index("other")
    if not series:
        return
    names = list(dict.fromkeys(n for s_ in series.values() for n in s_.index))
    fig, ax = plt.subplots(figsize=(9, 4.5))
    for k, (label, s_) in enumerate(series.items()):
        ys = [i + (k - (len(series) - 1) / 2) * 0.28 for i, n in enumerate(names) if n in s_.index]
        keep = [n for n in names if n in s_.index]
        ax.errorbar(s_.loc[keep, "diff"], ys, xerr=s_.loc[keep, "ci_half"], fmt="o", capsize=3, label=label)
    ax.axvline(0, color="black", lw=0.8)
    ax.set_yticks(range(len(names)))
    ax.set_yticklabels([n.split(" ", 1)[1] for n in names], fontsize=7)
    ax.invert_yaxis()
    ax.set_xlabel("cost of policy 6 minus cost of the other policy (negative = policy 6 cheaper)")
    ax.set_title("Offline comparison at sensor noise 2.0, false-alarm cost 2 (95% CI over noise draws)")
    ax.legend(fontsize=8)
    fig.tight_layout()
    os.makedirs(f"{outdir}/figures", exist_ok=True)
    fig.savefig(f"{outdir}/figures/offline_forest_noise2.png", dpi=160)
    plt.close(fig)


# ---------------------------------------------------------------- figures
def fig_success(tab, outdir, title, name="success_by_system.png"):
    os.makedirs(f"{outdir}/figures", exist_ok=True)
    fig, ax = plt.subplots(figsize=(8, 4))
    y = tab["success %"].to_numpy()
    err = np.vstack([y - tab["95% CI low"], tab["95% CI high"] - y])
    ax.bar(tab["system"], y, yerr=err, capsize=3, color="#4c72b0")
    ax.set_ylabel("success rate (%)")
    ax.set_ylim(0, 100)
    ax.set_title(title)
    fig.tight_layout()
    fig.savefig(f"{outdir}/figures/{name}", dpi=160)
    plt.close(fig)


def fig_tradeoff(tab, outdir):
    fig, ax = plt.subplots(figsize=(6, 4.5))
    ax.scatter(tab["steps per episode"], tab["success %"], color="#c44e52")
    for name, x, y in zip(tab["system"], tab["steps per episode"], tab["success %"]):
        ax.annotate(name, (x, y), textcoords="offset points", xytext=(4, 4), fontsize=8)
    ax.set_xlabel("simulation steps per episode (time)")
    ax.set_ylabel("success rate (%)")
    ax.set_title("Success against time")
    fig.tight_layout()
    fig.savefig(f"{outdir}/figures/success_vs_time.png", dpi=160)
    plt.close(fig)


def fig_accounting(acc, n, outdir):
    fig, ax = plt.subplots(figsize=(7, 2.6))
    left = 0
    for r, c in zip(acc.itertuples(), ["#55a868", "#8172b2", "#c44e52", "#ccb974"]):
        ax.barh([0], [r.count], left=left, color=c, label=f"{r.outcome} ({r.count})")
        left += r.count
    ax.set_yticks([])
    ax.set_xlabel(f"scenarios (the {n} where the blind robot failed)")
    ax.legend(loc="upper center", bbox_to_anchor=(0.5, -0.35), ncol=2, fontsize=8, frameon=False)
    fig.tight_layout()
    fig.savefig(f"{outdir}/figures/failure_accounting.png", dpi=160, bbox_inches="tight")
    plt.close(fig)


def fig_offline_cost(arb, outdir):
    fig, ax = plt.subplots(figsize=(7, 4))
    for pol, g in arb.groupby("policy"):
        ax.plot(g["noise"], g["cost"], marker="o", label=pol)
    ax.set_xlabel("sensor noise scale")
    ax.set_ylabel("expected cost per episode")
    ax.set_title("Offline policy comparison (assumed costs)")
    ax.legend(fontsize=6)
    fig.tight_layout()
    fig.savefig(f"{outdir}/figures/offline_policy_cost.png", dpi=160)
    plt.close(fig)


# ---------------------------------------------------------------- main
if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--results", default="results")
    ap.add_argument("--out", default="results/report")
    args = ap.parse_args()
    R, out = args.results, args.out
    os.makedirs(out, exist_ok=True)
    md = ["# RoboPilot-X: results summary\n",
          "All results are from simulation. Numbers are computed from the files in `results/`; "
          "confidence intervals are 95% bootstrap intervals over scenarios.\n"]

    for tag, fname, attempts in [("2 attempts", "final_2attempts.csv", 2), ("1 attempt", "final_1attempt.csv", 1)]:
        path = f"{R}/{fname}"
        if not os.path.exists(path):
            continue
        d = pd.read_csv(path)
        n_sc = d.seed.nunique()
        md.append(f"## Closed-loop evaluation, {tag} ({n_sc} held-out scenarios)\n")
        tab = system_table(d)
        save(tab, f"systems_{attempts}attempt", out, md, f"Systems ({tag})")
        save(paired_table(d), f"paired_{attempts}attempt", out, md, f"Paired differences ({tag})",
             "CI = 95% bootstrap interval over scenarios. 'clear' means the interval excludes zero. "
             "These are many unadjusted comparisons: treat small effects as descriptive.")
        acc, n_fail = accounting(d)
        save(acc, f"failure_accounting_{attempts}attempt", out, md,
             f"What happened to the blind robot's {n_fail} failures (E_full, {tag})")
        save(by_fault(d), f"recovery_by_fault_{attempts}attempt", out, md,
             f"Recovery rate (%) on the blind robot's failures, by injected fault ({tag})")
        if attempts == 2:
            fig_success(tab, out, f"Closed-loop success, {tag} ({n_sc} scenarios, 95% CI)")
            fig_tradeoff(tab, out)
            fig_accounting(acc, n_fail, out)

    p = f"{R}/monitor_summary.json"
    if os.path.exists(p):
        j = json.load(open(p))
        rows = [{"channel": n, "F1": j[k]["f1"], "precision": j[k]["precision"], "recall": j[k]["recall"],
                 "false-alarm rate": j[k]["false_alarm_rate"], "F1 CI low": j[f"f1_ci_{k}"][0],
                 "F1 CI high": j[f"f1_ci_{k}"][1]}
                for k, n in [("A", "A: learned MLP"), ("B", "B: constraint rules")]]
        md.append("## Failure monitors (development set, out-of-fold)\n")
        save(pd.DataFrame(rows).round(3), "monitors", out, md, "Detection quality",
             f"Calibration error of channel A: {j['ece_before']:.3f} before, {j['ece_after']:.3f} after "
             "temperature scaling. Rule thresholds were tuned on this development set (slip rule).")
        save(pd.DataFrame(j["disagreement"]).round(3), "disagreement", out, md,
             "Do the channels disagree, and does it mean anything?")

    p = f"{R}/arbitration_results.csv"
    if os.path.exists(p):
        arb = pd.read_csv(p)
        md.append("## Offline policy comparison (assumed sensor noise and assumed costs)\n")
        save(arb.round(3), "offline_policies", out, md, "Expected cost per episode by policy and noise")
        fig_offline_cost(arb, out)

    p = f"{R}/memory.db"
    if os.path.exists(p):
        db = sqlite3.connect(p)
        mem = pd.read_sql("SELECT failure_type, action, COUNT(*) AS n, ROUND(100*AVG(success),0) AS "
                          "success_pct FROM experiences GROUP BY failure_type, action "
                          "ORDER BY failure_type, success_pct DESC", db)
        md.append("## Experience memory (warm-up, random action order)\n")
        save(mem, "memory", out, md, "Success rate of each recovery action in the memory")

    stage_tab = stage_hypothesis_table(R)
    if len(stage_tab):
        md.append("## Offline Stage 1 and Stage 1b: does the kind of disagreement matter?\n\n"
                  "Two independent fresh test sets, 10 noise draws each. Intervals cover measurement-noise "
                  "draws only, not which 300 episodes were drawn, so they understate the true uncertainty.\n")
        save(stage_tab, "stage1_hypotheses", out, md,
             "Policy 6 (look again when the learned and rule monitors disagree) against the alternatives",
             "Negative cost difference = policy 6 cheaper. Hypotheses were fixed in docs/preregistration_stage1*.md.",
             dec=3)
        for label, seeds, d2, d5 in STAGES:
            t = stage_policy_table(R, d2)
            if t is not None:
                save(t, f"{d2}_policy_costs", out, md, f"{label} policy costs and look rates ({seeds}, false alarm 2)",
                     dec=3)
        fig_forest(R, out)

    p = f"{R}/stage2_noise2.csv"
    if os.path.exists(p):
        d = pd.read_csv(p)
        md.append(f"## Stage 2: closed loop at sensor noise 2.0 ({d.seed.nunique()} held-out scenarios)\n")
        t2 = system_table(d)
        save(t2, "stage2_systems", out, md, "Systems (noise 2.0, 2 attempts)")
        pt = paired_table(d, [("E_nomem", "E_A"), ("E_nomem", "E_B"), ("E_nomem", "B2")])
        save(pt, "stage2_paired", out, md, "Pre-registered comparisons (C1 = E_nomem vs E_A, C2 = E_nomem vs E_B)",
             "A hypothesis counts as supported only if the success-difference interval excludes zero in the "
             "positive direction (docs/preregistration_stage2.md).")
        for tag, other in [("C1", "E_nomem minus E_A"), ("C2", "E_nomem minus E_B")]:
            r = pt[pt["comparison"] == other]
            if len(r):
                r = r.iloc[0]
                ok = r["CI low"] > 0
                md.append(f"**{tag} ({other}): {'supported' if ok else 'not supported'}** "
                          f"(success difference {r['success diff (pts)']:+.1f} points, "
                          f"CI [{r['CI low']:+.1f}, {r['CI high']:+.1f}]).\n")
        fig_success(t2, out, f"Closed-loop success at noise 2.0 ({d.seed.nunique()} scenarios, 95% CI)",
                    name="stage2_success_by_system.png")

    md.append("## Limitations to carry into the report\n\n"
              "- Simulation only: no physical robot was used.\n"
              "- Sensor-noise levels and offline cost weights are assumptions, not measurements.\n"
              "- Faults are injected and transient (they affect the first attempt only).\n"
              "- The containment rim exists only in the closed-loop world; the monitor training data "
              "came from the world without it.\n"
              "- The slip-rule threshold (25 mm) was tuned on the development set.\n"
              "- The reachability gate is conservative (any grid cell touching a measured hole is "
              "treated as unreachable), so the 'out of reach' share is an upper bound.\n"
              "- The post-release verifier is nearly the success definition itself, so its accuracy is "
              "an upper bound.\n"
              "- A second observation costs nothing in the closed-loop simulator, so always-looking-twice "
              "cannot be penalised there.\n"
              "- Many paired comparisons are reported without adjustment; small differences are descriptive.\n")
    with open(f"{out}/results_summary.md", "w") as fh:
        fh.write("\n".join(md))
    print(f"Wrote {out}/results_summary.md, {out}/tables/, {out}/figures/")
