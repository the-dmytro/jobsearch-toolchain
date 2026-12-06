from __future__ import annotations

from dataclasses import replace
from typing import Any

from jobtracker.core.models import Candidate, FetchMetrics
from jobtracker.sources.generic.json_api import JsonApiSource
from jobtracker.sources.registry import register_source
from jobtracker.sources.shared.infer import _infer_engagement_type, _infer_work_model
from jobtracker.url_tools import clean_url
from jobtracker.utils import normalize_space


def _locations(job: dict[str, Any]) -> list[str]:
    locations = job.get("locations") or [
        {"city": job.get("city"), "region": job.get("state"), "country": job.get("country")}
    ]
    return [
        ", ".join(
            dict.fromkeys(
                value
                for key in ("city", "region", "country")
                if (value := normalize_space(location.get(key)))
            )
        )
        for location in locations
        if isinstance(location, dict) and not location.get("hidden")
    ]


@register_source
class WorkableSource(JsonApiSource):
    slug = "workable"
    api_url_template = "https://www.workable.com/api/accounts/{token}?details=true"
    external_id_prefix = "workable:"

    def _extract_jobs(self, payload: Any) -> list[dict[str, Any]]:
        if not isinstance(payload, dict) or not isinstance(payload.get("jobs"), list):
            raise ValueError("expected a Workable jobs array")
        jobs: dict[str, dict[str, Any]] = {}
        for row in payload["jobs"]:
            if not isinstance(row, dict):
                continue
            key = normalize_space(row.get("shortcode")) or clean_url(row.get("url"))
            if not key:
                continue
            job = jobs.setdefault(key, {**row, "company": payload.get("name"), "offices": []})
            job["offices"].extend(_locations(row))
        return list(jobs.values())

    def _parse_job(
        self, item: dict[str, Any], token: str, lane: dict[str, Any], metrics: FetchMetrics
    ) -> Candidate | None:
        date = item.get("published_on")
        location = "; ".join(dict.fromkeys(filter(None, item["offices"])))
        candidate = super()._parse_job(
            {
                **item,
                "id": item.get("shortcode") or item.get("url"),
                "hostedUrl": item.get("url"),
                "location": location,
                "first_published": date,
            },
            token,
            lane,
            metrics,
        )
        if candidate is None:
            return None
        work_model = _infer_work_model(candidate.title, location)
        return replace(
            candidate,
            apply_url=clean_url(item.get("application_url")) or candidate.source_url,
            work_model=work_model or ("Remote" if item.get("telecommuting") is True else None),
            engagement_type=_infer_engagement_type(item.get("employment_type")),
            metadata={**candidate.metadata, "department": item.get("department")},
        )
