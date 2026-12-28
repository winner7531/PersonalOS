import unittest
from unittest.mock import patch
from urllib.parse import parse_qs, urlparse

from tools.spotify.auth import build_authorization_url, open_authorization_page


class BuildAuthorizationUrlTests(unittest.TestCase):
    def test_builds_spotify_pkce_authorization_url(self):
        url = build_authorization_url(
            client_id="client-id-123",
            redirect_uri="http://localhost:8888/callback?source=jarvisor",
            scopes=["user-read-private", "user-read-email"],
            state="state-value",
            code_challenge="challenge-value",
        )

        parsed = urlparse(url)
        self.assertEqual(parsed.scheme, "https")
        self.assertEqual(parsed.netloc, "accounts.spotify.com")
        self.assertEqual(parsed.path, "/authorize")
        self.assertEqual(
            parse_qs(parsed.query),
            {
                "client_id": ["client-id-123"],
                "response_type": ["code"],
                "redirect_uri": ["http://localhost:8888/callback?source=jarvisor"],
                "scope": ["user-read-private user-read-email"],
                "state": ["state-value"],
                "code_challenge_method": ["S256"],
                "code_challenge": ["challenge-value"],
            },
        )

    def test_url_encodes_query_parameters(self):
        url = build_authorization_url(
            client_id="id with spaces",
            redirect_uri="http://localhost/callback/path?x=1&y=2",
            scopes="user-read-private user-read-email",
            state="state/with?reserved",
            code_challenge="challenge+value",
        )

        self.assertIn("client_id=id+with+spaces", url)
        self.assertIn("redirect_uri=http%3A%2F%2Flocalhost%2Fcallback%2Fpath%3Fx%3D1%26y%3D2", url)
        self.assertIn("state=state%2Fwith%3Freserved", url)
        self.assertIn("code_challenge=challenge%2Bvalue", url)

    @patch("tools.spotify.auth.webbrowser.open", return_value=True)
    def test_opens_the_supplied_url_unchanged(self, browser_open):
        url = "https://accounts.spotify.com/authorize?client_id=test%2Bid&state=a%2Fb"

        result = open_authorization_page(url)

        self.assertTrue(result)
        browser_open.assert_called_once_with(url)


if __name__ == "__main__":
    unittest.main()
