"""Run every method x condition x question and append each trace to results/runs.jsonl.

Resumable: runs already in the file are skipped, so an interrupted run continues where it stopped.
Usage:  python experiment.py            (full study: 4 methods x 2 conditions x 80 questions)
        python experiment.py --n 10     (pilot on the first 10 questions)
"""
import argparse
import json
import threading
from concurrent.futures import ThreadPoolExecutor, as_completed

from config import CONDITIONS, METHODS, N_QUESTIONS, RESULTS
from pipeline import LLMError, load_questions, run_one

RUNS = RESULTS / "runs.jsonl"
MAX_FAILS_IN_A_ROW = 3  # after this, the quota is probably used up for now: stop instead of failing every run
WORKERS = 8  # runs in parallel; rate limits are absorbed by llm()'s backoff


def load_runs():
    latest = {}
    if RUNS.exists():
        for line in RUNS.read_text(encoding="utf-8").splitlines():
            try:
                r = json.loads(line)
            except json.JSONDecodeError:
                continue  # a line cut off by a crash; that run is simply redone
            latest[(r["qid"], r["method"], r["condition"])] = r
    return list(latest.values())


def run_grid(n=N_QUESTIONS, methods=METHODS, conditions=CONDITIONS, on_progress=None, should_stop=lambda: False):
    """Returns (new runs saved, transient errors)."""
    questions = load_questions()[:n]
    done = {(r["qid"], r["method"], r["condition"]) for r in load_runs()}
    # Methods interleave per question, so even a partial run gives paired comparisons.
    todo = [(q, m, c) for c in conditions for q in questions for m in methods if (q["id"], m, c) not in done]
    RESULTS.mkdir(exist_ok=True)
    saved = errors = in_a_row = 0
    halt = threading.Event()

    def work(item):
        if halt.is_set() or should_stop():
            return None  # skipped; picked up next time
        try:
            return run_one(*item)
        except LLMError as e:
            return e
        except Exception:
            halt.set()  # a bug: let the queued runs skip instead of spending quota
            raise

    # Workers only call the API; this thread alone writes the file, so lines never interleave.
    with RUNS.open("a", encoding="utf-8") as f, ThreadPoolExecutor(WORKERS) as pool:
        futures = {pool.submit(work, item): item for item in todo}
        for i, fut in enumerate(as_completed(futures), 1):
            q, m, c = futures[fut]
            rec = fut.result()
            if isinstance(rec, LLMError):
                if not rec.transient:
                    halt.set()
                    raise rec  # bad key, bad model name, bad request: stop instead of failing 640 times
                errors += 1
                in_a_row += 1
                print(f"  ! {c}/{m}/{q['id']}: {rec} (will retry on next run)")
                if in_a_row == MAX_FAILS_IN_A_ROW:
                    halt.set()
                    print("  ! API keeps failing (rate limit or daily quota?). Stopped; start again later to resume.")
            elif rec is not None:
                f.write(json.dumps(rec, ensure_ascii=False) + "\n")
                f.flush()
                saved += 1
                in_a_row = 0
            if on_progress:
                on_progress(i, len(todo), errors, f"{c} / {m} / {q['question'][:60]}")
    return saved, errors


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--n", type=int, default=N_QUESTIONS, help="number of questions (default: all)")
    ap.add_argument("--methods", nargs="+", default=METHODS, choices=METHODS)
    ap.add_argument("--conditions", nargs="+", default=CONDITIONS, choices=CONDITIONS)
    a = ap.parse_args()

    def show(i, total, errors, current):
        print(f"[{i}/{total}] errors={errors}  {current}", flush=True)

    saved, errors = run_grid(a.n, a.methods, a.conditions, show)
    print(f"Done: {saved} new runs, {errors} transient errors. Results in {RUNS}")
    print("Next: python evaluate.py")
