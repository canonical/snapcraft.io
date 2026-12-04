import unittest
from unittest.mock import patch, Mock
import requests
from flask_testing import TestCase
from webapp.app import create_app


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
