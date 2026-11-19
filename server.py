"""FastAPI backend: live pipeline runs, the experiment job, and results for the web frontend.

Start:  python server.py   then open http://127.0.0.1:8000   (API docs at /docs)
"""
import os
import threading
import time

import uvicorn
from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

import evaluate
from config import CONDITIONS, DATA, LLM_MODEL, METHODS, MOCK, N_QUESTIONS, RESULTS, ROOT, TEMPERATURE, TOP_K
from experiment import load_runs, run_grid
from pipeline import LLMError, index, load_questions, run_one
from prompts import GENERATE, GRADER, REWRITE

app = FastAPI(title="CRAG grader-prompt study")
RESULTS.mkdir(exist_ok=True)


class RunRequest(BaseModel):
    method: str
    condition: str = "clean"
    qid: str | None = None
    question: str | None = Field(None, max_length=500)


class ExperimentRequest(BaseModel):
    n: int = Field(N_QUESTIONS, ge=1, le=N_QUESTIONS)
    methods: list[str] = METHODS
    conditions: list[str] = CONDITIONS


def need_data():
    if not (DATA / "web.faiss").exists():
        raise HTTPException(503, "Data is not prepared yet. Run: python prepare_data.py")


def check(methods, conditions):
    if not methods or not conditions or set(methods) - set(METHODS) or set(conditions) - set(CONDITIONS):
        raise HTTPException(422, f"methods must be from {METHODS}, conditions from {CONDITIONS}")


@app.exception_handler(LLMError)
def llm_error(_, e: LLMError):
    hint = " Check gemini_api_key.txt, or start with CRAG_MOCK=1 for offline mode." if e.status in (400, 401, 403) else ""
    return JSONResponse({"detail": f"{e}{hint}"}, status_code=502)


@app.get("/api/info")
def info():
    return {"model": LLM_MODEL, "temperature": TEMPERATURE, "mock": MOCK, "top_k": TOP_K, "n_questions": N_QUESTIONS,
            "methods": METHODS, "conditions": CONDITIONS, "data_ready": (DATA / "web.faiss").exists(),
            "prompts": {**GRADER, "REWRITE": REWRITE, "GENERATE": GENERATE}}


@app.get("/api/questions")
def questions():
    need_data()
    return load_questions()


@app.post("/api/run")
def run(req: RunRequest):
    need_data()
    check([req.method], [req.condition])
    if req.qid:
        q = next((q for q in load_questions() if q["id"] == req.qid), None)
        if q is None:
            raise HTTPException(404, "Unknown question id")
    elif req.question and req.question.strip():
        q = {"id": "custom", "question": req.question.strip(), "answer": "", "gold_titles": []}
    else:
        raise HTTPException(422, "Give a qid or a question")
    return run_one(q, req.method, req.condition)


# ---------- Experiment job (one at a time, in a background thread) ----------

job = {"running": False, "done": 0, "total": 0, "errors": 0, "current": "", "message": "Idle", "finished_at": None}
job_lock = threading.Lock()
stop_flag = threading.Event()


def _work(req: ExperimentRequest):
    def progress(done, total, errors, current):
        job.update(done=done, total=total, errors=errors, current=current)
    try:
        saved, errors = run_grid(req.n, req.methods, req.conditions, progress, stop_flag.is_set)
        job["message"] = "Evaluating…"
        evaluate.main()
        if stop_flag.is_set():
            job["message"] = "Stopped. Finished runs are saved; start again to resume."
        else:
            job["message"] = f"Finished: {saved} new runs, {errors} transient errors (start again to retry them)."
    except Exception as e:  # surfaced in the UI; finished runs are already on disk
        job["message"] = f"Failed: {e}"
    finally:
        job.update(running=False, current="", finished_at=time.time())


@app.post("/api/experiment")
def start_experiment(req: ExperimentRequest):
    need_data()
    check(req.methods, req.conditions)
    with job_lock:
        if job["running"]:
            raise HTTPException(409, "An experiment is already running")
        job.update(running=True, done=0, total=0, errors=0, current="", message="Running…", finished_at=None)
    stop_flag.clear()
    threading.Thread(target=_work, args=(req,), daemon=True).start()
    return job


@app.post("/api/experiment/stop")
def stop_experiment():
    stop_flag.set()
    return job


@app.get("/api/experiment")
def experiment_status():
    return job


@app.post("/api/evaluate")
def run_evaluate():
    summary = evaluate.main()
    if summary is None:
        raise HTTPException(404, "No runs yet")
    return summary


@app.get("/api/results")
def results():
    path = RESULTS / "summary.json"
    if not path.exists():
        raise HTTPException(404, "No results yet")
    return FileResponse(path, media_type="application/json", headers={"Cache-Control": "no-store"})


@app.get("/api/runs")
def runs():
    return [{k: v for k, v in r.items() if k != "calls"} for r in load_runs()]


@app.get("/api/runs/{condition}/{method}/{qid}")
def run_detail(condition: str, method: str, qid: str):
    r = next((r for r in load_runs() if (r["condition"], r["method"], r["qid"]) == (condition, method, qid)), None)
    if r is None:
        raise HTTPException(404, "Run not found")
    return r


app.mount("/results", StaticFiles(directory=RESULTS), name="results")
app.mount("/", StaticFiles(directory=ROOT / "static", html=True), name="static")

if __name__ == "__main__":
    port = int(os.getenv("PORT", "8000"))
    print(f"CRAG app on http://127.0.0.1:{port}  (model {LLM_MODEL}{', MOCK MODE' if MOCK else ''})")
    if (DATA / "web.faiss").exists():  # load the embedder now so the first click is not a ~20 s wait
        threading.Thread(target=lambda: index("local").search("warm-up", 1), daemon=True).start()
    uvicorn.run(app, host="127.0.0.1", port=port)
