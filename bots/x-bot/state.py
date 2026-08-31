"""Persistent state for deduplication and rate limiting."""

from __future__ import annotations

import json
import os
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


@dataclass
class BotState:
    seen_ids: set[str] = field(default_factory=set)
    posted_ids: list[str] = field(default_factory=list)
    last_post_at: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "seen_ids": sorted(self.seen_ids),
            "posted_ids": self.posted_ids[-500:],
            "last_post_at": self.last_post_at,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "BotState":
        return cls(
            seen_ids=set(data.get("seen_ids", [])),
            posted_ids=list(data.get("posted_ids", [])),
            last_post_at=data.get("last_post_at"),
        )


class StateStore:
    def __init__(self, path: str | Path | None = None) -> None:
        default = Path(__file__).resolve().parent / "data" / "state.json"
        self.path = Path(path or os.getenv("STATE_PATH", default))
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.state = self._load()

    def _load(self) -> BotState:
        if not self.path.exists():
            return BotState()
        try:
            with self.path.open("r", encoding="utf-8") as handle:
                return BotState.from_dict(json.load(handle))
        except (json.JSONDecodeError, OSError):
            return BotState()

    def save(self) -> None:
        with self.path.open("w", encoding="utf-8") as handle:
            json.dump(self.state.to_dict(), handle, indent=2)

    def has_seen(self, item_id: str) -> bool:
        return item_id in self.state.seen_ids or item_id in self.state.posted_ids

    def mark_seen(self, item_id: str) -> None:
        self.state.seen_ids.add(item_id)

    def mark_posted(self, item_id: str) -> None:
        self.state.posted_ids.append(item_id)
        self.state.seen_ids.add(item_id)
        self.state.last_post_at = _utc_now()

    def minutes_since_last_post(self) -> float | None:
        if not self.state.last_post_at:
            return None
        last = datetime.fromisoformat(self.state.last_post_at)
        delta = datetime.now(timezone.utc) - last
        return delta.total_seconds() / 60
