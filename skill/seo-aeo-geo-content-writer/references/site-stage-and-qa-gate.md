# Site-Stage Adaptation & QA Gate

## 1. Site-Stage Adaptation Matrix

Not every website can win the same keywords the same way. Adapt the content strategy to the site's current authority stage:

| Dimension | Stage 1: Zero-Authority (DR 0–15) | Stage 2: Growing (DR 16–45) | Stage 3: Established (DR 46+) |
| :--- | :--- | :--- | :--- |
| **Target Queries** | Long-tail, low-competition, high-specificity problems | Mid-tail cluster topics, "X vs Y", "best X for Y" | Head terms, broad category guides, high-volume commercial |
| **Primary Wedge** | Information gain + AEO/GEO answer capsules to win AI citations early | Topical cluster depth + comparison tables + internal link hubs | Comprehensive entity coverage + original data + brand authority |
| **Word Count Target** | 900–1,600 words (tight, zero-fluff) | 1,200–2,200 words | 1,500–3,000+ words |
| **Internal Linking** | Link to 2–3 foundational/related pages; build first mini-clusters | Link 4–6 pages across hub-and-spoke clusters | Link 5–10+ pages with strict pillar-cluster taxonomy |
| **E-E-A-T Signals** | First-hand walkthroughs, exact screenshots/configs, primary-source citations | Case studies, benchmarks, transparent methodology | Original research, expert bylines, industry-standard definitions |

---

## 2. Dual-Scoring QA Gate (Aligned with `cli/seo_scorer.py`)

Every draft is evaluated on a **0–100 composite scale** combining **Traditional SEO (50%)** and **AI Search / AEO+GEO Extractability (50%)**, plus hard hygiene checks.

### Score Bands

- **🟢 GREEN (80–100) — Publish-Ready**
  - Strong keyword placement, clean heading hierarchy, valid CMS frontmatter, zero unresolved placeholders, and high AI extractability (tables, lists, answer capsules, entities, citations).
  - Action: Proceed to CMS staging and publishing.

- **🟡 YELLOW (50–79) — Needs Targeted Revision**
  - Core topic is present, but one or more dimensions are weak (e.g., missing comparison table, weak meta description, low entity/stat density, missing FAQ block, or thin internal/external links).
  - Action: Inspect the CLI dimension breakdown, fix the lowest-scoring items, and re-run `seo_scorer.py` until Green (80+).

- **🔴 RED (<50) — Blocked**
  - Severe structural, SEO, or extractability deficits, or critical blockers such as missing/invalid frontmatter or unresolved placeholders.
  - Action: Do **not** publish. Rewrite or repair blockers before re-scoring.

### Hard Hygiene Blockers

Regardless of raw score, a draft **cannot** pass QA if it has:
1. Missing or unparseable YAML frontmatter (`title`, `description`, `slug`, `primary_keyword`).
2. Any unresolved placeholder (`[TODO]`, `[INSERT ...]`, `[TBD]`, `TBD`, `XXX`, `{{...}}`, `<placeholder>`).
3. Missing `H1` heading or fewer than 300 words of body content.
