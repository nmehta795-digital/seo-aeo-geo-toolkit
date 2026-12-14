---
name: seo-aeo-geo-content-writer
description: Domain-agnostic, site-stage-adaptive AI writing and optimization skill for Traditional SEO, Answer Engine Optimization (AEO), and Generative Engine Optimization (GEO). Use when drafting, optimizing, or auditing articles for search engines and AI answer engines before running the local QA scorer CLI.
---

# SEO + AEO + GEO Content Writer

Write and optimize long-form articles that rank in traditional search (SEO), win featured snippets and voice/answer boxes (AEO), and get cited by LLM-powered search engines (GEO) — regardless of industry or domain authority.

## Core Principles

1. **Dual-Engine Optimization**: Every article must satisfy both classic lexical/structural SEO signals and AI-extractability (concise answer capsules, named entities, structured tables, verifiable facts).
2. **Site-Stage Adaptation**: Adapt topic scope, keyword competitiveness, internal-linking strategy, and E-E-A-T depth to the target site's authority stage (Zero-Authority, Growing, or Established).
3. **Zero-Placeholder Hygiene**: Never leave unresolved placeholders (`[TODO]`, `[INSERT ...]`, `TBD`, `{{...}}`, `XXX`) or incomplete CMS frontmatter in a finished draft.
4. **Gate-Verified Output**: Every draft must be scored with `cli/seo_scorer.py` and target **80+ (Green)** before publishing.

## Workflow: Two-Turn "Ideate -> Pick -> Auto-Write & Auto-Score"

Whenever a user gives a broad seed keyword or topic idea without a finalized title, enforce this two-turn workflow:

### Turn 1 — Intent + Topic Ideation & Stage Check (Pause for Approval)
**MANDATORY HARD STOP — DO NOT WRITE THE ARTICLE YET:** Whenever a user gives a primary keyword or topic request without explicitly stating both a finalized title AND an approved intent, you MUST stop after Turn 1 and wait for the user's reply before generating any article draft.

In Turn 1, always present:
- **Question 1 — Content Intent:** Ask the user to pick:
  1. `Informational Blog/Guide` (`informational` — default for `thursd.com`)
  2. `Commercial Review/Listicle` (`commercial-review`)
  3. `Commercial Service Page` (`service-page`)
  4. `E-Commerce Product/Category Page` (`product-page`)
- **Question 2 — Topic Angle (3 Options):** Show 3 distinct, high-potential article angles for the primary keyword. For each option, show:
  - **Proposed H1 / SEO Title** (`<= 60 chars`)
  - **Target Search & AI Intent** (who is searching and what problem it solves)
  - **Recommended Site Stage** (`established` for `thursd.com`, `growing`, or `zero-authority`)
- **Question 3 — Optional Competitor / AI-Cited URLs:** Output **3 Suggested AI Search Prompts** the writer can paste into free Perplexity or ChatGPT Search to grab top cited URLs, and invite them to paste any specific competitor or AI-cited URLs they want benchmarked before drafting:
  *"Paste any URLs ChatGPT or Perplexity cited if you want me to reverse-engineer and out-rank them."*

Stop and wait for the user's reply before drafting.

### Turn 2 — Autonomous Drafting, Scoring & Self-Correction to 80+ GREEN
Once the user picks an option:
1. **Draft & Save**: Generate the complete Markdown article following all SEO/AEO/GEO rules (valid YAML frontmatter including `intent: <chosen_intent>` and, if the user provided cited URLs, `ai_cited_urls:` listing them; 40–60 word Answer Capsules under H2s; Markdown comparison table; FAQ section with clean question headings; and concrete metrics) and save it to `drafts/<slug>.md`.
2. **Auto-Score**: Automatically run the local scorer CLI in the terminal (passing `-c <cited_urls>` if provided outside frontmatter):
   - Windows: `.venv\Scripts\python.exe cli\seo_scorer.py drafts\<slug>.md -s <stage> -i <intent>`
   - macOS / Linux: `.venv/bin/python cli/seo_scorer.py drafts/<slug>.md -s <stage> -i <intent>`
3. **Self-Correct to 80+ GREEN**: If the score is below `80` (`YELLOW` or `RED`), automatically revise `drafts/<slug>.md` to fix every item in `Top Action Items` and re-run `seo_scorer.py` (up to 3 passes) until it hits **80+ GREEN**.
4. **Deliver**: Present the **final scorecard (Final Score & Gate `80+ GREEN`, Word Count & Site Stage, Intent, and Benchmarked Competitor URLs from `competitor_urls`)** first, followed by the **complete finished Markdown article** (or file path) ready for CMS upload.

### Step 1: Intake & Site-Stage Classification
Collect or confirm:
- **Primary Keyword** and **2–5 Secondary/Semantic Keywords**
- **Target Audience & Search Intent** (informational, commercial investigation, comparison, how-to)
- **Site Authority Stage** (see [site-stage-and-qa-gate.md](references/site-stage-and-qa-gate.md)):
  - *Stage 1 (Zero-Authority / DR 0–15)*: Focus on ultra-specific long-tail queries, high information gain, and direct answer capsules to earn AI citations without high domain authority.
  - *Stage 2 (Growing / DR 16–45)*: Build hub-and-spoke clusters, comparison tables, and strong internal link bridges.
  - *Stage 3 (Established / DR 46+)*: Target competitive head terms, comprehensive entity coverage, and authoritative synthesis.

### Step 2: Outline & Extractable Architecture
Before writing prose, design a scannable structure:
- **H1**: Clear, compelling title containing the primary keyword.
- **Intro (≤120 words)**: Hook + problem + thesis + primary keyword naturally in the first 100 words.
- **H2 / H3 Hierarchy**: Use question-based or intent-mapped headings where appropriate.
- **Answer Capsules**: Immediately after key H2/H3s, write a **40–60 word** self-contained, factual answer before elaborating.
- **Structured Elements**: Include at least one Markdown comparison/summary table and bulleted/numbered lists for scannability.
- **FAQ Section**: 3–5 concise Q&A pairs targeting People Also Ask (PAA) and conversational AI prompts.

### Step 3: Draft with the SEO + AEO + GEO Framework
Follow the full checklist in [seo-aeo-geo-framework.md](references/seo-aeo-geo-framework.md):
- **SEO**: Keyword in title, slug, meta description, H1, intro, and ≥1 H2; natural density (no stuffing); descriptive anchor text for internal/external links; readable sentence length.
- **AEO**: Direct, front-loaded answers; clear definitions ("X is..."); step-by-step numbered lists for processes.
- **GEO**: Specific numbers, percentages, timeframes, or benchmarks; named entities (tools, standards, organizations, concepts); authoritative citations; zero fluff or vague filler.

### Step 4: CMS Markdown Frontmatter & Hygiene
Every draft must start with valid YAML frontmatter containing:
```yaml
---
title: "Compelling SEO Title (50-65 chars)"
description: "Clear meta description with primary keyword (140-160 chars)."
slug: "url-friendly-primary-keyword-slug"
primary_keyword: "exact primary keyword"
secondary_keywords:
  - "secondary term one"
  - "secondary term two"
site_stage: "zero-authority" # zero-authority | growing | established
intent: "informational" # informational | commercial-review | service-page | product-page
ai_cited_urls: [] # optional list of ChatGPT/Perplexity/AI Overview cited URLs
author: "Author Name"
date: "YYYY-MM-DD"
---
```
Ensure **zero** unresolved placeholders remain in frontmatter or body.

### Step 5: Run Local QA Gate
Run the local scorer CLI on the draft:
```bash
python cli/seo_scorer.py drafts/your_article.md --keyword "exact primary keyword"
```
Interpret the result using [site-stage-and-qa-gate.md](references/site-stage-and-qa-gate.md):
- **Green (80–100)**: Ready for CMS staging/publishing.
- **Yellow (50–79)**: Revise weak dimensions (Traditional SEO, AI Extractability/GEO, Structure, or Frontmatter) and re-score.
- **Red (<50)**: Do not publish; restructure and rewrite.

#### Offline Agent Sandbox Handling (`benchmark_verified: false`)
If the agent's terminal sandbox blocks outbound network requests, `seo_scorer.py` will return `"benchmark_verified": false` and cap `seo_score` at `30/50` (`79/100 YELLOW` max). In that case:
1. Compute the **Uncapped Score** (`sum(breakdown.seo.values()) + ai_score`, e.g., `50 + 50 = 100/100`) and clearly report it as passing when `>= 80` with `0` blockers.
2. Give the user the one-line local PowerShell command to verify against live competitors from their own terminal:
   ```powershell
   .venv\Scripts\python.exe cli\seo_scorer.py drafts\<slug>.md -s <stage> -i <intent>
   ```

#### Post-Writing Scorecard Summary
Whenever you finish writing and scoring an article, always include a concise scorecard in your final reply listing:
- **Final Score & Gate** (`80+ GREEN`, or Uncapped Score if offline)
- **Word Count & Site Stage**
- **Benchmarked Competitor URLs** (every valid URL from `competitor_urls` that the toolkit checked against)

## References
- [SEO + AEO + GEO Framework](references/seo-aeo-geo-framework.md)
- [Site-Stage Adaptation & QA Gate](references/site-stage-and-qa-gate.md)
