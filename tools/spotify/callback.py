"""Temporary local OAuth callback server for Spotify PKCE authorization."""

from __future__ import annotations

import html
import time
from http.server import BaseHTTPRequestHandler, HTTPServer
from typing import Any
from urllib.parse import parse_qs, urlparse


HOST = "127.0.0.1"
PORT = 8888
CALLBACK_PATH = "/callback"


def _browser_page(title: str, message: str, success: bool) -> bytes:
    color = "#167c3a" if success else "#b42318"
    document = f"""<!doctype html>
<html lang="en">
<head><meta charset="utf-8"><title>{html.escape(title)}</title></head>
<body style="font-family: sans-serif; margin: 3rem;">
  <h1 style="color: {color};">{html.escape(title)}</h1>
  <p>{html.escape(message)}</p>
</body>
</html>"""
    return document.encode("utf-8")


class _CallbackServer(HTTPServer):
    allow_reuse_address = True

    def __init__(self, expected_state: str):
        super().__init__((HOST, PORT), _CallbackHandler)
        self.expected_state = expected_state
        self.callback_result: dict[str, Any] | None = None


class _CallbackHandler(BaseHTTPRequestHandler):
    server: _CallbackServer

    def log_message(self, format: str, *args: object) -> None:
        """Keep callback requests quiet in the CLI."""

    def _respond(self, status: int, title: str, message: str, success: bool) -> None:
        body = _browser_page(title, message, success)
        self.send_response(status)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self) -> None:
        parsed = urlparse(self.path)
        if parsed.path != CALLBACK_PATH:
            self._respond(404, "Jarvisor OAuth callback", "Callback endpoint not found.", False)
            return

        query = parse_qs(parsed.query, keep_blank_values=True)
        received_state = query.get("state", [None])[0]
        error = query.get("error", [None])[0]
        error_description = query.get("error_description", [None])[0]

        if not received_state:
            self.server.callback_result = {
                "success": False,
                "error": "missing_state",
                "message": "The callback did not include an OAuth state.",
            }
            self._respond(400, "Spotify authorization failed", "Missing OAuth state. You can close this window.", False)
            return

        if received_state != self.server.expected_state:
            self.server.callback_result = {
                "success": False,
                "error": "state_mismatch",
                "message": "The callback state did not match the authorization request.",
                "state": received_state,
            }
            self._respond(400, "Spotify authorization failed", "State validation failed. You can close this window.", False)
            return

        if error:
            self.server.callback_result = {
                "success": False,
                "error": error,
                "error_description": error_description or "Spotify authorization was not granted.",
                "state": received_state,
            }
            message = error_description or f"Spotify returned: {error}."
            self._respond(400, "Spotify authorization failed", message + " You can close this window.", False)
            return

        code = query.get("code", [None])[0]
        if not code:
            self.server.callback_result = {
                "success": False,
                "error": "missing_code",
                "message": "The callback did not include an authorization code.",
                "state": received_state,
            }
            self._respond(400, "Spotify authorization failed", "Missing authorization code. You can close this window.", False)
            return

        self.server.callback_result = {
            "success": True,
            "code": code,
            "state": received_state,
        }
        self._respond(200, "Spotify authorization successful", "Jarvisor received the authorization code. You can close this window.", True)


def run_callback_server(expected_state: str, timeout: float = 300) -> dict[str, Any]:
    """Wait for one Spotify callback, validate it, and then close the server.

    The server binds only to 127.0.0.1:8888 and does not exchange the returned
    authorization code for tokens.
    """

    server = _CallbackServer(expected_state)
    server.timeout = 1
    deadline = time.monotonic() + timeout
    try:
        while server.callback_result is None and time.monotonic() < deadline:
            server.handle_request()

        if server.callback_result is not None:
            return server.callback_result
        return {
            "success": False,
            "error": "timeout",
            "message": "No OAuth callback was received before the timeout.",
        }
    finally:
        server.server_close()
