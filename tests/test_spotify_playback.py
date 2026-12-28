import os
import unittest
from unittest.mock import Mock, patch

import requests

from tools.spotify.playback import (
    PLAYER_URL,
    SpotifyNoActiveDeviceError,
    SpotifyPlaybackAuthenticationError,
    SpotifyPlaybackRateLimitError,
    get_playback_state,
    pause_playback,
    play_track,
    resume_playback,
    skip_next,
    skip_previous,
)


def response(status_code=204, body=None):
    result = Mock()
    result.status_code = status_code
    result.headers = {}
    result.json.return_value = body
    return result


class PlaybackTests(unittest.TestCase):
    def setUp(self):
        self.env = patch.dict(os.environ, {"SPOTIFY_CLIENT_ID": "client-id"})
        self.env.start()
        self.addCleanup(self.env.stop)

    @patch("tools.spotify.playback.requests.put")
    @patch("tools.spotify.playback.SpotifyTokenManager")
    def test_play_track_sends_exact_uri_and_accepts_204(self, manager, put):
        manager.return_value.get_access_token.return_value = "access-token"
        put.return_value = response()

        result = play_track("spotify:track:abc123")

        self.assertEqual(result, {"success": True, "message": "Playback started."})
        put.assert_called_once_with(
            f"{PLAYER_URL}/play",
            headers={"Authorization": "Bearer access-token"},
            json={"uris": ["spotify:track:abc123"]},
            timeout=15,
        )

    @patch("tools.spotify.playback.requests.put")
    @patch("tools.spotify.playback.SpotifyTokenManager")
    def test_pause_and_resume_accept_204(self, manager, put):
        manager.return_value.get_access_token.return_value = "access-token"
        put.return_value = response()

        self.assertEqual(pause_playback()["success"], True)
        self.assertEqual(resume_playback()["success"], True)
        self.assertEqual(put.call_count, 2)
        self.assertEqual(put.call_args_list[0].args[0], f"{PLAYER_URL}/pause")
        self.assertEqual(put.call_args_list[1].args[0], f"{PLAYER_URL}/play")

    @patch("tools.spotify.playback.requests.post")
    @patch("tools.spotify.playback.SpotifyTokenManager")
    def test_skip_commands_accept_204(self, manager, post):
        manager.return_value.get_access_token.return_value = "access-token"
        post.return_value = response()

        skip_next()
        skip_previous()

        self.assertEqual(post.call_args_list[0].args[0], f"{PLAYER_URL}/next")
        self.assertEqual(post.call_args_list[1].args[0], f"{PLAYER_URL}/previous")

    @patch("tools.spotify.playback.requests.get")
    @patch("tools.spotify.playback.SpotifyTokenManager")
    def test_get_playback_state_returns_json_and_handles_204(self, manager, get):
        manager.return_value.get_access_token.return_value = "access-token"
        get.return_value = response(200, {
            "is_playing": True,
            "item": {
                "name": "Believer",
                "uri": "spotify:track:abc123",
                "artists": [{"name": "Imagine Dragons", "id": "hidden"}],
                "album": {"name": "Evolve", "images": [{"url": "hidden"}]},
                "available_markets": ["US", "GB"],
            },
            "device": {"name": "Web Player (Chrome)", "id": "hidden"},
            "progress_ms": 12345,
        })

        self.assertEqual(get_playback_state(), {
            "is_playing": True,
            "track": "Believer",
            "artists": ["Imagine Dragons"],
            "album": "Evolve",
            "track_uri": "spotify:track:abc123",
            "device": "Web Player (Chrome)",
        })

        get.return_value = response(204)
        self.assertIsNone(get_playback_state())

    @patch("tools.spotify.playback.requests.put")
    @patch("tools.spotify.playback.SpotifyTokenManager")
    def test_reports_missing_active_device(self, manager, put):
        manager.return_value.get_access_token.return_value = "access-token"
        put.return_value = response(404)

        with self.assertRaisesRegex(SpotifyNoActiveDeviceError, "Open Spotify on a device"):
            pause_playback()

    @patch("tools.spotify.playback.requests.put")
    @patch("tools.spotify.playback.SpotifyTokenManager")
    def test_handles_expired_access_token(self, manager, put):
        manager.return_value.get_access_token.return_value = "access-token"
        put.return_value = response(401)

        with self.assertRaises(SpotifyPlaybackAuthenticationError):
            resume_playback()

    @patch("tools.spotify.playback.requests.put")
    @patch("tools.spotify.playback.SpotifyTokenManager")
    def test_handles_rate_limiting(self, manager, put):
        manager.return_value.get_access_token.return_value = "access-token"
        limited = response(429)
        limited.headers = {"Retry-After": "9"}
        put.return_value = limited

        with self.assertRaises(SpotifyPlaybackRateLimitError) as raised:
            pause_playback()

        self.assertEqual(raised.exception.retry_after, 9)

    @patch("tools.spotify.playback.requests.put")
    @patch("tools.spotify.playback.SpotifyTokenManager")
    def test_rejects_song_names_instead_of_track_uris(self, manager, put):
        with self.assertRaises(ValueError):
            play_track("Believer by Imagine Dragons")
        manager.assert_not_called()
        put.assert_not_called()


class PlaybackToolSchemaTests(unittest.TestCase):
    def test_playback_tools_are_registered_once(self):
        from tools.registry import TOOL_MAP, TOOLS
        from tools.spotify.playback import TOOLS as PLAYBACK_TOOLS

        expected = {
            "play_track",
            "pause_playback",
            "resume_playback",
            "skip_next",
            "skip_previous",
            "get_playback_state",
        }
        names = [schema["function"]["name"] for _, schema in PLAYBACK_TOOLS]
        registered_names = [schema["function"]["name"] for schema in TOOLS]

        self.assertEqual(set(names), expected)
        self.assertEqual(len(names), len(set(names)))
        for name in expected:
            self.assertIn(name, TOOL_MAP)
            self.assertIn(name, registered_names)


if __name__ == "__main__":
    unittest.main()
