"""Turn results/runs.jsonl into tables, paired significance tests, the quality-vs-cost chart and failure cases.

Outputs in results/: summary.json (read by the web app), tables.md (paste into the paper),
quality_vs_cost.png, failure_cases.md
"""
import json
import random
from collections import Counter, defaultdict
from datetime import datetime

import matplotlib
matplotlib.use("Agg")  # no display needed; also safe inside the server thread
import matplotlib.pyplot as plt
import numpy as np

from config import CONDITIONS, LLM_MODEL, METHODS, MOCK, RESULTS, SEED
from experiment import load_runs

PAIRS = [("P1", "P0"), ("P2", "P0"), ("P0", "B0"), ("P1", "B0"), ("P2", "B0")]
MIN_QUESTIONS = 10  # a condition with fewer questions finished by every method is too small to report
METRICS = {
    "f1": lambda r: r["f1"],
    "routing": lambda r: float(r["routing_correct"]),
    "tokens": lambda r: r["in_tokens"] + r["out_tokens"],
}


def mean(xs):
    xs = [x for x in xs if x is not None]
    return float(np.mean(xs)) if xs else None


def route_label(r):
    return " → ".join(r["route_path"]) if r["route_path"] else "no grader"


def paired_bootstrap(a, b, n_boot=10_000):
    """Mean of a - b over the same questions, its 95% CI, and a two-sided bootstrap p-value."""
    d = np.asarray(a, float) - np.asarray(b, float)
    boots = d[np.random.default_rng(SEED).integers(0, len(d), (n_boot, len(d)))].mean(1)
    lo, hi = np.percentile(boots, [2.5, 97.5])
    p = min(1.0, 2 * min((boots <= 0).mean(), (boots >= 0).mean()))
    return float(d.mean()), float(lo), float(hi), float(p)


def table_rows(by):
    rows = []
    for c in CONDITIONS:
        for m in METHODS:
            rs = by.get((c, m))
            if not rs:
                continue
            lat = [r["latency_s"] for r in rs]
            rows.append({
                "condition": c, "method": m, "n": len(rs),
                "em": mean(r["em"] for r in rs), "f1": mean(r["f1"] for r in rs),
                "routing_acc": mean(float(r["routing_correct"]) for r in rs) if m != "B0" else None,
                "invalid_rate": mean(float(not r["grader_valid"]) for r in rs) if m != "B0" else None,
                "gold_recall": mean(r["gold_recall"] for r in rs),
                "latency_median": float(np.median(lat)),
                "latency_iqr": [float(x) for x in np.percentile(lat, [25, 75])],
                "in_tokens": mean(r["in_tokens"] for r in rs), "out_tokens": mean(r["out_tokens"] for r in rs),
                "tokens": mean(r["in_tokens"] + r["out_tokens"] for r in rs),
                "calls": mean(r["n_calls"] for r in rs),
                "routes": dict(Counter(route_label(r) for r in rs).most_common()),
            })
    return rows


def comparisons(by):
    out = []
    for c in CONDITIONS:
        for a, b in PAIRS:
            ra = {r["qid"]: r for r in by.get((c, a), [])}
            rb = {r["qid"]: r for r in by.get((c, b), [])}
            qids = sorted(ra.keys() & rb.keys())
            if len(qids) < 2:
                continue
            for name, get in METRICS.items():
                if name == "routing" and b == "B0":
                    continue
                d, lo, hi, p = paired_bootstrap([get(ra[q]) for q in qids], [get(rb[q]) for q in qids])
                out.append({"condition": c, "a": a, "b": b, "metric": name, "n": len(qids),
                            "diff": d, "ci_low": lo, "ci_high": hi, "p": p})
    return out


def pick_failures(runs, k=5):
    cats = {
        "Routing error": lambda r: r["grader_valid"] and r["routing_correct"] is False,
        "Invalid grader output": lambda r: r["grader_valid"] is False,
        "Wrong answer despite gold evidence": lambda r: r["gold_recall"] == 1 and r["f1"] == 0,
    }
    pools = {name: [r for r in runs if r["method"] != "B0" and test(r)] for name, test in cats.items()}
    rng = random.Random(SEED)
    for pool in pools.values():
        rng.shuffle(pool)  # seeded: cases spread over methods/conditions but stay reproducible
    picked, seen = [], set()
    while len(picked) < k and any(pools.values()):
        for name, pool in pools.items():  # round-robin over failure types, one case per question
            while pool and pool[0]["qid"] in seen:
                pool.pop(0)
            if pool and len(picked) < k:
                r = pool.pop(0)
                seen.add(r["qid"])
                picked.append((name, r))
    return picked


def chart(rows, path):
    fig, ax = plt.subplots(figsize=(7, 4.5), dpi=150)
    colors = {"B0": "#6b7280", "P0": "#2563eb", "P1": "#16a34a", "P2": "#d97706"}
    markers = {"clean": "o", "degraded": "s"}
    for r in rows:
        ax.scatter(r["tokens"], r["f1"], s=90, c=colors[r["method"]], marker=markers[r["condition"]],
                   edgecolors="white", linewidths=1, zorder=3, label=f'{r["method"]} · {r["condition"]}')
    ax.set_xlabel("Mean tokens per question (input + output)")
    ax.set_ylabel("Mean token F1")
    ax.set_title("Answer quality vs. token cost")
    ax.legend(fontsize=8, ncol=2)
    ax.grid(alpha=0.3, zorder=0)
    fig.tight_layout()
    fig.savefig(path)
    plt.close(fig)


def fmt(x, pct=False):
    if x is None:
        return "–"
    return f"{100 * x:.1f}" if pct else f"{x:.1f}"


def write_markdown(rows, comps, failures):
    lines = [f"# Results ({LLM_MODEL}{', MOCK MODE - not real results' if MOCK else ''})", ""]
    for c in [c for c in CONDITIONS if any(r["condition"] == c for r in rows)]:
        lines += [f"## {c.capitalize()} condition", "",
                  "| Method | n | EM % | F1 % | Routing acc % | Invalid grader % | Gold recall % | "
                  "Median latency s (IQR) | Tokens in | Tokens out | LLM calls |",
                  "|---|---|---|---|---|---|---|---|---|---|---|"]
        for r in (r for r in rows if r["condition"] == c):
            lo, hi = r["latency_iqr"]
            lines.append(f'| {r["method"]} | {r["n"]} | {fmt(r["em"], 1)} | {fmt(r["f1"], 1)} | '
                         f'{fmt(r["routing_acc"], 1)} | {fmt(r["invalid_rate"], 1)} | {fmt(r["gold_recall"], 1)} | '
                         f'{r["latency_median"]:.2f} ({lo:.2f}–{hi:.2f}) | {fmt(r["in_tokens"])} | '
                         f'{fmt(r["out_tokens"])} | {r["calls"]:.2f} |')
        lines.append("")
        for r in (r for r in rows if r["condition"] == c and r["method"] != "B0"):
            lines.append(f'- {r["method"]} routes: ' + ", ".join(f"{k}: {v}" for k, v in r["routes"].items()))
        lines.append("")
    lines += ["## Paired differences (A − B, same questions, 10,000 bootstrap resamples)", "",
              "| Condition | A − B | Metric | n | Mean diff | 95% CI | p |", "|---|---|---|---|---|---|---|"]
    for x in comps:
        scale = 1 if x["metric"] == "tokens" else 100  # f1 and routing in percentage points
        lines.append(f'| {x["condition"]} | {x["a"]} − {x["b"]} | {x["metric"]} | {x["n"]} | '
                     f'{scale * x["diff"]:+.1f} | [{scale * x["ci_low"]:+.1f}, {scale * x["ci_high"]:+.1f}] | '
                     f'{"<0.001" if x["p"] < 0.001 else format(x["p"], ".3f")} |')
    (RESULTS / "tables.md").write_text("\n".join(lines) + "\n", encoding="utf-8")

    out = ["# Failure cases", ""]
    for i, (kind, r) in enumerate(failures, 1):
        out += [f"## {i}. {kind}: {r['method']}, {r['condition']} condition", "",
                f"- **Question:** {r['question']}", f"- **Gold answer:** {r['gold_answer']}",
                f"- **Model answer:** {r['answer']}  (F1 {r['f1']:.2f})",
                f"- **Route:** {route_label(r)} → generated from **{r['final_source']}**",
                f"- **Gold passages:** {', '.join(r['gold_titles'])}",
                f"- **First retrieval:** {', '.join(r['first_retrieval'])}", ""]
        for c in r["calls"]:
            if c["step"] == "grade":
                out += ["Grader output:", "```", c["output"][:1200], "```", ""]
    (RESULTS / "failure_cases.md").write_text("\n".join(out), encoding="utf-8")


def main():
    saved = load_runs()
    # Every method is compared on the same questions: keep only questions all methods finished in that condition.
    done = Counter((r["condition"], r["qid"]) for r in saved)
    runs = [r for r in saved if done[(r["condition"], r["qid"])] == len(METHODS)]
    per_cond = Counter(r["condition"] for r in runs)
    runs = [r for r in runs if per_cond[r["condition"]] >= MIN_QUESTIONS * len(METHODS)]
    if not runs:
        print("No complete runs yet. Run: python experiment.py")
        return None
    excluded = len(saved) - len(runs)
    by = defaultdict(list)
    for r in runs:
        by[(r["condition"], r["method"])].append(r)
    rows, comps = table_rows(by), comparisons(by)
    failures = pick_failures(runs)
    chart(rows, RESULTS / "quality_vs_cost.png")
    write_markdown(rows, comps, failures)
    summary = {
        "generated_at": datetime.now().isoformat(timespec="seconds"), "model": LLM_MODEL, "mock": MOCK,
        "n_runs": len(runs), "excluded": excluded, "rows": rows, "comparisons": comps,
        "failures": [{"kind": k, "qid": r["qid"], "method": r["method"], "condition": r["condition"],
                      "question": r["question"], "gold_answer": r["gold_answer"], "answer": r["answer"],
                      "route": route_label(r), "final_source": r["final_source"]} for k, r in failures],
    }
    (RESULTS / "summary.json").write_text(json.dumps(summary, indent=1, ensure_ascii=False), encoding="utf-8")
    if excluded:
        print(f"{excluded} saved runs left out: their question was not finished by every method "
              f"(conditions need {MIN_QUESTIONS}+ complete questions).")
    print(f"{len(runs)} runs evaluated. Wrote tables.md, summary.json, quality_vs_cost.png, failure_cases.md in {RESULTS}")
    return summary


if __name__ == "__main__":
    main()
