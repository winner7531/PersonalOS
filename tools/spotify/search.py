"""Spotify track search independent of Jarvisor's agent orchestration."""

from __future__ import annotations

import os
from typing import Any

import requests

from .tokens import (
    SpotifyReauthorizationRequired,
    SpotifyTokenManager,
    SpotifyTokenStorageError,
)


SEARCH_URL = "https://api.spotify.com/v1/search"
REQUEST_TIMEOUT = 15


class SpotifySearchError(RuntimeError):
    """Raised when Spotify track search cannot be completed."""


class SpotifySearchAuthenticationError(SpotifySearchError):
    """Raised when Spotify credentials are missing, expired, or rejected."""


class SpotifySearchRateLimitError(SpotifySearchError):
    """Raised when Spotify rate-limits a search request."""

    def __init__(self, message: str, retry_after: int | None = None) -> None:
        super().__init__(message)
        self.retry_after = retry_after


def _get_token_manager() -> SpotifyTokenManager:
    client_id = os.environ.get("SPOTIFY_CLIENT_ID")
    if not client_id:
        raise SpotifySearchAuthenticationError("Spotify client credentials are not configured.")
    return SpotifyTokenManager(client_id)


def _parse_retry_after(value: str | None) -> int | None:
    if value is None:
        return None
    try:
        return max(0, int(value))
    except (TypeError, ValueError):
        return None


def _parse_tracks(response_json: Any) -> list[dict[str, object]]:
    if not isinstance(response_json, dict):
        raise SpotifySearchError("Spotify returned an invalid search response.")

    tracks = response_json.get("tracks")
    if not isinstance(tracks, dict):
        raise SpotifySearchError("Spotify returned an invalid track search response.")

    items = tracks.get("items", [])
    if not isinstance(items, list):
        raise SpotifySearchError("Spotify returned an invalid track list.")

    results: list[dict[str, object]] = []
    for item in items:
        if not isinstance(item, dict):
            raise SpotifySearchError("Spotify returned an invalid track item.")

        artists = item.get("artists", [])
        album = item.get("album", {})
        external_urls = item.get("external_urls", {})
        if not isinstance(artists, list) or not isinstance(album, dict) or not isinstance(external_urls, dict):
            raise SpotifySearchError("Spotify returned an invalid track item.")

        artist_names: list[str] = []
        for artist in artists:
            if not isinstance(artist, dict) or not isinstance(artist.get("name"), str):
                raise SpotifySearchError("Spotify returned an invalid artist item.")
            artist_names.append(artist["name"])

        name = item.get("name")
        album_name = album.get("name")
        uri = item.get("uri")
        spotify_url = external_urls.get("spotify")
        if not all(isinstance(value, str) for value in (name, album_name, uri, spotify_url)):
            raise SpotifySearchError("Spotify returned an incomplete track item.")

        results.append(
            {
                "name": name,
                "artists": artist_names,
                "album": album_name,
                "uri": uri,
                "spotify_url": spotify_url,
            }
        )

    return results


def search_tracks(query: str, limit: int = 5) -> list[dict[str, object]]:
    """Search Spotify tracks and return a normalized list of track metadata."""

    if not isinstance(limit, int) or isinstance(limit, bool) or not 1 <= limit <= 50:
        raise ValueError("limit must be an integer between 1 and 50")

    try:
        access_token = _get_token_manager().get_access_token()
    except SpotifyReauthorizationRequired as exc:
        raise SpotifySearchAuthenticationError(
            "Spotify authorization is required before searching."
        ) from exc
    except SpotifyTokenStorageError as exc:
        raise SpotifySearchAuthenticationError(
            "Spotify credentials could not be loaded."
        ) from exc

    if not access_token:
        raise SpotifySearchAuthenticationError(
            "Spotify authorization is required before searching."
        )

    try:
        response = requests.get(
            SEARCH_URL,
            params={"q": query, "type": "track", "limit": limit},
            headers={"Authorization": f"Bearer {access_token}"},
            timeout=REQUEST_TIMEOUT,
        )
    except requests.RequestException as exc:
        raise SpotifySearchError("Could not reach Spotify's search endpoint.") from exc

    if response.status_code == 401:
        raise SpotifySearchAuthenticationError(
            "Spotify rejected the access token; authorization is required."
        )

    if response.status_code == 429:
        retry_after = _parse_retry_after(response.headers.get("Retry-After"))
        raise SpotifySearchRateLimitError(
            "Spotify rate-limited the search request.",
            retry_after=retry_after,
        )

    try:
        response.raise_for_status()
    except requests.HTTPError as exc:
        raise SpotifySearchError("Spotify rejected the track search request.") from exc

    try:
        response_json = response.json()
    except (ValueError, TypeError) as exc:
        raise SpotifySearchError("Spotify returned malformed search JSON.") from exc

    return _parse_tracks(response_json)


def search_tracks_tool(query: str, limit: int = 5) -> list[dict[str, object]]:
    """Thin Jarvisor tool adapter for the Spotify track-search service."""

    return search_tracks(query=query, limit=limit)


TOOLS = [
    (
        search_tracks_tool,
        {
            "type": "function",
            "function": {
                "name": "search_tracks",
                "description": "Search Spotify for tracks and return their names, artists, albums, URIs, and Spotify URLs.",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "query": {
                            "type": "string",
                            "description": "Track, artist, album, or keyword query to search for.",
                        },
                        "limit": {
                            "type": "integer",
                            "description": "Maximum number of tracks to return. Defaults to 5; allowed range is 1 to 50.",
                        },
                    },
                    "required": ["query"],
                },
            },
        }
    )
]
