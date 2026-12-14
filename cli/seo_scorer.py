#!/usr/bin/env python3
"""Lightweight SEO + AEO + GEO Content Quality & Batch QA Engine.

Evaluates Markdown drafts on a 0-100 dual-scoring scale:
  - Traditional SEO (50 pts)
  - AI Search Extractability / AEO + GEO (50 pts)
Enforces 80+ Green / 50-79 Yellow / <50 Red quality gates, CMS frontmatter
validation, unresolved placeholder detection, CSV batch reporting, and
optional Slack webhook alerts.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import os
import re
import sys
import time
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any
from urllib.parse import parse_qsl, urlencode, urlparse, urlunparse

import httpx
import trafilatura
import yaml
from bs4 import BeautifulSoup
from dotenv import load_dotenv
from rich import box
from rich.console import Console
from rich.panel import Panel
from rich.table import Table
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity

try:
    import spacy
except ImportError:  # pragma: no cover
    spacy = None

SITE_STAGE_WORD_TARGETS = {
    "zero-authority": 900,
    "growing": 1200,
    "established": 1500,
}

VALID_INTENTS = ("informational", "commercial-review", "service-page", "product-page")
INTENT_DRAFT_WORD_TARGETS = {
    "service-page": 500,
    "product-page": 300,
}
INTENT_MIN_COMPETITOR_WORDS = {
    "informational": 600,
    "commercial-review": 400,
    "service-page": 500,
    "product-page": 300,
}
COMMERCIAL_PATH_SEGMENTS = (
    "/product/",
    "/products/",
    "/shop/",
    "/collections/",
    "/category/",
    "/cart/",
    "/pricing/",
    "/services/",
    "/service/",
    "/contact/",
    "/quote/",
    "/agency/",
    "/hire/",
)
TRANSACTIONAL_TITLE_PREFIXES = ("buy ", "shop ", "hire ", "order ", "pricing", "get a quote")

BLOCKED_EDITORIAL_DOMAINS = (
    "facebook.com",
    "fb.com",
    "instagram.com",
    "youtube.com",
    "youtu.be",
    "tiktok.com",
    "x.com",
    "twitter.com",
    "linkedin.com",
    "threads.net",
    "tumblr.com",
    "snapchat.com",
    "reddit.com",
    "quora.com",
    "stackexchange.com",
    "stackoverflow.com",
    "quizlet.com",
    "chegg.com",
    "coursehero.com",
    "scribd.com",
    "slideshare.net",
    "studocu.com",
    "googleadservices.com",
    "doubleclick.net",
)

TRACKING_QUERY_PARAMS = {
    "srsltid",
    "utm_source",
    "utm_medium",
    "utm_campaign",
    "utm_term",
    "utm_content",
    "fbclid",
    "gclid",
}

TARGET_COMPETITORS = 5
MIN_COMPETITOR_WORDS = 250
SERPER_NUM_RESULTS = 20
CACHE_TTL_SECONDS = 7 * 24 * 60 * 60

CHROME_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/131.0.0.0 Safari/537.36"
    ),
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,image/avif,image/webp,*/*;q=0.8",
    "Accept-Language": "en-US,en;q=0.9",
    "Referer": "https://www.google.com/",
    "Upgrade-Insecure-Requests": "1",
}

REQUIRED_FRONTMATTER_KEYS = ("title", "description", "slug", "primary_keyword")

PLACEHOLDER_PATTERNS = [
    re.compile(r"\[TODO[^\]]*\]", re.IGNORECASE),
    re.compile(r"\[INSERT[^\]]*\]", re.IGNORECASE),
    re.compile(r"\[TBD[^\]]*\]", re.IGNORECASE),
    re.compile(r"\bTBD\b"),
    re.compile(r"\bXXX\b"),
    re.compile(r"\bFIXME\b"),
    re.compile(r"\{\{[^}]+\}\}"),
    re.compile(r"<placeholder[^>]*>", re.IGNORECASE),
]

_NLP_MODEL: Any = None
_NLP_CHECKED = False


@dataclass
class ParsedDocument:
    """Structured representation of a Markdown article."""

    frontmatter: dict[str, Any]
    frontmatter_valid: bool
    body: str
    plain_text: str
    words: list[str]
    headings: list[tuple[int, str, int]]  # (level, text, line_index)
    paragraphs: list[str]
    tables_count: int
    lists_count: int
    internal_links: list[str]
    external_links: list[str]
    answer_capsules: int


@dataclass
class CompetitorFetchResult:
    """Result of fetching and extracting a single competitor URL."""

    url: str
    domain: str
    text: str
    word_count: int
    page_title: str = ""
    status_code: int | None = None
    error_reason: str = ""
    via_jina: bool = False

    @property
    def ok(self) -> bool:
        return self.word_count >= MIN_COMPETITOR_WORDS


@dataclass
class CompetitorBenchmark:
    """Aggregated valid competitor texts and fetch metadata."""

    texts: list[str]
    valid_count: int
    target_count: int
    domains: list[str] = field(default_factory=list)
    competitor_urls: list[dict[str, Any]] = field(default_factory=list)
    serp_snippet_urls: list[str] = field(default_factory=list)
    paa_questions: list[dict[str, str]] = field(default_factory=list)
    related_searches: list[str] = field(default_factory=list)
    used_serp_fallback: bool = False
    benchmark_mode: str = "unverified"


@dataclass
class ScoreResult:
    """Evaluation output for a single Markdown draft."""

    file: str
    title: str
    primary_keyword: str
    site_stage: str
    intent: str
    word_count: int
    seo_score: int
    ai_score: int
    total_score: int
    gate: str
    competitors_valid: int = 0
    competitors_target: int = TARGET_COMPETITORS
    benchmark_verified: bool = False
    benchmark_mode: str = "unverified"
    used_serp_fallback: bool = False
    competitor_urls: list[dict[str, Any]] = field(default_factory=list)
    serp_snippet_urls: list[str] = field(default_factory=list)
    paa_questions: list[dict[str, Any]] = field(default_factory=list)
    related_searches: list[str] = field(default_factory=list)
    blockers: list[str] = field(default_factory=list)
    recommendations: list[str] = field(default_factory=list)
    breakdown: dict[str, Any] = field(default_factory=dict)


def get_spacy_model() -> Any:
    """Lazy-load en_core_web_sm once per process, returning None if unavailable."""
    global _NLP_MODEL, _NLP_CHECKED
    if _NLP_CHECKED:
        return _NLP_MODEL
    _NLP_CHECKED = True
    if spacy is None:
        return None
    try:
        _NLP_MODEL = spacy.load("en_core_web_sm", disable=["parser", "lemmatizer"])
    except OSError:
        _NLP_MODEL = None
    return _NLP_MODEL


def strip_markdown(text: str) -> str:
    """Convert Markdown body to clean plain text for NLP and readability checks."""
    cleaned = re.sub(r"```[\s\S]*?```", " ", text)
    cleaned = re.sub(r"`[^`]+`", " ", cleaned)
    cleaned = re.sub(r"!\[[^\]]*\]\([^)]+\)", " ", cleaned)
    cleaned = re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", cleaned)
    cleaned = re.sub(r"^#{1,6}\s+", "", cleaned, flags=re.MULTILINE)
    cleaned = re.sub(r"^\|.*\|$", " ", cleaned, flags=re.MULTILINE)
    cleaned = re.sub(r"[*_~>-]", " ", cleaned)
    return re.sub(r"\s+", " ", cleaned).strip()


def parse_markdown(raw_text: str) -> ParsedDocument:
    """Parse YAML frontmatter and Markdown structural elements."""
    frontmatter: dict[str, Any] = {}
    frontmatter_valid = False
    body = raw_text

    fm_match = re.match(r"^---\s*\r?\n([\s\S]*?)\r?\n---\s*\r?\n?", raw_text)
    if fm_match:
        try:
            loaded = yaml.safe_load(fm_match.group(1))
            if isinstance(loaded, dict):
                frontmatter = loaded
                frontmatter_valid = True
        except yaml.YAMLError:
            frontmatter_valid = False
        body = raw_text[fm_match.end() :]

    lines = body.splitlines()
    headings: list[tuple[int, str, int]] = []
    tables_count = 0
    lists_count = 0
    in_table = False
    in_list = False
    in_code_block = False

    for idx, line in enumerate(lines):
        stripped = line.strip()
        if stripped.startswith("```"):
            in_code_block = not in_code_block
            continue
        if in_code_block:
            continue

        h_match = re.match(r"^(#{1,6})\s+(.+)$", stripped)
        if h_match:
            clean_heading = h_match.group(2).strip().strip("*_").strip()
            headings.append((len(h_match.group(1)), clean_heading, idx))
            in_table = False
            in_list = False
            continue

        if re.match(r"^\|.+\|$", stripped):
            if not in_table and re.search(r"\|\s*:?-{3,}", stripped):
                tables_count += 1
                in_table = True
            continue
        in_table = False

        if re.match(r"^([-*+]|\d+\.)\s+", stripped):
            if not in_list:
                lists_count += 1
                in_list = True
            continue
        if not stripped:
            in_list = False

    # Extract paragraphs and answer capsules (30-75 words right after H2/H3)
    paragraphs: list[str] = []
    answer_capsules = 0
    heading_lines = {idx for _, _, idx in headings}

    current_para: list[str] = []
    last_block_was_subheading = False
    in_code_block = False

    def flush_para() -> None:
        nonlocal answer_capsules, last_block_was_subheading
        if not current_para:
            return
        para_text = strip_markdown(" ".join(current_para))
        if para_text:
            paragraphs.append(para_text)
            wc = len(para_text.split())
            if last_block_was_subheading and 30 <= wc <= 75:
                answer_capsules += 1
        current_para.clear()
        last_block_was_subheading = False

    for idx, line in enumerate(lines):
        stripped = line.strip()
        if stripped.startswith("```"):
            flush_para()
            in_code_block = not in_code_block
            continue
        if in_code_block:
            continue
        if idx in heading_lines:
            flush_para()
            level = next(lvl for lvl, _, h_idx in headings if h_idx == idx)
            last_block_was_subheading = level in (2, 3)
            continue
        if not stripped or stripped.startswith("|") or re.match(r"^([-*+]|\d+\.)\s+", stripped):
            flush_para()
            continue
        current_para.append(stripped)
    flush_para()

    # Links
    all_links = re.findall(r"(?<!!)\[[^\]]+\]\(([^)\s]+)", body)
    internal_links = [lnk for lnk in all_links if not lnk.startswith(("http://", "https://"))]
    external_links = [lnk for lnk in all_links if lnk.startswith(("http://", "https://"))]

    plain_text = strip_markdown(body)
    words = re.findall(r"\b[\w'-]+\b", plain_text.lower())

    return ParsedDocument(
        frontmatter=frontmatter,
        frontmatter_valid=frontmatter_valid,
        body=body,
        plain_text=plain_text,
        words=words,
        headings=headings,
        paragraphs=paragraphs,
        tables_count=tables_count,
        lists_count=lists_count,
        internal_links=internal_links,
        external_links=external_links,
        answer_capsules=answer_capsules,
    )


def check_hygiene(raw_text: str, doc: ParsedDocument) -> list[str]:
    """Detect hard-fail blockers: missing frontmatter, unresolved placeholders, thin body."""
    blockers: list[str] = []

    if not doc.frontmatter_valid:
        blockers.append("Missing or invalid YAML frontmatter")
    else:
        missing_keys = [k for k in REQUIRED_FRONTMATTER_KEYS if not str(doc.frontmatter.get(k, "")).strip()]
        if missing_keys:
            blockers.append(f"Missing frontmatter keys: {', '.join(missing_keys)}")

    found_placeholders: list[str] = []
    for pattern in PLACEHOLDER_PATTERNS:
        matches = pattern.findall(raw_text)
        found_placeholders.extend(matches[:2])
    if found_placeholders:
        sample = ", ".join(dict.fromkeys(found_placeholders))
        blockers.append(f"Unresolved placeholders detected: {sample}")

    h1_count = sum(1 for lvl, _, _ in doc.headings if lvl == 1)
    if h1_count == 0:
        blockers.append("Missing H1 heading in Markdown body")
    if len(doc.words) < 300:
        blockers.append(f"Thin content ({len(doc.words)} words; minimum 300 required)")

    return blockers


def extract_domain(url: str) -> str:
    """Return normalized lowercase domain without www. prefix."""
    return urlparse(url).netloc.lower().split(":")[0].removeprefix("www.")


def clean_competitor_url(url: str) -> str:
    """Strip noisy tracking query parameters (srsltid, utm_*, fbclid, gclid) from a URL."""
    parsed = urlparse(url.strip())
    if not parsed.query:
        return url.strip()
    kept_params = [
        (k, v)
        for k, v in parse_qsl(parsed.query, keep_blank_values=True)
        if k.lower() not in TRACKING_QUERY_PARAMS and not k.lower().startswith("utm_")
    ]
    return urlunparse(parsed._replace(query=urlencode(kept_params)))


def is_blocked_editorial_domain(url: str) -> bool:
    """Return True if URL belongs to social media, forums/Q&A, or flashcard/UGC repositories."""
    host = extract_domain(url)
    if not host:
        return False
    if "pinterest." in host:
        return True
    return any(host == dom or host.endswith(f".{dom}") for dom in BLOCKED_EDITORIAL_DOMAINS)


def _extract_clean_text(html: str) -> str:
    """Extract main readable text from HTML using trafilatura with BS4 fallback."""
    extracted = trafilatura.extract(html, include_comments=False, include_tables=True) or ""
    if not extracted:
        soup = BeautifulSoup(html, "html.parser")
        for tag in soup(["script", "style", "nav", "footer", "header"]):
            tag.decompose()
        extracted = soup.get_text(" ", strip=True)
    return extracted.strip()


def _extract_page_title(html: str) -> str:
    """Extract HTML <title> text if present."""
    soup = BeautifulSoup(html, "html.parser")
    if soup.title and soup.title.string:
        return soup.title.string.strip()
    return ""


def check_url_intent(
    url: str,
    intent: str,
    page_title: str = "",
    word_count: int | None = None,
) -> str | None:
    """Return a rejection reason if URL/page violates the target Content Intent, else None."""
    path = urlparse(url).path.lower()
    is_root = path in ("", "/")

    if intent in ("informational", "commercial-review") and is_blocked_editorial_domain(url):
        return "social/non-editorial domain"

    if intent == "informational":
        if is_root:
            return "homepage"
        if any(seg in path for seg in COMMERCIAL_PATH_SEGMENTS):
            return "non-article page"
        title_lower = page_title.strip().lower()
        if title_lower and title_lower.startswith(TRANSACTIONAL_TITLE_PREFIXES):
            return "non-article page"
    elif intent == "commercial-review":
        if is_root:
            return "homepage"
        if "/cart/" in path or "/checkout/" in path:
            return "non-article page"
    elif intent in ("service-page", "product-page"):
        if "/cart/" in path or "/checkout/" in path:
            return "non-article page"

    if word_count is not None:
        min_words = INTENT_MIN_COMPETITOR_WORDS.get(intent, 600)
        if word_count < min_words:
            return f"thin ({word_count} words < {min_words})"

    return None


def _read_url_cache(cache_dir: Path, url: str) -> CompetitorFetchResult | None:
    """Read a valid 7-day cached competitor extraction from cache/*.json."""
    url_hash = hashlib.sha256(url.encode("utf-8")).hexdigest()[:16]
    json_cache = cache_dir / f"comp_{url_hash}.json"
    if json_cache.exists():
        try:
            payload = json.loads(json_cache.read_text(encoding="utf-8", errors="ignore"))
            if time.time() - float(payload.get("cached_at", 0)) <= CACHE_TTL_SECONDS:
                text = str(payload.get("text", "")).strip()
                wc = int(payload.get("word_count", len(text.split())))
                if wc >= MIN_COMPETITOR_WORDS:
                    return CompetitorFetchResult(
                        url=str(payload.get("url", url)),
                        domain=str(payload.get("domain", extract_domain(url))),
                        text=text,
                        word_count=wc,
                        page_title=str(payload.get("page_title", "")),
                        status_code=200,
                    )
        except (ValueError, TypeError, OSError):
            pass
    return None


def _write_url_cache(
    cache_dir: Path,
    url: str,
    domain: str,
    text: str,
    word_count: int,
    page_title: str = "",
) -> None:
    """Persist competitor extraction and metadata to 7-day cache/*.json."""
    cache_dir.mkdir(parents=True, exist_ok=True)
    url_hash = hashlib.sha256(url.encode("utf-8")).hexdigest()[:16]
    json_cache = cache_dir / f"comp_{url_hash}.json"
    payload = {
        "url": url,
        "domain": domain,
        "page_title": page_title,
        "word_count": word_count,
        "cached_at": time.time(),
        "text": text,
    }
    json_cache.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")


def fetch_via_jina(url: str, cache_dir: Path) -> CompetitorFetchResult:
    """Fallback fetch via https://r.jina.ai/<url> with a 12s timeout."""
    domain = extract_domain(url)
    jina_url = f"https://r.jina.ai/{url}"
    try:
        resp = httpx.get(
            jina_url,
            timeout=12.0,
            follow_redirects=True,
            headers={"User-Agent": CHROME_HEADERS["User-Agent"], "Accept": "text/plain,text/markdown,*/*"},
        )
        if resp.status_code in (403, 429) or resp.status_code >= 400:
            return CompetitorFetchResult(
                url=url,
                domain=domain,
                text="",
                word_count=0,
                status_code=resp.status_code,
                error_reason=f"Jina {resp.status_code}",
                via_jina=True,
            )
        text = resp.text.strip()
        wc = len(text.split())
        if wc < MIN_COMPETITOR_WORDS:
            return CompetitorFetchResult(
                url=url,
                domain=domain,
                text="",
                word_count=wc,
                status_code=resp.status_code,
                error_reason=f"thin ({wc} words via Jina)",
                via_jina=True,
            )
        _write_url_cache(cache_dir, url, domain, text, wc)
        return CompetitorFetchResult(
            url=url,
            domain=domain,
            text=text,
            word_count=wc,
            status_code=resp.status_code,
            via_jina=True,
        )
    except httpx.TimeoutException:
        return CompetitorFetchResult(url=url, domain=domain, text="", word_count=0, error_reason="Jina timeout", via_jina=True)
    except httpx.HTTPError as exc:
        return CompetitorFetchResult(url=url, domain=domain, text="", word_count=0, error_reason=f"Jina error ({type(exc).__name__})", via_jina=True)


def fetch_competitor_text(url: str, cache_dir: Path, try_jina_on_403: bool = False) -> CompetitorFetchResult:
    """Fetch and extract clean text from a competitor URL with Chrome headers and caching."""
    cache_dir.mkdir(parents=True, exist_ok=True)
    domain = extract_domain(url)
    cached_res = _read_url_cache(cache_dir, url)
    if cached_res is not None:
        return cached_res

    try:
        resp = httpx.get(
            url,
            timeout=15.0,
            follow_redirects=True,
            headers=CHROME_HEADERS,
        )
        if resp.status_code == 403:
            if try_jina_on_403:
                jina_res = fetch_via_jina(url, cache_dir)
                if jina_res.ok:
                    return jina_res
            return CompetitorFetchResult(
                url=url,
                domain=domain,
                text="",
                word_count=0,
                status_code=403,
                error_reason="403",
            )
        if resp.status_code == 429:
            return CompetitorFetchResult(
                url=url,
                domain=domain,
                text="",
                word_count=0,
                status_code=429,
                error_reason="429",
            )
        resp.raise_for_status()
        html = resp.text
    except httpx.TimeoutException:
        return CompetitorFetchResult(url=url, domain=domain, text="", word_count=0, error_reason="timeout")
    except httpx.HTTPStatusError as exc:
        return CompetitorFetchResult(
            url=url,
            domain=domain,
            text="",
            word_count=0,
            status_code=exc.response.status_code,
            error_reason=str(exc.response.status_code),
        )
    except httpx.HTTPError as exc:
        return CompetitorFetchResult(url=url, domain=domain, text="", word_count=0, error_reason=type(exc).__name__)

    extracted = _extract_clean_text(html)
    page_title = _extract_page_title(html)
    wc = len(extracted.split())
    if wc < MIN_COMPETITOR_WORDS:
        return CompetitorFetchResult(
            url=url,
            domain=domain,
            text="",
            word_count=wc,
            page_title=page_title,
            status_code=resp.status_code,
            error_reason=f"thin ({wc} words)",
        )

    _write_url_cache(cache_dir, url, domain, extracted, wc, page_title=page_title)
    return CompetitorFetchResult(
        url=url,
        domain=domain,
        text=extracted,
        word_count=wc,
        page_title=page_title,
        status_code=resp.status_code,
    )


def fetch_serper_data(
    keyword: str, api_key: str, num: int = SERPER_NUM_RESULTS
) -> tuple[list[str], list[str], list[dict[str, str]], list[str]]:
    """Query Serper.dev Google Search API for organic URLs, fallback snippets, PAA, and related searches."""
    if not keyword.strip() or not api_key.strip():
        return [], [], [], []
    try:
        resp = httpx.post(
            "https://google.serper.dev/search",
            headers={"X-API-KEY": api_key.strip(), "Content-Type": "application/json"},
            json={"q": keyword.strip(), "num": num},
            timeout=15.0,
        )
        resp.raise_for_status()
        data = resp.json()
        urls = [item["link"] for item in data.get("organic", []) if isinstance(item, dict) and item.get("link")]
        fallback_parts: list[str] = []
        for item in data.get("organic", []):
            if not isinstance(item, dict):
                continue
            title = str(item.get("title", "")).strip()
            snippet = str(item.get("snippet", "")).strip()
            combined = f"{title}. {snippet}".strip(" .")
            if combined:
                fallback_parts.append(combined)

        paa_questions: list[dict[str, str]] = []
        for paa in data.get("peopleAlsoAsk", []):
            if not isinstance(paa, dict):
                continue
            question = str(paa.get("question", "")).strip()
            snippet = str(paa.get("snippet", "")).strip()
            title = str(paa.get("title", "")).strip()
            if question:
                paa_questions.append({"question": question, "snippet": snippet})
            combined = " ".join(p for p in (question, title, snippet) if p).strip()
            if combined:
                fallback_parts.append(combined)

        related_searches: list[str] = []
        for rel in data.get("relatedSearches", []):
            if isinstance(rel, dict) and rel.get("query"):
                q = str(rel["query"]).strip()
                if q:
                    related_searches.append(q)

        return urls, fallback_parts, paa_questions, related_searches
    except (httpx.HTTPError, ValueError):
        return [], [], [], []


def _process_serp_candidates(
    serp_urls: list[str],
    intent: str,
    cache_dir: Path,
    console: Console,
    quiet: bool,
    seen_domains: set[str],
    valid_domains: list[str],
    valid_texts: list[str],
    competitor_urls: list[dict[str, Any]],
    serper_filtered_urls: list[str],
    seen_filtered_domains: set[str],
) -> None:
    """Filter and fetch SERP candidate URLs until TARGET_COMPETITORS are collected."""
    for raw_url in serp_urls:
        url = clean_competitor_url(raw_url)
        domain = extract_domain(url)
        if not domain:
            continue
        pre_reject = check_url_intent(url, intent)
        if pre_reject:
            if len(valid_texts) < TARGET_COMPETITORS and domain not in seen_domains and not quiet:
                console.print(f"[dim]Skipped {pre_reject}: {domain} -> trying next SERP result[/dim]")
            continue

        if domain not in seen_filtered_domains:
            seen_filtered_domains.add(domain)
            serper_filtered_urls.append(url)

        if len(valid_texts) >= TARGET_COMPETITORS or domain in seen_domains:
            continue

        res = fetch_competitor_text(url, cache_dir, try_jina_on_403=False)
        if not res.ok:
            if not quiet:
                console.print(f"[dim]Skipped {res.error_reason}: {domain} -> trying next SERP result[/dim]")
            continue
        post_reject = check_url_intent(url, intent, page_title=res.page_title, word_count=res.word_count)
        if post_reject:
            if not quiet:
                console.print(f"[dim]Skipped {post_reject}: {domain} -> trying next SERP result[/dim]")
            continue
        seen_domains.add(domain)
        valid_domains.append(domain)
        valid_texts.append(res.text)
        competitor_urls.append({"url": res.url, "word_count": res.word_count})


def collect_competitors(
    manual_urls: list[str],
    target_keyword: str,
    cache_dir: Path,
    console: Console,
    quiet: bool = False,
    intent: str = "informational",
    cited_urls: list[str] | None = None,
) -> CompetitorBenchmark:
    """Collect up to 5 valid distinct competitor domains + AI-cited URLs with intent filtering and 7-day cache."""
    cited_list = [u.strip() for u in (cited_urls or []) if u and u.strip()]
    cache_dir.mkdir(parents=True, exist_ok=True)
    serp_cache_key = hashlib.sha256(
        f"{','.join(manual_urls)}::{','.join(cited_list)}::{target_keyword.strip().lower()}::{intent}".encode("utf-8")
    ).hexdigest()[:16]
    serp_cache_file = cache_dir / f"benchmark_{serp_cache_key}.json"
    if not manual_urls and serp_cache_file.exists():
        try:
            cached = json.loads(serp_cache_file.read_text(encoding="utf-8", errors="ignore"))
            if time.time() - float(cached.get("cached_at", 0)) <= CACHE_TTL_SECONDS:
                entries = cached.get("competitor_urls", [])
                texts: list[str] = []
                valid_entries: list[dict[str, Any]] = []
                for entry in entries:
                    u = str(entry.get("url", ""))
                    src = str(entry.get("source", "serp"))
                    if u:
                        res = _read_url_cache(cache_dir, u)
                        if res is not None and (
                            src == "ai_cited"
                            or not check_url_intent(res.url, intent, page_title=res.page_title, word_count=res.word_count)
                        ):
                            texts.append(res.text)
                            valid_entries.append({"url": res.url, "word_count": res.word_count, "source": src})
                if len(valid_entries) >= 2:
                    return CompetitorBenchmark(
                        texts=texts,
                        valid_count=len(valid_entries),
                        target_count=int(cached.get("target_count", TARGET_COMPETITORS)),
                        domains=[extract_domain(e["url"]) for e in valid_entries],
                        competitor_urls=valid_entries,
                        serp_snippet_urls=cached.get("serp_snippet_urls", []),
                        paa_questions=cached.get("paa_questions", []),
                        related_searches=cached.get("related_searches", []),
                        used_serp_fallback=bool(cached.get("used_serp_fallback", False)),
                        benchmark_mode=str(cached.get("benchmark_mode", "full-text")),
                    )
                cached_fallback = str(cached.get("fallback_corpus", "")).strip()
                cached_snippet_urls = cached.get("serp_snippet_urls", [])
                if cached.get("benchmark_mode") == "serp-snippets" and cached_fallback and len(cached_snippet_urls) >= 3:
                    return CompetitorBenchmark(
                        texts=[*texts, cached_fallback],
                        valid_count=len(valid_entries),
                        target_count=int(cached.get("target_count", TARGET_COMPETITORS)),
                        domains=[extract_domain(u) for u in cached_snippet_urls],
                        competitor_urls=valid_entries,
                        serp_snippet_urls=cached_snippet_urls,
                        paa_questions=cached.get("paa_questions", []),
                        related_searches=cached.get("related_searches", []),
                        used_serp_fallback=True,
                        benchmark_mode="serp-snippets",
                    )
        except (ValueError, TypeError, OSError):
            pass

    valid_texts: list[str] = []
    seen_domains: set[str] = set()
    valid_domains: list[str] = []
    competitor_urls: list[dict[str, Any]] = []
    serper_filtered_urls: list[str] = []
    seen_filtered_domains: set[str] = set()

    for raw_url in cited_list:
        url = clean_competitor_url(raw_url)
        domain = extract_domain(url)
        if not domain or domain in seen_domains:
            continue
        res = fetch_competitor_text(url, cache_dir, try_jina_on_403=True)
        if res.ok:
            seen_domains.add(domain)
            valid_domains.append(domain)
            valid_texts.append(res.text)
            competitor_urls.append({"url": res.url, "word_count": res.word_count, "source": "ai_cited"})
        elif not quiet:
            console.print(f"[dim]Skipped AI-cited ({res.error_reason}): {domain}[/dim]")

    for raw_url in manual_urls:
        url = clean_competitor_url(raw_url)
        domain = extract_domain(url)
        if not domain or domain in seen_domains:
            continue
        res = fetch_competitor_text(url, cache_dir, try_jina_on_403=True)
        if res.ok:
            seen_domains.add(domain)
            valid_domains.append(domain)
            valid_texts.append(res.text)
            competitor_urls.append({"url": res.url, "word_count": res.word_count, "source": "manual"})
        elif not quiet:
            console.print(f"[dim]Skipped {res.error_reason}: {domain}[/dim]")

    serper_key = os.getenv("SERPER_API_KEY", "").strip()
    serper_used = False
    serp_fallback_parts: list[str] = []
    paa_questions: list[dict[str, str]] = []
    related_searches: list[str] = []
    should_query_serp = bool(serper_key and target_keyword.strip()) and (
        not manual_urls or len(valid_texts) < 3
    )

    if should_query_serp:
        serper_used = True
        serp_urls, serp_fallback_parts, paa_questions, related_searches = fetch_serper_data(
            target_keyword, serper_key, num=SERPER_NUM_RESULTS
        )
        _process_serp_candidates(
            serp_urls,
            intent,
            cache_dir,
            console,
            quiet,
            seen_domains,
            valid_domains,
            valid_texts,
            competitor_urls,
            serper_filtered_urls,
            seen_filtered_domains,
        )
        if intent == "informational" and len(valid_texts) < 3:
            editorial_query = f"{target_keyword.strip()} guide OR blog OR tips"
            if not quiet:
                console.print(f"[dim]Running editorial fallback search: {editorial_query}[/dim]")
            extra_urls, extra_fallback, extra_paa, extra_rel = fetch_serper_data(
                editorial_query, serper_key, num=SERPER_NUM_RESULTS
            )
            serp_fallback_parts.extend(extra_fallback)
            seen_q = {p["question"].lower() for p in paa_questions}
            for p in extra_paa:
                if p["question"].lower() not in seen_q:
                    paa_questions.append(p)
                    seen_q.add(p["question"].lower())
            for r in extra_rel:
                if r not in related_searches:
                    related_searches.append(r)
            _process_serp_candidates(
                extra_urls,
                intent,
                cache_dir,
                console,
                quiet,
                seen_domains,
                valid_domains,
                valid_texts,
                competitor_urls,
                serper_filtered_urls,
                seen_filtered_domains,
            )

    full_valid_count = len(valid_texts)
    used_serp_fallback = False
    serp_snippet_urls: list[str] = []
    fallback_corpus = ""
    if full_valid_count >= 2:
        benchmark_mode = "full-text"
    elif serp_fallback_parts and len(serper_filtered_urls) >= 3:
        fallback_corpus = "\n".join(serp_fallback_parts)
        if len(fallback_corpus.split()) > 50:
            valid_texts.append(fallback_corpus)
            used_serp_fallback = True
            benchmark_mode = "serp-snippets"
            serp_snippet_urls = serper_filtered_urls[:TARGET_COMPETITORS]
            if not quiet:
                console.print(
                    "[dim]Fewer than 2 full competitor articles succeeded; using SERP snippets fallback corpus.[/dim]"
                )
        else:
            benchmark_mode = "unverified"
    else:
        benchmark_mode = "unverified"

    target_count = len(manual_urls) if (manual_urls and not serper_used) else TARGET_COMPETITORS
    if not manual_urls and (competitor_urls or serp_snippet_urls or paa_questions or related_searches):
        serp_cache_file.write_text(
            json.dumps(
                {
                    "keyword": target_keyword,
                    "intent": intent,
                    "cached_at": time.time(),
                    "target_count": target_count,
                    "benchmark_mode": benchmark_mode,
                    "used_serp_fallback": used_serp_fallback,
                    "competitor_urls": competitor_urls,
                    "serp_snippet_urls": serp_snippet_urls,
                    "fallback_corpus": fallback_corpus,
                    "paa_questions": paa_questions,
                    "related_searches": related_searches,
                },
                ensure_ascii=False,
                indent=2,
            ),
            encoding="utf-8",
        )

    return CompetitorBenchmark(
        texts=valid_texts,
        valid_count=full_valid_count,
        target_count=target_count,
        domains=valid_domains,
        competitor_urls=competitor_urls,
        serp_snippet_urls=serp_snippet_urls,
        paa_questions=paa_questions,
        related_searches=related_searches,
        used_serp_fallback=used_serp_fallback,
        benchmark_mode=benchmark_mode,
    )


def compute_tfidf_similarity(draft_text: str, competitor_texts: list[str]) -> float:
    """Compute average TF-IDF cosine similarity between draft and competitor texts."""
    valid_comps = [t for t in competitor_texts if len(t.split()) > 50]
    if not valid_comps or len(draft_text.split()) < 30:
        return 0.0
    vectorizer = TfidfVectorizer(stop_words="english", max_features=2000, ngram_range=(1, 2))
    matrix = vectorizer.fit_transform([draft_text, *valid_comps])
    sims = cosine_similarity(matrix[0:1], matrix[1:])[0]
    return float(sims.mean()) if len(sims) else 0.0


def extract_entities(text: str) -> tuple[int, bool]:
    """Return (unique_entity_count, used_spacy). Falls back to heuristic if model missing."""
    nlp = get_spacy_model()
    if nlp is not None:
        doc = nlp(text[:100_000])
        ents = {
            ent.text.strip().lower()
            for ent in doc.ents
            if ent.label_ in {"ORG", "PRODUCT", "GPE", "NORP", "LAW", "WORK_OF_ART", "EVENT", "PERCENT", "MONEY"}
            and len(ent.text.strip()) > 1
        }
        return len(ents), True

    # Lightweight fallback: multi-word capitalized phrases & acronyms
    candidates = set(re.findall(r"\b(?:[A-Z]{2,6}|[A-Z][a-z]+(?:\s+[A-Z][a-z]+)+)\b", text))
    return len(candidates), False


def score_traditional_seo(
    doc: ParsedDocument,
    primary_kw: str,
    site_stage: str,
    competitor_texts: list[str],
    intent: str = "informational",
) -> tuple[int, dict[str, int], list[str]]:
    """Score Traditional SEO signals out of 50 points."""
    recs: list[str] = []
    kw = primary_kw.strip().lower()
    title = str(doc.frontmatter.get("title", "")).strip()
    desc = str(doc.frontmatter.get("description", "")).strip()
    slug = str(doc.frontmatter.get("slug", "")).strip()

    h1_texts = [t for lvl, t, _ in doc.headings if lvl == 1]
    h2_texts = [t for lvl, t, _ in doc.headings if lvl == 2]
    first_100 = " ".join(doc.words[:100])

    # 1. Keyword placement (15 pts)
    placement_pts = 0
    if kw:
        if kw in title.lower():
            placement_pts += 3
        else:
            recs.append("Include primary keyword in YAML frontmatter `title`.")

        if kw in desc.lower():
            placement_pts += 3
        else:
            recs.append("Include primary keyword in YAML frontmatter `description`.")

        kw_slug = re.sub(r"[^a-z0-9]+", "-", kw).strip("-")
        if kw_slug and kw_slug in slug.lower():
            placement_pts += 2
        else:
            recs.append("Align YAML `slug` with the primary keyword.")

        if any(kw in h.lower() for h in h1_texts):
            placement_pts += 3
        else:
            recs.append("Include primary keyword in the H1 heading.")

        if kw in first_100:
            placement_pts += 2
        else:
            recs.append("Mention primary keyword within the first 100 words.")

        if any(kw in h.lower() for h in h2_texts):
            placement_pts += 2
        else:
            recs.append("Include primary keyword in at least one H2 subheading.")
    else:
        recs.append("Provide a `primary_keyword` in frontmatter or via --keyword.")

    # 2. Keyword density & semantic coverage (10 pts)
    density_pts = 0
    word_count = max(len(doc.words), 1)
    if kw:
        kw_occurrences = len(re.findall(rf"\b{re.escape(kw)}\b", doc.plain_text.lower()))
        kw_word_len = max(len(kw.split()), 1)
        density = (kw_occurrences * kw_word_len / word_count) * 100
        if 0.4 <= density <= 2.5:
            density_pts += 5
        elif 0.15 <= density < 0.4 or 2.5 < density <= 3.5:
            density_pts += 3
            recs.append(f"Adjust primary keyword density (currently {density:.2f}%; target 0.4%-2.5%).")
        else:
            density_pts += 1
            recs.append(f"Primary keyword density is {density:.2f}% (target 0.4%-2.5%).")

    secondary_kws = doc.frontmatter.get("secondary_keywords") or []
    if competitor_texts:
        sim = compute_tfidf_similarity(doc.plain_text, competitor_texts)
        if sim >= 0.25:
            density_pts += 5
        elif sim >= 0.12:
            density_pts += 3
            recs.append(f"Expand semantic topic overlap with competitors (TF-IDF similarity: {sim:.2f}).")
        else:
            density_pts += 1
            recs.append(f"Low semantic overlap with competitor URLs (TF-IDF similarity: {sim:.2f}).")
    elif isinstance(secondary_kws, list) and secondary_kws:
        body_lower = doc.plain_text.lower()
        hits = sum(1 for sk in secondary_kws if str(sk).strip().lower() in body_lower)
        ratio = hits / len(secondary_kws)
        if ratio >= 0.75:
            density_pts += 5
        elif ratio >= 0.4:
            density_pts += 3
            recs.append("Weave more of your `secondary_keywords` naturally into the body.")
        else:
            density_pts += 1
            recs.append("Most `secondary_keywords` are missing from the draft body.")
    else:
        density_pts += 3  # neutral baseline when neither competitor URLs nor secondary keywords provided

    # 3. Structure & site-stage word count (10 pts)
    struct_pts = 0
    if len(h1_texts) == 1 and len(h2_texts) >= 3:
        struct_pts += 5
    elif len(h1_texts) == 1 and len(h2_texts) >= 1:
        struct_pts += 3
        recs.append("Add at least 3 H2 sections for clear topical structure.")
    else:
        recs.append("Ensure exactly one H1 heading and multiple H2 subheadings.")

    target_words = INTENT_DRAFT_WORD_TARGETS.get(intent, SITE_STAGE_WORD_TARGETS.get(site_stage, 900))
    if word_count >= target_words:
        struct_pts += 5
    elif word_count >= int(target_words * 0.7):
        struct_pts += 3
        recs.append(f"Expand content toward {target_words}+ words for `{site_stage}` site stage.")
    else:
        struct_pts += 1
        recs.append(f"Content is short ({word_count} words) for `{site_stage}` stage (target {target_words}+).")

    # 4. Internal & external links (8 pts)
    link_pts = 0
    if len(doc.internal_links) >= 2:
        link_pts += 4
    elif len(doc.internal_links) == 1:
        link_pts += 2
        recs.append("Add at least 2 internal links to related cluster pages.")
    else:
        recs.append("Add internal links to build topical cluster authority.")

    if len(doc.external_links) >= 2:
        link_pts += 4
    elif len(doc.external_links) == 1:
        link_pts += 2
        recs.append("Add at least 2 authoritative external citations.")
    else:
        recs.append("Add external links to primary sources or official documentation.")

    # 5. Meta lengths & readability (7 pts)
    meta_pts = 0
    if 30 <= len(title) <= 70 and 110 <= len(desc) <= 165:
        meta_pts += 4
    elif title and desc:
        meta_pts += 2
        recs.append("Tune frontmatter `title` (30-70 chars) and `description` (110-165 chars).")
    else:
        recs.append("Provide valid `title` and `description` in frontmatter.")

    sentences = [s.strip() for s in re.split(r"[.!?]+", doc.plain_text) if len(s.strip().split()) > 2]
    avg_sent_len = (sum(len(s.split()) for s in sentences) / len(sentences)) if sentences else 0
    if 0 < avg_sent_len <= 22:
        meta_pts += 3
    elif avg_sent_len <= 28:
        meta_pts += 2
        recs.append(f"Shorten sentences for readability (avg {avg_sent_len:.1f} words; target <=22).")
    else:
        meta_pts += 1
        recs.append(f"Sentences are too long (avg {avg_sent_len:.1f} words; target <=22).")

    total_seo = placement_pts + density_pts + struct_pts + link_pts + meta_pts
    breakdown = {
        "keyword_placement": placement_pts,
        "density_and_semantics": density_pts,
        "structure_and_length": struct_pts,
        "links": link_pts,
        "meta_and_readability": meta_pts,
    }
    return total_seo, breakdown, recs


def score_ai_extractability(doc: ParsedDocument) -> tuple[int, dict[str, int], list[str]]:
    """Score AI Search Extractability (AEO + GEO) out of 50 points."""
    recs: list[str] = []

    # 1. Answer-first capsules (12 pts)
    if doc.answer_capsules >= 2:
        capsule_pts = 12
    elif doc.answer_capsules == 1:
        capsule_pts = 7
        recs.append("Add another 40-60 word direct answer capsule immediately after an H2/H3.")
    else:
        capsule_pts = 2
        recs.append("Add 40-60 word answer-first capsules right beneath key H2/H3 headings for AEO.")

    # 2. Structured elements: tables & lists (10 pts)
    struct_pts = 0
    if doc.tables_count >= 1:
        struct_pts += 5
    else:
        recs.append("Add at least one Markdown comparison or summary table.")

    if doc.lists_count >= 2:
        struct_pts += 5
    elif doc.lists_count == 1:
        struct_pts += 3
        recs.append("Add another structured bulleted or numbered list.")
    else:
        recs.append("Use bulleted or numbered lists for scannable steps and criteria.")

    # 3. FAQ / Q&A readiness (8 pts)
    question_headings = sum(1 for _, h, _ in doc.headings if h.endswith("?"))
    has_faq_heading = any("faq" in h.lower() or "frequently asked" in h.lower() for _, h, _ in doc.headings)
    if has_faq_heading and question_headings >= 3:
        faq_pts = 8
    elif has_faq_heading or question_headings >= 2:
        faq_pts = 5
        recs.append("Include a dedicated FAQ section with at least 3 question headings (`?`).")
    else:
        faq_pts = 1
        recs.append("Add an FAQ section with 3-5 concise Q&A pairs for People Also Ask & AI answers.")

    # 4. Named entity density (10 pts)
    ent_count, used_spacy = extract_entities(doc.plain_text)
    if ent_count >= 8:
        entity_pts = 10
    elif ent_count >= 4:
        entity_pts = 6
        recs.append(f"Increase named entity density (found {ent_count}; target 8+ specific tools, orgs, or standards).")
    else:
        entity_pts = 2
        recs.append("Include more concrete named entities (tools, standards, organizations) for GEO.")
    if not used_spacy:
        recs.append("Install spaCy `en_core_web_sm` for full NER entity scoring (`python -m spacy download en_core_web_sm`).")

    # 5. Quantitative specificity & citations (10 pts)
    quant_matches = re.findall(r"\b\d+(?:\.\d+)?%|\b\d+(?:\.\d+)?\s*(?:ms|s|MB|GB|KB|words|pts|points|x)\b|\b\d{1,3}(?:,\d{3})+\b", doc.plain_text)
    quant_pts = 5 if len(quant_matches) >= 4 else (3 if len(quant_matches) >= 2 else 1)
    if quant_pts < 5:
        recs.append("Add more concrete numbers, percentages, or benchmarks for GEO verifiability.")

    cite_pts = 5 if len(doc.external_links) >= 2 else (3 if len(doc.external_links) == 1 else 1)
    spec_pts = quant_pts + cite_pts

    total_ai = capsule_pts + struct_pts + faq_pts + entity_pts + spec_pts
    breakdown = {
        "answer_capsules": capsule_pts,
        "tables_and_lists": struct_pts,
        "faq_readiness": faq_pts,
        "named_entities": entity_pts,
        "specificity_and_citations": spec_pts,
    }
    return total_ai, breakdown, recs


def assign_gate(score: int, blockers: list[str]) -> tuple[int, str]:
    """Apply quality gate thresholds and hard-blocker caps."""
    if blockers:
        capped = min(score, 49)
        return capped, "RED"
    if score >= 80:
        return score, "GREEN"
    if score >= 50:
        return score, "YELLOW"
    return score, "RED"


_STOPWORDS = {
    "what", "when", "where", "which", "who", "whom", "whose", "why", "how",
    "is", "are", "was", "were", "do", "does", "did", "can", "could", "should",
    "would", "will", "the", "a", "an", "for", "and", "or", "in", "on", "to",
    "of", "with", "my", "your", "you", "they", "their", "it", "this", "that",
}


def evaluate_paa_coverage(
    doc: ParsedDocument,
    paa_questions: list[dict[str, str]],
) -> tuple[list[dict[str, Any]], list[str]]:
    """Check which Serper peopleAlsoAsk questions are covered by the draft."""
    if not paa_questions:
        return [], []
    searchable = (
        " ".join(t for _, t, _ in doc.headings).lower() + "\n" + doc.plain_text.lower()
    )
    evaluated: list[dict[str, Any]] = []
    missing_recs: list[str] = []
    for item in paa_questions:
        q = str(item.get("question", "")).strip()
        if not q:
            continue
        q_lower = q.lower()
        tokens = [w for w in re.findall(r"\b[a-z0-9]{3,}\b", q_lower) if w not in _STOPWORDS]
        if q_lower in searchable:
            covered = True
        elif tokens:
            hits = sum(1 for tok in tokens if tok in searchable)
            covered = (hits / len(tokens)) >= 0.6
        else:
            covered = False
        evaluated.append({"question": q, "covered": covered, "snippet": item.get("snippet", "")})
        if not covered:
            missing_recs.append(f'Answer missing PAA question: "{q}"')
    return evaluated, missing_recs


def evaluate_file(
    file_path: Path,
    keyword_override: str | None,
    stage_override: str | None,
    benchmark: CompetitorBenchmark,
    intent_override: str | None = None,
) -> ScoreResult:
    """Run full SEO + AEO + GEO evaluation on a single Markdown file."""
    raw_text = file_path.read_text(encoding="utf-8", errors="ignore")
    doc = parse_markdown(raw_text)
    blockers = check_hygiene(raw_text, doc)

    primary_kw = (keyword_override or str(doc.frontmatter.get("primary_keyword", ""))).strip()
    site_stage = (stage_override or str(doc.frontmatter.get("site_stage", "zero-authority"))).strip().lower()
    if site_stage not in SITE_STAGE_WORD_TARGETS:
        site_stage = "zero-authority"
    intent = (intent_override or str(doc.frontmatter.get("intent", "informational"))).strip().lower()
    if intent not in VALID_INTENTS:
        intent = "informational"

    seo_score, seo_bd, seo_recs = score_traditional_seo(
        doc, primary_kw, site_stage, benchmark.texts, intent=intent
    )
    ai_score, ai_bd, ai_recs = score_ai_extractability(doc)

    benchmark_verified = benchmark.valid_count >= 2 or benchmark.benchmark_mode == "serp-snippets"
    if not benchmark_verified:
        seo_score = min(seo_score, 30)
        seo_recs.insert(0, "Insufficient competitor text — SEO benchmark unverified (SEO capped at 30/50).")

    raw_total = seo_score + ai_score
    final_total, gate = assign_gate(raw_total, blockers)
    if not benchmark_verified and gate == "GREEN":
        final_total = min(final_total, 79)
        gate = "YELLOW"

    paa_evaluated, paa_recs = evaluate_paa_coverage(doc, benchmark.paa_questions)
    all_recs = seo_recs + ai_recs + paa_recs

    return ScoreResult(
        file=str(file_path),
        title=str(doc.frontmatter.get("title", file_path.stem)),
        primary_keyword=primary_kw or "(none)",
        site_stage=site_stage,
        intent=intent,
        word_count=len(doc.words),
        seo_score=seo_score,
        ai_score=ai_score,
        total_score=final_total,
        gate=gate,
        competitors_valid=benchmark.valid_count,
        competitors_target=benchmark.target_count,
        benchmark_verified=benchmark_verified,
        benchmark_mode=benchmark.benchmark_mode,
        used_serp_fallback=benchmark.used_serp_fallback,
        competitor_urls=benchmark.competitor_urls,
        serp_snippet_urls=benchmark.serp_snippet_urls,
        paa_questions=paa_evaluated,
        related_searches=benchmark.related_searches,
        blockers=blockers,
        recommendations=all_recs,
        breakdown={"seo": seo_bd, "ai": ai_bd},
    )


def render_rich_report(results: list[ScoreResult], console: Console) -> None:
    """Display dual-scoring results in a clean Rich table."""
    table = Table(title="SEO + AEO + GEO Dual-Scoring QA Report", box=box.ROUNDED, show_lines=True)
    table.add_column("File", style="cyan", no_wrap=True)
    table.add_column("Stage", style="magenta")
    table.add_column("Intent", style="blue")
    table.add_column("Words", justify="right")
    table.add_column("Competitors", justify="center")
    table.add_column("SEO (50)", justify="right")
    table.add_column("AI (50)", justify="right")
    table.add_column("Total", justify="right")
    table.add_column("Gate", justify="center")
    table.add_column("Top Action Items")

    gate_styles = {"GREEN": "bold green", "YELLOW": "bold yellow", "RED": "bold red"}

    for r in results:
        items = r.blockers + r.recommendations[:3]
        notes = "\n".join(f"- {item}" for item in items[:4]) if items else "Publish-ready"
        if r.benchmark_mode == "serp-snippets":
            comp_label = f"{len(r.serp_snippet_urls)}/{r.competitors_target} SERP\n(serp-snippets)"
        else:
            comp_label = f"{r.competitors_valid}/{r.competitors_target} valid"
            if r.used_serp_fallback:
                comp_label += "\n(SERP snippets fallback)"
        comp_cell = f"[green]{comp_label}[/green]" if r.benchmark_verified else f"[yellow]{comp_label}[/yellow]"
        table.add_row(
            Path(r.file).name,
            r.site_stage,
            r.intent,
            str(r.word_count),
            comp_cell,
            str(r.seo_score),
            str(r.ai_score),
            str(r.total_score),
            f"[{gate_styles[r.gate]}]{r.gate}[/{gate_styles[r.gate]}]",
            notes,
        )

    console.print(table)
    for r in results:
        if r.competitor_urls:
            console.print(f"\n[bold cyan]Benchmarked Competitor URLs (Full Text) ({Path(r.file).name}):[/bold cyan]")
            for item in r.competitor_urls:
                src_tag = " [AI-cited]" if item.get("source") == "ai_cited" else ""
                console.print(f"  - {item['url']} ({item['word_count']:,} words){src_tag}")
        elif r.serp_snippet_urls:
            console.print(f"\n[bold cyan]Benchmarked Competitor URLs (SERP Snippet Corpus) ({Path(r.file).name}):[/bold cyan]")
            for u in r.serp_snippet_urls:
                console.print(f"  - {u}")
        else:
            console.print(f"\n[bold cyan]Benchmarked Competitor URLs ({Path(r.file).name}):[/bold cyan]")
            console.print("  - [dim](none)[/dim]")

        console.print(f"[bold cyan]Target AI/PAA Questions Discovered ({Path(r.file).name}):[/bold cyan]")
        if r.paa_questions:
            for q_item in r.paa_questions:
                badge = "[green]covered[/green]" if q_item["covered"] else "[yellow]missing[/yellow]"
                console.print(f"  - [{badge}] {q_item['question']}")
        else:
            console.print("  - [dim](none — offline/no SERP data)[/dim]")
        if r.related_searches:
            console.print(f"[dim]  Related Searches: {', '.join(r.related_searches[:8])}[/dim]")

    for r in results:
        if not r.benchmark_verified:
            if r.used_serp_fallback:
                console.print(
                    f"[bold yellow]Warning ({Path(r.file).name}):[/bold yellow] "
                    f"Competitors: {r.competitors_valid}/{r.competitors_target} valid (SERP snippets fallback) — "
                    "Fewer than 2 full competitor articles fetched (SEO capped at 30/50)."
                )
            else:
                console.print(
                    f"[bold yellow]Warning ({Path(r.file).name}):[/bold yellow] "
                    f"Competitors: {r.competitors_valid}/{r.competitors_target} valid — "
                    "Insufficient competitor text — SEO benchmark unverified (SEO capped at 30/50)."
                )
    greens = sum(1 for r in results if r.gate == "GREEN")
    yellows = sum(1 for r in results if r.gate == "YELLOW")
    reds = sum(1 for r in results if r.gate == "RED")
    console.print(
        Panel.fit(
            f"[green]GREEN: {greens}[/green]  |  [yellow]YELLOW: {yellows}[/yellow]  |  [red]RED: {reds}[/red]",
            title="Batch Summary",
        )
    )


def write_csv_report(results: list[ScoreResult], csv_path: Path) -> None:
    """Export batch evaluation results to CSV."""
    csv_path.parent.mkdir(parents=True, exist_ok=True)
    fieldnames = [
        "file",
        "title",
        "primary_keyword",
        "site_stage",
        "intent",
        "word_count",
        "competitors_valid",
        "competitors_target",
        "benchmark_verified",
        "benchmark_mode",
        "competitor_urls",
        "seo_score",
        "ai_score",
        "total_score",
        "gate",
        "blockers",
        "top_recommendations",
    ]
    with csv_path.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        for r in results:
            writer.writerow(
                {
                    "file": r.file,
                    "title": r.title,
                    "primary_keyword": r.primary_keyword,
                    "site_stage": r.site_stage,
                    "intent": r.intent,
                    "word_count": r.word_count,
                    "competitors_valid": r.competitors_valid,
                    "competitors_target": r.competitors_target,
                    "benchmark_verified": r.benchmark_verified,
                    "benchmark_mode": r.benchmark_mode,
                    "competitor_urls": "; ".join(
                        [item["url"] for item in r.competitor_urls] if r.competitor_urls else r.serp_snippet_urls
                    ),
                    "seo_score": r.seo_score,
                    "ai_score": r.ai_score,
                    "total_score": r.total_score,
                    "gate": r.gate,
                    "blockers": " | ".join(r.blockers),
                    "top_recommendations": " | ".join(r.recommendations[:5]),
                }
            )


def send_slack_alert(results: list[ScoreResult], webhook_url: str) -> bool:
    """Post a concise QA summary to a Slack incoming webhook."""
    greens = sum(1 for r in results if r.gate == "GREEN")
    yellows = sum(1 for r in results if r.gate == "YELLOW")
    reds = sum(1 for r in results if r.gate == "RED")
    lines = [
        f"*SEO + AEO + GEO QA Report* ({len(results)} files)",
        f":large_green_circle: Green: {greens} | :large_yellow_circle: Yellow: {yellows} | :red_circle: Red: {reds}",
    ]
    for r in results:
        if r.gate != "GREEN":
            lines.append(f"• `{Path(r.file).name}` -> *{r.gate}* ({r.total_score}/100)")
    try:
        resp = httpx.post(webhook_url, json={"text": "\n".join(lines)}, timeout=10.0)
        resp.raise_for_status()
        return True
    except httpx.HTTPError:
        return False


def build_parser() -> argparse.ArgumentParser:
    """Configure CLI arguments."""
    parser = argparse.ArgumentParser(
        description="Lightweight SEO + AEO + GEO Content Quality & Batch QA Engine"
    )
    parser.add_argument("target", help="Path to a Markdown file or a directory of .md drafts")
    parser.add_argument("-k", "--keyword", help="Override primary keyword from frontmatter")
    parser.add_argument(
        "-s",
        "--stage",
        choices=list(SITE_STAGE_WORD_TARGETS.keys()),
        help="Override site authority stage from frontmatter",
    )
    parser.add_argument(
        "-i",
        "--intent",
        choices=list(VALID_INTENTS),
        help="Override content intent from frontmatter (default: informational)",
    )
    parser.add_argument(
        "-u",
        "--competitor-urls",
        nargs="*",
        default=[],
        help="Optional competitor URLs for TF-IDF semantic overlap scoring",
    )
    parser.add_argument(
        "-c",
        "--cited-urls",
        nargs="*",
        default=[],
        help="Optional AI-cited URLs (ChatGPT/Perplexity/AI Overviews) to benchmark alongside SERP competitors",
    )
    parser.add_argument("--csv", help="Path to write CSV batch report")
    parser.add_argument("--slack", action="store_true", help="Send summary alert to SLACK_WEBHOOK_URL")
    parser.add_argument("--json", action="store_true", help="Print raw JSON output instead of Rich table")
    parser.add_argument(
        "--strict",
        action="store_true",
        help="Exit with code 1 if any draft scores RED (<50) or has blockers",
    )
    return parser


def main() -> int:
    """CLI entrypoint."""
    load_dotenv(Path(__file__).resolve().parent.parent / ".env")
    args = build_parser().parse_args()
    console = Console()

    target_path = Path(args.target)
    if not target_path.exists():
        console.print(f"[red]Error:[/red] Target not found: {target_path}")
        return 2

    if target_path.is_dir():
        files = sorted(p for p in target_path.rglob("*.md") if p.is_file())
    else:
        files = [target_path]

    if not files:
        console.print(f"[yellow]No Markdown files found in {target_path}[/yellow]")
        return 0

    cache_dir = Path(os.getenv("SEO_CACHE_DIR", "cache"))
    benchmark_cache: dict[str, CompetitorBenchmark] = {}
    results: list[ScoreResult] = []

    for f in files:
        raw_text = f.read_text(encoding="utf-8", errors="ignore")
        doc = parse_markdown(raw_text)
        target_kw = (args.keyword or str(doc.frontmatter.get("primary_keyword", ""))).strip()
        target_intent = (args.intent or str(doc.frontmatter.get("intent", "informational"))).strip().lower()
        if target_intent not in VALID_INTENTS:
            target_intent = "informational"
        fm_cited = doc.frontmatter.get("ai_cited_urls") or []
        if isinstance(fm_cited, str):
            fm_cited_list = [u.strip() for u in fm_cited.split(",") if u.strip()]
        elif isinstance(fm_cited, list):
            fm_cited_list = [str(u).strip() for u in fm_cited if str(u).strip()]
        else:
            fm_cited_list = []
        combined_cited = list(dict.fromkeys([*args.cited_urls, *fm_cited_list]))

        cache_key = (
            f"{','.join(args.competitor_urls)}::{','.join(combined_cited)}::{target_kw.lower()}::{target_intent}"
        )
        if cache_key not in benchmark_cache:
            benchmark_cache[cache_key] = collect_competitors(
                manual_urls=args.competitor_urls,
                target_keyword=target_kw,
                cache_dir=cache_dir,
                console=console,
                quiet=args.json,
                intent=target_intent,
                cited_urls=combined_cited,
            )
        results.append(
            evaluate_file(
                f,
                args.keyword,
                args.stage,
                benchmark_cache[cache_key],
                intent_override=args.intent,
            )
        )

    if args.json:
        print(json.dumps([asdict(r) for r in results], indent=2))
    else:
        render_rich_report(results, console)

    if args.csv:
        csv_path = Path(args.csv)
        write_csv_report(results, csv_path)
        if not args.json:
            console.print(f"[dim]CSV report written to {csv_path}[/dim]")

    if args.slack:
        webhook = os.getenv("SLACK_WEBHOOK_URL", "").strip()
        if not webhook:
            console.print("[yellow]Warning:[/yellow] --slack passed but SLACK_WEBHOOK_URL is not set.")
        else:
            ok = send_slack_alert(results, webhook)
            if not args.json:
                status = "[green]sent[/green]" if ok else "[red]failed[/red]"
                console.print(f"Slack alert {status}.")

    if args.strict and any(r.gate == "RED" for r in results):
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
