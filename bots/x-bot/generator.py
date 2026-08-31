"""Generate human-sounding Tesla opinions in @01Ananto voice."""

from __future__ import annotations

import os
import random
import re

from openai import OpenAI

from fetcher import NewsItem, load_config


def _pick_hashtags(config: dict, text: str) -> list[str]:
    tags = config["keywords"]["monetization_tags"]
    lowered = text.lower()
    selected: list[str] = []
    for tag in tags:
        if tag.lower().replace("#", "") in lowered and tag not in selected:
            selected.append(f"#{tag}" if not tag.startswith("#") else tag)
    if len(selected) < 2:
        extras = [f"#{tag}" for tag in tags if f"#{tag}" not in selected]
        random.shuffle(extras)
        selected.extend(extras[: max(0, 2 - len(selected))])
    return selected[:3]


def _trim_to_limit(text: str, limit: int = 280) -> str:
    if len(text) <= limit:
        return text
    return text[: limit - 1].rstrip() + "…"


def _fallback_post(item: NewsItem, config: dict) -> str:
    tags = " ".join(_pick_hashtags(config, item.text))
    hooks = [
        "This is worth a look.",
        "Big one if true.",
        "Keeping an eye on this.",
        "Some great features could be coming.",
        "Tesla people need to see this.",
    ]
    opener = random.choice(hooks)
    body = item.text.split("\n")[0][:140]
    post = f"{opener} {body}"
    if tags:
        post = f"{post}\n\n{tags}"
    return _trim_to_limit(post)


def generate_post(item: NewsItem, config: dict | None = None) -> dict[str, str]:
    config = config or load_config()
    api_key = os.getenv("OPENAI_API_KEY")
    if not api_key:
        text = _fallback_post(item, config)
        return {"text": text, "mode": "quote" if item.kind == "post" else "original"}

    client = OpenAI(api_key=api_key)
    tags = " ".join(_pick_hashtags(config, item.text))
    voice = config["voice"]["style_notes"]

    prompt = f"""
You are 𝕏-Bot posting as @01Ananto on X about Tesla news.

VOICE:
{voice}

SOURCE ({item.source} / @{item.author_username}):
{item.text[:1200]}

SOURCE URL: {item.url}

RULES:
- Write ONE post only, max 260 characters before hashtags.
- Sound human, not like AI or a news bot.
- Add a short opinion or takeaway — what matters and why Tesla people should care.
- Only post if this is actually important; if the source is weak, keep it skeptical and brief.
- Do NOT start with "BREAKING" unless it truly is major news.
- Do NOT use more than 1 emoji.
- Do NOT mention being a bot.
- If quoting a post, write text that works as a quote-tweet caption (no need to repeat the whole story).
- End with these hashtags on a new line: {tags}

Return only the tweet text.
""".strip()

    response = client.chat.completions.create(
        model=os.getenv("OPENAI_MODEL", "gpt-4o-mini"),
        messages=[
            {"role": "system", "content": "You write viral but authentic Tesla posts for X."},
            {"role": "user", "content": prompt},
        ],
        temperature=0.85,
        max_tokens=180,
    )
    text = (response.choices[0].message.content or "").strip()
    text = re.sub(r'^["\']|["\']$', "", text)
    text = _trim_to_limit(text)
    mode = "quote" if item.kind == "post" and item.id.isdigit() else "original"
    return {"text": text, "mode": mode}
