"""Download HotpotQA (distractor dev set), sample the study questions, and build both FAISS indexes.

Outputs in data/:
  questions.json        the N sampled questions with answers and gold passage titles
  local_passages.json   local corpus: every paragraph (gold + distractors) of the sampled questions
  web_passages.json     simulated web: the local corpus plus paragraphs of N_WEB_NOISE other questions
  local.faiss, web.faiss
"""
import json
import random
import urllib.request

import faiss
import pyarrow.parquet as pq

from config import DATA, HOTPOT_URL, N_QUESTIONS, N_WEB_NOISE, SEED
from pipeline import embed


def passages_of(item):
    ctx = item["context"]
    return [{"title": t, "text": "".join(sents).strip()} for t, sents in zip(ctx["title"], ctx["sentences"])]


def dedupe(passages):
    seen = {}
    for p in passages:
        seen.setdefault(p["title"], p)
    return list(seen.values())


def build_index(passages, name):
    vecs = embed([f'{p["title"]}. {p["text"]}' for p in passages])
    index = faiss.IndexFlatIP(vecs.shape[1])  # exact inner product on normalized vectors = cosine
    index.add(vecs)
    faiss.write_index(index, str(DATA / f"{name}.faiss"))
    (DATA / f"{name}_passages.json").write_text(json.dumps(passages, ensure_ascii=False), encoding="utf-8")
    print(f"{name}: {len(passages)} passages indexed")


def main():
    DATA.mkdir(exist_ok=True)
    raw = DATA / "hotpot_dev_distractor.parquet"
    if not raw.exists():
        print(f"Downloading HotpotQA dev (distractor), ~27 MB from {HOTPOT_URL}")
        urllib.request.urlretrieve(HOTPOT_URL, raw)
    items = pq.read_table(raw).to_pylist()

    rng = random.Random(SEED)
    picked = rng.sample(items, N_QUESTIONS + N_WEB_NOISE)
    study, noise = picked[:N_QUESTIONS], picked[N_QUESTIONS:]

    questions = []
    for it in study:
        gold = sorted(set(it["supporting_facts"]["title"]))
        assert set(gold) <= set(it["context"]["title"]), it["id"]
        questions.append({"id": it["id"], "question": it["question"], "answer": it["answer"],
                          "type": it["type"], "level": it["level"], "gold_titles": gold})
    (DATA / "questions.json").write_text(json.dumps(questions, indent=1, ensure_ascii=False), encoding="utf-8")
    print(f"questions: {len(questions)} sampled with seed {SEED}")

    local = dedupe(p for it in study for p in passages_of(it))
    web = dedupe(local + [p for it in noise for p in passages_of(it)])
    build_index(local, "local")
    build_index(web, "web")


if __name__ == "__main__":
    main()
