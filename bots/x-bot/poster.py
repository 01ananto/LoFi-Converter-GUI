"""Post to X with human-like pacing."""

from __future__ import annotations

import os
import random
import time

import tweepy

from fetcher import NewsItem


def _build_post_client() -> tweepy.Client:
    return tweepy.Client(
        consumer_key=os.environ["X_API_KEY"],
        consumer_secret=os.environ["X_API_SECRET"],
        access_token=os.environ["X_ACCESS_TOKEN"],
        access_token_secret=os.environ["X_ACCESS_TOKEN_SECRET"],
        wait_on_rate_limit=True,
    )


def post_tweet(
    text: str,
    item: NewsItem,
    mode: str = "quote",
    dry_run: bool = False,
    gap_range: tuple[int, int] = (240, 720),
) -> dict:
    payload = {"text": text, "mode": mode, "dry_run": dry_run, "source_id": item.id}

    if dry_run:
        payload["status"] = "dry_run"
        print(f"[DRY RUN] Would post ({mode}): {text}")
        return payload

    client = _build_post_client()
    if mode == "quote" and item.kind == "post" and item.id.isdigit():
        response = client.create_tweet(text=text, quote_tweet_id=item.id)
    else:
        response = client.create_tweet(text=text)

    tweet_id = response.data["id"] if response.data else None
    payload["posted_id"] = tweet_id
    payload["status"] = "posted"
    print(f"Posted tweet {tweet_id}: {text}")
    return payload


def post_batch(
    posts: list[tuple[str, NewsItem, str]],
    dry_run: bool = False,
    gap_range: tuple[int, int] = (240, 720),
) -> list[dict]:
    results = []
    for index, (text, item, mode) in enumerate(posts):
        if index > 0 and not dry_run:
            delay = random.randint(*gap_range)
            print(f"Waiting {delay}s before next tweet...")
            time.sleep(delay)
        results.append(post_tweet(text, item, mode=mode, dry_run=dry_run, gap_range=gap_range))
    return results
