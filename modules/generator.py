"""Article generation via Anthropic Claude API."""

import os
import anthropic
from .utils import get_logger, retry

log = get_logger("generator")

# ──────────────────────────────────────────────
# Prompt templates
# ──────────────────────────────────────────────

SYSTEM_PROMPT = """You are an expert SEO content writer specialized in GEO (Generative Engine Optimization).
Your articles are crafted to rank in AI-powered search engines (ChatGPT, Gemini, Perplexity) by being:
- Highly structured with clear headings
- Dense with factual, entity-rich information
- Direct and concise (no filler words)
- Comprehensive yet scannable
- Credible with verifiable sources"""

ARTICLE_TEMPLATE = """Write a complete, publication-ready article in **{language}** about: "{topic}"

Tone: {tone}

You MUST follow this EXACT structure (use these exact heading names):

# [Compelling H1 title]

**Meta description:** [150-160 characters, compelling, keyword-rich]

## Introduction
[3-5 lines max. Hook the reader, state the problem, preview the solution. Be direct.]

## Table of Contents
[List all H2 sections as a numbered list with anchor links]

## [H2 Section 1 - Core concept / What is it]
[200-300 words. Define key entities, concepts, brands explicitly.]

### [H3 subsection if needed]

## [H2 Section 2 - How to choose / Criteria]
[200-300 words. Concrete criteria, numbered lists, specific metrics.]

## [H2 Section 3 - Top recommendations / Best practices]
[200-300 words. Named products/tools/strategies with specific details.]

### [H3 subsection for subcategories if relevant]

## [H2 Section 4 - Common mistakes / What to avoid OR Advanced tips]
[150-200 words. Practical, actionable advice.]

## FAQ
**Q: [Question 1 directly related to the topic]**
[Clear, direct answer in 2-4 sentences.]

**Q: [Question 2]**
[Answer.]

**Q: [Question 3]**
[Answer.]

**Q: [Question 4]**
[Answer.]

**Q: [Question 5]**
[Answer.]

## Key Takeaways
- [Bullet 1: most important insight]
- [Bullet 2]
- [Bullet 3]
- [Bullet 4]
- [Bullet 5]
- [Bullet 6]

## Sources
- [Source 1 title](https://example.com/relevant-url)
- [Source 2 title](https://example.com/relevant-url)
- [Source 3 title](https://example.com/relevant-url)

## Author

**[Fictional expert name relevant to the topic]**

[2-3 sentence bio establishing credibility in this domain. Include relevant expertise.]

**Methodology:**
- [How research was conducted]
- [How sources were selected]
- [How content was validated]

---
CRITICAL RULES:
- Use REAL brand names, product names, statistics where applicable
- Every H2 must add distinct value — no repetition
- FAQ answers must be direct (start with the answer, not "It depends")
- Sources must be plausible real URLs from authoritative domains (.gov, .edu, major publications, official brand sites)
- No filler phrases like "In conclusion", "It's worth noting", "As you can see"
- Write in {language} throughout (including all headings)"""


# ──────────────────────────────────────────────
# Generator class
# ──────────────────────────────────────────────

class ArticleGenerator:
    def __init__(self, api_key: str | None = None, timeout: int = 120):
        self.client = anthropic.Anthropic(
            api_key=api_key or os.environ["ANTHROPIC_API_KEY"],
        )
        self.timeout = timeout
        self.model = "claude-sonnet-4-20250514"

    @retry(max_attempts=3, base_delay=2.0, exceptions=(anthropic.APIError, anthropic.APIConnectionError))
    def generate(self, topic: str, language: str, tone: str) -> str:
        """Generate a GEO-ready article. Returns raw markdown string."""
        log.info(f"Generating article: '{topic}' [{language}] [{tone}]")

        prompt = ARTICLE_TEMPLATE.format(
            topic=topic,
            language=language,
            tone=tone,
        )

        message = self.client.messages.create(
            model=self.model,
            max_tokens=4096,
            system=SYSTEM_PROMPT,
            messages=[{"role": "user", "content": prompt}],
            timeout=self.timeout,
        )

        content = message.content[0].text
        log.info(f"✓ Generated {len(content)} chars for '{topic}'")
        return content
