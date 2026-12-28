"""Ollama client and tool-calling loop for Jarvisor."""

from __future__ import annotations

import json
import logging
import socket
from collections.abc import Callable
from typing import Any

import requests
import urllib3.util.connection

from tools.registry import TOOL_MAP, TOOLS

logger = logging.getLogger("Jarvisor")

# The local setup has broken IPv6 connectivity; keep Ollama requests on IPv4.
urllib3.util.connection.allowed_gai_family = lambda: socket.AF_INET


class JarvisorClient:
    def __init__(self, model: str, url: str, timeout: int = 600, num_ctx: int = 4096, num_gpu: int = 20, output: Callable[[str], None] | None = None) -> None:
        self.model = model
        self.url = url
        self.timeout = timeout
        self.num_ctx = num_ctx
        self.num_gpu = num_gpu
        self.output = output or print
        self.messages: list[dict[str, Any]] = [{
            "role": "system",
            "content": (
                "You are Jarvisor, a personal AI assistant.\n"
                "Use the provided tools when filesystem or system access is needed.\n"
                "Before modifying an existing file, read it first.\n"
                "Use the smallest appropriate file operation and verify changes.\n"
                "Never claim an action succeeded unless the tool confirms it."
            ),
        }]

    def clear(self) -> None:
        self.messages = [self.messages[0]]

    def tool_names(self) -> list[str]:
        return list(TOOL_MAP)

    def _request(self) -> dict[str, Any]:
        response = requests.post(
            self.url,
            json={
                "model": self.model,
                "messages": self.messages,
                "tools": TOOLS,
                "stream": False,
                "think": False,
                "options": {"num_ctx": self.num_ctx, "num_gpu": self.num_gpu},
            },
            timeout=(5, self.timeout),
        )
        if response.status_code != 200:
            logger.error("Ollama HTTP %s: %s", response.status_code, response.text)
        response.raise_for_status()
        return response.json()

    @staticmethod
    def _arguments(value: Any) -> dict[str, Any]:
        if value is None or value == "":
            return {}
        if isinstance(value, dict):
            return value
        if isinstance(value, str):
            parsed = json.loads(value)
            if not isinstance(parsed, dict):
                raise ValueError("Tool arguments must be a JSON object.")
            return parsed
        raise TypeError(f"Unsupported tool argument type: {type(value).__name__}")

    def _execute_tool(self, tool_call: dict[str, Any]) -> dict[str, Any]:
        function_data = tool_call.get("function", {})
        name = function_data.get("name", "")
        arguments = self._arguments(function_data.get("arguments"))
        logger.info("Tool requested: %s(%s)", name, arguments)
        self.output(f"[tool] {name} {json.dumps(arguments, ensure_ascii=False)}")
        function = TOOL_MAP.get(name)
        if function is None:
            return {"success": False, "error": f"Unknown tool: {name}"}
        try:
            result = function(**arguments)
            logger.info("Tool completed: %s", name)
            self.output(f"[tool result] {json.dumps(result, default=str, ensure_ascii=False)}")
            return result
        except Exception as exc:
            logger.exception("Tool failed: %s", name)
            self.output(f"[tool error] {exc}")
            return {"success": False, "error": str(exc)}

    def ask(self, prompt: str, max_iterations: int = 10) -> str:
        self.messages.append({"role": "user", "content": prompt})
        try:
            result = self._request()
            for _ in range(max_iterations):
                assistant = result.get("message", {})
                tool_calls = assistant.get("tool_calls", [])
                self.messages.append(assistant)
                if not tool_calls:
                    return assistant.get("content", "")
                for tool_call in tool_calls:
                    try:
                        tool_result = self._execute_tool(tool_call)
                    except (TypeError, ValueError, json.JSONDecodeError) as exc:
                        logger.exception("Invalid tool arguments")
                        tool_result = {"success": False, "error": f"Invalid tool arguments: {exc}"}
                    name = tool_call.get("function", {}).get("name", "unknown")
                    self.messages.append({"role": "tool", "tool_name": name, "content": json.dumps(tool_result, default=str)})
                result = self._request()
            return "I reached the maximum tool-call limit for this request."
        except requests.RequestException as exc:
            logger.exception("Ollama request failed")
            return f"Jarvisor could not reach the model: {exc}"
        except (ValueError, TypeError, json.JSONDecodeError) as exc:
            logger.exception("Invalid model response")
            return f"Jarvisor received an invalid model response: {exc}"
