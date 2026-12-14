# Antigravity SEO + AEO + GEO Content Workflow Rules

This workspace uses the `/seo-aeo-geo-content-writer` skill (`skill/seo-aeo-geo-content-writer/SKILL.md`) and local Python QA scorer (`cli/seo_scorer.py`) for producing search- and AI-extractable Markdown articles.

## 1. Site Maturity Stages

Always adapt topic depth, word count, and internal linking to the target site's authority stage:

- `zero-authority` (DR 0–15): Long-tail, high-specificity queries, 900+ words, tight zero-fluff answer capsules to win AI citations early.
- `growing` (DR 16–45): Hub-and-spoke cluster articles and comparisons, 1,200+ words, strong internal link bridges.
- `established` (DR 46+, e.g. `thursd.com`): Competitive head terms and definitive guides, 1,500+ words, comprehensive entity coverage and primary-source citations.

## 2. Two-Turn "Ideate -> Pick -> Auto-Write & Auto-Score" Workflow

**MANDATORY HARD STOP — DO NOT WRITE THE ARTICLE YET:** Whenever a user gives a primary keyword or topic request without explicitly stating both a finalized title AND an approved intent, you MUST stop after Turn 1 and wait for the user's reply before generating any article draft.

1. **Turn 1 — Intent + Topic Ideation & Stage Check (Pause for Approval)**:
   - **Question 1 — Content Intent:** Ask the user to pick `1. Informational Blog/Guide` (default for `thursd.com`), `2. Commercial Review/Listicle`, `3. Commercial Service Page`, or `4. E-Commerce Product/Category Page`.
   - **Question 2 — Topic Angle (3 Options):** Show 3 proposed H1/SEO titles (`<= 60 chars`), target search intent, and recommended Site Stage (`established` for `thursd.com`, `growing`, or `zero-authority`).
   - **Question 3 — Optional Competitor / AI-Cited URLs:** Include 3 suggested prompts they can test in free Perplexity/ChatGPT Search, and invite them to paste any specific competitor or AI-cited URLs they want benchmarked before drafting (*"Paste any URLs ChatGPT or Perplexity cited if you want me to reverse-engineer and out-rank them."*).
   - **Stop** and wait for the user's reply before drafting.
2. **Turn 2 — Autonomous Drafting, Scoring & Self-Correction to 80+ GREEN**:
   - Generate the complete Markdown article following all SEO/AEO/GEO rules (valid YAML frontmatter including `intent: <chosen_intent>` and `ai_cited_urls:` if cited URLs were provided, 40–60 word Answer Capsules under H2s, Markdown comparison table, FAQ section with clean question headings, and concrete metrics) and save it to `drafts/<slug>.md`.
   - Automatically run `cli/seo_scorer.py` on `drafts/<slug>.md` with `-s <stage> -i <intent>` (and `-c <cited_urls>` if provided outside frontmatter).
   - If the score is below `80` (`YELLOW` or `RED`), automatically revise `drafts/<slug>.md` to fix every item in `Top Action Items` and re-run `seo_scorer.py` (up to 3 passes) until it hits **`80+ GREEN`**.
   - Present the **final scorecard (Final Score & Gate `80+ GREEN`, Word Count & Site Stage, Intent, and Benchmarked Competitor URLs from `competitor_urls`)** first, followed by the **complete finished Markdown article** (or file path) ready for CMS upload.

## 3. Draft Output & Required Frontmatter

Always save new articles inside `drafts/<slug>.md` with complete YAML frontmatter:

```yaml
---
site: "thursd.com"
primary_keyword: "exact primary keyword"
title: "SEO Title (<= 60 chars)"
description: "Meta description with primary keyword (120-160 chars)."
slug: "url-friendly-slug"
site_stage: "established" # zero-authority | growing | established
intent: "informational" # informational | commercial-review | service-page | product-page
ai_cited_urls: [] # optional list of ChatGPT/Perplexity/AI Overview cited URLs
author: "Author Name"
last_updated: "YYYY-MM-DD"
---
```

Never leave unresolved `[EDITOR ACTION]`, `[TODO]`, `[INSERT ...]`, `TBD`, or `{{...}}` placeholders in any finished draft.

## 4. Mandatory QA Verification Loop

After writing or editing a draft, run the local scorer CLI and iterate automatically (up to 3 passes) until the article achieves **`80+ GREEN`** with zero unresolved `[EDITOR ACTION]` placeholders:

- **Windows:**
  ```powershell
  .venv\Scripts\python.exe cli\seo_scorer.py drafts\<slug>.md -s <stage> -i <intent>
  ```
- **macOS / Linux:**
  ```bash
  .venv/bin/python cli/seo_scorer.py drafts/<slug>.md -s <stage> -i <intent>
  ```

If the score is `YELLOW` (`50–79`) or `RED` (`<50`), address every item in `Top Action Items` and re-run the scorer until it passes `80+ GREEN`.

### Post-Writing Scorecard Summary

Whenever you finish writing and scoring an article, always include a concise scorecard in your final reply listing:
- **Final Score & Gate** (`80+ GREEN`)
- **Word Count & Site Stage**
- **Benchmarked Competitor URLs** (every valid URL from `competitor_urls` that the toolkit checked against)
