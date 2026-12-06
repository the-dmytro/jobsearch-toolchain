from __future__ import annotations

import unittest
from dataclasses import dataclass

from jobtracker.core.models import CollectionContext, FetchMetrics
from jobtracker.sources.generic.html import HtmlSource


@dataclass
class HtmlFetcher:
    markup: str

    def get_text(self, url: str, kind: str) -> str:
        return self.markup


class HtmlSourceCardsTests(unittest.TestCase):
    url = "https://jobs.example.invalid/projects"

    def context(self, markup: str, **options) -> CollectionContext:
        return CollectionContext(
            conn=None,
            fetcher=HtmlFetcher(markup),
            targets={"role_lane": {"include_terms": ["ios"]}},
            metrics=FetchMetrics(),
            provider_slug="example",
            options={"listing_url": self.url, "require_items": True, **options},
        )

    def test_card_with_sibling_title_and_empty_link_text(self) -> None:
        context = self.context(
            """
            <article>
              <h2>Senior iOS Engineer</h2>
              <div class="company">Example Ltd</div>
              <div class="location">Berlin (remote)</div>
              <div class="summary">Part-time development</div>
              <a href="/projects/example?returnPath=/projects"></a>
            </article>
            <article><h2>Senior Android Engineer</h2><a href="/projects/other"></a></article>
            """,
            item_selector="article",
            link_selector="a[href]",
            title_selector="h2",
            company_selector=".company",
            location_selector=".location",
            summary_selector=".summary",
            engagement_type="Contract",
            strip_query=True,
        )

        candidates, status, blockers = HtmlSource().discover(context)

        self.assertEqual(status, "completed")
        self.assertEqual(blockers, [])
        self.assertEqual(context.metrics.jobs_skipped_by_filter, 1)
        self.assertEqual(len(candidates), 1)
        candidate = candidates[0]
        self.assertEqual(candidate.title, "Senior iOS Engineer")
        self.assertEqual(candidate.external_id, "https://jobs.example.invalid/projects/example")
        self.assertEqual(candidate.company, "Example Ltd")
        self.assertEqual(candidate.location, "Berlin (remote)")
        self.assertEqual(candidate.work_model, "Remote")
        self.assertEqual(candidate.engagement_type, "Contract")
        self.assertEqual(candidate.summary, "Part-time development")

    def test_nested_title_ignores_other_anchor_text(self) -> None:
        context = self.context(
            '<a href="/projects/one"><h2>iOS Lead</h2><span>Apply now</span></a>',
            title_selector="h2",
        )

        candidates, status, _ = HtmlSource().discover(context)

        self.assertEqual(status, "completed")
        self.assertEqual([candidate.title for candidate in candidates], ["iOS Lead"])

    def test_missing_cards_are_partial_but_filtered_cards_are_completed(self) -> None:
        for markup, expected_status in [
            ("<div>Sign in</div>", "partial"),
            ("<a href='/projects/one'>Android Lead</a>", "completed"),
        ]:
            with self.subTest(expected_status=expected_status):
                candidates, status, blockers = HtmlSource().discover(self.context(markup))
                self.assertEqual(candidates, [])
                self.assertEqual(status, expected_status)
                self.assertEqual(bool(blockers), expected_status == "partial")
