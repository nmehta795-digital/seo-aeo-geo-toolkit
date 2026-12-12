# CLAUDE.md — SEO + AEO + GEO Content Toolkit

This repository provides an AI writing skill (`/seo-aeo-geo-content-writer`) and a local Python QA scorer (`cli/seo_scorer.py`) for producing search- and AI-extractable Markdown articles.

## 1. Site Maturity Stages

Always adapt topic depth, word count, and internal linking to the target site's authority stage:

- `zero-authority` (DR 0–15): Long-tail, high-specificity queries, 900+ words, tight zero-fluff answer capsules to win AI citations early.
- `growing` (DR 16–45): Hub-and-spoke cluster articles and comparisons, 1,200+ words, strong internal link bridges.
- `established` (DR 46+, e.g. `thursd.com`): Competitive head terms and definitive guides, 1,500+ words, comprehensive entity coverage and primary-source citations.

## 2. Draft Output & Required Frontmatter

Always save new articles inside `drafts/<slug>.md` with complete YAML frontmatter:

```yaml
---
site: "thursd.com"
target_keyword: "exact primary keyword"
title: "SEO Title (50-65 chars)"
meta_description: "Meta description with target keyword (120-160 chars)."
slug: "url-friendly-slug"
author: "Author Name"
last_updated: "YYYY-MM-DD"
---
```

Never leave unresolved `[EDITOR ACTION]`, `[TODO]`, `[INSERT ...]`, `TBD`, or `{{...}}` placeholders in any finished draft.

## 3. Mandatory QA Verification Loop

After writing or editing a draft, run the local scorer CLI and iterate automatically until the article achieves **`80+ GREEN`** with zero unresolved `[EDITOR ACTION]` placeholders:

- **Windows:**
  ```powershell
  .venv\Scripts\python.exe cli\seo_scorer.py drafts\<slug>.md -s <stage>
  ```
- **macOS / Linux:**
  ```bash
  .venv/bin/python cli/seo_scorer.py drafts/<slug>.md -s <stage>
  ```

If the score is `YELLOW` (`50–79`) or `RED` (`<50`), address the lowest-scoring recommendations or blockers and re-run the scorer until it passes `80+ GREEN`.
