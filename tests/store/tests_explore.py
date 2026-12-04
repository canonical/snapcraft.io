import unittest
from unittest.mock import patch, Mock
import requests
import responses
from flask_testing import TestCase
from webapp.app import create_app
from webapp.store.views import (
    _get_cached_recommendation,
    _get_publisher_usernames,
)


class ExploreViewTest(unittest.TestCase):
    def setUp(self):
        self.recommendations_url = (
            "https://recommendations.snapcraft.io/api/category"
        )

        self.mock_snaps = [
            {
                "details": {
                    "contact": "https://example.com/contact",
                    "description": "Test description",
                    "icon": "https://example.com/icon.png",
                    "links": {
                        "contact": ["https://example.com/contact"],
                        "website": ["https://example.com"],
                    },
                    "name": "test-snap",
                    "publisher": "Canonical",
                    "title": "Test snap",
                },
                "snap_id": "test-snap-id",
            }
        ]

    @patch("requests.get")
    def test_popular_snaps(self, mock_requests_get):
        mock_response = Mock()
        mock_response.json.return_value = self.mock_snaps
        mock_requests_get.return_value = mock_response

        res = requests.get(f"{self.recommendations_url}/popular")
        popular_snaps = res.json()

        self.assertEqual(popular_snaps, self.mock_snaps)

    @patch("requests.get")
    def test_recent_snaps(self, mock_requests_get):
        mock_response = Mock()
        mock_response.json.return_value = self.mock_snaps
        mock_requests_get.return_value = mock_response

        res = requests.get(f"{self.recommendations_url}/recent")
        recent_snaps = res.json()

        self.assertEqual(recent_snaps, self.mock_snaps)

    @patch("requests.get")
    def test_trending_snaps(self, mock_requests_get):
        mock_response = Mock()
        mock_response.json.return_value = self.mock_snaps
        mock_requests_get.return_value = mock_response

        res = requests.get(f"{self.recommendations_url}/trending")
        trending_snaps = res.json()

        self.assertEqual(trending_snaps, self.mock_snaps)


class ExplorePublisherLinkTest(TestCase):
    def create_app(self):
        app = create_app(testing=True)
        app.secret_key = "secret_key"
        app.config["WTF_CSRF_METHODS"] = []
        return app

    def test_publisher_links_use_username(self):
        featured = {
            "_embedded": {
                "clickindex:package": [
                    {
                        "developer_validation": "unproven",
                        "media": [],
                        "package_name": "soundcraft",
                        "publisher": "Ken VanDine",
                        "origin": "ken-vandine",
                        "summary": "A snap",
                        "title": "Soundcraft",
                    }
                ]
            }
        }
        results = {
            "popular": [],
            "recent": [],
            "trending": [],
            "top-rated": [],
            "categories": [],
            "featured": featured,
        }
        with patch("webapp.store.views.run_tasks", return_value=results):
            with patch(
                "webapp.store.views.redis_cache.get", return_value=None
            ):
                response = self.client.get("/store")

        self.assert200(response)
        html = response.get_data(as_text=True)
        self.assertIn('href="/publisher/ken-vandine"', html)
        self.assertNotIn("/publisher/Ken VanDine", html)


class PublisherUsernamesTest(unittest.TestCase):
    refresh_url = "https://api.snapcraft.io/v2/snaps/refresh"

    @responses.activate
    def test_usernames_are_mapped_by_snap_id(self):
        responses.post(
            self.refresh_url,
            json={
                "results": [
                    {
                        "instance-key": "id-1",
                        "snap": {"publisher": {"username": "canonical"}},
                    },
                    {"instance-key": "id-2", "result": "error"},
                    {"instance-key": "id-3", "snap": None},
                ]
            },
        )

        usernames = _get_publisher_usernames(["id-1", "id-2", "id-3"])

        self.assertEqual(usernames, {"id-1": "canonical"})

    @responses.activate
    def test_lookup_failure_returns_none(self):
        responses.post(self.refresh_url, json={}, status=500)

        self.assertIsNone(_get_publisher_usernames(["id-1"]))

    @patch("webapp.store.views.redis_cache")
    @patch("webapp.store.views._get_publisher_usernames")
    def test_recommendations_are_cached_with_usernames(
        self, mock_usernames, mock_cache
    ):
        mock_cache.get.return_value = None
        mock_usernames.return_value = {"id-1": "canonical"}
        snaps = [
            {"snap_id": "id-1", "details": {"publisher": "Canonical"}},
            {"snap_id": "id-2", "details": {"publisher": "Someone"}},
        ]

        result = _get_cached_recommendation("key", lambda _: snaps)

        self.assertEqual(
            result[0]["details"]["publisher_username"], "canonical"
        )
        self.assertNotIn("publisher_username", result[1]["details"])
        mock_cache.set.assert_called_once_with("key", snaps, ttl=3600)

    @patch("webapp.store.views.redis_cache")
    @patch("webapp.store.views._get_publisher_usernames", return_value=None)
    def test_recommendations_not_cached_when_lookup_fails(
        self, _mock_usernames, mock_cache
    ):
        mock_cache.get.return_value = None
        snaps = [{"snap_id": "id-1", "details": {"publisher": "Canonical"}}]

        result = _get_cached_recommendation("key", lambda _: snaps)

        self.assertEqual(result, snaps)
        mock_cache.set.assert_not_called()
