"""Deterministic samples of public ATS feeds with multiple office locations."""

from __future__ import annotations

import unittest
from unittest.mock import Mock

from jobtracker.core.models import CollectionContext
from jobtracker.sources.registry import resolve_source


class WorkableSourceTests(unittest.TestCase):
    def test_merges_location_rows_under_one_stable_posting(self):
        fetcher = Mock()
        remote_job = {
            "title": "Senior iOS Engineer",
            "shortcode": "ABC123",
            "url": "https://apply.workable.com/j/ABC123",
            "application_url": "https://apply.workable.com/j/ABC123/apply",
            "telecommuting": True,
            "employment_type": "Full-time",
            "published_on": "2026-11-01",
            "department": "Engineering",
            "description": "<p>Build iOS apps.</p>",
        }
        fetcher.get_json.return_value = {
            "name": "Example Labs",
            "jobs": [
                {**remote_job, "locations": [{"city": "Paris", "country": "France"}]},
                {
                    **remote_job,
                    "locations": [
                        {"city": "Berlin", "country": "Germany"},
                        {"city": "Hidden office", "hidden": True},
                    ],
                },
            ],
        }
        ctx = CollectionContext(
            fetcher=fetcher,
            targets={"role_lane": {"include_terms": ["iOS"]}},
            options={"board_tokens": ["example"]},
        )

        rows, status, blockers = resolve_source("workable").discover(ctx)

        self.assertEqual((status, blockers), ("completed", []))
        self.assertEqual(len(rows), 1)
        candidate = rows[0]
        self.assertEqual(candidate.external_id, "workable:example:ABC123")
        self.assertEqual(candidate.company, "Example Labs")
        self.assertEqual(candidate.location, "Paris, France; Berlin, Germany")
        self.assertEqual(candidate.work_model, "Remote")
        self.assertEqual(candidate.engagement_type, "Full-time")
        self.assertEqual(candidate.apply_url, remote_job["application_url"])
        self.assertEqual(candidate.metadata["department"], "Engineering")
        self.assertEqual(candidate.first_seen_at, "2026-11-01T00:00:00+00:00")

    def test_reports_malformed_listing_instead_of_a_successful_empty_run(self):
        fetcher = Mock()
        fetcher.get_json.return_value = {"error": "Unexpected output"}
        ctx = CollectionContext(fetcher=fetcher, options={"board_tokens": ["broken"]})

        rows, status, blockers = resolve_source("workable").discover(ctx)

        self.assertEqual((rows, status), ([], "partial"))
        self.assertIn("broken", blockers[0])


class PersonioSourceTests(unittest.TestCase):
    def test_reads_english_xml_offices_and_retains_good_board_when_another_fails(self):
        fetcher = Mock()
        fetcher.get_text.side_effect = [
            """
            <workzag-jobs>
              <position>
                <id>42</id><name>Senior iOS Engineer</name><office>Lisbon</office>
                <additionalOffices><office>Remote, Portugal</office><office>Lisbon</office></additionalOffices>
                <department>Engineering</department><schedule>full-time</schedule>
                <subcompany>Example Lab GmbH</subcompany>
                <createdAt>2026-11-02T12:30:00+00:00</createdAt>
                <jobDescriptions><jobDescription><value><![CDATA[<p>Build iOS apps.</p>]]></value>
                </jobDescription></jobDescriptions>
              </position>
              <position><id>43</id><name>Recruiter</name></position>
            </workzag-jobs>
            """,
            "<html/>",
        ]
        ctx = CollectionContext(
            fetcher=fetcher,
            targets={"role_lane": {"include_terms": ["iOS"]}},
            options={"board_tokens": ["example", "broken"], "company_names": {"example": "Example Lab"}},
        )

        rows, status, blockers = resolve_source("personio").discover(ctx)

        self.assertEqual(status, "partial")
        self.assertEqual(len(rows), 1)
        self.assertIn("broken", blockers[0])
        self.assertEqual(ctx.metrics.jobs_skipped_by_filter, 1)
        candidate = rows[0]
        self.assertEqual(candidate.external_id, "personio:example:42")
        self.assertEqual(candidate.source_url, "https://example.jobs.personio.com/job/42?language=en")
        self.assertEqual(candidate.company, "Example Lab")
        self.assertEqual(candidate.metadata["legal_entity"], "Example Lab GmbH")
        self.assertEqual(candidate.location, "Lisbon; Remote, Portugal")
        self.assertEqual(candidate.work_model, "Remote")
        self.assertEqual(candidate.engagement_type, "Full-time")
        self.assertEqual(candidate.description, "Build iOS apps.")
        fetcher.get_text.assert_any_call("https://example.jobs.personio.com/xml?language=en", "api")


class PublicAtsFixtureRunTests(unittest.TestCase):
    def test_mapped_fixtures_build_validated_payloads(self):
        from datetime import datetime, timezone
        from pathlib import Path

        from jobtracker.provider_fetch import collect_provider_run

        fixtures = Path(__file__).resolve().parents[1] / "jobtracker/fixtures"
        expected = {
            "workable": ("Example Talent", "Paris, France; Berlin, Germany"),
            "personio": ("Example Engineering", "Lisbon; Remote, Portugal"),
        }
        for provider, (company, location) in expected.items():
            with self.subTest(provider=provider):
                result = collect_provider_run(
                    provider,
                    dry_run=True,
                    fixture_dir=fixtures / "provider_fetch",
                    targets_path=fixtures / "provider_targets.toml",
                    config_path=fixtures / "no-app-config.toml",
                    now=datetime(2026, 4, 29, tzinfo=timezone.utc),
                )
                self.assertEqual(result.status, "completed")
                self.assertEqual(result.metrics.api_request_count, 1)
                self.assertEqual(result.metrics.board_tokens, ["fixture"])
                self.assertEqual(len(result.payload["opportunities"]), 1)
                opportunity = result.payload["opportunities"][0]
                self.assertEqual(opportunity["company"], company)
                self.assertEqual(opportunity["location"], location)
                self.assertEqual(opportunity["work_model"], "Remote")
                self.assertIsNone(result.payload_path)
