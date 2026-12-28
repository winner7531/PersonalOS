"""Temporary manual Spotify Authorization Code with PKCE integration test.

This script performs one real authorization attempt. It keeps OAuth values in
memory and prints only generic status messages.
"""

from __future__ import annotations

import os
import socket
import threading
import time
from typing import Any

from tools.spotify.auth import (
    SpotifyTokenExchangeError,
    build_authorization_url,
    exchange_authorization_code,
    generate_code_challange,
    generate_code_verifier,
    generate_state,
    open_authorization_page,
)
from tools.spotify.callback import HOST, PORT, run_callback_server
from tools.spotify.tokens import SpotifyTokenManager, SpotifyTokenStorageError


CALLBACK_TIMEOUT = 300
SERVER_READY_TIMEOUT = 5


def _server_is_listening() -> bool:
    """Return whether the local callback port accepts TCP connections."""

    try:
        with socket.create_connection((HOST, PORT), timeout=0.25):
            return True
    except OSError:
        return False


def _wait_for_server(thread: threading.Thread, server_error: dict[str, BaseException]) -> bool:
    """Wait for the callback server to bind without exposing exception data."""

    deadline = time.monotonic() + SERVER_READY_TIMEOUT
    while time.monotonic() < deadline:
        if _server_is_listening():
            return True
        if not thread.is_alive():
            return False
        time.sleep(0.05)

    return not server_error and _server_is_listening()


def main() -> int:
    client_id = os.environ.get("SPOTIFY_CLIENT_ID")
    redirect_uri = os.environ.get("SPOTIFY_REDIRECT_URI", f"http://{HOST}:{PORT}/callback")
    scopes = os.environ.get("SPOTIFY_SCOPES", "user-read-private user-read-email")

    if not client_id:
        print("Spotify OAuth test failed: SPOTIFY_CLIENT_ID is not configured.")
        return 1

    code_verifier = generate_code_verifier()
    code_challenge = generate_code_challange(code_verifier)
    state = generate_state()
    authorization_url = build_authorization_url(
        client_id=client_id,
        redirect_uri=redirect_uri,
        scopes=scopes,
        state=state,
        code_challenge=code_challenge,
    )

    callback_result: dict[str, Any] = {}
    server_error: dict[str, BaseException] = {}

    def wait_for_callback() -> None:
        try:
            callback_result["value"] = run_callback_server(
                expected_state=state,
                timeout=CALLBACK_TIMEOUT,
            )
        except OSError as error:
            server_error["value"] = error

    callback_thread = threading.Thread(target=wait_for_callback, daemon=True)
    callback_thread.start()

    if not _wait_for_server(callback_thread, server_error):
        print("Spotify OAuth test failed: callback server could not start.")
        return 1

    try:
        browser_opened = open_authorization_page(authorization_url)
    except Exception:
        browser_opened = False

    if not browser_opened:
        print("Spotify OAuth test failed: could not open the authorization browser.")
        return 1

    callback_thread.join(CALLBACK_TIMEOUT + 2)
    if callback_thread.is_alive() or "value" not in callback_result:
        print("Spotify OAuth test failed: callback timed out.")
        return 1

    result = callback_result["value"]
    if not result.get("success"):
        print("Spotify OAuth test failed: authorization was denied or invalid.")
        return 1

    authorization_code = result.get("code")
    if not isinstance(authorization_code, str) or not authorization_code:
        print("Spotify OAuth test failed: no authorization code was received.")
        return 1

    try:
        token_response = exchange_authorization_code(
            authorization_code=authorization_code,
            code_verifier=code_verifier,
            client_id=client_id,
            redirect_uri=redirect_uri,
        )
    except SpotifyTokenExchangeError:
        print("Spotify OAuth test failed: token exchange was unsuccessful.")
        return 1

    access_token = token_response.get("access_token")
    if not isinstance(access_token, str) or not access_token:
        print("Spotify OAuth test failed: Spotify returned no valid access token.")
        return 1

    try:
        SpotifyTokenManager(client_id).save_token_response(token_response)
    except SpotifyTokenStorageError:
        print("Spotify OAuth test failed: could not save credentials to the system keyring.")
        return 1

    print("Spotify OAuth test succeeded: Spotify credentials were saved securely.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
