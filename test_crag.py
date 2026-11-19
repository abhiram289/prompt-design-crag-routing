"""Offline self-checks (no API key, no cost). Run:  python test_crag.py   (or pytest test_crag.py)"""
import os

os.environ["CRAG_MOCK"] = "1"  # must be set before config is imported

from config import DATA  # noqa: E402
from pipeline import exact_match, f1_score, load_questions, run_one  # noqa: E402
from prompts import parse_grade  # noqa: E402


def test_metrics():
    assert exact_match("The Eiffel Tower!", "eiffel tower") == 1.0
    assert f1_score("yes", "no") == 0.0
    assert f1_score("no", "no") == 1.0
    assert abs(f1_score("Barack Obama", "Obama") - 2 / 3) < 1e-9
    assert f1_score("unknown", "1755") == 0.0


def test_grader_parsing():
    assert parse_grade("P0", "ACCEPT") == "accept"
    assert parse_grade("P0", "Fallback.") == "fallback"
    assert parse_grade("P0", "ACCEPT or REWRITE") is None  # ambiguous
    assert parse_grade("P0", "Relevant") is None
    assert parse_grade("P1", "1. Relevance: met\n2. ...\nROUTE: REWRITE") == "rewrite"
    assert parse_grade("P1", "I would accept these passages.") is None
    good = '{"relevance": "high", "evidence": "x", "sufficiency": "sufficient", "route": "accept"}'
    assert parse_grade("P2", good) == "accept"
    assert parse_grade("P2", f"```json\n{good}\n```") == "accept"
    assert parse_grade("P2", "Here it is: " + good) is None  # extra text breaks the format
    assert parse_grade("P2", '{"route": "accept"}') is None  # missing keys
    assert parse_grade("P2", good.replace('"accept"', '"maybe"')) is None


def test_llm_retries_rate_limit_only():
    import io
    import json
    import urllib.error
    import urllib.request

    import pipeline

    calls = []

    def fake_urlopen(req, timeout):
        calls.append(req)
        if status:
            raise urllib.error.HTTPError(req.full_url, status.pop(0), "err", {}, io.BytesIO(body))
        return io.BytesIO(json.dumps({"candidates": [{"content": {"parts": [{"text": " ACCEPT "}]}, "finishReason": "STOP"}],
                                      "usageMetadata": {"promptTokenCount": 7, "candidatesTokenCount": 1}}).encode())

    saved = pipeline.MOCK, urllib.request.urlopen, os.environ.get("GEMINI_API_KEY")
    pipeline.MOCK, urllib.request.urlopen, os.environ["GEMINI_API_KEY"] = False, fake_urlopen, "test-key"
    try:
        status, body = [429], b"details"
        r = pipeline.llm("hi", waits=(0,))
        assert len(calls) == 2 and r["output"] == "ACCEPT" and (r["in_tokens"], r["out_tokens"]) == (7, 1)
        assert calls[0].get_header("X-goog-api-key") == "test-key"
        calls.clear()
        status = [400]
        try:
            pipeline.llm("hi", waits=(0,))
            raise AssertionError("400 must raise")
        except pipeline.LLMError as e:
            assert e.status == 400 and not e.transient and len(calls) == 1  # no retry on a bad request
        calls.clear()
        status, body = [429], b'{"quotaId": "GenerateRequestsPerDayPerProjectPerModel-FreeTier"}'
        try:
            pipeline.llm("hi", waits=(0,))
            raise AssertionError("daily quota must raise")
        except pipeline.LLMError as e:
            assert e.status == 429 and not e.transient and len(calls) == 1  # no retry on the daily quota
    finally:
        pipeline.MOCK, urllib.request.urlopen = saved[:2]
        if saved[2] is None:
            os.environ.pop("GEMINI_API_KEY")
        else:
            os.environ["GEMINI_API_KEY"] = saved[2]


def test_pipeline_end_to_end():
    if not (DATA / "web.faiss").exists():
        print("  skipped: run python prepare_data.py first")
        return
    q = load_questions()[0]
    for method in ["B0", "P0", "P1", "P2"]:
        for cond in ["clean", "degraded"]:
            r = run_one(q, method, cond)
            assert r["n_calls"] >= 1 and r["calls"][-1]["step"] == "generate"
            assert 0 <= r["f1"] <= 1 and r["final_source"] in ("local", "web")
            if cond == "degraded":
                assert not set(q["gold_titles"]) & set(r["first_retrieval"])  # gold really removed
            if method == "B0":
                assert r["route_path"] == [] and r["routing_correct"] is None and r["final_source"] == "local"
            else:
                assert r["route_path"] and isinstance(r["routing_correct"], bool)
                assert r["n_calls"] <= 4  # grade, rewrite, re-grade, generate at most


if __name__ == "__main__":
    for name, fn in list(globals().items()):
        if name.startswith("test_"):
            fn()
            print(f"ok  {name}")
