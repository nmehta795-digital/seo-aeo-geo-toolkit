# seo-aeo-geo-toolkit

A lightweight, open-source **SEO + AEO + GEO Content Toolkit** built for small-to-medium publishing workflows (<60 articles/week) on modest hardware (16 GB RAM, 250 GB SSD, <300 MB runtime RAM, ~250 MB disk footprint).

It combines:
1. **AI Writing & Optimization Skill** (`skill/seo-aeo-geo-content-writer/`) — Domain-agnostic, site-stage-adaptive workflow for Traditional SEO, Answer Engine Optimization (AEO), and Generative Engine Optimization (GEO).
2. **Python CLI Content Quality & Batch QA Engine** (`cli/seo_scorer.py`) — SurferSEO-inspired dual scoring (50 pts Traditional SEO + 50 pts AI Search Extractability) with **80+ Green / 50–79 Yellow / <50 Red** quality gates, CMS Markdown frontmatter validation, unresolved placeholder detection, CSV batch reporting, and optional Slack webhook alerts.

---

## Repository Structure

```text
seo-aeo-geo-toolkit/
├── skill/
│   └── seo-aeo-geo-content-writer/
│       ├── SKILL.md
│       └── references/
│           ├── seo-aeo-geo-framework.md
│           └── site-stage-and-qa-gate.md
├── cli/
│   ├── seo_scorer.py
│   ├── SCORE.md
│   └── requirements.txt
├── drafts/
│   └── sample_draft.md
├── cache/
│   └── .gitkeep
├── .env.example
├── .gitignore
└── README.md
```

---

## Quick Start

### 1. Create a Lightweight Virtual Environment
No PyTorch, TensorFlow, HuggingFace transformers, Playwright, or Docker required.

```bash
python -m venv .venv
# Windows PowerShell:
.venv\Scripts\Activate.ps1
# macOS/Linux:
# source .venv/bin/activate

pip install -r cli/requirements.txt
python -m spacy download en_core_web_sm
```

### 2. Configure Environment (Optional)
Copy `.env.example` to `.env` if you want Slack webhook alerts:
```bash
cp .env.example .env
```

### 3. Score a Draft or Batch Directory
```bash
# Score the included sample draft
python cli/seo_scorer.py drafts/sample_draft.md

# Batch score all drafts and export CSV
python cli/seo_scorer.py drafts/ --csv cache/batch_report.csv

# Compare against competitor URLs (cached locally in cache/)
python cli/seo_scorer.py drafts/sample_draft.md --competitor-urls https://example.com/competitor

# Enforce strict CI gate (exits 1 if any draft is RED)
python cli/seo_scorer.py drafts/ --strict
```

See [cli/SCORE.md](cli/SCORE.md) for the full 100-point rubric and [skill/seo-aeo-geo-content-writer/SKILL.md](skill/seo-aeo-geo-content-writer/SKILL.md) for the AI writing workflow.
