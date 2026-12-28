"""Spotify playback controls using the existing token manager."""

from __future__ import annotations

import os
from typing import Any, Callable

import requests

from .tokens import (
    SpotifyReauthorizationRequired,
    SpotifyTokenManager,
    SpotifyTokenStorageError,
)


PLAYER_URL = "https://api.spotify.com/v1/me/player"
REQUEST_TIMEOUT = 15


class SpotifyPlaybackError(RuntimeError):
    """Raised when Spotify playback cannot be controlled or read."""


class SpotifyPlaybackAuthenticationError(SpotifyPlaybackError):
    """Raised when Spotify credentials are missing, expired, or rejected."""


class SpotifyNoActiveDeviceError(SpotifyPlaybackError):
    """Raised when Spotify has no active playback device."""


class SpotifyPlaybackRateLimitError(SpotifyPlaybackError):
    """Raised when Spotify rate-limits a playback request."""

    def __init__(self, message: str, retry_after: int | None = None) -> None:
        super().__init__(message)
        self.retry_after = retry_after


def _get_access_token() -> str:
    client_id = os.environ.get("SPOTIFY_CLIENT_ID")
    if not client_id:
        raise SpotifyPlaybackAuthenticationError("Spotify client credentials are not configured.")

    try:
        access_token = SpotifyTokenManager(client_id).get_access_token()
    except SpotifyReauthorizationRequired as exc:
        raise SpotifyPlaybackAuthenticationError(
            "Spotify authorization is required before controlling playback."
        ) from exc
    except SpotifyTokenStorageError as exc:
        raise SpotifyPlaybackAuthenticationError(
            "Spotify credentials could not be loaded."
        ) from exc

    if not access_token:
        raise SpotifyPlaybackAuthenticationError(
            "Spotify authorization is required before controlling playback."
        )
    return access_token


def _parse_retry_after(value: str | None) -> int | None:
    if value is None:
        return None
    try:
        return max(0, int(value))
    except (TypeError, ValueError):
        return None


def _request(
    method: str,
    endpoint: str,
    *,
    json_body: dict[str, object] | None = None,
) -> requests.Response:
    access_token = _get_access_token()
    request: Callable[..., requests.Response] = getattr(requests, method.lower())

    try:
        response = request(
            endpoint,
            headers={"Authorization": f"Bearer {access_token}"},
            json=json_body,
            timeout=REQUEST_TIMEOUT,
        )
    except requests.RequestException as exc:
        raise SpotifyPlaybackError("Could not reach Spotify's playback endpoint.") from exc

    if response.status_code == 401:
        raise SpotifyPlaybackAuthenticationError(
            "Spotify rejected the access token; reauthorization is required."
        )

    if response.status_code == 403:
        raise SpotifyPlaybackError(
            "Spotify denied playback. The account may need Premium and the required playback scopes."
        )

    if response.status_code == 404:
        raise SpotifyNoActiveDeviceError(
            "No active Spotify device found. Open Spotify on a device, start playback, and try again."
        )

    if response.status_code == 429:
        retry_after = _parse_retry_after(response.headers.get("Retry-After"))
        raise SpotifyPlaybackRateLimitError(
            "Spotify rate-limited the playback request.",
            retry_after=retry_after,
        )

    try:
        response.raise_for_status()
    except requests.HTTPError as exc:
        raise SpotifyPlaybackError(
            f"Spotify rejected the playback request (HTTP {response.status_code})."
        ) from exc

    return response


def _command_result(response: requests.Response, message: str) -> dict[str, object]:
    if response.status_code == 204:
        return {"success": True, "message": message}
    return {"success": True, "message": message, "response": response.json()}


def play_track(track_uri: str) -> dict[str, object]:
    """Start the exact Spotify track URI on the user's active device."""

    if not isinstance(track_uri, str) or not track_uri.startswith("spotify:track:"):
        raise ValueError("track_uri must be an exact Spotify track URI, such as spotify:track:<id>.")

    response = _request(
        "put",
        f"{PLAYER_URL}/play",
        json_body={"uris": [track_uri]},
    )
    return _command_result(response, "Playback started.")


def pause_playback() -> dict[str, object]:
    """Pause playback on the user's active Spotify device."""

    response = _request("put", f"{PLAYER_URL}/pause")
    return _command_result(response, "Playback paused.")


def resume_playback() -> dict[str, object]:
    """Resume playback on the user's active Spotify device."""

    response = _request("put", f"{PLAYER_URL}/play")
    return _command_result(response, "Playback resumed.")


def skip_next() -> dict[str, object]:
    """Skip to the next track in the user's Spotify queue."""

    response = _request("post", f"{PLAYER_URL}/next")
    return _command_result(response, "Skipped to the next track.")


def skip_previous() -> dict[str, object]:
    """Skip to the previous track in the user's Spotify queue."""

    response = _request("post", f"{PLAYER_URL}/previous")
    return _command_result(response, "Skipped to the previous track.")


def get_playback_state() -> dict[str, object] | None:
    """Return a concise summary of the current Spotify playback state."""

    response = _request("get", PLAYER_URL)
    if response.status_code == 204:
        return None
    try:
        state = response.json()
    except (ValueError, TypeError) as exc:
        raise SpotifyPlaybackError("Spotify returned malformed playback state JSON.") from exc
    if not isinstance(state, dict):
        raise SpotifyPlaybackError("Spotify returned an invalid playback state.")

    item = state.get("item")
    if not isinstance(item, dict):
        item = {}

    artists = item.get("artists", [])
    artist_names = [
        artist.get("name")
        for artist in artists
        if isinstance(artist, dict) and isinstance(artist.get("name"), str)
    ] if isinstance(artists, list) else []

    album = item.get("album")
    album_name = album.get("name") if isinstance(album, dict) else None

    device = state.get("device")
    device_name = device.get("name") if isinstance(device, dict) else None

    return {
        "is_playing": bool(state.get("is_playing", False)),
        "track": item.get("name") if isinstance(item.get("name"), str) else None,
        "artists": artist_names,
        "album": album_name if isinstance(album_name, str) else None,
        "track_uri": item.get("uri") if isinstance(item.get("uri"), str) else None,
        "device": device_name if isinstance(device_name, str) else None,
    }


def play_track_tool(track_uri: str) -> dict[str, object]:
    return play_track(track_uri=track_uri)


def pause_playback_tool() -> dict[str, object]:
    return pause_playback()


def resume_playback_tool() -> dict[str, object]:
    return resume_playback()


def skip_next_tool() -> dict[str, object]:
    return skip_next()


def skip_previous_tool() -> dict[str, object]:
    return skip_previous()


def get_playback_state_tool() -> dict[str, object] | None:
    return get_playback_state()


TOOLS = [
    (
        play_track_tool,
        {
            "type": "function",
            "function": {
                "name": "play_track",
                "description": "Play an exact Spotify track URI on the active Spotify device.",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "track_uri": {
                            "type": "string",
                            "description": "Exact Spotify track URI returned by search_tracks, such as spotify:track:<id>.",
                        }
                    },
                    "required": ["track_uri"],
                },
            },
        },
    ),
    (
        pause_playback_tool,
        {
            "type": "function",
            "function": {
                "name": "pause_playback",
                "description": "Pause playback on the active Spotify device.",
                "parameters": {"type": "object", "properties": {}, "required": []},
            },
        },
    ),
    (
        resume_playback_tool,
        {
            "type": "function",
            "function": {
                "name": "resume_playback",
                "description": "Resume playback on the active Spotify device.",
                "parameters": {"type": "object", "properties": {}, "required": []},
            },
        },
    ),
    (
        skip_next_tool,
        {
            "type": "function",
            "function": {
                "name": "skip_next",
                "description": "Skip to the next Spotify track.",
                "parameters": {"type": "object", "properties": {}, "required": []},
            },
        },
    ),
    (
        skip_previous_tool,
        {
            "type": "function",
            "function": {
                "name": "skip_previous",
                "description": "Skip to the previous Spotify track.",
                "parameters": {"type": "object", "properties": {}, "required": []},
            },
        },
    ),
    (
        get_playback_state_tool,
        {
            "type": "function",
            "function": {
                "name": "get_playback_state",
                "description": "Get the current Spotify playback state and active device.",
                "parameters": {"type": "object", "properties": {}, "required": []},
            },
        },
    ),
]
