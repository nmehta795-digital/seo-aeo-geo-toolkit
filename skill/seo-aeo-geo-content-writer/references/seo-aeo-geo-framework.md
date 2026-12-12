# SEO + AEO + GEO Optimization Framework

This framework unifies **Traditional SEO** (ranking in SERPs), **AEO** (Answer Engine Optimization for featured snippets and voice/AI answers), and **GEO** (Generative Engine Optimization for LLM citations in ChatGPT, Perplexity, Gemini, and Google AI Overviews).

---

## 1. Traditional SEO Signals

- **Search Intent Match**: Align format (guide, comparison, checklist, definition) with what users actually expect for the query.
- **Primary Keyword Placement**:
  - YAML `title` and `H1` (ideally near the beginning)
  - YAML `description` (meta description, 120–160 chars)
  - URL `slug` (short, lowercase, hyphenated)
  - First 100 words of the body
  - At least one `H2` subheading
  - Natural distribution across the body (target ~0.5%–2.0% density; never stuff)
- **Heading Hierarchy**: Exactly one `H1` (or frontmatter `title` + body `H1`), logical `H2` → `H3` nesting without skipping levels.
- **Depth & Length**: Match topic complexity (typically 1,000–2,500+ words for comprehensive informational guides; 800+ words minimum for standard posts).
- **Links**:
  - **Internal links** (2–5+): Descriptive anchor text connecting to related cluster pages.
  - **External citations** (2–4+): Authoritative primary sources, standards bodies, official docs, or studies.
- **Readability**: Short paragraphs (2–4 sentences), varied sentence length, active voice, clear transitions.

---

## 2. Answer Engine Optimization (AEO)

- **Answer-First Capsules**: Right below major `H2` or `H3` headings—especially question headings—provide a **40–60 word** direct, standalone answer before diving into nuance.
- **Definitional Clarity**: When introducing core concepts, use crisp `"<Term> is <definition>"` phrasing so parsers can extract clean definitions.
- **Structured Lists**:
  - Use **numbered lists** for sequential steps, workflows, and rankings.
  - Use **bulleted lists** with bold lead-ins (`- **Point**: Explanation`) for features, pros/cons, and criteria.
- **Comparison Tables**: Include at least one Markdown table comparing options, thresholds, stages, or specifications. AI and snippet extractors heavily favor tabular data.
- **FAQ Block**: End with an `## Frequently Asked Questions` section containing 3–5 concise Q&A pairs (`### Question?` followed by a 2–3 sentence direct answer).

---

## 3. Generative Engine Optimization (GEO)

LLMs cite content that maximizes **information gain**, **verifiability**, and **entity clarity**:

- **Named Entity Richness**: Reference concrete tools, protocols, standards, organizations, metrics, and frameworks relevant to the domain rather than vague generalities.
- **Quantitative Specificity**: Replace vague claims ("much faster", "many users") with concrete figures, ranges, thresholds, or benchmarks ("under 300 MB RAM", "40–60 words", "80+ score").
- **Source Attribution**: Attribute claims to named studies, documentation, or observable methodologies.
- **Self-Contained Sections**: Write each `H2` section so it makes sense even if an AI retrieves only that chunk via RAG.
- **Zero Fluff**: Cut throat-clearing intros ("In today's fast-paced digital landscape..."). Every paragraph should add a fact, example, step, or decision rule.
