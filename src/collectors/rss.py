from __future__ import annotations

from typing import Any

import feedparser
import requests

from src.models import Candidate
from src.utils import USER_AGENT, clean_text, stable_id, truncate_text


def _read_feed(url: str) -> feedparser.FeedParserDict:
    response = requests.get(url, headers={"User-Agent": USER_AGENT}, timeout=25)
    response.raise_for_status()
    return feedparser.parse(response.content)


def _candidate_from_entry(
    entry: Any, source: str, feed_url: str, content_kind: str
) -> Candidate:
    link = entry.get("link", "")
    title = clean_text(entry.get("title"))
    full_description = clean_text(entry.get("summary") or entry.get("description"))
    description = truncate_text(full_description or title)
    published = entry.get("published") or entry.get("updated") or ""
    tags = [tag.get("term", "") for tag in entry.get("tags", []) if tag.get("term")]
    identity = entry.get("id") or link or title
    return Candidate(
        id=stable_id(source.lower().replace(" ", "-"), identity),
        source=source,
        name=title or "Untitled feed item",
        url=link,
        description=description or title,
        published_at=published,
        author=clean_text(entry.get("author")),
        tags=tags,
        evidence=[f"Published via {source}", published] if published else [f"Published via {source}"],
        raw_text=truncate_text(" ".join([title, full_description, " ".join(tags)]), 1800),
        metadata={
            "feed_url": feed_url,
            "content_kind": content_kind,
            "original_title": title,
        },
    )


def collect_feeds(
    config: dict[str, Any], source_key: str, source_name: str, content_kind: str, limit: int
) -> tuple[list[Candidate], list[str]]:
    source_config = config["sources"][source_key]
    if not source_config.get("enabled", True):
        return [], []

    candidates: list[Candidate] = []
    warnings: list[str] = []
    for feed_url in source_config.get("feeds", []):
        try:
            parsed = _read_feed(feed_url)
            if parsed.bozo and not parsed.entries:
                raise ValueError("No entries in malformed feed")
            title = source_name
            if content_kind == "news":
                title = clean_text(parsed.feed.get("title")) or "AI News"
            entries = [
                _candidate_from_entry(entry, title, feed_url, content_kind)
                for entry in parsed.entries[:limit]
            ]
        except (requests.RequestException, ValueError) as exc:
            warnings.append(f"{source_name} ({feed_url}): {type(exc).__name__}: {exc}")
            continue
        candidates.extend(entries)
    return candidates, warnings


def collect_producthunt(config: dict[str, Any]) -> tuple[list[Candidate], list[str]]:
    return collect_feeds(config, "producthunt", "Product Hunt", "product_launch", 40)


def collect_news(config: dict[str, Any]) -> tuple[list[Candidate], list[str]]:
    return collect_feeds(config, "news", "AI news RSS", "news", 50)
