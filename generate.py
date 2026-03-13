#!/usr/bin/env python3
"""
GEO/GSO Pipeline — generate.py
Usage:
    python generate.py --input topics.json --output ./out [--threshold 0.85]
"""

import argparse
import json
import os
import sys
from pathlib import Path

from dotenv import load_dotenv
from tqdm import tqdm

# Load .env before importing modules that need API keys
load_dotenv()

from modules.generator    import ArticleGenerator
from modules.scorer       import ArticleScorer
from modules.deduplication import DuplicationChecker
from modules.exporter     import Exporter, build_article_dict
from modules.utils        import get_logger

log = get_logger("pipeline")


# ──────────────────────────────────────────────
# CLI
# ──────────────────────────────────────────────

def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="GEO/GSO Article Pipeline — generates, scores, and exports AI-ready articles"
    )
    parser.add_argument("--input",     required=True, help="Path to topics.json")
    parser.add_argument("--output",    default="./out", help="Output directory (default: ./out)")
    parser.add_argument("--threshold", type=float,
                        default=float(os.getenv("SIMILARITY_THRESHOLD", "0.85")),
                        help="Cosine similarity threshold for duplicate detection (default: 0.85)")
    parser.add_argument("--timeout",   type=int,
                        default=int(os.getenv("REQUEST_TIMEOUT", "120")),
                        help="API request timeout in seconds (default: 120)")
    return parser.parse_args()


# ──────────────────────────────────────────────
# Pipeline
# ──────────────────────────────────────────────

def run_pipeline(
    topics: list[dict],
    output_dir: str,
    threshold: float,
    timeout: int,
) -> None:

    generator = ArticleGenerator(timeout=timeout)
    scorer    = ArticleScorer()
    deduper   = DuplicationChecker(threshold=threshold)
    exporter  = Exporter(output_dir)

    articles: list[dict] = []
    errors:   list[dict] = []

    # ── Phase 1: Generate ──────────────────────
    log.info(f"━━ Phase 1/3: Generating {len(topics)} articles ━━")
    raw_articles = []  # list of (topic_entry, markdown) or None on error

    for entry in tqdm(topics, desc="Generating", unit="article"):
        try:
            markdown = generator.generate(
                topic=entry["topic"],
                language=entry.get("language", "en"),
                tone=entry.get("tone", "neutral"),
            )
            raw_articles.append((entry, markdown))
        except Exception as exc:
            log.error(f"FAILED to generate '{entry['topic']}': {exc}")
            errors.append({"topic": entry["topic"], "error": str(exc)})
            raw_articles.append(None)

    # ── Phase 2: Deduplication ─────────────────
    log.info("━━ Phase 2/3: Running anti-duplication check ━━")

    # Build preliminary article dicts for dedup (just slug + content)
    prelim = []
    for item in raw_articles:
        if item is None:
            continue
        entry, markdown = item
        from modules.utils import make_slug, extract_title
        title = extract_title(markdown)
        slug  = make_slug(title or entry["topic"])
        prelim.append({"slug": slug, "content_markdown": markdown})

    dup_result = deduper.check(prelim)
    max_sims   = dup_result["max_similarities"]

    # ── Phase 3: Score + Export ────────────────
    log.info("━━ Phase 3/3: Scoring and exporting ━━")

    for item in tqdm(raw_articles, desc="Scoring & exporting", unit="article"):
        if item is None:
            continue
        entry, markdown = item
        from modules.utils import make_slug, extract_title
        title = extract_title(markdown)
        slug  = make_slug(title or entry["topic"])

        max_sim = max_sims.get(slug, 0.0)
        score   = scorer.score(markdown, similarity_score=max_sim)

        # Warn if above threshold
        if max_sim > threshold:
            log.warning(
                f"Article '{slug}' has similarity {max_sim:.3f} > threshold {threshold} — "
                "flagged (kept but warned; set strategy='reject' to auto-drop)"
            )

        article = build_article_dict(entry, markdown, score)
        articles.append(article)
        exporter.export_article(article)

    # ── Summary ────────────────────────────────
    exporter.write_summary(articles, dup_result, errors)

    log.info("━━ Pipeline complete ━━")
    log.info(f"   Articles generated : {len(articles)}")
    log.info(f"   Errors             : {len(errors)}")
    log.info(f"   Duplicates flagged : {len(dup_result['flagged_pairs'])}")
    if articles:
        avg = sum(a["score"]["total"] for a in articles) / len(articles)
        log.info(f"   Average score      : {avg:.1f}/100")
    log.info(f"   Output             : {output_dir}/")


# ──────────────────────────────────────────────
# Main
# ──────────────────────────────────────────────

def main() -> None:
    args = parse_args()

    # Validate API key
    if not os.getenv("ANTHROPIC_API_KEY"):
        log.error("ANTHROPIC_API_KEY not set. Copy .env.example to .env and add your key.")
        sys.exit(1)

    # Load topics
    topics_path = Path(args.input)
    if not topics_path.exists():
        log.error(f"Input file not found: {topics_path}")
        sys.exit(1)

    with open(topics_path, encoding="utf-8") as f:
        topics = json.load(f)

    if not isinstance(topics, list) or not topics:
        log.error("topics.json must be a non-empty JSON array")
        sys.exit(1)

    log.info(f"Loaded {len(topics)} topics from {topics_path}")
    log.info(f"Output directory : {args.output}")
    log.info(f"Similarity threshold : {args.threshold}")

    run_pipeline(
        topics=topics,
        output_dir=args.output,
        threshold=args.threshold,
        timeout=args.timeout,
    )


if __name__ == "__main__":
    main()
