"""Quality scoring module for GEO-ready articles.

Scores articles on 6 criteria (total: 100 points):
  1. Structure       (25 pts) — all required sections present
  2. Sources         (20 pts) — count + domain diversity
  3. Readability     (15 pts) — sentence/paragraph length heuristics
  4. LLM-Friendliness(20 pts) — direct answers, lists, FAQ completeness
  5. Content Density (10 pts) — info per word ratio heuristics
  6. Duplication Risk(10 pts) — injected after dedup pass (default: max if not yet set)
"""

import re
from dataclasses import dataclass, field
from .utils import (
    get_logger,
    count_h2, count_h3,
    extract_faq_pairs,
    extract_sources,
    extract_meta_description,
    extract_key_takeaways,
    extract_section,
)

log = get_logger("scorer")

# ──────────────────────────────────────────────
# Score constants
# ──────────────────────────────────────────────

MAX_STRUCTURE    = 25
MAX_SOURCES      = 20
MAX_READABILITY  = 15
MAX_LLM_FRIENDLY = 20
MAX_DENSITY      = 10
MAX_DUPLICATION  = 10


@dataclass
class ScoreResult:
    total: int = 0
    details: dict = field(default_factory=dict)
    warnings: list = field(default_factory=list)


# ──────────────────────────────────────────────
# Individual criteria
# ──────────────────────────────────────────────

def score_structure(markdown: str) -> tuple[int, list[str]]:
    """Check presence of all mandatory sections."""
    warnings = []
    score = 0
    max_s = MAX_STRUCTURE

    # H1 present
    if re.search(r"^#\s+.+", markdown, re.MULTILINE):
        score += 3
    else:
        warnings.append("Missing H1 title")

    # Meta description
    if extract_meta_description(markdown):
        score += 3
    else:
        warnings.append("Missing meta description")

    # Introduction
    if extract_section(markdown, "Introduction"):
        score += 2
    else:
        warnings.append("Missing Introduction section")

    # Table of contents
    if re.search(r"(?i)(table of contents|sommaire|table des matières)", markdown):
        score += 2
    else:
        warnings.append("Missing Table of Contents")

    # Minimum 4 H2 sections
    h2_count = count_h2(markdown)
    if h2_count >= 4:
        score += 7
    elif h2_count >= 2:
        score += 4
        warnings.append(f"Only {h2_count} H2 sections found (minimum 4 required)")
    else:
        warnings.append(f"Only {h2_count} H2 sections found (minimum 4 required)")

    # FAQ section
    faq = extract_faq_pairs(markdown)
    if len(faq) >= 5:
        score += 4
    elif len(faq) >= 3:
        score += 2
        warnings.append(f"FAQ has only {len(faq)} Q&A pairs (minimum 5 required)")
    else:
        warnings.append(f"FAQ too short: {len(faq)} Q&A pairs (minimum 5 required)")

    # Key takeaways
    takeaways = extract_key_takeaways(markdown)
    if len(takeaways) >= 5:
        score += 2
    else:
        warnings.append(f"Key Takeaways has only {len(takeaways)} bullets (minimum 5)")

    # Author block
    author_section = extract_section(markdown, "Author") or extract_section(markdown, "Auteur")
    if author_section and len(author_section) > 50:
        score += 2
    else:
        warnings.append("Author block missing or too short")

    return min(score, max_s), warnings


def score_sources(markdown: str) -> tuple[int, list[str]]:
    """Evaluate source quantity and domain diversity."""
    warnings = []
    score = 0
    sources = extract_sources(markdown)
    n = len(sources)

    # Count
    if n >= 5:
        score += 12
    elif n >= 3:
        score += 8
    elif n >= 1:
        score += 4
        warnings.append(f"Only {n} source(s) found (minimum 3 recommended)")
    else:
        warnings.append("No sources found")

    # Domain diversity
    domains = set()
    for url in sources:
        match = re.search(r"https?://(?:www\.)?([^/]+)", url)
        if match:
            domains.add(match.group(1))

    if len(domains) >= 3:
        score += 8
    elif len(domains) >= 2:
        score += 5
        warnings.append("Low source diversity (< 3 distinct domains)")
    else:
        warnings.append("All sources from same domain — diversify references")

    return min(score, MAX_SOURCES), warnings


def score_readability(markdown: str) -> tuple[int, list[str]]:
    """Heuristic readability: sentence length, paragraph length, bullet usage."""
    warnings = []
    score = 0

    # Strip markdown syntax for analysis
    plain = re.sub(r"[#*`_\[\]()]", "", markdown)
    plain = re.sub(r"https?://\S+", "", plain)

    sentences = re.split(r"[.!?]+", plain)
    sentences = [s.strip() for s in sentences if len(s.strip()) > 20]

    if not sentences:
        return 0, ["Could not parse sentences for readability check"]

    avg_words = sum(len(s.split()) for s in sentences) / len(sentences)

    if avg_words <= 20:
        score += 7
    elif avg_words <= 28:
        score += 5
    else:
        score += 2
        warnings.append(f"Average sentence length is high ({avg_words:.0f} words) — aim for ≤20")

    # Paragraph length: no wall-of-text
    paragraphs = [p.strip() for p in markdown.split("\n\n") if p.strip() and not p.startswith("#")]
    long_paras = [p for p in paragraphs if len(p.split()) > 150]
    if not long_paras:
        score += 5
    else:
        score += 2
        warnings.append(f"{len(long_paras)} paragraph(s) exceed 150 words — break them up")

    # Bullet/list usage
    bullet_lines = len(re.findall(r"^\s*[-*]\s+", markdown, re.MULTILINE))
    if bullet_lines >= 10:
        score += 3
    elif bullet_lines >= 5:
        score += 2
    else:
        warnings.append("Low use of bullet lists — add more structured lists for scannability")

    return min(score, MAX_READABILITY), warnings


def score_llm_friendliness(markdown: str) -> tuple[int, list[str]]:
    """Evaluate how well-structured the content is for LLM retrieval."""
    warnings = []
    score = 0

    # Direct FAQ answers (don't start with "It depends", "Well,", etc.)
    faq = extract_faq_pairs(markdown)
    hedging_phrases = re.compile(r"^(it depends|well,|that's a|this is a|when it comes)", re.IGNORECASE)
    direct_answers = sum(1 for qa in faq if not hedging_phrases.match(qa.get("a", "")))

    if faq:
        ratio = direct_answers / len(faq)
        if ratio >= 0.8:
            score += 6
        elif ratio >= 0.5:
            score += 4
            warnings.append("Some FAQ answers are indirect — start with the direct answer")
        else:
            score += 1
            warnings.append("FAQ answers are often indirect — LLMs prefer direct, specific responses")
    else:
        warnings.append("No FAQ pairs found — critical for LLM-friendliness")

    # Numbered lists (step-by-step clarity)
    numbered_lists = len(re.findall(r"^\d+\.\s+", markdown, re.MULTILINE))
    if numbered_lists >= 5:
        score += 4
    elif numbered_lists >= 2:
        score += 2

    # Named entities (brands, products, proper nouns — approximated by capitalized words)
    words = markdown.split()
    capitalized = [w for w in words if w and w[0].isupper() and len(w) > 2 and not w.startswith("#")]
    entity_density = len(capitalized) / max(len(words), 1)
    if entity_density >= 0.08:
        score += 4
    elif entity_density >= 0.05:
        score += 2
    else:
        warnings.append("Low entity density — name specific brands, tools, concepts explicitly")

    # No filler phrases
    filler = re.compile(
        r"\b(it's worth noting|needless to say|as you can see|in conclusion|at the end of the day"
        r"|obviously|clearly|simply put|in other words)\b",
        re.IGNORECASE
    )
    filler_count = len(filler.findall(markdown))
    if filler_count == 0:
        score += 6
    elif filler_count <= 2:
        score += 3
        warnings.append(f"{filler_count} filler phrase(s) detected — remove for better LLM signal")
    else:
        warnings.append(f"{filler_count} filler phrases detected — significantly reduces LLM-friendliness")

    return min(score, MAX_LLM_FRIENDLY), warnings


def score_content_density(markdown: str) -> tuple[int, list[str]]:
    """Heuristic: ratio of informative tokens vs total word count."""
    warnings = []
    score = 0

    words = markdown.split()
    total_words = len(words)

    if total_words < 800:
        warnings.append(f"Article is short ({total_words} words) — aim for 1000+ for GEO coverage")
        score += 2
    elif total_words < 1200:
        score += 6
    else:
        score += 10

    # Penalise very long articles (bloat)
    if total_words > 3000:
        score = max(score - 3, 0)
        warnings.append(f"Article may be too long ({total_words} words) — consider tightening")

    return min(score, MAX_DENSITY), warnings


# ──────────────────────────────────────────────
# Main scorer
# ──────────────────────────────────────────────

class ArticleScorer:
    def score(self, markdown: str, similarity_score: float = 0.0) -> ScoreResult:
        """
        Score an article. similarity_score should be the MAX similarity
        to any other article (0.0 = unique, 1.0 = identical).
        """
        result = ScoreResult()
        all_warnings = []

        s_structure, w = score_structure(markdown)
        all_warnings.extend(w)

        s_sources, w = score_sources(markdown)
        all_warnings.extend(w)

        s_readability, w = score_readability(markdown)
        all_warnings.extend(w)

        s_llm, w = score_llm_friendliness(markdown)
        all_warnings.extend(w)

        s_density, w = score_content_density(markdown)
        all_warnings.extend(w)

        # Duplication score: 10 pts if similarity < 0.5, scales down
        if similarity_score <= 0.5:
            s_dup = MAX_DUPLICATION
        elif similarity_score <= 0.75:
            s_dup = 6
            all_warnings.append(f"Moderate similarity to another article ({similarity_score:.2f}) — review content")
        elif similarity_score <= 0.85:
            s_dup = 3
            all_warnings.append(f"High similarity to another article ({similarity_score:.2f}) — consider rewrite")
        else:
            s_dup = 0
            all_warnings.append(f"CRITICAL: similarity {similarity_score:.2f} exceeds threshold — article flagged for regeneration")

        result.details = {
            "structure": s_structure,
            "sources": s_sources,
            "readability": s_readability,
            "llm_friendly": s_llm,
            "content_density": s_density,
            "duplication_risk": s_dup,
        }
        result.total = sum(result.details.values())
        result.warnings = all_warnings

        log.info(f"Score: {result.total}/100 | Warnings: {len(all_warnings)}")
        return result
