# Prompt Design for Corrective RAG Routing: A Controlled Empirical Comparison

[![Paper](https://img.shields.io/badge/Paper-IEEE_Format-blue.svg)](Prompt_Design_CRAG_Routing_IEEE_Paper.docx)
[![Python](https://img.shields.io/badge/Python-3.10%2B-brightgreen.svg)](requirements.txt)
[![Benchmark](https://img.shields.io/badge/Benchmark-HotpotQA-orange.svg)](https://hotpotqa.github.io/)
[![Model](https://img.shields.io/badge/LLM-Gemini_Flash--Lite-purple.svg)](https://ai.google.dev/)

> **Research Question:** Does grader-prompt design (basic, rubric, structured JSON) change routing accuracy and answer quality in Corrective RAG when retrieval is clean versus degraded, and at what token and latency cost?

---

## Overview

In Retrieval-Augmented Generation (RAG), retrieval errors lead directly to model hallucinations. **Corrective RAG (CRAG)** interposes an LLM "grader" between retrieval and generation to dynamically route queries:
* **`ACCEPT`**: Context is sufficient $\rightarrow$ generate directly from local documents.
* **`REWRITE`**: Context is relevant but incomplete $\rightarrow$ reformulate query, retrieve again, and re-grade.
* **`FALLBACK`**: Context is irrelevant $\rightarrow$ query an external fallback web pool.

This study isolates the **grader prompt template** as the sole experimental variable across 80 multi-hop questions from the **HotpotQA** benchmark, holding the retriever (FAISS + `all-MiniLM-L6-v2`), model (`gemini-3.5-flash-lite`, $T=0.0$), rewrite prompt, and answer generation prompt strictly constant.

---

## Evaluated Methods

| Method | Grader Prompt Strategy | Description |
|---|---|---|
| **B0** | **Baseline (No Grader)** | Standard RAG: Retrieve top-5 $\rightarrow$ generate directly. |
| **P0** | **Basic (Zero-Shot)** | Minimal prompt asking for one word: `ACCEPT`, `REWRITE`, or `FALLBACK`. |
| **P1** | **Rubric (Chain-of-Thought)** | Explicit evaluation across 3 criteria (*Relevance*, *Coverage*, *Sufficiency*) ending with `ROUTE: …`. |
| **P2** | **Structured (JSON + Evidence)** | Enforces strict JSON schema requiring a verbatim evidence quote snippet. `accept` is strictly prohibited if evidence is missing. |

### Evaluation Regimes
* **Clean Condition ($n = 77$):** Gold passages exist in local index. Optimal route: `ACCEPT`.
* **Degraded Condition ($n = 58$):** Gold passages withheld from local retrieval. Optimal route: `FALLBACK` to web pool.

---

## Key Findings

### Empirical Performance Summary

| Method | Clean EM (%) | Clean F1 (%) | Clean Route Acc | Degraded F1 (%) | Degraded Route Acc | Median Latency | Completion Tokens |
|---|:---:|:---:|:---:|:---:|:---:|:---:|:---:|
| **B0** | 36.4 | 48.9 | — | 1.7 | — | 1.51 s | 2.5 |
| **P0** | 33.8 | 46.7 | 80.5% | 43.8 | 96.6% | 3.07 s | 4.5 |
| **P1** | **42.9** | **56.6** | 80.5% | **43.8** | **98.3%** | 5.26 s | 144.6 |
| **P2** | 41.6 | 55.5 | 80.5% | 42.7 | 94.8% | **3.62 s** | **86.0** |

### Core Takeaways
1. **Naive Grading Hurts ($P_0$ Paradox):** Simple one-word grading ($P_0$) performs **worse** than un-graded standard RAG ($46.7\%$ vs. $48.9\%$ F1) due to premature acceptance of superficial lexical matches and unnecessary fallbacks.
2. **Guided Reasoning Works ($P_1$ & $P_2$):** Rubric ($P_1$) and Structured JSON ($P_2$) prompts yield statistically significant gains ($+9.8\%$ F1, $p=0.004$ and $+8.7\%$ F1, $p=0.002$ over $P_0$, bootstrap $B=10,000$).
3. **Standard RAG Collapses Under Degradation:** When gold passages are absent, baseline $B_0$ drops to $1.7\%$ F1, whereas corrective routing recovers performance to $42.7\%–43.8\%$.
4. **The Pareto Frontier ($P_2$):** Structured JSON ($P_2$) captures $98.1\%$ of $P_1$'s accuracy while **slashing completion tokens by 40.5%** and **reducing median latency by 31.2%**, making it the optimal design for production.

---

## Interactive Web Application

A built-in FastAPI + HTML5 dashboard (`server.py`) provides an interactive interface at `http://127.0.0.1:8000`:
* **Playground:** Select questions, toggle clean/degraded conditions, and click **Compare all 4 methods** to view retrieved passages (with gold $\star$), grader thought traces, query rewrites, and token metrics side-by-side.
* **Experiment Runner:** Run batch evaluations across question subsets with live progress tracking.
* **Results & Visualizations:** Interactive condition tables, bootstrap significance tests, and quality-vs-cost charts.
* **Prompts:** Side-by-side inspection of exact prompts used for grading, rewriting, and synthesis.

---

## Repository Structure

```
.
├── config.py             # Hyperparameters, paths, and fixed experimental settings
├── prompts.py            # P0, P1, P2 grader prompts, parsers, and shared prompts
├── pipeline.py           # Dense FAISS retriever, LLM API calls, and CRAG state machine
├── experiment.py         # Batch grid execution runner with resumable logging
├── evaluate.py           # Statistical evaluation, bootstrap resampling, and tables
├── server.py             # FastAPI backend for web playground and results UI
├── static/               # Lightweight HTML5/CSS/JS frontend dashboard
├── test_crag.py          # Offline unit tests for pipeline validation
├── data/                 # Sampled HotpotQA questions and pre-built FAISS indices
├── results/              # Experimental runs (runs.jsonl), summary JSON, and charts
│   ├── crag_pipeline_flow.png   # Architecture and routing flowchart
│   ├── em_f1_clean.png          # Clean condition EM/F1 performance bar chart
│   ├── quality_vs_cost.png      # Quality vs. token cost Pareto frontier
│   ├── latency_breakdown.png    # Latency distribution (median + IQR)
│   ├── route_distribution.png   # Routing pathway distribution
│   └── token_breakdown.png      # Input vs. output token profiles
└── README.md
```

---

## Authors & Acknowledgments

* **M Naga Sai Abhiram** (PES1UG24AM151)
* **Mohammed Sinan M T** (PES1UG24AM165)
* **M Rishyendra** (PES1UG24AM154)
* **Faculty Mentor:** Prof. Chetana Srinivas

*Department of Computer Science and Engineering (Artificial Intelligence and Machine Learning)*  
*PES University, Bengaluru, Karnataka, India*

---

## Citation

```bibtex
@article{abhiram2026cragprompt,
  title={Prompt Design for Corrective RAG Routing: A Controlled Empirical Comparison},
  author={Abhiram, M Naga Sai and Sinan, Mohammed M T and Rishyendra, M and Srinivas, Chetana},
  journal={Department of Computer Science and Engineering, PES University},
  year={2026}
}
```
