import copy
import responses
from urllib.parse import urlencode
from flask_testing import TestCase
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from webapp.app import create_app
from unittest.mock import patch
from cache.cache_utility import redis_cache
from webapp.api.exceptions import ApiTimeoutError

POPULAR_PATH = "webapp.store.views.SnapRecommendations.get_popular"
RECENT_PATH = "webapp.store.views.SnapRecommendations.get_recent"
TREND_PATH = "webapp.store.views.SnapRecommendations.get_trending"
TOP_PATH = "webapp.store.views.SnapRecommendations.get_top_rated"
CATEGORIES_PATH = "webapp.store.views.DeviceGW.get_categories"
FEATURED_PATH = "webapp.store.views.DeviceGW.get_featured_snaps"


EMPTY_EXTRA_DETAILS_PAYLOAD = {"aliases": None, "package_name": "vault"}
SNAP_PAYLOAD = {
    "snap-id": "id",
    "name": "toto",
    "default-track": None,
    "snap": {
        "title": "Snap Title",
        "summary": "This is a summary",
        "description": "this is a description",
        "media": [],
        "license": "license",
        "publisher": {
            "display-name": "Toto",
            "username": "toto",
            "validation": True,
        },
        "categories": [{"name": "test"}],
        "trending": False,
        "unlisted": False,
        "links": {},
    },
    "channel-map": [
        {
            "channel": {
                "architecture": "amd64",
                "name": "stable",
                "risk": "stable",
                "track": "latest",
                "released-at": "2018-09-18T14:45:28.064633+00:00",
            },
            "created-at": "2018-09-18T14:45:28.064633+00:00",
            "version": "1.0",
            "confinement": "conf",
            "download": {"size": 100000},
            "revision": 1,
        }
    ],
}


class GetDetailsPageTest(TestCase):
    def setUp(self):
        super().setUp()
        redis_cache.fallback.clear()
        self.snap_name = "toto"
        self.snap_id = "id"
        self.revision = 1
        self.api_url = "".join(
            [
                "https://api.snapcraft.io/v2/",
                "snaps/info/",
                self.snap_name,
                "?",
                urlencode(
                    {
                        "fields": ",".join(
                            [
                                "title",
                                "summary",
                                "description",
                                "license",
                                "contact",
                                "website",
                                "publisher",
                                "media",
                                "download",
                                "version",
                                "created-at",
                                "confinement",
                                "categories",
                                "trending",
                                "unlisted",
                                "links",
                                "revision",
                                "sboms",
                            ]
                        )
                    }
                ),
            ]
        )
        self.endpoint_url = "/" + self.snap_name
        self.api_url_details = "".join(
            [
                "https://api.snapcraft.io/api/v1/",
                "snaps/details/",
                self.snap_name,
                "?",
                urlencode({"fields": ",".join(["aliases"]), "channel": ""}),
            ]
        )

    def create_app(self):
        app = create_app(testing=True)
        app.secret_key = "secret_key"
        app.config["WTF_CSRF_METHODS"] = []

        return app

    def assert_not_in_context(self, name):
        try:
            self.get_context_variable(name)
        except Exception:
            # flask-testing throws exception if context doesn't have "name"
            # that's what we expect so we just return and let the test pass
            return
        # If we reach this point it means the variable IS in context
        self.fail(f"Context variable exists: {name}")

    @responses.activate
    def test_icons_snap_details_page_uses_store_route(self):
        snap_name = "icons"
        payload = copy.deepcopy(SNAP_PAYLOAD)
        payload["name"] = snap_name

        info_url = "".join(
            [
                "https://api.snapcraft.io/v2/snaps/info/",
                snap_name,
            ]
        )
        details_url = "".join(
            [
                "https://api.snapcraft.io/api/v1/snaps/details/",
                snap_name,
                "?",
                urlencode({"fields": ",".join(["aliases"])}),
                "&channel=",
            ]
        )
        metrics_url = "https://api.snapcraft.io/api/v1/snaps/metrics"

        responses.add(responses.GET, info_url, json=payload, status=200)
        responses.add(
            responses.GET,
            details_url,
            json=EMPTY_EXTRA_DETAILS_PAYLOAD,
            status=200,
        )
        responses.add(responses.POST, metrics_url, json={}, status=200)

        response = self.client.get("/" + snap_name)

        self.assertEqual(response.status_code, 200)
        self.assert_template_used("store/snap-details.html")
        self.assertEqual(self.get_context_variable("package_name"), snap_name)

    @responses.activate
    def test_more_from_publisher_uses_api(self):
        snap_name = "clion"
        payload = copy.deepcopy(SNAP_PAYLOAD)
        payload["name"] = snap_name
        payload["snap"]["title"] = "CLion"
        payload["snap"]["publisher"] = {
            "display-name": "JetBrains",
            "username": "jetbrains",
            "validation": "verified",
        }

        info_url = "".join(
            [
                "https://api.snapcraft.io/v2/snaps/info/",
                snap_name,
            ]
        )
        find_url = "https://api.snapcraft.io/v2/snaps/find"
        metrics_url = "https://api.snapcraft.io/api/v1/snaps/metrics"

        def find_snap(name, title):
            return {
                "name": name,
                "snap": {
                    "title": title,
                    "summary": title + " summary",
                    "media": [],
                },
            }

        find_response = {
            "results": [
                find_snap("clion", "CLion"),
                find_snap("intellij-idea", "IntelliJ IDEA"),
                find_snap("goland", "GoLand"),
                find_snap("webstorm", "WebStorm"),
            ]
        }

        responses.add(responses.GET, info_url, json=payload, status=200)
        responses.add(responses.GET, find_url, json=find_response, status=200)
        responses.add(responses.POST, metrics_url, json={}, status=200)

        response = self.client.get("/" + snap_name)
        self.assertEqual(response.status_code, 200)

        # publisher_snaps excludes the current snap (clion) and the
        # featured snaps (intellij-idea)
        publisher_snaps = self.get_context_variable("publisher_snaps")
        names = {snap["package_name"] for snap in publisher_snaps}
        self.assertEqual(names, {"goland", "webstorm"})
        goland = next(
            s for s in publisher_snaps if s["package_name"] == "goland"
        )
        self.assertEqual(goland["title"], "GoLand")

        # Featured snaps are hydrated from the API. intellij-idea is in
        # the API response so it stays, pycharm is not so it is dropped.
        featured = self.get_context_variable("publisher_featured_snaps")
        featured_names = [snap["package_name"] for snap in featured]
        self.assertEqual(featured_names, ["intellij-idea"])
        self.assertEqual(featured[0]["title"], "IntelliJ IDEA")
        self.assertEqual(featured[0]["background"], "#000000")

    @responses.activate
    def test_api_404(self):
        payload = {"error-list": [{"code": "resource-not-found"}]}
        responses.add(
            responses.Response(
                method="GET", url=self.api_url, json=payload, status=404
            )
        )

        response = self.client.get(self.endpoint_url)

        called = responses.calls[0]
        assert called.request.url == self.api_url
        assert len(responses.calls) == 1

        assert response.status_code == 404

    @responses.activate
    def test_extra_details_error(self):
        payload = SNAP_PAYLOAD
        extra_details_payload = {
            "error_list": [
                {
                    "code": "resource-not-found",
                    "message": "No snap named 'toto' found in series '16'.",
                }
            ],
            "errors": ["No snap named 'toto' found in series '16'."],
            "result": "error",
        }

        responses.add(
            responses.Response(
                method="GET", url=self.api_url, json=payload, status=200
            )
        )
        responses.add(
            responses.Response(
                method="GET",
                url=self.api_url_details,
                json=extra_details_payload,
                status=404,
            )
        )

        metrics_url = "https://api.snapcraft.io/api/v1/snaps/metrics"
        responses.add(
            responses.Response(
                method="POST", url=metrics_url, json={}, status=200
            )
        )

        with patch(
            "webapp.store.snap_details_views.logger.exception"
        ) as mock_exception:
            response = self.client.get(self.endpoint_url)

            assert response.status_code == 200
            mock_exception.assert_not_called()

    @responses.activate
    def test_extra_details_unexpected_error_is_logged(self):
        payload = SNAP_PAYLOAD

        responses.add(
            responses.Response(
                method="GET", url=self.api_url, json=payload, status=200
            )
        )
        responses.add(
            responses.Response(
                method="GET",
                url=self.api_url_details,
                json={"error_list": [{"code": "internal-error"}]},
                status=500,
            )
        )

        metrics_url = "https://api.snapcraft.io/api/v1/snaps/metrics"
        responses.add(
            responses.Response(
                method="POST", url=metrics_url, json={}, status=200
            )
        )

        with patch(
            "webapp.store.snap_details_views.logger.exception"
        ) as mock_exception:
            response = self.client.get(self.endpoint_url)

            assert response.status_code == 200
            mock_exception.assert_called_once_with(
                "Details endpoint returned an error"
            )

    @responses.activate
    def test_api_500(self):
        payload = {"error-list": []}
        responses.add(
            responses.Response(
                method="GET", url=self.api_url, json=payload, status=500
            )
        )

        response = self.client.get(self.endpoint_url)

        assert len(responses.calls) == 1
        called = responses.calls[0]
        assert called.request.url == self.api_url

        assert response.status_code == 502

    @responses.activate
    def test_api_500_no_answer(self):
        responses.add(
            responses.Response(method="GET", url=self.api_url, status=500)
        )

        response = self.client.get(self.endpoint_url)

        assert len(responses.calls) == 1
        called = responses.calls[0]
        assert called.request.url == self.api_url

        assert response.status_code == 502

    @responses.activate
    def test_no_channel_map(self):
        payload = {
            "snap-id": "id",
            "name": "toto",
            "default-track": None,
            "snap": {
                "title": "Snap Title",
                "summary": "This is a summary",
                "description": "this is a description",
                "media": [],
                "license": "license",
                "publisher": {
                    "display-name": "Toto",
                    "username": "toto",
                    "validation": True,
                },
                "categories": [{"name": "test"}],
                "trending": False,
                "unlisted": False,
                "links": {},
            },
        }

        responses.add(
            responses.Response(
                method="GET", url=self.api_url, json=payload, status=200
            )
        )
        responses.add(
            responses.Response(
                method="GET",
                url=self.api_url_details,
                json=EMPTY_EXTRA_DETAILS_PAYLOAD,
                status=200,
            )
        )

        response = self.client.get(self.endpoint_url)

        assert response.status_code == 404

    @responses.activate
    def test_user_connected(self):
        payload = SNAP_PAYLOAD

        responses.add(
            responses.Response(
                method="GET", url=self.api_url, json=payload, status=200
            )
        )
        responses.add(
            responses.Response(
                method="GET",
                url=self.api_url_details,
                json=EMPTY_EXTRA_DETAILS_PAYLOAD,
                status=200,
            )
        )

        metrics_url = "https://api.snapcraft.io/api/v1/snaps/metrics"
        responses.add(
            responses.Response(
                method="POST", url=metrics_url, json={}, status=200
            )
        )

        with self.client.session_transaction() as s:
            # make test session 'authenticated'
            s["publisher"] = {"nickname": "toto", "fullname": "Totinio"}
            s["macaroon_exchanged"] = "test"
            # mock test user snaps list
            s["user_snaps"] = {"toto": {"snap-id": "test"}}

        response = self.client.get(self.endpoint_url)

        self.assert200(response)
        self.assert_context("is_users_snap", True)

    @responses.activate
    def test_user_not_connected(self):
        payload = SNAP_PAYLOAD

        responses.add(
            responses.Response(
                method="GET", url=self.api_url, json=payload, status=200
            )
        )
        responses.add(
            responses.Response(
                method="GET",
                url=self.api_url_details,
                json=EMPTY_EXTRA_DETAILS_PAYLOAD,
                status=200,
            )
        )

        metrics_url = "https://api.snapcraft.io/api/v1/snaps/metrics"
        responses.add(
            responses.Response(
                method="POST", url=metrics_url, json={}, status=200
            )
        )

        response = self.client.get(self.endpoint_url)

        assert response.status_code == 200
        self.assert_context("is_users_snap", False)

    @responses.activate
    def test_package_size_in_channel_map(self):
        """Test that package size is correctly included in channel map data"""
        payload = {
            "snap-id": "id",
            "name": "toto",
            "default-track": None,
            "snap": {
                "title": "Test Snap",
                "summary": "This is a test snap",
                "description": "this is a description",
                "media": [],
                "license": "MIT",
                "publisher": {
                    "display-name": "Test Publisher",
                    "username": "testpub",
                    "validation": True,
                },
                "categories": [{"name": "test"}],
                "trending": False,
                "unlisted": False,
                "links": {},
            },
            "channel-map": [
                {
                    "channel": {
                        "architecture": "amd64",
                        "name": "stable",
                        "risk": "stable",
                        "track": "latest",
                        "released-at": "2018-09-18T14:45:28.064633+00:00",
                    },
                    "created-at": "2018-09-18T14:45:28.064633+00:00",
                    "version": "1.0",
                    "confinement": "strict",
                    "download": {"size": 52428800},  # 50 MB
                    "revision": 1,
                }
            ],
        }

        responses.add(
            responses.Response(
                method="GET", url=self.api_url, json=payload, status=200
            )
        )
        responses.add(
            responses.Response(
                method="GET",
                url=self.api_url_details,
                json=EMPTY_EXTRA_DETAILS_PAYLOAD,
                status=200,
            )
        )

        metrics_url = "https://api.snapcraft.io/api/v1/snaps/metrics"
        responses.add(
            responses.Response(
                method="POST", url=metrics_url, json={}, status=200
            )
        )

        response = self.client.get(self.endpoint_url)

        assert response.status_code == 200
        # Check that channel_map contains size information
        context = self.get_context_variable("channel_map")
        self.assertIsNotNone(context)
        # Check that size is included in the channel map data structure
        self.assertIn("amd64", context)
        self.assertIn("latest", context["amd64"])
        channel_data = context["amd64"]["latest"][0]
        self.assertEqual(channel_data["size"], 52428800)
        # Check that the Download Size column header is in the HTML
        expected_header = (
            b'<th width="18%" class="u-hide--medium u-hide--small">'
            b"Download Size</th>"
        )
        self.assertIn(expected_header, response.data)

    @responses.activate
    def test_user_connected_on_not_own_snap(self):
        payload = SNAP_PAYLOAD

        responses.add(
            responses.Response(
                method="GET", url=self.api_url, json=payload, status=200
            )
        )
        responses.add(
            responses.Response(
                method="GET",
                url=self.api_url_details,
                json=EMPTY_EXTRA_DETAILS_PAYLOAD,
                status=200,
            )
        )

        metrics_url = "https://api.snapcraft.io/api/v1/snaps/metrics"
        responses.add(
            responses.Response(
                method="POST", url=metrics_url, json={}, status=200
            )
        )

        with self.client.session_transaction() as s:
            s["publisher"] = {"nickname": "greg"}

        response = self.client.get(self.endpoint_url)

        assert response.status_code == 200
        self.assert_context("is_users_snap", False)

    @responses.activate
    def test_extra_details(self):
        payload = SNAP_PAYLOAD
        payload_extra_details = {
            "aliases": [
                {"name": "nu", "target": "nu"},
                {
                    "name": "nu_plugin_stress_internals",
                    "target": "nu-plugin-stress-internals",
                },
                {"name": "nu_plugin_gstat", "target": "nu-plugin-gstat"},
                {"name": "nu_plugin_formats", "target": "nu-plugin-formats"},
                {"name": "nu_plugin_polars", "target": "nu-plugin-polars"},
            ],
            "package_name": "toto",
        }

        responses.add(
            responses.Response(
                method="GET", url=self.api_url, json=payload, status=200
            )
        )
        responses.add(
            responses.Response(
                method="GET",
                url=self.api_url_details,
                json=payload_extra_details,
                status=200,
            )
        )

        metrics_url = "https://api.snapcraft.io/api/v1/snaps/metrics"
        responses.add(
            responses.Response(
                method="POST", url=metrics_url, json={}, status=200
            )
        )

        response = self.client.get(self.endpoint_url)
        assert response.status_code == 200
        self.assert_context(
            "aliases",
            [
                ["toto.nu", "nu"],
                [
                    "toto.nu-plugin-stress-internals",
                    "nu_plugin_stress_internals",
                ],
                ["toto.nu-plugin-gstat", "nu_plugin_gstat"],
                ["toto.nu-plugin-formats", "nu_plugin_formats"],
                ["toto.nu-plugin-polars", "nu_plugin_polars"],
            ],
        )

    @patch("webapp.store.concurrency.ThreadPoolExecutor")
    def test_explore_cached_empty_lists_do_not_create_threads(self, executor):
        for name in ("popular", "recent", "trending", "top-rated"):
            redis_cache.set(f"explore:{name}-snaps", [], ttl=3600)
        redis_cache.set("explore:categories", [], ttl=3600)

        with patch(
            "webapp.store.views.requests.RecommendationsSession"
        ) as recommendations_session, patch(
            CATEGORIES_PATH
        ) as categories, patch(
            FEATURED_PATH, return_value={}
        ) as featured:
            response = self.client.get("/store")

        self.assert200(response)
        self.assert_context("popular_snaps", [])
        recommendations_session.assert_not_called()
        categories.assert_not_called()
        featured.assert_called_once()
        executor.assert_not_called()

    @patch(
        "webapp.store.concurrency.ThreadPoolExecutor",
        wraps=ThreadPoolExecutor,
    )
    def test_explore_only_schedules_cache_misses(self, executor):
        for name in ("recent", "trending", "top-rated"):
            redis_cache.set(f"explore:{name}-snaps", [], ttl=3600)
        redis_cache.set("explore:categories", [], ttl=3600)

        with patch(POPULAR_PATH, return_value=[]) as popular, patch(
            CATEGORIES_PATH
        ) as categories, patch(FEATURED_PATH, return_value={}):
            response = self.client.get("/store")

        self.assert200(response)
        popular.assert_called_once()
        categories.assert_not_called()
        # Only the missing popular list and uncached featured snaps overlap.
        executor.assert_called_once_with(max_workers=2)
        self.assertEqual(
            redis_cache.get("explore:popular-snaps", expected_type=list), []
        )

    def _prime_details_cache(self):
        end = datetime(2026, 1, 1)
        redis_cache.set("snap-details:toto", copy.deepcopy(SNAP_PAYLOAD))
        redis_cache.set("snap-extra-details:toto", EMPTY_EXTRA_DETAILS_PAYLOAD)
        metrics_key = f"snap-public-metrics:id:{end.isoformat()}"
        redis_cache.set(metrics_key, [])
        return end, metrics_key

    @patch("webapp.store.concurrency.ThreadPoolExecutor")
    def test_cached_details_do_not_create_threads(self, executor):
        end, _ = self._prime_details_cache()
        with patch(
            "webapp.store.snap_details_views.metrics_helper."
            "get_last_metrics_processed_date",
            return_value=end,
        ), patch("webapp.store.snap_details_views.Session") as session:
            response = self.client.get(self.endpoint_url)

        self.assert200(response)
        self.assert_context("countries", None)
        session.assert_not_called()
        executor.assert_not_called()

    @patch("webapp.store.concurrency.ThreadPoolExecutor")
    def test_single_details_cache_miss_runs_inline(self, executor):
        gateway = "webapp.store.snap_details_views.DeviceGW"
        for missing in ("aliases", "metrics"):
            with self.subTest(missing=missing):
                end, metrics_key = self._prime_details_cache()
                redis_cache.delete(
                    "snap-extra-details:toto"
                    if missing == "aliases"
                    else metrics_key
                )
                with patch(
                    "webapp.store.snap_details_views.metrics_helper."
                    "get_last_metrics_processed_date",
                    return_value=end,
                ), patch(
                    f"{gateway}.get_snap_details",
                    return_value=EMPTY_EXTRA_DETAILS_PAYLOAD,
                ) as extra, patch(
                    f"{gateway}.get_public_metrics", return_value=[]
                ) as metrics:
                    response = self.client.get(self.endpoint_url)

                self.assert200(response)
                self.assertEqual(extra.call_count, missing == "aliases")
                self.assertEqual(metrics.call_count, missing == "metrics")
        executor.assert_not_called()

    @patch(
        "webapp.store.concurrency.ThreadPoolExecutor",
        wraps=ThreadPoolExecutor,
    )
    def test_details_cache_misses_overlap(self, executor):
        end, metrics_key = self._prime_details_cache()
        redis_cache.delete("snap-extra-details:toto")
        redis_cache.delete(metrics_key)
        with patch(
            "webapp.store.snap_details_views.metrics_helper."
            "get_last_metrics_processed_date",
            return_value=end,
        ), patch(
            "webapp.store.snap_details_views.DeviceGW.get_snap_details",
            return_value=EMPTY_EXTRA_DETAILS_PAYLOAD,
        ) as extra, patch(
            "webapp.store.snap_details_views.DeviceGW.get_public_metrics",
            return_value=[],
        ) as metrics:
            response = self.client.get(self.endpoint_url)

        self.assert200(response)
        extra.assert_called_once()
        metrics.assert_called_once()
        executor.assert_called_once_with(max_workers=2)

    @patch("webapp.store.concurrency.ThreadPoolExecutor")
    def test_single_metrics_failure_still_renders_details(self, executor):
        end, metrics_key = self._prime_details_cache()
        redis_cache.delete(metrics_key)
        with patch(
            "webapp.store.snap_details_views.metrics_helper."
            "get_last_metrics_processed_date",
            return_value=end,
        ), patch(
            "webapp.store.snap_details_views.DeviceGW.get_public_metrics",
            side_effect=ApiTimeoutError("timeout"),
        ):
            response = self.client.get(self.endpoint_url)

        self.assert200(response)
        self.assert_context("countries", None)
        executor.assert_not_called()

    @responses.activate
    def test_explore_uses_redis_cache(self):
        """When Redis has cached explore data, the recommendation APIs
        and category lookup should not be called and the view should
        return successfully using the cached values.
        """
        # seed redis
        popular = [
            {
                "details": {
                    "name": "/pop1",
                    "icon": "",
                    "title": "Pop 1",
                    "publisher": "Pub 1",
                    "developer_validation": None,
                    "summary": "Popular snap",
                },
            }
        ]
        recent = [
            {
                "details": {
                    "name": "/recent1",
                    "icon": "",
                    "title": "Recent 1",
                    "publisher": "Pub 2",
                    "developer_validation": None,
                    "summary": "Recent snap",
                },
            }
        ]
        trending = [
            {
                "details": {
                    "name": "/trend1",
                    "icon": "",
                    "title": "Trend 1",
                    "publisher": "Pub 3",
                    "developer_validation": None,
                    "summary": "Trending snap",
                },
            }
        ]
        top_rated = [
            {
                "details": {
                    "name": "/top1",
                    "icon": "",
                    "title": "Top 1",
                    "publisher": "Pub 4",
                    "developer_validation": None,
                    "summary": "Top rated snap",
                },
            }
        ]
        categories = [{"slug": "cat1", "name": "Cat 1"}]
        featured = {
            "_embedded": {
                "clickindex:package": [
                    {
                        "developer_validation": True,
                        "media": [],
                        "publisher": "Featured Pub",
                        "package_name": "featured-snap",
                        "origin": "featured-pub",
                        "summary": "Featured snap",
                        "title": "Featured Snap",
                    }
                ]
            }
        }
        expected_featured = [
            {
                "details": {
                    "developer_validation": True,
                    "icon": "",
                    "publisher": "Featured Pub",
                    "origin": "featured-pub",
                    "name": "featured-snap",
                    "summary": "Featured snap",
                    "title": "Featured Snap",
                }
            }
        ]

        redis_cache.set("explore:popular-snaps", popular, ttl=3600)
        redis_cache.set("explore:recent-snaps", recent, ttl=3600)
        redis_cache.set("explore:trending-snaps", trending, ttl=3600)
        redis_cache.set("explore:top-rated-snaps", top_rated, ttl=3600)
        redis_cache.set("explore:categories", categories, ttl=3600)

        with patch(POPULAR_PATH) as mock_popular:
            with patch(RECENT_PATH) as mock_recent:
                with patch(TREND_PATH) as mock_trending:
                    with patch(TOP_PATH) as mock_top_rated:
                        with patch(CATEGORIES_PATH) as mock_categories:
                            with patch(
                                FEATURED_PATH, return_value=featured
                            ) as mock_featured:
                                response = self.client.get("/store")

                                self.assert200(response)
                                self.assert_context(
                                    "featured_snaps", expected_featured
                                )

                                mock_popular.assert_not_called()
                                mock_recent.assert_not_called()
                                mock_trending.assert_not_called()
                                mock_top_rated.assert_not_called()
                                mock_categories.assert_not_called()
                                mock_featured.assert_called_once_with(
                                    fields=(
                                        "developer_validation,media,"
                                        "package_name,publisher,summary,"
                                        "title,origin"
                                    )
                                )

    @responses.activate
    @patch(
        "webapp.store.concurrency.ThreadPoolExecutor",
        wraps=ThreadPoolExecutor,
    )
    def test_explore_populates_cache_when_empty(self, executor):
        """When Redis cache is empty, the recommendation/device methods
        should be called and their results stored in Redis for subsequent
        requests.
        """
        featured = {
            "_embedded": {
                "clickindex:package": [
                    {
                        "developer_validation": None,
                        "media": [],
                        "publisher": "Featured Pub",
                        "package_name": "featured-snap",
                        "origin": "featured-pub",
                        "summary": "Featured snap",
                        "title": "Featured Snap",
                    }
                ]
            }
        }
        expected_featured = [
            {
                "details": {
                    "developer_validation": None,
                    "icon": "",
                    "publisher": "Featured Pub",
                    "origin": "featured-pub",
                    "name": "featured-snap",
                    "summary": "Featured snap",
                    "title": "Featured Snap",
                }
            }
        ]

        with patch(
            POPULAR_PATH,
            return_value=[
                {
                    "details": {
                        "name": "/popx",
                        "icon": "",
                        "title": "Pop X",
                        "publisher": "Pub X",
                        "developer_validation": None,
                        "summary": "Popular x",
                    }
                }
            ],
        ) as mock_popular:
            with patch(
                RECENT_PATH,
                return_value=[
                    {
                        "details": {
                            "name": "/recentx",
                            "icon": "",
                            "title": "Recent X",
                            "publisher": "Pub RX",
                            "developer_validation": None,
                            "summary": "Recent x",
                        }
                    }
                ],
            ) as mock_recent:
                with patch(
                    TREND_PATH,
                    return_value=[
                        {
                            "details": {
                                "name": "/trendx",
                                "icon": "",
                                "title": "Trend X",
                                "publisher": "Pub TX",
                                "developer_validation": None,
                                "summary": "Trend x",
                            }
                        }
                    ],
                ) as mock_trending:
                    with patch(
                        TOP_PATH,
                        return_value=[
                            {
                                "details": {
                                    "name": "/topx",
                                    "icon": "",
                                    "title": "Top X",
                                    "publisher": "Pub TX",
                                    "developer_validation": None,
                                    "summary": "Top x",
                                }
                            }
                        ],
                    ) as mock_top_rated:
                        with patch(
                            CATEGORIES_PATH,
                            return_value=[{"slug": "c1", "name": "C1"}],
                        ) as mock_categories:
                            with patch(
                                FEATURED_PATH, return_value=featured
                            ) as mock_featured:
                                response = self.client.get("/store")

                                self.assert200(response)
                                self.assert_context(
                                    "featured_snaps", expected_featured
                                )

                                executor.assert_called_once_with(max_workers=6)
                                # cache-populating methods were called
                                self.assertTrue(mock_popular.called)
                                self.assertTrue(mock_recent.called)
                                self.assertTrue(mock_trending.called)
                                self.assertTrue(mock_top_rated.called)
                                self.assertTrue(mock_categories.called)
                                self.assertTrue(mock_featured.called)
                                # cached values should now exist
                                pop_cached = redis_cache.get(
                                    "explore:popular-snaps"
                                )
                                recent_cached = redis_cache.get(
                                    "explore:recent-snaps"
                                )
                                trend_cached = redis_cache.get(
                                    "explore:trending-snaps"
                                )
                                top_cached = redis_cache.get(
                                    "explore:top-rated-snaps"
                                )
                                categories_cached = redis_cache.get(
                                    "explore:categories"
                                )

                                assert pop_cached is not None
                                assert recent_cached is not None
                                assert trend_cached is not None
                                assert top_cached is not None
                                assert categories_cached is not None


if __name__ == "__main__":
    import unittest

    unittest.main()
