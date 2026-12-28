"""Backward-compatible entry point for Jarvisor."""

from jarvisor.cli import main


if __name__ == "__main__":
    raise SystemExit(main())
