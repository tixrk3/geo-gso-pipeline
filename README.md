# GEO/GSO Article Pipeline

A production-grade pipeline that generates **GEO-ready articles** (optimised for generative search engines like ChatGPT, Gemini, Perplexity) with structured generation, quality scoring, anti-duplication, and publication-ready export.

---

## Features

| Module | What it does |
|---|---|
| **Generator** | Calls Claude (Anthropic) to produce structured Markdown articles |
| **Scorer** | Evaluates 6 criteria and outputs a score /100 with warnings |
| **Deduplication** | TF-IDF + cosine similarity across all generated articles |
| **Exporter** | Writes `.md`, `.html`, `.json` per article + global `summary.json` |

---

## Installation

```bash
# 1. Clone / unzip the project
cd geo-gso-pipeline

# 2. Create and activate a virtualenv (recommended)
python -m venv .venv
source .venv/bin/activate   # Windows: .venv\Scripts\activate

# 3. Install dependencies
pip install -r requirements.txt

# 4. Configure secrets
cp .env.example .env
# Then edit .env and paste your Anthropic API key
```

---

## Configuration (`.env`)

```
ANTHROPIC_API_KEY=sk-ant-...
SIMILARITY_THRESHOLD=0.85   # Above this → duplicate flagged
REQUEST_TIMEOUT=120          # Seconds per API call
```

---

## Running the pipeline

```bash
python generate.py --input topics.json --output ./out
```

**All CLI options:**

```
--input       Path to topics JSON file         (required)
--output      Output directory                 (default: ./out)
--threshold   Similarity threshold for dedup   (default: 0.85)
--timeout     API timeout in seconds           (default: 120)
```

**Example with custom options:**

```bash
python generate.py --input topics.json --output ./out --threshold 0.80 --timeout 90
```

---

## Input format (`topics.json`)

```json
[
  {"topic": "Meilleures protéines whey en 2026", "language": "fr", "tone": "expert"},
  {"topic": "How to choose the best CRM for SMBs", "language": "en", "tone": "friendly"}
]
```

| Field | Values | Description |
|---|---|---|
| `topic` | any string | The article subject |
| `language` | `fr`, `en`, … | Content language |
| `tone` | `expert`, `friendly`, `neutral` | Writing tone |

---

## Output structure

```
out/
├── articles/
│   ├── {slug}.md          ← Full Markdown article
│   └── {slug}.html        ← HTML with SEO meta tags (og:title, og:description…)
├── json/
│   └── {slug}.json        ← Publication-ready JSON payload
└── summary.json           ← Global run report (scores, errors, duplicates)
```

### JSON article payload (`json/{slug}.json`)

```json
{
  "slug": "best-crm-for-smbs",
  "title": "How to Choose the Best CRM for SMBs in 2026",
  "meta_description": "...",
  "faq": [{"q": "...", "a": "..."}],
  "key_takeaways": ["...", "..."],
  "sources": ["https://..."],
  "author": {"name": "...", "bio": "..."},
  "score": {
    "total": 87,
    "details": {
      "structure": 22,
      "sources": 18,
      "readability": 13,
      "llm_friendly": 17,
      "content_density": 10,
      "duplication_risk": 10
    },
    "warnings": ["..."]
  },
  "language": "en",
  "tone": "friendly"
}
```

---

## Technical choices

### LLM: Anthropic Claude (`claude-sonnet-4-20250514`)
- Best balance of quality and cost for long-form structured content
- Reliable instruction-following for strict format requirements
- Swappable: replace `generator.py` with any OpenAI / Gemini / Mistral client

### Anti-duplication: TF-IDF + cosine similarity
- **Why not embeddings?** Avoids a second API call per article (cost + latency)
- **Why TF-IDF?** Fast, deterministic, no external service, good for lexical similarity
- **Bigrams** (`ngram_range=(1,2)`) capture phrase-level similarity, not just word overlap
- **Threshold**: configurable (default 0.85). Articles above threshold are **flagged and warned** in `summary.json` (kept but marked — see *Limits* below for regeneration option)

### Scoring (6 criteria, 100 pts total)

| Criterion | Max pts | What's checked |
|---|---|---|
| Structure | 25 | H1, meta desc, intro, TOC, ≥4 H2, FAQ ≥5, takeaways, author block |
| Sources | 20 | Count (≥3) + domain diversity (≥3 distinct domains) |
| Readability | 15 | Avg sentence length, paragraph length, bullet list density |
| LLM-Friendliness | 20 | Direct FAQ answers, numbered lists, named entity density, filler phrase absence |
| Content Density | 10 | Word count target (800–3000 words) |
| Duplication Risk | 10 | Max cosine similarity to other articles in the batch |

### Robustness
- **Retry with exponential backoff** on API errors (3 attempts, 2s/4s/8s)
- **Per-article error isolation**: one failure doesn't kill the batch
- **Structured logging** with timestamps and log levels
- **Modular codebase**: generator / scorer / dedup / exporter are fully independent

---

## Limits & proposed improvements

### Current limits
- **Regeneration on duplicate**: currently the pipeline flags duplicates but keeps them. A `--strategy reject` flag could trigger automatic regeneration (at the cost of extra API calls)
- **Source verification**: sources are generated by the LLM and are plausible but not verified. A real scrape/search step would validate them
- **Readability score**: uses heuristics instead of a proper Flesch-Kincaid implementation (textstat is a dependency but not wired in to keep the scorer self-contained)
- **Batch size**: sequential processing — no concurrency by default

### Proposed improvements for scale

| Area | Improvement |
|---|---|
| **Queue** | Celery + Redis for distributed job processing |
| **Concurrency** | `asyncio` + Anthropic async client for parallel generation |
| **Sources** | Tavily / Serper API integration to fetch and cite real URLs |
| **RAG** | ChromaDB / Weaviate for a doc-grounded citation system |
| **CMS** | WordPress REST API export (`POST /wp/v2/posts`) |
| **Monitoring** | Prometheus metrics + Grafana dashboard for score trends |
| **Caching** | Redis cache on slug → article to avoid regenerating unchanged topics |
| **CI/CD** | GitHub Actions: lint, type-check, and smoke-test on push |
| **Embeddings dedup** | OpenAI / Cohere embeddings for semantic similarity (catches paraphrased duplicates that TF-IDF misses) |

---

## Project structure

```
geo-gso-pipeline/
├── generate.py              ← CLI entry point
├── topics.json              ← Sample input
├── requirements.txt
├── .env.example
├── README.md
└── modules/
    ├── __init__.py
    ├── generator.py         ← Anthropic API + prompt templates
    ├── scorer.py            ← 6-criteria quality scorer
    ├── deduplication.py     ← TF-IDF cosine similarity
    ├── exporter.py          ← JSON / Markdown / HTML writer
    └── utils.py             ← Logging, retry, markdown parsing
```
