"""Every fixed setting of the study lives here, so all methods share them."""
import os
from pathlib import Path

ROOT = Path(__file__).parent
DATA = ROOT / "data"
# Mock mode swaps the LLM for a deterministic fake so the app runs offline; its results go to a separate folder.
MOCK = os.getenv("CRAG_MOCK") == "1"
RESULTS = ROOT / ("results_mock" if MOCK else "results")

SEED = 42
N_QUESTIONS = 80
N_WEB_NOISE = 100  # extra unsampled HotpotQA questions whose paragraphs pad the simulated web pool
TOP_K = 5
EMBED_MODEL = "sentence-transformers/all-MiniLM-L6-v2"
# Official HotpotQA dev set, distractor setting (7,405 questions), as hosted on Hugging Face.
HOTPOT_URL = "https://huggingface.co/datasets/hotpotqa/hotpot_qa/resolve/main/distractor/validation-00000-of-00001.parquet"

# One low-cost model for grader, rewriter and generator, at a fixed temperature.
LLM_MODEL = os.getenv("CRAG_MODEL", "gemini-3.5-flash-lite")
TEMPERATURE = 0.0
MAX_TOKENS = 1024
REQUESTS_PER_MINUTE = 15  # Gemini free-tier limit for this model; raise it if billing is enabled
GEMINI_URL = "https://generativelanguage.googleapis.com/v1beta/models"
# The key is read from GEMINI_API_KEY or this file, so it never sits in the code. Do not share or submit it.
KEY_FILE = ROOT / "gemini_api_key.txt"

METHODS = ["B0", "P0", "P1", "P2"]
CONDITIONS = ["clean", "degraded"]
