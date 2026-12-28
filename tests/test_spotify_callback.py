import threading
import time
import unittest
from urllib.error import HTTPError, URLError
from urllib.request import urlopen

from tools.spotify.callback import run_callback_server


class CallbackServerTests(unittest.TestCase):
    def _run_callback(self, callback_path: str, expected_state: str = "expected-state"):
        result = {}

        def serve():
            result["value"] = run_callback_server(expected_state, timeout=5)

        thread = threading.Thread(target=serve)
        thread.start()
        try:
            request_url = f"http://127.0.0.1:8888{callback_path}"
            for attempt in range(20):
                try:
                    try:
                        with urlopen(request_url) as response:
                            response.read()
                    except HTTPError as error:
                        error.read()
                    break
                except URLError:
                    if attempt == 19:
                        raise
                    time.sleep(0.05)
        finally:
            thread.join(timeout=5)
        self.assertFalse(thread.is_alive())
        return result["value"]

    def test_accepts_valid_code_and_state(self):
        result = self._run_callback("/callback?code=auth-code&state=expected-state")

        self.assertEqual(result, {
            "success": True,
            "code": "auth-code",
            "state": "expected-state",
        })

    def test_rejects_mismatched_state(self):
        result = self._run_callback("/callback?code=auth-code&state=wrong-state")

        self.assertFalse(result["success"])
        self.assertEqual(result["error"], "state_mismatch")

    def test_handles_access_denied(self):
        result = self._run_callback(
            "/callback?error=access_denied&error_description=User+cancelled&state=expected-state"
        )

        self.assertFalse(result["success"])
        self.assertEqual(result["error"], "access_denied")
        self.assertEqual(result["error_description"], "User cancelled")


if __name__ == "__main__":
    unittest.main()
