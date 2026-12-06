from __future__ import annotations

import unittest
from urllib.parse import parse_qs, urlsplit

from jobtracker.core.models import CollectionContext
from jobtracker.sources.services.hacker_news import HackerNewsSource


class HackerNewsHiringSourceTests(unittest.TestCase):
    def setUp(self):
        self.responses = {
            "/v0/user/whoishiring.json": {"submitted": [18, 12, 19, 18]},
            "/v0/item/19.json": {
                "id": 19,
                "by": "whoishiring",
                "type": "story",
                "title": "Ask HN: Who wants to be hired? (November 2026)",
            },
            "/v0/item/18.json": {
                "id": 18,
                "by": "whoishiring",
                "type": "story",
                "title": "Ask HN: Who is hiring? (November 2026)",
            },
            "/api/v1/search_by_date": {"nbPages": 1, "nbHits": 0, "hits": []},
        }
        self.requests = []
        self.ctx = CollectionContext(
            fetcher=self,
            provider_slug="hacker-news",
            targets={"role_lane": {"include_terms": ["ios", "ai"], "exclude_terms": ["junior"]}},
        )

    def get_json(self, url, kind):
        parsed = urlsplit(url)
        self.requests.append((parsed.path, parse_qs(parsed.query), kind))
        page = parse_qs(parsed.query).get("page", [None])[0]
        response = self.responses.get((parsed.path, page), self.responses[parsed.path])
        if isinstance(response, Exception):
            raise response
        return response

    def comment(self, comment_id, text, *, parent=18, **fields):
        index = self.responses["/api/v1/search_by_date"]
        index["hits"].append({"objectID": str(comment_id), "comment_text": text, "parent_id": parent})
        index["nbHits"] += 1
        self.responses[f"/v0/item/{comment_id}.json"] = {
            "id": comment_id,
            "type": "comment",
            "parent": parent,
            "text": text,
            "time": 1793635200,
            **fields,
        }

    def test_latest_hiring_thread_and_live_matching_top_level_posts(self):
        self.comment(20, "Example Studio | Senior iOS Engineer | Remote EU<p>We build apps.")
        self.comment(21, "Rail Logistics Engineer<p>Experience maintaining trains.")
        self.comment(22, "Nested reply about AI", parent=20)
        self.comment(23, "Example AI | AI Engineer", dead=True)
        self.comment(24, "Example AI | AI Engineer", deleted=True)
        self.comment(25, "Example | Junior iOS Engineer")
        self.comment(26, "Stale index entry for iOS Engineer")
        self.responses["/v0/item/26.json"]["text"] = "This role is for a finance analyst."
        candidates, status, blockers = HackerNewsSource().discover(self.ctx)

        self.assertEqual(status, "completed")
        self.assertEqual(blockers, [])
        self.assertEqual([item.external_id for item in candidates], ["20"])
        candidate = candidates[0]
        self.assertEqual(candidate.company, "Example Studio")
        self.assertEqual(candidate.title, "Example Studio | Senior iOS Engineer | Remote EU")
        self.assertEqual(candidate.work_model, "Remote")
        self.assertEqual(candidate.source_url, "https://news.ycombinator.com/item?id=20")
        self.assertEqual(candidate.apply_url, candidate.source_url)
        self.assertEqual(candidate.metadata["thread_id"], 18)
        self.assertEqual(self.ctx.metrics.jobs_skipped_by_filter, 2)
        self.assertEqual(self.ctx.metrics.jobs_emitted, 1)
        urls = [path for path, _, _ in self.requests]
        for comment_id in (21, 22, 25):
            self.assertNotIn(f"/v0/item/{comment_id}.json", urls)
        index_request = next(query for path, query, _ in self.requests if path == "/api/v1/search_by_date")
        self.assertEqual(index_request["numericFilters"], ["parent_id=18"])

    def test_failed_detail_keeps_successful_comments_and_reports_partial(self):
        self.comment(20, "Example Studio | Senior iOS Engineer")
        self.comment(24, "Example AI | AI Engineer")
        self.responses["/v0/item/24.json"] = RuntimeError("upstream network failure")

        candidates, status, blockers = HackerNewsSource().discover(self.ctx)

        self.assertEqual([item.external_id for item in candidates], ["20"])
        self.assertEqual(status, "partial")
        self.assertIn("comment 24", blockers[0])
        self.assertEqual(blockers, self.ctx.metrics.partial_blockers)

    def test_bounded_comment_scan_reports_partial(self):
        self.ctx.options["max_comments"] = 1
        self.comment(20, "Example Studio | iOS Engineer")
        self.comment(25, "Second Studio | iOS Engineer")

        candidates, status, blockers = HackerNewsSource().discover(self.ctx)

        self.assertEqual([item.external_id for item in candidates], ["20"])
        self.assertEqual(status, "partial")
        self.assertIn("comment limit 1", blockers[0])

    def test_pagination_deduplicates_comments_and_preserves_order(self):
        self.comment(20, "Example Studio | iOS Engineer")
        self.comment(25, "Second Studio | iOS Engineer")
        index = self.responses["/api/v1/search_by_date"]
        first, second = index["hits"]
        index.update(nbPages=2, hits=[first])
        self.responses[("/api/v1/search_by_date", "1")] = {
            "nbPages": 2,
            "nbHits": 2,
            "hits": [first, second],
        }

        candidates, status, blockers = HackerNewsSource().discover(self.ctx)

        self.assertEqual([item.external_id for item in candidates], ["20", "25"])
        self.assertEqual((status, blockers), ("completed", []))
        self.assertEqual(sum(path == "/v0/item/20.json" for path, _, _ in self.requests), 1)

    def test_invalid_index_reports_partial(self):
        self.responses["/api/v1/search_by_date"] = {"hits": {}, "nbPages": 1, "nbHits": 1}

        candidates, status, blockers = HackerNewsSource().discover(self.ctx)

        self.assertEqual(candidates, [])
        self.assertEqual(status, "partial")
        self.assertIn("comment index page 1", blockers[0])


if __name__ == "__main__":
    unittest.main()
