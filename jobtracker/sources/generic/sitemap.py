from __future__ import annotations

import re
import xml.etree.ElementTree as ET
from dataclasses import replace
from typing import Any

from jobtracker.core.models import Candidate, CollectionContext
from jobtracker.sources.shared.infer import (
    _excerpt,
    _infer_engagement_type,
    _infer_seniority,
    _infer_work_model,
    _matches_lane,
    _optional_iso,
)
from jobtracker.sources.shared.parse import _parse_json_ld_jobs, _text_from_html
from jobtracker.url_tools import clean_url
from jobtracker.utils import normalize_space


def _list_of_objects(value: Any) -> list[dict]:
    return [item for item in (value if isinstance(value, list) else [value]) if isinstance(item, dict)]


def _enrich(candidate: Candidate, ctx: CollectionContext) -> Candidate:
    jobs = _parse_json_ld_jobs(ctx.fetcher.get_text(candidate.source_url, "detail"))
    if len(jobs) != 1:
        raise ValueError("Expected one JobPosting in the detail page.")
    job = jobs[0]
    locations = [
        ", ".join(
            normalize_space(address[key])
            for key in ("addressLocality", "addressRegion", "addressCountry")
            if isinstance(address.get(key), str) and normalize_space(address[key])
        )
        for location in _list_of_objects(job.get("jobLocation"))
        for address in _list_of_objects(location.get("address"))
    ]
    countries = [
        normalize_space(area.get("name"))
        for area in _list_of_objects(job.get("applicantLocationRequirements"))
    ]
    organizations = _list_of_objects(job.get("hiringOrganization"))
    description = _text_from_html(job.get("description"))
    title = normalize_space(job.get("title")) or candidate.title
    published_at = _optional_iso(job.get("datePosted"))
    employment_type = normalize_space(job.get("employmentType")).replace("_", " ")
    return replace(
        candidate,
        title=title,
        company=(normalize_space(organizations[0].get("name")) or None) if organizations else None,
        location=", ".join(dict.fromkeys(place for place in locations + countries if place)) or None,
        work_model=_infer_work_model(job.get("jobLocationType")),
        engagement_type=_infer_engagement_type(employment_type),
        seniority=_infer_seniority(title),
        summary=_excerpt(description),
        description=description or None,
        first_seen_at=published_at,
        last_seen_at=published_at,
    )


class SitemapSource:
    slug: str = "sitemap"

    def health(self, ctx: CollectionContext) -> list[str]:
        return []

    def discover(self, ctx: CollectionContext) -> tuple[list[Candidate], str, list[str]]:
        opts = ctx.options
        sitemap_urls = opts.get("sitemap_urls") or [opts.get("sitemap_url")]
        url_pattern = opts.get("url_pattern")
        lane = ctx.role_lane
        metrics = ctx.metrics
        candidates: list[Candidate] = []
        blockers: list[str] = []
        detail_limit = int(opts.get("detail_limit", 10)) if opts.get("jsonld_details") else 0
        detail_requests = 0
        pattern = re.compile(url_pattern) if url_pattern else None
        for sitemap_url in [url for url in sitemap_urls if url]:
            try:
                root = ET.fromstring(ctx.fetcher.get_text(sitemap_url, "list"))
                ns = {"sm": "http://www.sitemaps.org/schemas/sitemap/0.9"}
                for loc in root.findall(".//sm:loc", ns) or root.findall(".//loc"):
                    source_url = clean_url(loc.text)
                    if not source_url:
                        continue
                    if pattern and not pattern.search(source_url):
                        continue
                    title = normalize_space(source_url.rsplit("/", 1)[-1].replace("-", " "))
                    if not _matches_lane(title, lane):
                        metrics.jobs_skipped_by_filter += 1
                        continue
                    candidate = Candidate(
                        external_id=source_url,
                        title=title,
                        source_url=source_url,
                        apply_url=source_url,
                        seniority=_infer_seniority(title),
                        metadata={"provider": self.slug},
                    )
                    if detail_requests < detail_limit:
                        detail_requests += 1
                        try:
                            candidate = _enrich(candidate, ctx)
                        except Exception as exc:
                            blockers.append(f"Sitemap detail failed for {source_url}: {exc}")
                    candidates.append(candidate)
            except Exception as exc:
                blockers.append(f"Sitemap fetch failed for {sitemap_url}: {exc}")
        metrics.jobs_discovered = len(candidates)
        metrics.jobs_emitted = len(candidates)
        status = "partial" if blockers else "completed"
        return candidates, status, blockers
