"""Deterministic multi-level scheme search matching and relevance ranking.

Supports exact matches, normalized token/partial matches, reviewed search aliases
(non-authoritative discovery metadata only), multi-field matching, typo tolerance,
and deterministic relevance ranking without requiring external LLM/RAG services.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Iterable

from app.schemas.knowledge_base import SchemeRecord

_NON_ALNUM_RE = re.compile(r"[^a-z0-9]+")

# Generic words that should not cause unrelated schemes to match on their own
# when more specific query terms are present.
_GENERIC_STOPWORDS = frozenset({
    "a",
    "an",
    "and",
    "are",
    "benefit",
    "benefits",
    "for",
    "from",
    "government",
    "in",
    "is",
    "of",
    "on",
    "or",
    "program",
    "programme",
    "scheme",
    "schemes",
    "support",
    "the",
    "to",
    "with",
    "yojana",
})

# Reviewed non-authoritative search aliases for discovery only.
# These do NOT represent eligibility rules or verified policy claims.
REVIEWED_SEARCH_ALIASES: dict[str, tuple[str, ...]] = {
    "SCH-IN-PMUY-0001": (
        "lpg connection",
        "cooking gas",
        "gas connection",
        "gas cylinder connection",
        "ujjwala",
        "pmuy",
        "clean cooking fuel",
    ),
    "SCH-KA-SHAKTI-0001": (
        "free bus travel",
        "womens bus travel",
        "women bus travel",
        "free bus for women",
        "shakti scheme",
        "zero fare bus",
        "ksrtc free bus",
    ),
    "SCH-KA-ANNA-BHAGYA-0001": (
        "free rice",
        "food grains",
        "food grain",
        "ration",
        "ration support",
        "food security",
        "anna bhagya",
        "ahara",
    ),
    "SCH-IN-ABPMJAY-0001": (
        "health insurance",
        "medical treatment support",
        "hospital coverage",
        "hospital expenses",
        "ayushman bharat",
        "pmjay",
        "ab pmjay",
        "hospitalization coverage",
    ),
}

_CATEGORY_KEYWORDS: dict[str, tuple[str, ...]] = {
    "agriculture": ("agriculture", "farmer", "farming", "crop"),
    "education": ("education", "student", "scholarship", "school", "college"),
    "employment": ("employment", "job", "work", "livelihood"),
    "health": ("health", "healthcare", "medical", "hospital", "insurance"),
    "housing": ("housing", "home", "house", "shelter", "awas"),
    "social_security": ("social security", "pension", "food security", "ration", "welfare"),
    "women_and_child": ("women", "woman", "girl", "child", "family welfare", "maternal"),
    "financial_inclusion": ("financial", "bank", "credit", "loan", "subsidy"),
    "entrepreneurship": ("entrepreneurship", "business", "startup", "msme"),
    "skill_development": ("skill", "training", "vocational"),
    "disability": ("disability", "disabled", "divyang"),
    "rural_development": ("rural", "village", "panchayat"),
}


def normalize_text(text: str) -> str:
    """Lowercase, normalize hyphens/punctuation to spaces, and collapse whitespace."""
    cleaned = _NON_ALNUM_RE.sub(" ", text.casefold()).strip()
    return " ".join(cleaned.split())


def tokenize(text: str) -> list[str]:
    """Return normalized alphanumeric tokens from text."""
    norm = normalize_text(text)
    return norm.split() if norm else []


def _compact(text: str) -> str:
    return "".join(tokenize(text))


def _levenshtein(a: str, b: str) -> int:
    if a == b:
        return 0
    if not a:
        return len(b)
    if not b:
        return len(a)
    if abs(len(a) - len(b)) > 2:
        return 3
    prev = list(range(len(b) + 1))
    for i, ca in enumerate(a, start=1):
        curr = [i]
        for j, cb in enumerate(b, start=1):
            cost = 0 if ca == cb else 1
            curr.append(min(curr[j - 1] + 1, prev[j] + 1, prev[j - 1] + cost))
        prev = curr
    return prev[-1]


def _token_match_strength(query_token: str, target_tokens: Iterable[str]) -> int:
    """Return match quality: 3=exact token, 2=prefix/stem, 1=typo tolerance, 0=none."""
    best = 0
    q_len = len(query_token)
    max_dist = 1 if 4 <= q_len <= 6 else (2 if q_len >= 7 else 0)
    for target in target_tokens:
        if target == query_token:
            return 3
        if q_len >= 4 and (target.startswith(query_token) or (len(target) >= 4 and query_token.startswith(target))):
            best = max(best, 2)
            continue
        if max_dist > 0 and abs(len(target) - q_len) <= max_dist:
            dist = _levenshtein(query_token, target)
            if dist <= max_dist:
                best = max(best, 1)
    return best


@dataclass(frozen=True)
class RankedScheme:
    scheme: SchemeRecord
    score: int


def score_scheme(scheme: SchemeRecord, raw_query: str) -> int:
    """Compute relevance score (>0 if matched, 0 if no meaningful match)."""
    norm_query = normalize_text(raw_query)
    if not norm_query:
        return 1

    compact_query = _compact(raw_query)
    name_norm = normalize_text(scheme.name)
    official_norm = normalize_text(scheme.official_name or "")
    id_norm = normalize_text(scheme.scheme_id)
    translation_norms = [normalize_text(v) for v in scheme.translations.values()]

    # 1. Exact scheme-name / official-name / ID match
    if norm_query in {name_norm, official_norm, id_norm, *translation_norms} or (
        compact_query and compact_query in {_compact(scheme.scheme_id), _compact(scheme.name), _compact(scheme.official_name or "")}
    ):
        return 1000

    aliases = REVIEWED_SEARCH_ALIASES.get(scheme.scheme_id, ())
    alias_norms = [normalize_text(alias) for alias in aliases]

    # 2. Exact reviewed alias match
    if norm_query in alias_norms or (compact_query and any(compact_query == _compact(a) for a in aliases)):
        return 850

    # Prepare field token sets
    name_tokens = set(tokenize(scheme.name) + tokenize(scheme.official_name or "") + [scheme.scheme_id.casefold()])
    for t_val in scheme.translations.values():
        name_tokens.update(tokenize(t_val))

    alias_tokens: set[str] = set()
    for alias in aliases:
        alias_tokens.update(tokenize(alias))

    summary_tokens = set(tokenize(scheme.summary))
    benefit_tokens: set[str] = set()
    for benefit in scheme.benefits:
        benefit_tokens.update(tokenize(benefit.description))

    meta_tokens = set(tokenize(scheme.jurisdiction.name))
    for cat in scheme.categories:
        meta_tokens.update(tokenize(cat.value))
    for doc in scheme.required_documents:
        meta_tokens.update(tokenize(doc.name))
    for step in scheme.application_steps:
        meta_tokens.update(tokenize(step.instruction))

    all_tokens = name_tokens | alias_tokens | summary_tokens | benefit_tokens | meta_tokens

    # Exact phrase substring in normalized name, alias, summary, or benefits
    phrase_bonus = 0
    if norm_query in name_norm or (official_norm and norm_query in official_norm):
        phrase_bonus = 450
    elif any(norm_query in alias for alias in alias_norms):
        phrase_bonus = 350
    elif norm_query in summary_tokens or f" {norm_query} " in f" {normalize_text(scheme.summary)} ":
        phrase_bonus = 240
    elif any(f" {norm_query} " in f" {normalize_text(b.description)} " for b in scheme.benefits):
        phrase_bonus = 220

    raw_tokens = tokenize(raw_query)
    meaningful_tokens = [tok for tok in raw_tokens if tok not in _GENERIC_STOPWORDS]
    query_tokens = meaningful_tokens or raw_tokens

    matched_count = 0
    total_token_score = 0
    for q_tok in query_tokens:
        name_str = _token_match_strength(q_tok, name_tokens)
        alias_str = _token_match_strength(q_tok, alias_tokens)
        summary_str = _token_match_strength(q_tok, summary_tokens)
        benefit_str = _token_match_strength(q_tok, benefit_tokens)
        meta_str = _token_match_strength(q_tok, meta_tokens)

        best_field = max(
            name_str * 40,
            alias_str * 34,
            summary_str * 24,
            benefit_str * 22,
            meta_str * 14,
        )
        if best_field > 0:
            matched_count += 1
            total_token_score += best_field

    if matched_count == 0 and phrase_bonus == 0:
        return 0

    # Multi-word queries must match all meaningful tokens (or a majority for >=3 words)
    # unless an exact phrase or alias already matched.
    if phrase_bonus == 0:
        if len(query_tokens) == 2 and matched_count < 2:
            return 0
        elif len(query_tokens) >= 3 and matched_count * 2 < len(query_tokens):
            return 0

    coverage_bonus = 180 if matched_count == len(query_tokens) and len(query_tokens) > 1 else 0
    return phrase_bonus + coverage_bonus + total_token_score


def rank_schemes(schemes: Iterable[SchemeRecord], query: str) -> list[SchemeRecord]:
    """Filter and rank schemes by relevance, breaking ties deterministically by scheme_id."""
    scored: list[RankedScheme] = []
    for scheme in schemes:
        s = score_scheme(scheme, query)
        if s > 0:
            scored.append(RankedScheme(scheme=scheme, score=s))
    scored.sort(key=lambda item: (-item.score, item.scheme.scheme_id))
    return [item.scheme for item in scored]
