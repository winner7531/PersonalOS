import os
import unittest
from unittest.mock import Mock, patch

import requests

from tools.spotify.search import (
    SpotifySearchAuthenticationError,
    SpotifySearchError,
    SpotifySearchRateLimitError,
    search_tracks,
    search_tracks_tool,
    TOOLS,
)
from tools.registry import TOOL_MAP, TOOLS as REGISTERED_TOOLS


def spotify_response(items, status_code=200):
    response = Mock()
    response.status_code = status_code
    response.headers = {}
    response.json.return_value = {"tracks": {"items": items}}
    return response


class SearchTracksTests(unittest.TestCase):
    def setUp(self):
        self.client_id = patch.dict(os.environ, {"SPOTIFY_CLIENT_ID": "client-id"})
        self.client_id.start()
        self.addCleanup(self.client_id.stop)

    @patch("tools.spotify.search.requests.get")
    @patch("tools.spotify.search.SpotifyTokenManager")
    def test_searches_tracks_and_returns_clean_metadata(self, manager_class, get):
        manager_class.return_value.get_access_token.return_value = "access-token"
        get.return_value = spotify_response(
            [
                {
                    "name": "Track One",
                    "artists": [{"name": "Artist One"}, {"name": "Artist Two"}],
                    "album": {"name": "Album One"},
                    "uri": "spotify:track:abc123",
                    "external_urls": {"spotify": "https://open.spotify.com/track/abc123"},
                }
            ]
        )

        result = search_tracks("track query", limit=3)

        self.assertEqual(result, [{
            "name": "Track One",
            "artists": ["Artist One", "Artist Two"],
            "album": "Album One",
            "uri": "spotify:track:abc123",
            "spotify_url": "https://open.spotify.com/track/abc123",
        }])
        manager_class.assert_called_once_with("client-id")
        get.assert_called_once_with(
            "https://api.spotify.com/v1/search",
            params={"q": "track query", "type": "track", "limit": 3},
            headers={"Authorization": "Bearer access-token"},
            timeout=15,
        )

    @patch("tools.spotify.search.requests.get")
    @patch("tools.spotify.search.SpotifyTokenManager")
    def test_returns_empty_list_when_spotify_finds_no_tracks(self, manager_class, get):
        manager_class.return_value.get_access_token.return_value = "access-token"
        get.return_value = spotify_response([])

        self.assertEqual(search_tracks("nothing"), [])

    @patch("tools.spotify.search.requests.get")
    @patch("tools.spotify.search.SpotifyTokenManager")
    def test_handles_expired_or_invalid_access_token(self, manager_class, get):
        manager_class.return_value.get_access_token.return_value = "access-token"
        get.return_value = spotify_response([], status_code=401)

        with self.assertRaises(SpotifySearchAuthenticationError):
            search_tracks("query")

    @patch("tools.spotify.search.requests.get")
    @patch("tools.spotify.search.SpotifyTokenManager")
    def test_handles_rate_limiting_and_retry_after(self, manager_class, get):
        manager_class.return_value.get_access_token.return_value = "access-token"
        response = spotify_response([], status_code=429)
        response.headers = {"Retry-After": "12"}
        get.return_value = response

        with self.assertRaises(SpotifySearchRateLimitError) as raised:
            search_tracks("query")

        self.assertEqual(raised.exception.retry_after, 12)

    @patch("tools.spotify.search.SpotifyTokenManager")
    def test_handles_missing_or_invalid_stored_credentials(self, manager_class):
        manager_class.return_value.get_access_token.return_value = None

        with self.assertRaises(SpotifySearchAuthenticationError):
            search_tracks("query")

    @patch("tools.spotify.search.requests.get")
    @patch("tools.spotify.search.SpotifyTokenManager")
    def test_handles_other_http_errors(self, manager_class, get):
        manager_class.return_value.get_access_token.return_value = "access-token"
        response = spotify_response([], status_code=500)
        response.raise_for_status.side_effect = requests.HTTPError()
        get.return_value = response

        with self.assertRaises(SpotifySearchError):
            search_tracks("query")

    @patch("tools.spotify.search.search_tracks")
    def test_tool_handler_delegates_to_search_service(self, search):
        search.return_value = [{"name": "Track One"}]

        result = search_tracks_tool("track query", limit=2)

        self.assertEqual(result, [{"name": "Track One"}])
        search.assert_called_once_with(query="track query", limit=2)

    def test_tools_schema_uses_existing_function_convention(self):
        self.assertEqual(len(TOOLS), 1)
        handler, schema = TOOLS[0]
        self.assertIs(handler, search_tracks_tool)
        self.assertEqual(schema["type"], "function")
        self.assertEqual(schema["function"]["name"], "search_tracks")
        self.assertEqual(schema["function"]["parameters"]["required"], ["query"])
        self.assertEqual(
            schema["function"]["parameters"]["properties"]["limit"]["type"],
            "integer",
        )

    def test_registry_registers_spotify_search_once_with_matching_handler(self):
        registered = [
            schema for schema in REGISTERED_TOOLS
            if schema["function"]["name"] == "search_tracks"
        ]

        self.assertEqual(len(registered), 1)
        self.assertIs(TOOL_MAP["search_tracks"], search_tracks_tool)
        self.assertEqual(registered[0]["function"]["parameters"], TOOLS[0][1]["function"]["parameters"])


if __name__ == "__main__":
    unittest.main()
