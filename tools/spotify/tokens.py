"""Persistent Spotify token storage and automatic access-token renewal."""

from __future__ import annotations

import json
import math
import time
from dataclasses import asdict, dataclass
from typing import Any, Callable

from .auth import (
    SpotifyInvalidRefreshTokenError,
    SpotifyTokenExchangeError,
    refresh_access_token,
)


KEYRING_SERVICE = "jarvisor.spotify"
KEYRING_USERNAME = "default"
DEFAULT_EXPIRY_MARGIN = 60


class SpotifyTokenStorageError(RuntimeError):
    """Raised when the system keyring cannot load or save Spotify credentials."""


class SpotifyReauthorizationRequired(RuntimeError):
    """Raised when Spotify credentials must be obtained through authorization again."""


@dataclass(frozen=True)
class SpotifyTokens:
    """The small token record persisted in the system keyring."""

    access_token: str
    refresh_token: str
    expires_at: float

    @classmethod
    def from_response(
        cls,
        response: dict[str, object],
        *,
        refresh_token: str | None = None,
        now: float | None = None,
    ) -> "SpotifyTokens":
        access_token = response.get("access_token")
        expires_in = response.get("expires_in")
        returned_refresh_token = response.get("refresh_token")
        effective_refresh_token = returned_refresh_token or refresh_token

        if not isinstance(access_token, str) or not access_token:
            raise SpotifyTokenStorageError("Spotify response did not contain an access token.")
        if not isinstance(effective_refresh_token, str) or not effective_refresh_token:
            raise SpotifyTokenStorageError("Spotify response did not contain a refresh token.")
        if isinstance(expires_in, bool) or not isinstance(expires_in, (int, float)):
            raise SpotifyTokenStorageError("Spotify response did not contain a valid expiry.")
        if expires_in <= 0 or not math.isfinite(float(expires_in)):
            raise SpotifyTokenStorageError("Spotify response did not contain a valid expiry.")

        current_time = time.time() if now is None else now
        return cls(
            access_token=access_token,
            refresh_token=effective_refresh_token,
            expires_at=current_time + float(expires_in),
        )


class KeyringTokenStore:
    """Store Spotify tokens in the user's desktop system keyring.

    No plaintext fallback is provided. On Fedora, the normal backend is the
    Secret Service implementation supplied by GNOME Keyring or another
    Secret-Service-compatible desktop keyring.
    """

    def __init__(self, keyring_backend: Any | None = None) -> None:
        if keyring_backend is not None:
            self._keyring = keyring_backend
            return

        try:
            import keyring
        except ImportError as exc:
            raise SpotifyTokenStorageError(
                "The Python keyring package is required for Spotify credentials."
            ) from exc
        self._keyring = keyring

    def load(self) -> SpotifyTokens | None:
        try:
            stored = self._keyring.get_password(KEYRING_SERVICE, KEYRING_USERNAME)
        except Exception as exc:
            raise SpotifyTokenStorageError("Could not access the system keyring.") from exc

        if stored is None:
            return None

        try:
            values = json.loads(stored)
            if not isinstance(values, dict):
                raise ValueError
            tokens = SpotifyTokens(
                access_token=values["access_token"],
                refresh_token=values["refresh_token"],
                expires_at=values["expires_at"],
            )
        except (KeyError, TypeError, ValueError, json.JSONDecodeError) as exc:
            raise SpotifyTokenStorageError("Stored Spotify credentials are invalid.") from exc

        if (
            not isinstance(tokens.access_token, str)
            or not tokens.access_token
            or not isinstance(tokens.refresh_token, str)
            or not tokens.refresh_token
            or isinstance(tokens.expires_at, bool)
            or not isinstance(tokens.expires_at, (int, float))
            or not math.isfinite(float(tokens.expires_at))
        ):
            raise SpotifyTokenStorageError("Stored Spotify credentials are invalid.")
        return tokens

    def save(self, tokens: SpotifyTokens) -> None:
        try:
            payload = json.dumps(asdict(tokens), separators=(",", ":"))
            self._keyring.set_password(KEYRING_SERVICE, KEYRING_USERNAME, payload)
        except Exception as exc:
            raise SpotifyTokenStorageError("Could not save Spotify credentials to the system keyring.") from exc

    def delete(self) -> None:
        try:
            self._keyring.delete_password(KEYRING_SERVICE, KEYRING_USERNAME)
        except Exception as exc:
            error_type = getattr(getattr(self._keyring, "errors", None), "PasswordDeleteError", None)
            if error_type is not None and isinstance(exc, error_type):
                return
            raise SpotifyTokenStorageError("Could not remove Spotify credentials from the system keyring.") from exc


class SpotifyTokenManager:
    """Load, persist, and renew Spotify credentials on demand."""

    def __init__(
        self,
        client_id: str,
        *,
        store: KeyringTokenStore | None = None,
        expiry_margin: float = DEFAULT_EXPIRY_MARGIN,
        clock: Callable[[], float] = time.time,
    ) -> None:
        self.client_id = client_id
        self.store = store or KeyringTokenStore()
        self.expiry_margin = expiry_margin
        self.clock = clock

    def load_tokens(self) -> SpotifyTokens | None:
        """Return stored credentials, or None when the user has not authorized."""

        return self.store.load()

    def save_token_response(
        self,
        response: dict[str, object],
        *,
        existing_refresh_token: str | None = None,
    ) -> SpotifyTokens:
        """Persist a new authorization or refresh response."""

        tokens = SpotifyTokens.from_response(
            response,
            refresh_token=existing_refresh_token,
            now=self.clock(),
        )
        self.store.save(tokens)
        return tokens

    def clear_tokens(self) -> None:
        self.store.delete()

    def get_access_token(self) -> str | None:
        """Return a usable access token, refreshing shortly before expiry.

        Returns None when no credentials exist. Raises
        SpotifyReauthorizationRequired when Spotify has revoked or invalidated
        the stored refresh token.
        """

        tokens = self.store.load()
        if tokens is None:
            return None

        if self.clock() < tokens.expires_at - self.expiry_margin:
            return tokens.access_token

        try:
            response = refresh_access_token(tokens.refresh_token, self.client_id)
        except SpotifyInvalidRefreshTokenError as exc:
            self.store.delete()
            raise SpotifyReauthorizationRequired(
                "Spotify authorization has expired or been revoked; reauthorization is required."
            ) from exc
        except SpotifyTokenExchangeError:
            raise

        refreshed = SpotifyTokens.from_response(
            response,
            refresh_token=tokens.refresh_token,
            now=self.clock(),
        )
        self.store.save(refreshed)
        return refreshed.access_token
