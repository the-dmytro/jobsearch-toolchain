from __future__ import annotations

import re
from collections.abc import Iterator
from datetime import datetime, timezone
from typing import Any
from urllib.parse import urlencode

from jobtracker.core.models import Candidate, CollectionContext
from jobtracker.sources.registry import register_source
from jobtracker.sources.shared.infer import (
    _excerpt,
    _find_money_text,
    _infer_engagement_type,
    _infer_seniority,
    _infer_work_model,
)
from jobtracker.sources.shared.parse import _text_from_html
from jobtracker.utils import normalize_name, normalize_space

_API_URL = "https://hacker-news.firebaseio.com/v0"
_INDEX_URL = "https://hn.algolia.com/api/v1/search_by_date"
_THREAD_AUTHOR = "whoishiring"
_THREAD_TITLE = "ask hn: who is hiring? ("
_POST_HEADING_END = re.compile(r"<(?:p|br)\b[^>]*>|\n\s*\n", re.IGNORECASE)
_MAX_THREAD_LOOKUP = 8
_PAGE_SIZE = 100
_MAX_COMMENTS = 500


def _matches_post(text: str, lane: dict[str, Any]) -> bool:
    words = f" {normalize_name(text)} "

    def has_phrase(term: str) -> bool:
        normalized = normalize_name(term)
        return bool(normalized and f" {normalized} " in words)

    return any(has_phrase(term) for term in (lane.get("include_terms") or [])) and not any(
        has_phrase(term) for term in (lane.get("exclude_terms") or [])
    )


def _load_item(ctx: CollectionContext, item_id: int, kind: str) -> dict[str, Any]:
    item = ctx.fetcher.get_json(f"{_API_URL}/item/{item_id}.json", kind)
    if item is None:
        return {}
    if not isinstance(item, dict) or item.get("id") != item_id:
        raise ValueError("unexpected item response")
    return item


def _latest_thread(ctx: CollectionContext) -> dict[str, Any]:
    profile = ctx.fetcher.get_json(f"{_API_URL}/user/{_THREAD_AUTHOR}.json", "api")
    submitted = profile.get("submitted") if isinstance(profile, dict) else None
    if not isinstance(submitted, list):
        raise ValueError("the hiring account returned no submissions list")
    recent_ids = sorted({item for item in submitted if type(item) is int}, reverse=True)
    for item_id in recent_ids[:_MAX_THREAD_LOOKUP]:
        story = _load_item(ctx, item_id, "api")
        if (
            story.get("by") == _THREAD_AUTHOR
            and story.get("type") == "story"
            and not story.get("dead")
            and not story.get("deleted")
            and normalize_space(story.get("title")).casefold().startswith(_THREAD_TITLE)
        ):
            return story
    raise ValueError(f"no live monthly thread in the {_MAX_THREAD_LOOKUP} latest submissions")


def _comment_ids(
    ctx: CollectionContext, thread_id: int, limit: int, blockers: list[str]
) -> Iterator[tuple[int, str]]:
    seen: set[int] = set()
    page_size = min(limit, _PAGE_SIZE)
    for page in range((limit + page_size - 1) // page_size):
        query = urlencode(
            {
                "tags": f"comment,story_{thread_id}",
                "numericFilters": f"parent_id={thread_id}",
                "hitsPerPage": page_size,
                "page": page,
            }
        )
        try:
            payload = ctx.fetcher.get_json(f"{_INDEX_URL}?{query}", "list")
            hits = payload.get("hits") if isinstance(payload, dict) else None
            page_count = payload.get("nbPages") if isinstance(payload, dict) else None
            total = payload.get("nbHits") if isinstance(payload, dict) else None
            if (
                not isinstance(hits, list)
                or type(page_count) is not int
                or page_count < 0
                or type(total) is not int
                or total < 0
            ):
                raise ValueError("unexpected comment index response")
        except Exception as exc:
            blockers.append(f"HN thread {thread_id}, comment index page {page + 1}: {exc}")
            return
        for hit in hits[: min(limit - page * page_size, page_size)]:
            if not isinstance(hit, dict) or hit.get("parent_id") != thread_id:
                continue
            object_id = str(hit.get("objectID", ""))
            raw_text = hit.get("comment_text")
            if not object_id.isascii() or not object_id.isdecimal() or not isinstance(raw_text, str):
                continue
            comment_id = int(object_id)
            if comment_id not in seen:
                seen.add(comment_id)
                yield comment_id, _text_from_html(raw_text)
        if page + 1 >= page_count:
            break
    if total > limit:
        blockers.append(f"HN thread {thread_id}: comment limit {limit} reached")


def _candidate(item: dict[str, Any], thread_id: int, lane: dict[str, Any]) -> Candidate | None:
    raw_text = item.get("text")
    if (
        item.get("type") != "comment"
        or item.get("parent") != thread_id
        or item.get("dead")
        or item.get("deleted")
        or not isinstance(raw_text, str)
    ):
        return None
    description = _text_from_html(raw_text)
    if not _matches_post(description, lane):
        return None
    heading = _text_from_html(_POST_HEADING_END.split(raw_text, maxsplit=1)[0])
    title = _excerpt(heading or description, limit=180)
    if title is None:
        return None
    timestamp = item.get("time")
    posted_at = (
        datetime.fromtimestamp(timestamp, tz=timezone.utc).isoformat() if type(timestamp) is int else None
    )
    item_id = item["id"]
    permalink = f"https://news.ycombinator.com/item?id={item_id}"
    company, separator, _ = heading.partition("|")
    return Candidate(
        external_id=str(item_id),
        title=title,
        source_url=permalink,
        apply_url=permalink,
        company=(normalize_space(company) or None) if separator else None,
        work_model=_infer_work_model(heading),
        engagement_type=_infer_engagement_type(heading),
        seniority=_infer_seniority(heading),
        compensation_text=_find_money_text(heading),
        summary=_excerpt(description),
        description=description,
        first_seen_at=posted_at,
        last_seen_at=posted_at,
        metadata={"provider": "hacker-news", "thread_id": thread_id},
    )


@register_source
class HackerNewsSource:
    slug = "hacker-news"

    def health(self, ctx: CollectionContext) -> list[str]:
        return []

    def discover(self, ctx: CollectionContext) -> tuple[list[Candidate], str, list[str]]:
        candidates: list[Candidate] = []
        blockers: list[str] = []
        try:
            thread_id = _latest_thread(ctx)["id"]
            limit = max(1, min(int(ctx.options.get("max_comments", _MAX_COMMENTS)), _MAX_COMMENTS))
        except Exception as exc:
            blockers.append(f"HN monthly hiring thread: {exc}")
        else:
            for comment_id, indexed_text in _comment_ids(ctx, thread_id, limit, blockers):
                if not _matches_post(indexed_text, ctx.role_lane):
                    ctx.metrics.jobs_skipped_by_filter += 1
                    continue
                try:
                    item = _load_item(ctx, comment_id, "detail")
                    candidate = _candidate(item, thread_id, ctx.role_lane)
                except Exception as exc:
                    blockers.append(f"HN thread {thread_id}, comment {comment_id}: {exc}")
                    continue
                if candidate:
                    candidates.append(candidate)
        ctx.metrics.jobs_discovered = len(candidates)
        ctx.metrics.jobs_emitted = len(candidates)
        ctx.metrics.partial_blockers.extend(blockers)
        return candidates, "partial" if blockers else "completed", blockers
