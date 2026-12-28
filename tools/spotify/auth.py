"""PKCE and OAuth state helpers for Spotify authentication."""

import base64
import hashlib
import secrets
import webbrowser
from collections.abc import Iterable
from urllib.parse import urlencode

import requests


class SpotifyTokenExchangeError(RuntimeError):
    """Raised when Spotify's authorization-code exchange cannot be completed."""


class SpotifyInvalidRefreshTokenError(SpotifyTokenExchangeError):
    """Raised when Spotify rejects a refresh token as invalid or revoked."""


def generate_code_verifier() -> str:
    """Generate a cryptographically secure PKCE code verifier."""

    return secrets.token_urlsafe(64)


def generate_code_challange(verifier: str) -> str:
    """Generate the S256 PKCE code challenge for a code verifier."""

    digest = hashlib.sha256(verifier.encode("ascii")).digest()
    return base64.urlsafe_b64encode(digest).rstrip(b"=").decode("ascii")


def generate_state() -> str:
    """Generate a cryptographically secure OAuth state value."""

    return secrets.token_urlsafe(32)


def build_authorization_url(
    client_id: str,
    redirect_uri: str,
    scopes: str | Iterable[str],
    state: str,
    code_challenge: str,
) -> str:
    """Build a Spotify PKCE authorization URL."""

    scope_value = " ".join(scopes) if not isinstance(scopes, str) else scopes
    query = urlencode(
        {
            "client_id": client_id,
            "response_type": "code",
            "redirect_uri": redirect_uri,
            "scope": scope_value,
            "state": state,
            "code_challenge_method": "S256",
            "code_challenge": code_challenge,
        }
    )
    return f"https://accounts.spotify.com/authorize?{query}"


def open_authorization_page(url: str) -> bool:
    """Open an existing Spotify authorization URL in the default browser."""

    return webbrowser.open(url)


def exchange_authorization_code(
    authorization_code: str,
    code_verifier: str,
    client_id: str,
    redirect_uri: str,
    *,
    timeout: float = 15,
) -> dict[str, object]:
    """Exchange a Spotify authorization code for PKCE tokens.

    Spotify's PKCE flow does not use a client secret. The authorization code,
    verifier, client ID, and registered redirect URI are sent as form data.

    Raises:
        SpotifyTokenExchangeError: If the request fails or Spotify returns a
            response that is not a JSON object.
    """

    form_data = {
        "grant_type": "authorization_code",
        "code": authorization_code,
        "redirect_uri": redirect_uri,
        "client_id": client_id,
        "code_verifier": code_verifier,
    }

    try:
        response = requests.post(
            "https://accounts.spotify.com/api/token",
            data=form_data,
            timeout=timeout,
        )
        response.raise_for_status()
    except requests.HTTPError as exc:
        status_code = exc.response.status_code if exc.response is not None else "unknown"
        raise SpotifyTokenExchangeError(
            f"Spotify rejected the authorization-code exchange (HTTP {status_code})."
        ) from exc
    except requests.RequestException as exc:
        raise SpotifyTokenExchangeError("Could not reach Spotify's token endpoint.") from exc

    try:
        token_response = response.json()
    except (ValueError, TypeError) as exc:
        raise SpotifyTokenExchangeError("Spotify returned malformed token JSON.") from exc

    if not isinstance(token_response, dict) or not {
        "access_token",
        "token_type",
        "expires_in",
    }.issubset(token_response):
        raise SpotifyTokenExchangeError("Spotify returned an invalid token response.")

    return token_response


def refresh_access_token(
    refresh_token: str,
    client_id: str,
    *,
    timeout: float = 15,
) -> dict[str, object]:
    """Refresh a Spotify access token using Authorization Code with PKCE.

    PKCE refresh requests use the client ID in the form body and do not use a
    client secret. The response may contain a rotated refresh token.
    """

    try:
        response = requests.post(
            "https://accounts.spotify.com/api/token",
            data={
                "grant_type": "refresh_token",
                "refresh_token": refresh_token,
                "client_id": client_id,
            },
            timeout=timeout,
        )
        response.raise_for_status()
    except requests.HTTPError as exc:
        error_code = None
        if exc.response is not None:
            try:
                error_body = exc.response.json()
            except (ValueError, TypeError):
                error_body = {}
            if isinstance(error_body, dict):
                error_code = error_body.get("error")

        if error_code == "invalid_grant":
            raise SpotifyInvalidRefreshTokenError(
                "Spotify rejected the stored refresh credentials; reauthorization is required."
            ) from exc

        status_code = exc.response.status_code if exc.response is not None else "unknown"
        raise SpotifyTokenExchangeError(
            f"Spotify rejected the token refresh (HTTP {status_code})."
        ) from exc
    except requests.RequestException as exc:
        raise SpotifyTokenExchangeError("Could not reach Spotify's token endpoint.") from exc

    try:
        token_response = response.json()
    except (ValueError, TypeError) as exc:
        raise SpotifyTokenExchangeError("Spotify returned malformed token JSON.") from exc

    if not isinstance(token_response, dict) or not {
        "access_token",
        "token_type",
        "expires_in",
    }.issubset(token_response):
        raise SpotifyTokenExchangeError("Spotify returned an invalid refreshed token response.")

    return token_response
