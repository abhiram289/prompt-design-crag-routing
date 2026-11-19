# Prompt Design for Corrective RAG Routing: A Controlled Comparison

M Naga Sai Abhiram (PES1UG24AM151) · Mohammed Sinan M T (PES1UG24AM165) · M Rishyendra (PES1UG24AM154)

**RQ.** Does grader-prompt design (basic, rubric, structured) change routing accuracy and answer quality when
retrieval is clean versus degraded, and at what token and latency cost?

Everything except the grader prompt is held fixed: same 80 HotpotQA questions (seed 42), same retriever and
top-k, same LLM, same rewrite and generation prompts, same simulated web pool.

| Method | Grader |
|---|---|
| B0 | none (standard RAG: retrieve → generate) |
| P0 | Basic: one-word ACCEPT / REWRITE / FALLBACK |
| P1 | Rubric: relevance, coverage, sufficiency + decision rule, ends with `ROUTE: …` |
| P2 | Structured: JSON with relevance, evidence, sufficiency, route |

Pipeline for P0–P2: retrieve top-5 from the local corpus → grade →
**accept** (answer from local) / **rewrite** (rewrite the query once, retrieve again, grade again; anything but accept
then falls back) / **fallback** (search the simulated web pool) → generate. An unparsable grader output is logged as
`invalid`, treated as accept, and counted as a routing failure.

Conditions: **clean** (gold passages are in the local corpus; correct route = answer from local) and **degraded**
(gold passages removed from local retrieval; correct route = fallback to the web pool, which contains them).

80 questions × 4 methods × 2 conditions = **640 paired runs**.

## Files

| File | What it does |
|---|---|
| `config.py` | Every fixed setting (seed, n, top-k, model, embedder) |
| `prepare_data.py` | Downloads HotpotQA dev, samples questions, builds the local and web FAISS indexes into `data/` |
| `prompts.py` | The grader prompts P0/P1/P2, their parsers, and the shared rewrite and generation prompts |
| `pipeline.py` | Retrieval, LLM calls, the CRAG routing logic, EM/F1 |
| `experiment.py` | Runs the 640-run grid, appends every run to `results/runs.jsonl` (resumable) |
| `evaluate.py` | Tables, paired bootstrap tests, quality-vs-cost chart, five failure cases |
| `server.py` + `static/` | Web app (FastAPI backend + HTML/JS frontend) |
| `test_crag.py` | Offline self-checks (no API key, no cost) |
| `gemini_api_key.txt` | Your Gemini API key (private: never share or submit it) |

## 1. Install (once)

Needs Python 3.10+. From this folder (`python -m pip` installs into the same Python that will run the app):

```bash
python -m pip install -r requirements.txt
```

## 2. Prepare the data (once)

Downloads HotpotQA dev (~27 MB) and the MiniLM embedder (~90 MB), then builds the indexes. Takes a few minutes.
`data/` is already built in this folder, so you can skip this unless you delete it.

```bash
python prepare_data.py
```

## 3. Check everything works offline

```bash
python test_crag.py
```

All three lines should print `ok`.

## 4. Try the app with no API key (mock mode)

Mock mode swaps the LLM for a deterministic stand-in, so you can click through the whole interface for free.
Mock results go to `results_mock/` and must never be reported.

PowerShell:

```powershell
$env:CRAG_MOCK="1"; python server.py
```

bash / Git Bash:

```bash
CRAG_MOCK=1 python server.py
```

Open http://127.0.0.1:8000. Close the terminal (or Ctrl+C) to stop. In PowerShell, run
`Remove-Item Env:CRAG_MOCK` before step 5, or open a new terminal.

## 5. Real runs (Gemini)

The LLM is Google's `gemini-3.5-flash-lite` at temperature 0. The API key is read from `gemini_api_key.txt` in this
folder (or the `GEMINI_API_KEY` environment variable), so it is not inside the code. **Do not share or submit
`gemini_api_key.txt`.** To use another model, set `CRAG_MODEL` before starting (e.g. `$env:CRAG_MODEL="gemini-3.5-flash"`);
the model name is saved with every run. Get a key at https://aistudio.google.com/apikey.

The results in `results/` are real Gemini runs for the **clean condition: 77 questions × 4 methods = 308 runs**. The
free tier's daily quota ran out before the degraded condition; the 14 runs of unfinished questions (7 of them
degraded) stay in `runs.jsonl` but are left out of the analysis. Run the steps below to extend it (finished runs are
skipped), or delete `results/runs.jsonl` to start from zero.

### Option A: from the web app

```bash
python server.py
```

Open http://127.0.0.1:8000:

1. **Playground**: pick a question, a condition and a method, press **Run** (or **Compare all 4 methods**). You see
   every step: what was retrieved (gold passages marked ★), the grader's decision, the rewrite, the fallback, the
   final answer, tokens and latency, and every raw prompt and LLM output.
2. **Experiment**: set questions to **10** and press **Start experiment** (pilot, 80 runs). Check the Results tab,
   then set questions to **80** and start again; the 80 pilot runs are reused, only the rest are new.
   You can press **Stop** at any time and start again later; finished runs are never repeated.
3. **Results**: per-condition tables, the chart, paired significance tests, five failure cases, and a browser of
   every run (click a row to see its full trace).
4. **Prompts**: the exact prompt text used by each method.

### Option B: from the command line

```bash
python experiment.py --n 10
```

```bash
python experiment.py
```

```bash
python evaluate.py
```

`--n 10` is the pilot. The second command runs all 80 questions (skipping finished runs), the third writes the
results. You can also limit `--methods P1 P2` or `--conditions degraded`.

**Time.** Each run makes 1–4 LLM calls, so the full grid is roughly 1,600 calls. The free tier allows 15 requests
per minute (calls are spaced 4 s apart, `REQUESTS_PER_MINUTE` in `config.py`) and only 500 per day, so on the free
tier the study takes about 3 days of resuming. With billing enabled on the Google project, raise
`REQUESTS_PER_MINUTE` and it finishes in well under an hour.

**Errors.** Rate limits and server errors are retried with backoff (5–60 s). Waiting time is not counted as latency.
If 3 runs in a row still fail (usually the free daily quota), the experiment stops; start it again later and it
resumes. A 400/403 error means the key in `gemini_api_key.txt` is wrong. The "unauthenticated requests to the HF Hub"
warning is harmless.

## 6. What goes in the report

All files are in `results/`:

| File | Use |
|---|---|
| `tables.md` | Per-condition table (EM, F1, routing accuracy, invalid-output rate, gold recall, latency median and IQR, tokens, LLM calls) and the paired-difference table. Paste into the paper. |
| `quality_vs_cost.png` | The quality-vs-cost chart |
| `failure_cases.md` | Five failure cases (routing errors, invalid grader outputs, wrong answers despite gold evidence) with the grader's raw output |
| `runs.jsonl` | Every run with every prompt and output (raw data, for the appendix) |
| `summary.json` | All numbers in one file (read by the web app) |

How each hypothesis is tested (paired bootstrap over the same questions, 10,000 resamples, 95% CI):

- **H1** (rubric and structured route more accurately than basic): routing accuracy P1 − P0 and P2 − P0.
- **H2** (corrective routing beats standard RAG when gold is missing): degraded-condition F1 of P0/P1/P2 − B0.
- **H3** (richer prompts cost more, gain may not justify it when retrieval is clean): token difference P1/P2 − P0
  and clean-condition F1 P1/P2 − P0, read together with the latency medians in the tables.

A difference is significant when its 95% CI excludes 0 (shown in bold in the app). Report negative results as they are.

## Limitations to state in the paper

- One model, 77 questions, one seed: confidence intervals are wide.
- Only the clean condition was run (free-tier daily quota), so H2 (the degraded condition) is not tested, and H1
  routing accuracy is measured on clean questions only (correct = answer from local).
- The web pool is simulated (a fixed passage set that contains the gold passages plus distractors), not live search.
- "Clean" means the gold passages are in the local corpus, not that both are in the top 5: HotpotQA is multi-hop,
  and the top-5 local retrieval contains all gold passages for about 79% of clean questions (`gold recall` column).
  Routing labels still follow the condition, as the proposal defines.
- The model may answer from its own memory even when retrieval fails; the generation prompt asks it to reply
  `unknown` instead, but this cannot be fully prevented.
- Latency was measured on the free Gemini tier, where response times vary a lot from call to call; compare medians
  and IQRs, not single runs.
- An invalid grader output is treated as accept (answer from local), so invalid outputs also lower F1 in the
  degraded condition.
