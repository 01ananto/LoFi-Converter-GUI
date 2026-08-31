"""Fetch Tesla news from X, RSS feeds, and priority accounts."""

from __future__ import annotations

import os
import re
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from typing import Any
from xml.etree import ElementTree

import feedparser
import requests
import tweepy
import yaml


@dataclass
class NewsItem:
    id: str
    text: str
    source: str
    author: str
    author_username: str
    created_at: datetime
    url: str
    metrics: dict[str, int] = field(default_factory=dict)
    kind: str = "post"
    priority_boost: float = 1.0
    raw: dict[str, Any] = field(default_factory=dict)

    @property
    def engagement(self) -> int:
        return (
            self.metrics.get("like_count", 0)
            + self.metrics.get("retweet_count", 0) * 3
            + self.metrics.get("quote_count", 0) * 2
            + self.metrics.get("reply_count", 0)
        )


def load_config() -> dict[str, Any]:
    config_path = os.path.join(os.path.dirname(__file__), "config.yaml")
    with open(config_path, "r", encoding="utf-8") as handle:
        return yaml.safe_load(handle)


def _parse_tweet_time(value: str | None) -> datetime:
    if not value:
        return datetime.now(timezone.utc)
    return datetime.strptime(value, "%Y-%m-%dT%H:%M:%S.%fZ").replace(tzinfo=timezone.utc)


def _build_client() -> tweepy.Client:
    bearer = os.environ["X_BEARER_TOKEN"]
    return tweepy.Client(
        bearer_token=bearer,
        consumer_key=os.getenv("X_API_KEY"),
        consumer_secret=os.getenv("X_API_SECRET"),
        access_token=os.getenv("X_ACCESS_TOKEN"),
        access_token_secret=os.getenv("X_ACCESS_TOKEN_SECRET"),
        wait_on_rate_limit=True,
    )


def _user_lookup(client: tweepy.Client, usernames: list[str]) -> dict[str, Any]:
    if not usernames:
        return {}
    response = client.get_users(usernames=usernames, user_fields=["public_metrics", "username"])
    users = response.data or []
    return {user.username.lower(): user for user in users}


def _tweet_to_item(tweet: Any, users: dict[str, Any], source: str, boost: float = 1.0) -> NewsItem | None:
    if not tweet or not getattr(tweet, "text", None):
        return None
    author = users.get(str(getattr(tweet, "author_id", "")), None)
    username = getattr(author, "username", "unknown") if author else "unknown"
    metrics = getattr(tweet, "public_metrics", None) or {}
    tweet_id = str(tweet.id)
    return NewsItem(
        id=tweet_id,
        text=tweet.text,
        source=source,
        author=getattr(author, "name", username) if author else username,
        author_username=username,
        created_at=_parse_tweet_time(getattr(tweet, "created_at", None)),
        url=f"https://x.com/{username}/status/{tweet_id}",
        metrics=dict(metrics),
        kind="post",
        priority_boost=boost,
        raw={"tweet": tweet, "author": author},
    )


def fetch_account_posts(client: tweepy.Client, config: dict[str, Any], hours: int = 6) -> list[NewsItem]:
    priority = config["accounts"]["priority"]
    watch = config["accounts"].get("watch", [])
    usernames = list(priority.keys()) + watch
    users_by_name = _user_lookup(client, usernames)
    items: list[NewsItem] = []
    start_time = datetime.now(timezone.utc) - timedelta(hours=hours)

    for username, user in users_by_name.items():
        boost = priority.get(username, priority.get(username.capitalize(), 1.5))
        try:
            response = client.get_users_tweets(
                id=user.id,
                exclude=["retweets", "replies"],
                max_results=10,
                tweet_fields=["created_at", "public_metrics", "author_id", "text"],
                start_time=start_time,
            )
        except tweepy.TweepyException:
            continue
        user_map = {str(user.id): user}
        for tweet in response.data or []:
            item = _tweet_to_item(tweet, user_map, source=f"@{username}", boost=boost)
            if item:
                items.append(item)
    return items


def fetch_search_posts(client: tweepy.Client, config: dict[str, Any], hours: int = 3) -> list[NewsItem]:
    items: list[NewsItem] = []
    start_time = datetime.now(timezone.utc) - timedelta(hours=hours)
    for query in config["search_queries"]:
        try:
            response = client.search_recent_tweets(
                query=query,
                max_results=20,
                sort_order="recency",
                tweet_fields=["created_at", "public_metrics", "author_id", "text"],
                expansions=["author_id"],
                user_fields=["username", "name", "public_metrics", "verified"],
                start_time=start_time,
            )
        except tweepy.TweepyException:
            continue
        users = {str(user.id): user for user in (response.includes or {}).get("users", [])}
        for tweet in response.data or []:
            author = users.get(str(tweet.author_id))
            username = getattr(author, "username", "unknown").lower() if author else "unknown"
            boost = config["accounts"]["priority"].get(username, 1.0)
            item = _tweet_to_item(tweet, users, source="search", boost=boost)
            if item:
                items.append(item)
    return items


def fetch_x_news(client: tweepy.Client, config: dict[str, Any]) -> list[NewsItem]:
    items: list[NewsItem] = []
    bearer = os.environ.get("X_BEARER_TOKEN", "")
    if not bearer:
        return items

    headers = {"Authorization": f"Bearer {bearer}"}
    for query in config["news_queries"]:
        try:
            response = requests.get(
                "https://api.x.com/2/news/search",
                headers=headers,
                params={"query": query, "max_results": 10, "max_age_hours": 24},
                timeout=20,
            )
            response.raise_for_status()
            payload = response.json()
        except (requests.RequestException, ValueError):
            continue
        for story in payload.get("data", []):
            story_id = str(story.get("id", ""))
            hook = story.get("hook") or story.get("name") or ""
            summary = story.get("summary") or ""
            text = f"{hook}\n\n{summary}".strip()
            items.append(
                NewsItem(
                    id=f"news:{story_id}",
                    text=text[:1000],
                    source="X News",
                    author="X Trending",
                    author_username="news",
                    created_at=_parse_tweet_time(story.get("updated_at")),
                    url=story.get("url", f"https://x.com/i/trending/{story_id}"),
                    metrics={},
                    kind="news",
                    priority_boost=1.8,
                    raw=story,
                )
            )
    return items


def fetch_rss_feeds(config: dict[str, Any], hours: int = 24) -> list[NewsItem]:
    items: list[NewsItem] = []
    cutoff = datetime.now(timezone.utc) - timedelta(hours=hours)
    for feed_cfg in config.get("feeds", []):
        url = feed_cfg["url"]
        source = feed_cfg.get("source", url)
        boost = float(feed_cfg.get("boost", 1.5))
        parsed = feedparser.parse(url)
        for entry in parsed.entries[:8]:
            published = None
            if getattr(entry, "published_parsed", None):
                published = datetime(*entry.published_parsed[:6], tzinfo=timezone.utc)
            elif getattr(entry, "updated_parsed", None):
                published = datetime(*entry.updated_parsed[:6], tzinfo=timezone.utc)
            else:
                published = datetime.now(timezone.utc)
            if published < cutoff:
                continue
            entry_id = getattr(entry, "id", entry.link)
            summary = re.sub(r"<[^>]+>", "", getattr(entry, "summary", ""))[:500]
            text = f"{entry.title}\n\n{summary}".strip()
            items.append(
                NewsItem(
                    id=f"rss:{entry_id}",
                    text=text,
                    source=source,
                    author=source,
                    author_username=source.replace(" ", "").lower(),
                    created_at=published,
                    url=entry.link,
                    metrics={},
                    kind="blog",
                    priority_boost=boost,
                    raw={"title": entry.title},
                )
            )
    return items


def fetch_all(config: dict[str, Any] | None = None) -> list[NewsItem]:
    config = config or load_config()
    client = _build_client()
    items: list[NewsItem] = []
    items.extend(fetch_account_posts(client, config))
    items.extend(fetch_search_posts(client, config))
    items.extend(fetch_x_news(client, config))
    items.extend(fetch_rss_feeds(config))
    return items
