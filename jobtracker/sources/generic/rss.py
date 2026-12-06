from __future__ import annotations

import xml.etree.ElementTree as ET
from typing import Any

from jobtracker.core.models import Candidate, CollectionContext
from jobtracker.sources.shared.infer import (
    _excerpt,
    _infer_seniority,
    _infer_work_model,
    _matches_lane,
    _optional_iso,
)
from jobtracker.sources.shared.parse import _first_link_text_from_html, _text_from_html
from jobtracker.url_tools import clean_url
from jobtracker.utils import normalize_space


def _field(element: ET.Element, path: str | None) -> str | None:
    if not path:
        return None
    values = (normalize_space(node.text) for node in element.findall(path))
    return ", ".join(dict.fromkeys(value for value in values if value)) or None


def _parse_item(
    item: ET.Element, channel: ET.Element, opts: dict[str, Any], slug: str, source_url: str
) -> Candidate:
    title = normalize_space(item.findtext("title"))
    description_html = item.findtext("description")
    published_at = _optional_iso(item.findtext("pubDate"))
    company = (
        opts.get("company")
        or _field(item, opts.get("company_path"))
        or _field(channel, opts.get("channel_company_path"))
    )
    separator = opts.get("company_title_separator")
    if separator and separator in title:
        prefix, job_title = title.split(separator, 1)
        title = normalize_space(job_title)
        company = company or normalize_space(prefix)
    if not company and not (separator or opts.get("company_path") or opts.get("channel_company_path")):
        company = _first_link_text_from_html(description_html)
    work_model = _field(item, opts.get("work_model_path"))
    mapped = {str(k).lower(): v for k, v in (opts.get("work_model_map") or {}).items()}
    work_model = mapped.get((work_model or "").lower()) or _infer_work_model(work_model)
    metadata = {"provider": slug}
    department = _field(item, opts.get("department_path"))
    if department:
        metadata["department"] = department
    return Candidate(
        external_id=source_url,
        title=title,
        source_url=source_url,
        apply_url=source_url,
        company=company,
        location=_field(item, opts.get("location_path")),
        work_model=work_model or opts.get("work_model"),
        seniority=_infer_seniority(title),
        summary=_excerpt(_text_from_html(description_html)),
        first_seen_at=published_at,
        last_seen_at=published_at,
        metadata=metadata,
    )


class RssSource:
    slug: str = "rss"

    def health(self, ctx: CollectionContext) -> list[str]:
        return []

    def discover(self, ctx: CollectionContext) -> tuple[list[Candidate], str, list[str]]:
        opts = ctx.options
        feed_urls = opts.get("feed_urls") or [opts.get("feed_url")]
        lane = ctx.role_lane
        metrics = ctx.metrics
        candidates: list[Candidate] = []
        blockers: list[str] = []
        for feed_url in [url for url in feed_urls if url]:
            try:
                root = ET.fromstring(ctx.fetcher.get_text(feed_url, "list"))
                channel = root.find("channel")
                if root.tag != "rss" or channel is None:
                    raise ValueError("Expected an RSS channel.")
                for item in channel.findall("item"):
                    source_url = clean_url(item.findtext("link"))
                    if not source_url:
                        continue
                    candidate = _parse_item(item, channel, opts, self.slug, source_url)
                    if not _matches_lane(candidate.title, lane):
                        metrics.jobs_skipped_by_filter += 1
                        continue
                    candidates.append(candidate)
            except Exception as exc:
                blockers.append(f"RSS fetch failed for {feed_url}: {exc}")
        metrics.jobs_discovered = len(candidates)
        metrics.jobs_emitted = len(candidates)
        status = "partial" if blockers else "completed"
        return candidates, status, blockers
