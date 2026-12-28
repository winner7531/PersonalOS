"""Command-line interface for Jarvisor."""

from __future__ import annotations

import argparse
import logging
from pathlib import Path

from . import __version__
from .client import JarvisorClient
from .config import Config, load_config


def configure_logging(config: Config) -> None:
    log_dir = Path(__file__).resolve().parent.parent / "logs"
    log_dir.mkdir(exist_ok=True)
    logging.basicConfig(
        level=getattr(logging, config.log_level, logging.INFO),
        format="%(asctime)s | %(levelname)s | %(message)s",
        handlers=[logging.FileHandler(log_dir / "jarvisor.log"), logging.StreamHandler()],
    )


def parser() -> argparse.ArgumentParser:
    result = argparse.ArgumentParser(prog="jarvisor", description="A local Ollama-powered personal AI assistant.")
    result.add_argument("task", nargs="?", help="Run one task and exit.")
    result.add_argument("--version", action="version", version=f"jarvisor {__version__}")
    result.add_argument("--model", help="Override the configured Ollama model.")
    result.add_argument("--url", help="Override the configured Ollama chat URL.")
    result.add_argument("--config", type=Path, help="Use a specific JSON config file.")
    return result


def print_help() -> None:
    print("Commands:\n  /tools    List registered tools\n  /model    Display the current model and API URL\n  /clear    Clear conversation history\n  /help     Show these commands\n  /exit     Exit Jarvisor\n\nPress Ctrl+C or Ctrl+D to exit.")


def interactive(client: JarvisorClient) -> None:
    print("Jarvisor interactive mode. Type /help for commands.")
    while True:
        try:
            prompt = input("\nYOU: ").strip()
        except (EOFError, KeyboardInterrupt):
            print("\nGoodbye.")
            return
        if not prompt:
            continue
        if prompt in {"/exit", "/quit"}:
            print("Goodbye.")
            return
        if prompt in {"/help", "/?"}:
            print_help()
            continue
        if prompt == "/tools":
            print("Registered tools:\n" + "\n".join(f"  - {name}" for name in client.tool_names()))
            continue
        if prompt == "/model":
            print(f"Model: {client.model}\nURL: {client.url}")
            continue
        if prompt == "/clear":
            client.clear()
            print("Conversation cleared.")
            continue
        print(f"\nJarvisor: {client.ask(prompt)}")


def main(argv: list[str] | None = None) -> int:
    args = parser().parse_args(argv)
    config = load_config(args.config)
    if args.model:
        config.model = args.model
    if args.url:
        config.url = args.url
    configure_logging(config)
    client = JarvisorClient(
        config.model,
        config.url,
        config.request_timeout,
        config.num_ctx,
        config.num_gpu,
    )
    if args.task:
        print(client.ask(args.task))
    else:
        interactive(client)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
