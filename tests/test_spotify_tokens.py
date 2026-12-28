import json
import unittest
from unittest.mock import patch

from tools.spotify.auth import SpotifyInvalidRefreshTokenError
from tools.spotify.tokens import (
    KEYRING_SERVICE,
    KEYRING_USERNAME,
    KeyringTokenStore,
    SpotifyReauthorizationRequired,
    SpotifyTokenManager,
    SpotifyTokens,
)


class FakeKeyring:
    def __init__(self):
        self.values = {}

    def get_password(self, service, username):
        return self.values.get((service, username))

    def set_password(self, service, username, password):
        self.values[(service, username)] = password

    def delete_password(self, service, username):
        self.values.pop((service, username), None)


class TokenStoreTests(unittest.TestCase):
    def test_saves_and_loads_tokens_from_keyring(self):
        keyring = FakeKeyring()
        store = KeyringTokenStore(keyring)
        tokens = SpotifyTokens("access-token", "refresh-token", 1_700_000_000.0)

        store.save(tokens)

        self.assertEqual(store.load(), tokens)
        self.assertEqual(
            json.loads(keyring.values[(KEYRING_SERVICE, KEYRING_USERNAME)]),
            {
                "access_token": "access-token",
                "refresh_token": "refresh-token",
                "expires_at": 1_700_000_000.0,
            },
        )


class TokenManagerTests(unittest.TestCase):
    def setUp(self):
        self.keyring = FakeKeyring()
        self.store = KeyringTokenStore(self.keyring)

    def test_missing_stored_credentials_returns_none(self):
        manager = SpotifyTokenManager("client-id", store=self.store, clock=lambda: 1000)

        self.assertIsNone(manager.get_access_token())

    @patch("tools.spotify.tokens.refresh_access_token")
    def test_refreshes_expired_access_token(self, refresh):
        self.store.save(SpotifyTokens("old-access", "old-refresh", 900))
        refresh.return_value = {
            "access_token": "new-access",
            "token_type": "Bearer",
            "expires_in": 3600,
        }
        manager = SpotifyTokenManager("client-id", store=self.store, clock=lambda: 1000)

        result = manager.get_access_token()

        self.assertEqual(result, "new-access")
        refresh.assert_called_once_with("old-refresh", "client-id")
        self.assertEqual(self.store.load().refresh_token, "old-refresh")

    @patch("tools.spotify.tokens.refresh_access_token")
    def test_replaces_a_rotated_refresh_token(self, refresh):
        self.store.save(SpotifyTokens("old-access", "old-refresh", 900))
        refresh.return_value = {
            "access_token": "new-access",
            "refresh_token": "rotated-refresh",
            "token_type": "Bearer",
            "expires_in": 3600,
        }
        manager = SpotifyTokenManager("client-id", store=self.store, clock=lambda: 1000)

        manager.get_access_token()

        self.assertEqual(self.store.load().refresh_token, "rotated-refresh")

    @patch("tools.spotify.tokens.refresh_access_token")
    def test_invalid_refresh_token_clears_credentials_and_requests_reauthorization(self, refresh):
        self.store.save(SpotifyTokens("old-access", "revoked-refresh", 900))
        refresh.side_effect = SpotifyInvalidRefreshTokenError("generic failure")
        manager = SpotifyTokenManager("client-id", store=self.store, clock=lambda: 1000)

        with self.assertRaises(SpotifyReauthorizationRequired):
            manager.get_access_token()

        self.assertIsNone(self.store.load())


if __name__ == "__main__":
    unittest.main()
