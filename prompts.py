"""All prompt templates. The grader prompt (P0, P1, P2) is the ONLY variable of the study;
the passage format, rewrite prompt and generation prompt are shared by every method."""
import json
import re

ROUTES = ("accept", "rewrite", "fallback")


def format_passages(passages):
    return "\n\n".join(f'[{i}] {p["title"]}: {p["text"]}' for i, p in enumerate(passages, 1))


# ---------- Grader prompts (the experimental variable) ----------

GRADER = {
    # P0 - Basic: a bare relevance question mapped onto the three routes.
    "P0": """Question: {question}

Passages:
{passages}

Are these passages relevant to the question? Reply with one word: ACCEPT (relevant), REWRITE (partly relevant) or FALLBACK (not relevant).""",

    # P1 - Rubric: explicit criteria for relevance, coverage and sufficiency, plus a decision rule.
    "P1": """You are grading whether retrieved passages are good enough to answer a question. The question may need facts from more than one passage.

Question: {question}

Passages:
{passages}

Judge the passages on three criteria:
1. Relevance: the passages are about the entities the question asks about.
2. Coverage: every fact needed for the answer is present, including any bridge entity that links two passages.
3. Sufficiency: a careful reader could state the exact answer from these passages alone, without outside knowledge.

Decision rule:
- ACCEPT if all three criteria are met.
- REWRITE if the passages are relevant but a needed fact is missing, so a better search query might find it.
- FALLBACK if the passages are not about the question's entities, so this collection is unlikely to help.

Write one short line per criterion (met or not met, with the reason). Then end with a final line in exactly this format:
ROUTE: ACCEPT or ROUTE: REWRITE or ROUTE: FALLBACK""",

    # P2 - Structured: the same criteria, forced into a fixed JSON object with an evidence snippet.
    "P2": """You are grading whether retrieved passages are good enough to answer a question. The question may need facts from more than one passage.

Question: {question}

Passages:
{passages}

Return only a JSON object, with no other text, with exactly these keys:
{{
  "relevance": "high" | "partial" | "none",
  "evidence": "shortest quote from the passages that gives the answer, or an empty string",
  "sufficiency": "sufficient" | "insufficient",
  "route": "accept" | "rewrite" | "fallback"
}}

Rules:
- "accept" only if sufficiency is "sufficient" and evidence is not empty.
- "rewrite" if sufficiency is "insufficient" but relevance is "high" or "partial", so a better search query might find the missing fact.
- "fallback" if relevance is "none".""",
}


def parse_grade(method, text):
    """Return the route ('accept' | 'rewrite' | 'fallback') or None when the output breaks the prompt's format."""
    if method == "P0":
        found = set(re.findall(r"\b(accept|rewrite|fallback)\b", text.lower()))
        return found.pop() if len(found) == 1 else None
    if method == "P1":
        m = re.findall(r"^\s*ROUTE:\s*(ACCEPT|REWRITE|FALLBACK)\s*$", text, re.I | re.M)
        return m[-1].lower() if m else None
    if method == "P2":
        body = re.sub(r"^```(?:json)?\s*|\s*```$", "", text.strip())  # tolerate a markdown fence, nothing else
        try:
            obj = json.loads(body)
        except json.JSONDecodeError:
            return None
        keys = {"relevance", "evidence", "sufficiency", "route"}
        if not isinstance(obj, dict) or not keys <= obj.keys() or obj["route"] not in ROUTES:
            return None
        return obj["route"]
    raise ValueError(method)


# ---------- Shared prompts (identical for every method) ----------

REWRITE = """The search below did not find enough evidence to answer the question. Write one better search query for a Wikipedia paragraph search: keep the key entities and add the missing bridge entity or likely synonyms if you can infer them. Reply with the query only.

Question: {question}
Titles already retrieved: {titles}"""

GENERATE = """Answer the question using only the passages below. Reply with the shortest possible answer: a name, date, number, short phrase, or yes / no. Do not explain. If the passages do not contain the answer, reply exactly: unknown

Passages:
{passages}

Question: {question}"""
