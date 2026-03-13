"""Shared utilities: logging, retry logic, slug generation."""

import logging
import time
import functools
import re
from typing import Callable, Any

from slugify import slugify as _slugify


# ──────────────────────────────────────────────
# Logging
# ──────────────────────────────────────────────

def get_logger(name: str) -> logging.Logger:
    logger = logging.getLogger(name)
    if not logger.handlers:
        handler = logging.StreamHandler()
        formatter = logging.Formatter(
            "%(asctime)s [%(levelname)s] %(name)s — %(message)s",
            datefmt="%H:%M:%S",
        )
        handler.setFormatter(formatter)
        logger.addHandler(handler)
        logger.setLevel(logging.INFO)
    return logger


# ──────────────────────────────────────────────
# Retry decorator with exponential backoff
# ──────────────────────────────────────────────

def retry(max_attempts: int = 3, base_delay: float = 2.0, exceptions=(Exception,)):
    """Decorator: retry a function up to max_attempts times with exponential backoff."""
    def decorator(func: Callable) -> Callable:
        @functools.wraps(func)
        def wrapper(*args, **kwargs) -> Any:
            log = get_logger("retry")
            for attempt in range(1, max_attempts + 1):
                try:
                    return func(*args, **kwargs)
                except exceptions as exc:
                    if attempt == max_attempts:
                        log.error(f"{func.__name__} failed after {max_attempts} attempts: {exc}")
                        raise
                    delay = base_delay * (2 ** (attempt - 1))
                    log.warning(
                        f"{func.__name__} attempt {attempt}/{max_attempts} failed "
                        f"({exc}). Retrying in {delay:.1f}s…"
                    )
                    time.sleep(delay)
        return wrapper
    return decorator


# ──────────────────────────────────────────────
# Slug helpers
# ──────────────────────────────────────────────

def make_slug(text: str) -> str:
    """Return a URL-safe slug from any text."""
    return _slugify(text, max_length=80)


# ──────────────────────────────────────────────
# Markdown parsing helpers
# ──────────────────────────────────────────────

def extract_section(markdown: str, heading: str) -> str:
    """Return the text content under a specific heading (case-insensitive)."""
    pattern = rf"(?:^|\n)#{{1,3}}\s*{re.escape(heading)}\s*\n(.*?)(?=\n#|\Z)"
    match = re.search(pattern, markdown, re.IGNORECASE | re.DOTALL)
    return match.group(1).strip() if match else ""


def count_h2(markdown: str) -> int:
    return len(re.findall(r"^##\s+.+", markdown, re.MULTILINE))


def count_h3(markdown: str) -> int:
    return len(re.findall(r"^###\s+.+", markdown, re.MULTILINE))


def extract_faq_pairs(markdown: str) -> list[dict]:
    """Parse FAQ section into list of {q, a} dicts."""
    faq_block = extract_section(markdown, "FAQ")
    if not faq_block:
        # Try alternate headings
        faq_block = extract_section(markdown, "Questions fréquentes")
    pairs = []
    # Pattern 1: **Q: text** or **text?** on its own line, followed by answer
    q_pattern = re.findall(
        r"\*\*(?:Q\d*[:.]?\s*|Question\s*\d*[:.]?\s*)?(.*?\??)\*\*\s*\n+(.*?)(?=\n\*\*|\Z)",
        faq_block,
        re.DOTALL,
    )
    for q, a in q_pattern:
        if "?" in q or len(q) > 15:  # filter false positives
            pairs.append({"q": q.strip(), "a": a.strip()})

    if not pairs:
        # Pattern 2: numbered or bullet Q&A  "1. **Question?**"
        items = re.findall(r"(?:^|\n)\d+\.\s+\*\*(.*?)\*\*\s*\n+(.*?)(?=\n\d+\.|\Z)", faq_block, re.DOTALL)
        for q, a in items:
            pairs.append({"q": q.strip(), "a": a.strip()})

    if not pairs:
        # Pattern 3: plain "Q: ... \n A: ..." format
        items = re.findall(r"Q\s*[:：]\s*(.+?)\n+A\s*[:：]\s*(.+?)(?=\nQ\s*[:：]|\Z)", faq_block, re.DOTALL)
        for q, a in items:
            pairs.append({"q": q.strip(), "a": a.strip()})
    return pairs


def extract_sources(markdown: str) -> list[str]:
    """Extract all URLs from the Sources section."""
    sources_block = extract_section(markdown, "Sources")
    if not sources_block:
        sources_block = extract_section(markdown, "References")
    urls = re.findall(r"https?://[^\s\)\]\"]+", sources_block)
    return list(dict.fromkeys(urls))  # deduplicate, preserve order


def extract_meta_description(markdown: str) -> str:
    """Extract meta description line."""
    match = re.search(r"(?:Meta\s*[Dd]escription|meta_description)\s*[:\-]\s*(.+)", markdown)
    return match.group(1).strip() if match else ""


def extract_title(markdown: str) -> str:
    """Extract H1 title."""
    match = re.search(r"^#\s+(.+)", markdown, re.MULTILINE)
    return match.group(1).strip() if match else ""


def extract_key_takeaways(markdown: str) -> list[str]:
    block = extract_section(markdown, "Key Takeaways")
    if not block:
        block = extract_section(markdown, "Points clés")
    bullets = re.findall(r"^\s*[-*]\s+(.+)", block, re.MULTILINE)
    return [b.strip() for b in bullets]


def extract_author(markdown: str) -> dict:
    block = extract_section(markdown, "Author")
    if not block:
        block = extract_section(markdown, "Auteur")
    name_match = re.search(r"\*\*(.+?)\*\*", block)
    name = name_match.group(1) if name_match else "Unknown"
    bio_lines = [l.strip() for l in block.splitlines() if l.strip() and "**" not in l]
    bio = " ".join(bio_lines[:3])
    return {"name": name, "bio": bio}
