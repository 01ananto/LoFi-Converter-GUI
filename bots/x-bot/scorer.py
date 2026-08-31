"""Score and filter candidates for viral potential and relevance."""

from __future__ import annotations

import math
import re
from datetime import datetime, timezone

from fetcher import NewsItem, load_config


def _contains_spam(text: str, patterns: list[str]) -> bool:
    lowered = text.lower()
    return any(pattern in lowered for pattern in patterns)


def _keyword_score(text: str, keywords: list[str]) -> float:
    lowered = text.lower()
    hits = sum(1 for keyword in keywords if keyword in lowered)
    return min(hits * 8, 32)


def _recency_score(created_at: datetime) -> float:
    age_minutes = max((datetime.now(timezone.utc) - created_at).total_seconds() / 60, 1)
    if age_minutes <= 60:
        return 24
    if age_minutes <= 180:
        return 18
    if age_minutes <= 360:
        return 12
    if age_minutes <= 720:
        return 6
    return 2


def _engagement_score(item: NewsItem) -> float:
    engagement = item.engagement
    if engagement <= 0:
        return 0
    return min(math.log10(engagement + 1) * 18, 36)


def _source_score(item: NewsItem) -> float:
    if item.kind == "news":
        return 14
    if item.kind == "blog":
        return 10
    if item.author_username.lower() in {"wholemars", "tesla", "dirtytesla", "chuckcook", "elonmusk"}:
        return 16
    return 4


def score_item(item: NewsItem, config: dict | None = None) -> float:
    config = config or load_config()
    text = item.text

    if _contains_spam(text, config["spam_patterns"]):
        return 0

    if text.strip().startswith("@"):
        return 0

    score = 20.0
    score += _keyword_score(text, config["keywords"]["high_value"])
    score += _recency_score(item.created_at)
    score += _engagement_score(item)
    score += _source_score(item)
    score *= item.priority_boost

    # Penalize very short/low-signal posts unless from priority accounts
    if len(text) < 40 and item.priority_boost < 2:
        score *= 0.5

    # Boost posts with media/links indicators
    if "http" in text or "t.co" in text:
        score += 4

    # Viral signals
    if item.metrics.get("like_count", 0) >= 500:
        score += 12
    if item.metrics.get("retweet_count", 0) >= 100:
        score += 10
    if item.metrics.get("quote_count", 0) >= 25:
        score += 8

    return round(score, 2)


def rank_items(items: list[NewsItem], config: dict | None = None) -> list[tuple[NewsItem, float]]:
    config = config or load_config()
    ranked = [(item, score_item(item, config)) for item in items]
    ranked = [(item, score) for item, score in ranked if score > 0]
    ranked.sort(key=lambda pair: pair[1], reverse=True)
    return ranked
