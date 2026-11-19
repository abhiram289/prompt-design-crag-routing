"""Retrieval, LLM calls, the corrective routing pipeline (B0, P0, P1, P2) and the answer metrics."""
import functools
import json
import os
import re
import string
import threading
import time
import urllib.error
import urllib.request
from collections import Counter

from config import (CONDITIONS, DATA, EMBED_MODEL, GEMINI_URL, KEY_FILE, LLM_MODEL, MAX_TOKENS, METHODS, MOCK,
                    REQUESTS_PER_MINUTE, TEMPERATURE, TOP_K)
from prompts import GENERATE, GRADER, REWRITE, format_passages, parse_grade

_lock = threading.Lock()
_embedder = None
_pace_lock = threading.Lock()
_next_slot = 0.0


# ---------- Retrieval ----------

def embed(texts):
    global _embedder
    with _lock:  # one shared model; serialize encode calls from server threads
        if _embedder is None:
            from sentence_transformers import SentenceTransformer
            _embedder = SentenceTransformer(EMBED_MODEL)
        return _embedder.encode(texts, normalize_embeddings=True, convert_to_numpy=True).astype("float32")


class Index:
    def __init__(self, name):
        import faiss
        self.passages = json.loads((DATA / f"{name}_passages.json").read_text(encoding="utf-8"))
        self.index = faiss.read_index(str(DATA / f"{name}.faiss"))

    def search(self, query, k, exclude=()):
        # Titles are unique, so k + len(exclude) hits always leave k after dropping the excluded ones.
        _, ids = self.index.search(embed([query]), k + len(exclude))
        return [self.passages[i] for i in ids[0] if i >= 0 and self.passages[i]["title"] not in exclude][:k]


@functools.cache
def index(name):
    return Index(name)


@functools.cache
def load_questions():
    return json.loads((DATA / "questions.json").read_text(encoding="utf-8"))


# ---------- LLM ----------

class LLMError(Exception):
    def __init__(self, status, message, transient=None):
        super().__init__(f"Gemini API error {status}: {message}")
        self.status = status
        # rate limit, server error, or no connection (599)
        self.transient = status == 429 or status >= 500 if transient is None else transient


def api_key():
    key = os.getenv("GEMINI_API_KEY") or (KEY_FILE.read_text().strip() if KEY_FILE.exists() else "")
    if not key:
        raise LLMError(401, f"no API key: put it in {KEY_FILE.name} or set GEMINI_API_KEY")
    return key


def _pace():
    """Space requests across all threads so the per-minute quota is never exceeded."""
    global _next_slot
    with _pace_lock:
        now = time.monotonic()
        slot = max(now, _next_slot)
        _next_slot = slot + 60 / REQUESTS_PER_MINUTE
    time.sleep(slot - now)


def llm(prompt, waits=(5, 10, 20, 40, 60)):
    if MOCK:
        return _mock_llm(prompt)
    body = {"contents": [{"role": "user", "parts": [{"text": prompt}]}],
            "generationConfig": {"temperature": TEMPERATURE, "maxOutputTokens": MAX_TOKENS}}
    req = urllib.request.Request(f"{GEMINI_URL}/{LLM_MODEL}:generateContent", data=json.dumps(body).encode(),
                                 headers={"x-goog-api-key": api_key(), "Content-Type": "application/json"})
    t0 = time.perf_counter()
    for wait in (*waits, None):
        _pace()
        start = time.perf_counter()
        try:
            with urllib.request.urlopen(req, timeout=120) as r:
                d = json.load(r)
            break
        except urllib.error.HTTPError as e:
            text = e.read().decode(errors="replace")
            if "PerDay" in text:  # daily quota: retrying cannot help until it resets
                raise LLMError(e.code, "the daily request quota for this API key's project is used up; "
                                       "it resets at midnight Pacific time (about 1:30 pm IST)", transient=False)
            err = LLMError(e.code, text[:500])
        except OSError as e:  # no connection, timeout, connection reset
            err = LLMError(599, f"cannot reach the API ({e})")
        if not err.transient or wait is None:
            raise err
        time.sleep(wait)
    c = (d.get("candidates") or [{}])[0]
    u = d.get("usageMetadata", {})
    return {"output": "".join(p.get("text", "") for p in c.get("content", {}).get("parts", [])).strip(),
            "in_tokens": u.get("promptTokenCount", 0),
            "out_tokens": u.get("candidatesTokenCount", 0) + u.get("thoughtsTokenCount", 0),
            "stop_reason": c.get("finishReason") or d.get("promptFeedback", {}).get("blockReason"),
            "retry_s": round(start - t0, 3)}  # time lost to pacing and retries, excluded from latency


def _words(s):
    return set(re.findall(r"[a-z0-9]{4,}", s.lower()))


def _mock_llm(prompt):
    """Deterministic stand-in for offline demos and tests. Its answers are NOT meaningful results."""
    question = re.search(r"Question: (.*)", prompt).group(1)
    titles = re.findall(r"^\[\d+\] ([^:\n]+):", prompt, re.M)
    if "Titles already retrieved" in prompt:
        out = question.rstrip("?") + " Wikipedia"
    elif prompt.startswith("Answer the question"):
        out = titles[0] if titles else "unknown"
    else:
        q = _words(question)
        overlap = len(q & _words(prompt.split("Passages:")[1])) / max(len(q), 1)
        route = "accept" if overlap >= 0.9 else "rewrite" if overlap >= 0.7 else "fallback"
        if '"route"' in prompt:
            out = json.dumps({"relevance": "high", "evidence": "", "sufficiency": "insufficient", "route": route})
        elif "ROUTE: ACCEPT or" in prompt:
            out = f"1. Relevance: met\n2. Coverage: overlap {overlap:.2f}\n3. Sufficiency: see route\nROUTE: {route.upper()}"
        else:
            out = route.upper()
    return {"output": out, "in_tokens": len(prompt) // 4, "out_tokens": max(1, len(out) // 4), "stop_reason": "mock"}


# ---------- Metrics (official HotpotQA / SQuAD normalization) ----------

def normalize(s):
    s = "".join(ch for ch in s.lower() if ch not in set(string.punctuation))
    s = re.sub(r"\b(a|an|the)\b", " ", s)
    return " ".join(s.split())


def exact_match(pred, gold):
    return float(normalize(pred) == normalize(gold))


def f1_score(pred, gold):
    p, g = normalize(pred), normalize(gold)
    special = ("yes", "no", "noanswer")
    if (p in special or g in special) and p != g:
        return 0.0
    common = Counter(p.split()) & Counter(g.split())
    same = sum(common.values())
    if same == 0:
        return 0.0
    precision, recall = same / len(p.split()), same / len(g.split())
    return 2 * precision * recall / (precision + recall)


# ---------- Pipeline ----------

def run_one(q, method, condition):
    """Answer one question with one method under one condition and return the full trace.

    q: {"id", "question", "answer", "gold_titles"}; answer "" means an unscored custom question.
    """
    if method not in METHODS or condition not in CONDITIONS:
        raise ValueError(f"unknown method/condition: {method}/{condition}")
    t0 = time.perf_counter()
    exclude = set(q["gold_titles"]) if condition == "degraded" else set()
    calls, path = [], []

    def call(step, prompt):
        c = {"step": step, "prompt": prompt, **llm(prompt)}
        calls.append(c)
        return c["output"]

    def grade(passages):
        out = call("grade", GRADER[method].format(question=q["question"], passages=format_passages(passages)))
        route = parse_grade(method, out)
        path.append(route or "invalid")
        return route or "accept"  # invalid output = no correction, i.e. behave like standard RAG

    passages = index("local").search(q["question"], TOP_K, exclude)
    first = [p["title"] for p in passages]
    source, query = "local", None
    if method != "B0":
        route = grade(passages)
        if route == "rewrite":
            query = call("rewrite", REWRITE.format(question=q["question"], titles="; ".join(first)))
            passages = index("local").search(query, TOP_K, exclude)
            route = "accept" if grade(passages) == "accept" else "fallback"  # one retry only
        if route == "fallback":
            passages = index("web").search(q["question"], TOP_K)
            source = "web"
    answer = call("generate", GENERATE.format(question=q["question"], passages=format_passages(passages)))
    latency = time.perf_counter() - t0 - sum(c.get("retry_s", 0) for c in calls)

    final = [p["title"] for p in passages]
    gold, scored = q["gold_titles"], bool(q["answer"])
    graded = method != "B0" and scored
    return {
        "qid": q["id"], "method": method, "condition": condition, "model": LLM_MODEL, "mock": MOCK,
        "question": q["question"], "gold_answer": q["answer"], "answer": answer,
        "em": exact_match(answer, q["answer"]) if scored else None,
        "f1": f1_score(answer, q["answer"]) if scored else None,
        "route_path": path, "final_source": source, "rewrite_query": query,
        "grader_valid": "invalid" not in path if method != "B0" else None,
        # Clean evidence should be accepted; degraded evidence should end in fallback.
        "routing_correct": ("invalid" not in path and source == ("local" if condition == "clean" else "web"))
        if graded else None,
        "first_retrieval": first, "final_passages": final, "gold_titles": gold,
        "gold_recall": len(set(gold) & set(final)) / len(gold) if gold else None,
        "n_calls": len(calls),
        "in_tokens": sum(c["in_tokens"] for c in calls),
        "out_tokens": sum(c["out_tokens"] for c in calls),
        "latency_s": round(latency, 3),
        "calls": calls,
    }
