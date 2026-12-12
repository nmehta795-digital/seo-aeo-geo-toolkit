# Dual-Scoring Rubric (`seo_scorer.py`)

`seo_scorer.py` evaluates Markdown articles on a **0–100 composite scale** modeled on SurferSEO's dual-engine approach: **Traditional SEO (50 points)** + **AI Search Extractability / AEO + GEO (50 points)**, combined with **CMS Frontmatter & Placeholder Hygiene** gates.

---

## 1. Quality Gates

| Gate | Score Range | Meaning | Action |
| :--- | :--- | :--- | :--- |
| **GREEN** | `80 – 100` | Publish-ready across SEO, AEO, GEO, and CMS hygiene | Proceed to CMS staging/publish |
| **YELLOW** | `50 – 79` | Acceptable core, but weak in specific dimensions | Fix flagged recommendations and re-score |
| **RED** | `0 – 49` | Severe structural, SEO, extractability, or hygiene issues | Blocked from publish; rewrite or fix blockers |

### Hard Hygiene Blockers
Even if the raw score is high, any of the following **hard blockers** caps the final score at **49 (RED)** until resolved:
1. Missing or invalid YAML frontmatter (`title`, `description`, `slug`, `primary_keyword`).
2. Unresolved placeholders anywhere in frontmatter or body (`[TODO]`, `[INSERT ...]`, `[TBD]`, `TBD`, `XXX`, `{{...}}`, `FIXME`).
3. Missing `H1` heading or fewer than `300` words of body content.

---

## 2. Scoring Breakdown (100 Points Total)

### Part A: Traditional SEO (50 Points)
1. **Keyword Placement (15 pts)**:
   - In YAML `title` (3 pts)
   - In YAML `description` (3 pts)
   - In YAML `slug` (2 pts)
   - In `H1` heading (3 pts)
   - In first 100 words of body (2 pts)
   - In at least one `H2` subheading (2 pts)
2. **Keyword Density & Semantic Coverage (10 pts)**:
   - Natural primary keyword density (`0.4% – 2.5%` = 5 pts; slightly low/high = partial)
   - Secondary keywords coverage or competitor TF-IDF cosine similarity via `scikit-learn` (5 pts)
3. **Structure & Site-Stage Word Count (10 pts)**:
   - Single `H1` + ≥3 `H2` headings (5 pts)
   - Word count meets site-stage target (`zero-authority`: 900+, `growing`: 1200+, `established`: 1500+) (5 pts)
4. **Internal & External Links (8 pts)**:
   - ≥2 internal/relative links (4 pts)
   - ≥2 external authoritative links (4 pts)
5. **Frontmatter Meta & Readability (7 pts)**:
   - Valid `title` (30–70 chars) and `description` (110–165 chars) (4 pts)
   - Average sentence length ≤22 words and scannable paragraphs (3 pts)

### Part B: AI Search Extractability — AEO + GEO (50 Points)
1. **Answer-First Capsules (12 pts)**:
   - Paragraphs of `30–75` words immediately following `H2`/`H3` headings (target ≥2 capsules).
2. **Structured Elements (10 pts)**:
   - At least one Markdown table (5 pts)
   - At least 2 bulleted or numbered lists (5 pts)
3. **FAQ / Q&A Readiness (8 pts)**:
   - Dedicated FAQ section or ≥3 question-format headings (`?`) with concise answers.
4. **Named Entity Density (10 pts)**:
   - Distinct named entities extracted via `spacy` (`en_core_web_sm`) — organizations, products, standards, metrics, locations (target ≥8 unique entities).
5. **Quantitative Specificity & Citations (10 pts)**:
   - Concrete numbers, percentages, ranges, or measurements (5 pts)
   - External source links / attribution phrases supporting claims (5 pts)

---

## 3. CLI Usage

```bash
# Score a single draft (reads primary_keyword & site_stage from frontmatter)
python cli/seo_scorer.py drafts/sample_draft.md

# Override keyword and site stage
python cli/seo_scorer.py drafts/sample_draft.md --keyword "local seo checklist" --stage growing

# Compare against live competitor URLs (cached in cache/)
python cli/seo_scorer.py drafts/sample_draft.md --competitor-urls https://example.com/guide

# Batch QA a directory and export CSV + Slack alert
python cli/seo_scorer.py drafts/ --csv cache/batch_report.csv --slack
```

### CSV Output Columns
`file,title,primary_keyword,site_stage,word_count,seo_score,ai_score,total_score,gate,blockers,top_recommendations`

### Slack Webhook
Set `SLACK_WEBHOOK_URL` in `.env` and pass `--slack` to post a summary block with Green/Yellow/Red counts and any blocked files.
