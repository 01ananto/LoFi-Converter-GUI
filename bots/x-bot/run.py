#!/usr/bin/env python3
"""𝕏-Bot — Tesla news curator for @01Ananto."""

from __future__ import annotations

import os
import sys
from pathlib import Path

from dotenv import load_dotenv

from fetcher import fetch_all, load_config
from generator import generate_post
from poster import post_tweet
from scorer import rank_items
from state import StateStore


def _env_bool(name: str, default: bool = False) -> bool:
    value = os.getenv(name)
    if value is None:
        return default
    return value.strip().lower() in {"1", "true", "yes", "on"}


def main() -> int:
    load_dotenv(Path(__file__).resolve().parent / ".env")
    config = load_config()

    dry_run = _env_bool("DRY_RUN", config["bot"].get("dry_run", True))
    threshold = float(os.getenv("MIN_SCORE_THRESHOLD", config["bot"]["min_score_threshold"]))
    max_posts = int(config["bot"]["max_posts_per_run"])
    min_gap_minutes = float(config["bot"]["min_minutes_between_posts"])
    gap_seconds = (
        int(config["bot"]["tweet_gap_min_seconds"]),
        int(config["bot"]["tweet_gap_max_min_seconds"]),
    )

    store = StateStore()
    minutes_since = store.minutes_since_last_post()
    if minutes_since is not None and minutes_since < min_gap_minutes:
        print(f"Skipping run — last post was {minutes_since:.1f} min ago (min {min_gap_minutes})")
        return 0

    print("Fetching Tesla news from X, priority accounts, and Whole Mars blog...")
    items = fetch_all(config)
    print(f"Fetched {len(items)} raw items")

    fresh_items = [item for item in items if item.id not in store.state.posted_ids]
    for item in items:
        store.mark_seen(item.id)

    ranked = rank_items(fresh_items, config)
    if not ranked:
        print("No candidates found.")
        store.save()
        return 0

    print("Top candidates:")
    for item, score in ranked[:5]:
        preview = item.text.replace("\n", " ")[:90]
        print(f"  [{score:>5.1f}] @{item.author_username}: {preview}")

    posted = 0
    for item, score in ranked:
        if score < threshold:
            print(f"Best score {score} below threshold {threshold}. Nothing important enough.")
            break
        if posted >= max_posts:
            break

        print(f"\nSelected (score={score}) from @{item.author_username}")
        draft = generate_post(item, config)
        print(f"Draft ({draft['mode']}): {draft['text']}")

        result = post_tweet(
            draft["text"],
            item,
            mode=draft["mode"],
            dry_run=dry_run,
            gap_range=gap_seconds,
        )
        if result.get("status") in {"posted", "dry_run"}:
            store.mark_posted(item.id)
            posted += 1

    store.save()
    print(f"Run complete. Posted {posted} item(s). dry_run={dry_run}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
