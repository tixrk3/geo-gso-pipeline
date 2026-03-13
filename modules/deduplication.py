"""Anti-duplication module using TF-IDF + cosine similarity.

Strategy:
- Vectorise all article texts with TF-IDF
- Compute pairwise cosine similarity matrix
- If similarity > threshold: flag article pair
- Return per-article max similarity for scoring integration
"""

import re
import numpy as np
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity

from .utils import get_logger

log = get_logger("deduplication")


def _clean_for_comparison(text: str) -> str:
    """Strip markdown syntax to compare raw content."""
    text = re.sub(r"https?://\S+", "", text)
    text = re.sub(r"[#*`_\[\]()]", " ", text)
    text = re.sub(r"\s+", " ", text)
    return text.strip()


class DuplicationChecker:
    def __init__(self, threshold: float = 0.85):
        self.threshold = threshold

    def check(self, articles: list[dict]) -> dict:
        """
        Analyse a list of article dicts (must have 'slug' and 'content_markdown').

        Returns:
            {
                "similarity_matrix": [[float, ...], ...],
                "max_similarities": {"slug": float, ...},
                "flagged_pairs": [("slug_a", "slug_b", similarity), ...],
            }
        """
        if len(articles) < 2:
            log.info("Only one article — skipping duplication check")
            slugs = [a["slug"] for a in articles]
            return {
                "similarity_matrix": [[1.0]],
                "max_similarities": {slugs[0]: 0.0},
                "flagged_pairs": [],
            }

        slugs = [a["slug"] for a in articles]
        texts = [_clean_for_comparison(a["content_markdown"]) for a in articles]

        log.info(f"Computing TF-IDF similarity for {len(texts)} articles…")

        vectorizer = TfidfVectorizer(
            ngram_range=(1, 2),
            min_df=1,
            sublinear_tf=True,
        )
        tfidf_matrix = vectorizer.fit_transform(texts)
        sim_matrix = cosine_similarity(tfidf_matrix).tolist()

        # Remove self-similarity from max calculation
        max_similarities: dict[str, float] = {}
        for i, slug in enumerate(slugs):
            row = [sim_matrix[i][j] for j in range(len(slugs)) if j != i]
            max_similarities[slug] = max(row) if row else 0.0

        # Flagged pairs (above threshold)
        flagged_pairs = []
        for i in range(len(slugs)):
            for j in range(i + 1, len(slugs)):
                sim = sim_matrix[i][j]
                if sim > self.threshold:
                    flagged_pairs.append((slugs[i], slugs[j], round(sim, 4)))
                    log.warning(
                        f"⚠ High similarity ({sim:.3f}) between "
                        f"'{slugs[i]}' and '{slugs[j]}'"
                    )

        if not flagged_pairs:
            log.info("✓ No duplicate articles detected")

        return {
            "similarity_matrix": [[round(v, 4) for v in row] for row in sim_matrix],
            "max_similarities": {k: round(v, 4) for k, v in max_similarities.items()},
            "flagged_pairs": flagged_pairs,
        }
