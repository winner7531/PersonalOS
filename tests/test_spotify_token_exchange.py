import unittest
from unittest.mock import Mock, patch

import requests

from tools.spotify.auth import (
    SpotifyInvalidRefreshTokenError,
    SpotifyTokenExchangeError,
    exchange_authorization_code,
    refresh_access_token,
)


class ExchangeAuthorizationCodeTests(unittest.TestCase):
    @patch("tools.spotify.auth.requests.post")
    def test_posts_pkce_form_data_and_returns_token_response(self, post):
        response = Mock()
        response.json.return_value = {
            "access_token": "access-token",
            "token_type": "Bearer",
            "expires_in": 3600,
        }
        post.return_value = response

        result = exchange_authorization_code(
            authorization_code="authorization-code",
            code_verifier="original-code-verifier",
            client_id="client-id",
            redirect_uri="http://127.0.0.1:8888/callback",
        )

        self.assertEqual(result, response.json.return_value)
        post.assert_called_once_with(
            "https://accounts.spotify.com/api/token",
            data={
                "grant_type": "authorization_code",
                "code": "authorization-code",
                "redirect_uri": "http://127.0.0.1:8888/callback",
                "client_id": "client-id",
                "code_verifier": "original-code-verifier",
            },
            timeout=15,
        )
        response.raise_for_status.assert_called_once_with()

    @patch("tools.spotify.auth.requests.post")
    def test_translates_http_errors_without_exposing_response_body(self, post):
        response = Mock()
        response.status_code = 400
        error = requests.HTTPError(response=response)
        response.raise_for_status.side_effect = error
        post.return_value = response

        with self.assertRaisesRegex(SpotifyTokenExchangeError, "HTTP 400"):
            exchange_authorization_code("bad-code", "verifier", "client-id", "redirect-uri")

    @patch("tools.spotify.auth.requests.post")
    def test_rejects_malformed_json(self, post):
        response = Mock()
        response.json.side_effect = ValueError("not json")
        post.return_value = response

        with self.assertRaisesRegex(SpotifyTokenExchangeError, "malformed token JSON"):
            exchange_authorization_code("code", "verifier", "client-id", "redirect-uri")

    @patch("tools.spotify.auth.requests.post")
    def test_rejects_non_object_json(self, post):
        response = Mock()
        response.json.return_value = ["not", "a", "token", "object"]
        post.return_value = response

        with self.assertRaisesRegex(SpotifyTokenExchangeError, "invalid token response"):
            exchange_authorization_code("code", "verifier", "client-id", "redirect-uri")

    @patch("tools.spotify.auth.requests.post")
    def test_rejects_object_missing_required_token_fields(self, post):
        response = Mock()
        response.json.return_value = {"token_type": "Bearer"}
        post.return_value = response

        with self.assertRaisesRegex(SpotifyTokenExchangeError, "invalid token response"):
            exchange_authorization_code("code", "verifier", "client-id", "redirect-uri")

    @patch("tools.spotify.auth.requests.post")
    def test_translates_network_errors(self, post):
        post.side_effect = requests.ConnectionError("connection failed")

        with self.assertRaisesRegex(SpotifyTokenExchangeError, "Could not reach Spotify"):
            exchange_authorization_code("code", "verifier", "client-id", "redirect-uri")

    @patch("tools.spotify.auth.requests.post")
    def test_classifies_invalid_grant_refresh_failure_for_reauthorization(self, post):
        response = Mock()
        response.status_code = 400
        response.json.return_value = {"error": "invalid_grant"}
        response.raise_for_status.side_effect = requests.HTTPError(response=response)
        post.return_value = response

        with self.assertRaises(SpotifyInvalidRefreshTokenError):
            refresh_access_token("refresh-token", "client-id")

        post.assert_called_once_with(
            "https://accounts.spotify.com/api/token",
            data={
                "grant_type": "refresh_token",
                "refresh_token": "refresh-token",
                "client_id": "client-id",
            },
            timeout=15,
        )


if __name__ == "__main__":
    unittest.main()
