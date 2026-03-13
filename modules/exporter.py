"""Exporter: writes article JSON, Markdown, HTML, and summary files."""

import json
import re
from pathlib import Path
from datetime import datetime

from .utils import (
    get_logger,
    make_slug,
    extract_title,
    extract_meta_description,
    extract_faq_pairs,
    extract_sources,
    extract_key_takeaways,
    extract_author,
)
from .scorer import ScoreResult

log = get_logger("exporter")


# ──────────────────────────────────────────────
# Markdown → HTML (lightweight, no dependency)
# ──────────────────────────────────────────────

def _md_to_html(markdown: str, title: str, meta_desc: str, language: str) -> str:
    """Convert basic Markdown to HTML with SEO meta tags."""
    content = markdown

    # Headings
    content = re.sub(r"^#### (.+)$", r"<h4>\1</h4>", content, flags=re.MULTILINE)
    content = re.sub(r"^### (.+)$",  r"<h3>\1</h3>", content, flags=re.MULTILINE)
    content = re.sub(r"^## (.+)$",   r"<h2>\1</h2>", content, flags=re.MULTILINE)
    content = re.sub(r"^# (.+)$",    r"<h1>\1</h1>", content, flags=re.MULTILINE)

    # Bold / Italic
    content = re.sub(r"\*\*(.+?)\*\*", r"<strong>\1</strong>", content)
    content = re.sub(r"\*(.+?)\*",     r"<em>\1</em>", content)

    # Links
    content = re.sub(r"\[(.+?)\]\((https?://[^\)]+)\)", r'<a href="\2" target="_blank" rel="noopener">\1</a>', content)

    # Bullet lists
    lines = content.split("\n")
    html_lines = []
    in_ul = False
    in_ol = False
    for line in lines:
        if re.match(r"^\s*[-*]\s+", line):
            if not in_ul:
                html_lines.append("<ul>")
                in_ul = True
            item = re.sub(r"^\s*[-*]\s+", "", line)
            html_lines.append(f"  <li>{item}</li>")
        elif re.match(r"^\s*\d+\.\s+", line):
            if not in_ol:
                html_lines.append("<ol>")
                in_ol = True
            item = re.sub(r"^\s*\d+\.\s+", "", line)
            html_lines.append(f"  <li>{item}</li>")
        else:
            if in_ul:
                html_lines.append("</ul>")
                in_ul = False
            if in_ol:
                html_lines.append("</ol>")
                in_ol = False
            html_lines.append(line)
    if in_ul:
        html_lines.append("</ul>")
    if in_ol:
        html_lines.append("</ol>")
    content = "\n".join(html_lines)

    # Paragraphs (lines separated by blank line)
    paragraphs = re.split(r"\n{2,}", content)
    wrapped = []
    for p in paragraphs:
        p = p.strip()
        if not p:
            continue
        if re.match(r"^<(h[1-6]|ul|ol|li|div|hr)", p):
            wrapped.append(p)
        else:
            wrapped.append(f"<p>{p}</p>")
    content = "\n\n".join(wrapped)

    og_title = title.replace('"', "&quot;")
    og_desc  = meta_desc.replace('"', "&quot;")

    return f"""<!DOCTYPE html>
<html lang="{language}">
<head>
  <meta charset="UTF-8">
  <meta name="viewport" content="width=device-width, initial-scale=1.0">
  <title>{og_title}</title>
  <meta name="description" content="{og_desc}">
  <meta property="og:title" content="{og_title}">
  <meta property="og:description" content="{og_desc}">
  <meta property="og:type" content="article">
  <meta name="robots" content="index, follow">
  <style>
    body {{ font-family: system-ui, sans-serif; max-width: 860px; margin: 0 auto; padding: 2rem; line-height: 1.7; color: #1a1a1a; }}
    h1 {{ font-size: 2rem; margin-bottom: 0.5rem; }}
    h2 {{ font-size: 1.4rem; margin-top: 2.5rem; border-bottom: 2px solid #eee; padding-bottom: 0.3rem; }}
    h3 {{ font-size: 1.15rem; margin-top: 1.5rem; }}
    ul, ol {{ padding-left: 1.5rem; }}
    li {{ margin-bottom: 0.4rem; }}
    a {{ color: #0066cc; }}
    blockquote {{ border-left: 4px solid #ccc; margin: 0; padding-left: 1rem; color: #555; }}
    .meta-desc {{ color: #666; font-style: italic; margin-bottom: 1.5rem; }}
  </style>
</head>
<body>
{content}
</body>
</html>"""


# ──────────────────────────────────────────────
# Article dict builder
# ──────────────────────────────────────────────

def build_article_dict(
    topic_entry: dict,
    markdown: str,
    score: ScoreResult,
) -> dict:
    """Assemble the canonical article dict from raw markdown + score."""
    title    = extract_title(markdown)
    meta     = extract_meta_description(markdown)
    slug     = make_slug(title or topic_entry["topic"])
    faq      = extract_faq_pairs(markdown)
    sources  = extract_sources(markdown)
    author   = extract_author(markdown)

    return {
        "slug": slug,
        "title": title,
        "meta_description": meta,
        "content_markdown": markdown,
        "faq": faq,
        "key_takeaways": extract_key_takeaways(markdown),
        "sources": sources,
        "author": author,
        "score": {
            "total": score.total,
            "details": score.details,
            "warnings": score.warnings,
        },
        "language": topic_entry.get("language", "en"),
        "tone": topic_entry.get("tone", "neutral"),
        "topic": topic_entry["topic"],
        "generated_at": datetime.utcnow().isoformat() + "Z",
    }


# ──────────────────────────────────────────────
# File writers
# ──────────────────────────────────────────────

class Exporter:
    def __init__(self, output_dir: str):
        self.out = Path(output_dir)
        self.articles_dir = self.out / "articles"
        self.json_dir = self.out / "json"
        self.articles_dir.mkdir(parents=True, exist_ok=True)
        self.json_dir.mkdir(parents=True, exist_ok=True)

    def export_article(self, article: dict) -> dict:
        """Write .md, .html, and .json files. Returns file paths."""
        slug = article["slug"]

        # Markdown
        md_path = self.articles_dir / f"{slug}.md"
        md_path.write_text(article["content_markdown"], encoding="utf-8")

        # HTML
        html_path = self.articles_dir / f"{slug}.html"
        html = _md_to_html(
            article["content_markdown"],
            article["title"],
            article["meta_description"],
            article["language"],
        )
        html_path.write_text(html, encoding="utf-8")

        # JSON (exclude full markdown to keep it readable; keep slug ref)
        json_export = {k: v for k, v in article.items() if k != "content_markdown"}
        json_export["content_markdown_file"] = f"articles/{slug}.md"
        json_path = self.json_dir / f"{slug}.json"
        json_path.write_text(json.dumps(json_export, ensure_ascii=False, indent=2), encoding="utf-8")

        log.info(f"✓ Exported: {slug}  [score: {article['score']['total']}/100]")
        return {
            "md": str(md_path),
            "html": str(html_path),
            "json": str(json_path),
        }

    def write_summary(
        self,
        articles: list[dict],
        dup_result: dict,
        errors: list[dict],
    ) -> Path:
        """Write global summary.json."""
        summary = {
            "generated_at": datetime.utcnow().isoformat() + "Z",
            "total_articles": len(articles),
            "total_errors": len(errors),
            "scores": [
                {
                    "slug": a["slug"],
                    "topic": a["topic"],
                    "language": a["language"],
                    "score": a["score"]["total"],
                    "warnings_count": len(a["score"]["warnings"]),
                }
                for a in articles
            ],
            "average_score": round(
                sum(a["score"]["total"] for a in articles) / max(len(articles), 1), 1
            ),
            "duplicates_detected": len(dup_result.get("flagged_pairs", [])),
            "flagged_pairs": dup_result.get("flagged_pairs", []),
            "errors": errors,
        }
        path = self.out / "summary.json"
        path.write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
        log.info(f"✓ Summary written → {path}")
        return path
