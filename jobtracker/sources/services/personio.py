from __future__ import annotations

import re
import xml.etree.ElementTree as ET

from jobtracker.core.models import Candidate, CollectionContext
from jobtracker.sources.registry import register_source
from jobtracker.sources.shared.infer import (
    _excerpt,
    _infer_engagement_type,
    _infer_seniority,
    _infer_work_model,
    _matches_lane,
    _optional_iso,
)
from jobtracker.sources.shared.parse import _text_from_html
from jobtracker.sources.shared.payload import _is_duplicate, _load_existing_refs
from jobtracker.utils import normalize_space


@register_source
class PersonioSource:
    slug = "personio"

    def health(self, ctx: CollectionContext) -> list[str]:
        return []

    def discover(self, ctx: CollectionContext) -> tuple[list[Candidate], str, list[str]]:
        opts = ctx.options
        tokens = opts.get("board_tokens") or opts.get("tokens") or []
        tokens = list(dict.fromkeys(tokens))[: opts.get("max_boards") or None]
        ctx.metrics.board_tokens = tokens
        candidates: list[Candidate] = []
        blockers: list[str] = []
        company_names = opts.get("company_names") or {}
        for token in tokens:
            try:
                if not re.fullmatch(r"[a-z0-9-]+", token):
                    raise ValueError("invalid Personio board token")
                board = f"https://{token}.jobs.personio.com"
                root = ET.fromstring(ctx.fetcher.get_text(f"{board}/xml?language=en", "api"))
                if root.tag != "workzag-jobs":
                    raise ValueError("expected a Personio workzag-jobs feed")
                seen: set[str] = set()
                for item in root.findall("./position"):
                    job_id = normalize_space(item.findtext("id"))
                    if not job_id.isascii() or not job_id.isdigit() or job_id in seen:
                        continue
                    seen.add(job_id)
                    title = normalize_space(item.findtext("name"))
                    if not _matches_lane(title, ctx.role_lane):
                        ctx.metrics.jobs_skipped_by_filter += 1
                        continue
                    offices = [
                        item.findtext("office"),
                        *(e.text for e in item.findall("./additionalOffices/office")),
                    ]
                    location = "; ".join(dict.fromkeys(filter(None, map(normalize_space, offices))))
                    description = " ".join(
                        filter(
                            None,
                            (
                                _text_from_html(e.text)
                                for e in item.findall("./jobDescriptions/jobDescription/value")
                            ),
                        )
                    )
                    url = f"{board}/job/{job_id}?language=en"
                    published_at = _optional_iso(item.findtext("createdAt"))
                    legal_entity = normalize_space(item.findtext("subcompany")) or None
                    candidates.append(
                        Candidate(
                            external_id=f"{self.slug}:{token}:{job_id}",
                            title=title,
                            source_url=url,
                            apply_url=url,
                            company=normalize_space(company_names.get(token)) or legal_entity,
                            location=location or None,
                            work_model=_infer_work_model(title, location),
                            engagement_type=_infer_engagement_type(
                                item.findtext("schedule"), item.findtext("employmentType")
                            ),
                            seniority=_infer_seniority(title),
                            summary=_excerpt(description),
                            description=description or None,
                            first_seen_at=published_at,
                            last_seen_at=published_at,
                            metadata={
                                "provider": self.slug,
                                "board_token": token,
                                "department": item.findtext("department"),
                                "legal_entity": legal_entity,
                            },
                        )
                    )
            except Exception as exc:
                blockers.append(f"{self.slug} board {token} failed: {exc}")

        ctx.metrics.jobs_discovered = len(candidates)
        by_external_id, by_source_url = _load_existing_refs(ctx.conn, self.slug, candidates)
        emitted = []
        for candidate in candidates:
            if _is_duplicate(candidate, by_external_id, by_source_url):
                ctx.metrics.jobs_skipped_as_duplicates += 1
            else:
                emitted.append(candidate)
        ctx.metrics.jobs_emitted = len(emitted)
        ctx.metrics.partial_blockers.extend(blockers)
        return emitted, "partial" if blockers else "completed", blockers
