from __future__ import annotations

from urllib.parse import urljoin, urlsplit, urlunsplit

from bs4 import Tag

from jobtracker.core.models import Candidate, CollectionContext
from jobtracker.sources.shared.infer import (
    _excerpt,
    _infer_seniority,
    _infer_work_model,
    _matches_lane,
)
from jobtracker.sources.shared.parse import _soup
from jobtracker.url_tools import clean_url
from jobtracker.utils import normalize_space


def _selected_text(element: Tag, selector: str | None) -> str | None:
    node = element.select_one(selector) if selector else None
    if node is None:
        return None
    return normalize_space(node.get_text(" ", strip=True)) or None


class HtmlSource:
    slug: str = "html"

    def health(self, ctx: CollectionContext) -> list[str]:
        return []

    def discover(self, ctx: CollectionContext) -> tuple[list[Candidate], str, list[str]]:
        opts = ctx.options
        listing_urls = opts.get("listing_urls") or [opts.get("listing_url")]
        base_url = opts.get("base_url") or ""
        link_selector = opts.get("link_selector") or "a[href]"
        item_selector = opts.get("item_selector")
        title_selector = opts.get("title_selector")
        company_selector = opts.get("company_selector")
        location_selector = opts.get("location_selector")
        summary_selector = opts.get("summary_selector")
        lane = ctx.role_lane
        metrics = ctx.metrics
        candidates: list[Candidate] = []
        blockers: list[str] = []
        seen: set[str] = set()
        for listing_url in [url for url in listing_urls if url]:
            try:
                soup = _soup(ctx.fetcher.get_text(listing_url, "list"))
                rows = soup.select(item_selector or link_selector)
                matched_item = False
                for row in rows:
                    anchor = row.select_one(link_selector) if item_selector else row
                    href = anchor.get("href") if anchor else None
                    if not href:
                        continue
                    title = (
                        _selected_text(row, title_selector)
                        if title_selector
                        else normalize_space(anchor.get_text(" ", strip=True))
                    )
                    if not title:
                        continue
                    absolute_url = urljoin(base_url or listing_url, href)
                    if opts.get("strip_query"):
                        absolute_url = urlunsplit(urlsplit(absolute_url)._replace(query=""))
                    source_url = clean_url(absolute_url)
                    if not source_url:
                        continue
                    matched_item = True
                    if not _matches_lane(title, lane):
                        metrics.jobs_skipped_by_filter += 1
                        continue
                    if source_url in seen:
                        continue
                    seen.add(source_url)
                    location = _selected_text(row, location_selector)
                    candidates.append(
                        Candidate(
                            external_id=source_url,
                            title=title,
                            source_url=source_url,
                            apply_url=source_url,
                            company=_selected_text(row, company_selector),
                            location=location,
                            work_model=_infer_work_model(location, title) if item_selector else None,
                            engagement_type=opts.get("engagement_type"),
                            seniority=_infer_seniority(title),
                            summary=_excerpt(_selected_text(row, summary_selector) or title),
                            metadata={"provider": self.slug},
                        )
                    )
                if opts.get("require_items") and not matched_item:
                    blockers.append(f"HTML listing {listing_url}: no matching listing items found.")
            except Exception as exc:
                blockers.append(f"HTML listing fetch failed for {listing_url}: {exc}")
        metrics.jobs_discovered = len(candidates)
        metrics.jobs_emitted = len(candidates)
        status = "partial" if blockers else "completed"
        return candidates, status, blockers
