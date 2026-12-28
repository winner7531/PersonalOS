import subprocess
from pathlib import Path


PROJECT_ROOT = Path("/home/panda/personalOS").resolve()


def get_brightness():
    """Get current screen brightness as a percentage."""

    try:
        current = subprocess.run(
            ["brightnessctl", "get"],
            capture_output=True,
            text=True,
            check=True,
            timeout=5
        )

        maximum = subprocess.run(
            ["brightnessctl", "max"],
            capture_output=True,
            text=True,
            check=True,
            timeout=5
        )

        current_value = int(current.stdout.strip())
        max_value = int(maximum.stdout.strip())

        if max_value <= 0:
            return {
                "success": False,
                "error": "Invalid maximum brightness value."
            }

        percentage = round((current_value / max_value) * 100)

        return {
            "success": True,
            "brightness": percentage,
            "message": f"Current brightness is {percentage}%."
        }

    except FileNotFoundError:
        return {
            "success": False,
            "error": "brightnessctl is not installed."
        }

    except subprocess.CalledProcessError as e:
        return {
            "success": False,
            "error": f"Could not get brightness: {e.stderr.strip()}"
        }

    except subprocess.TimeoutExpired:
        return {
            "success": False,
            "error": "Brightness command timed out."
        }

    except (ValueError, ZeroDivisionError):
        return {
            "success": False,
            "error": "Could not interpret brightness values."
        }


def increase_brightness(step: int = 10):
    """Increase screen brightness by a percentage."""

    return change_brightness(step, increase=True)


def decrease_brightness(step: int = 10):
    """Decrease screen brightness by a percentage."""

    return change_brightness(step, increase=False)


def change_brightness(step: int, increase: bool):
    """Adjust screen brightness by a percentage."""

    if not isinstance(step, int) or isinstance(step, bool) or not 1 <= step <= 100:
        return {
            "success": False,
            "error": "Step must be an integer between 1 and 100."
        }

    adjustment = f"+{step}%" if increase else f"{step}%-"

    try:
        subprocess.run(
            ["brightnessctl", "set", adjustment],
            capture_output=True,
            text=True,
            check=True,
            timeout=5
        )

        return get_brightness()

    except FileNotFoundError:
        return {
            "success": False,
            "error": "brightnessctl is not installed."
        }

    except subprocess.CalledProcessError as e:
        return {
            "success": False,
            "error": f"Could not change brightness: {e.stderr.strip()}"
        }

    except subprocess.TimeoutExpired:
        return {
            "success": False,
            "error": "Brightness command timed out."
        }


def append_file(path: str, content: str) -> dict:
    """Append text to a file, creating it if it does not exist."""

    try:
        target = Path(path).expanduser()

        if not target.is_absolute():
            target = PROJECT_ROOT / target

        target = target.resolve()

        # Security: prevent writing outside project
        if not target.is_relative_to(PROJECT_ROOT):
            return {
                "success": False,
                "error": "Access denied. Can only write inside the project directory."
            }

        # Ensure parent directory exists
        if not target.parent.exists():
            return {
                "success": False,
                "error": "Parent directory does not exist."
            }

        # Reject directories
        if target.exists() and not target.is_file():
            return {
                "success": False,
                "error": "The specified path is not a file."
            }

        # Append content (creates file if missing)
        with target.open("a", encoding="utf-8") as file:
            file.write(content)

        return {
            "success": True,
            "path": str(target.relative_to(PROJECT_ROOT)),
            "message": "Content appended successfully."
        }

    except PermissionError:
        return {
            "success": False,
            "error": "Permission denied."
        }

    except OSError as e:
        return {
            "success": False,
            "error": str(e)
        }


def edit_file(path: str, old_text: str, new_text: str) -> dict:
    """Replace a specific, uniquely occurring text fragment in a file."""

    try:
        target = Path(path).expanduser()

        if not target.is_absolute():
            target = PROJECT_ROOT / target

        target = target.resolve()

        # Security: prevent access outside project
        if not target.is_relative_to(PROJECT_ROOT):
            return {
                "success": False,
                "error": "Access denied. Can only edit files inside the project directory."
            }

        if not target.exists():
            return {
                "success": False,
                "error": "File does not exist."
            }

        if not target.is_file():
            return {
                "success": False,
                "error": "Path is not a regular file."
            }

        if not old_text:
            return {
                "success": False,
                "error": "old_text cannot be empty."
            }

        # Read existing content
        content = target.read_text(encoding="utf-8")

        occurrences = content.count(old_text)

        if occurrences == 0:
            return {
                "success": False,
                "error": "The specified text was not found."
            }

        if occurrences > 1:
            return {
                "success": False,
                "error": f"Text occurs {occurrences} times. Provide a more specific fragment."
            }

        # Replace exactly one occurrence
        updated_content = content.replace(old_text, new_text, 1)

        target.write_text(updated_content, encoding="utf-8")

        return {
            "success": True,
            "path": str(target.relative_to(PROJECT_ROOT)),
            "message": "File edited successfully."
        }

    except PermissionError:
        return {
            "success": False,
            "error": "Permission denied."
        }

    except UnicodeDecodeError:
        return {
            "success": False,
            "error": "Cannot edit binary or non-UTF-8 files."
        }

    except OSError as e:
        return {
            "success": False,
            "error": str(e)
        }


TOOLS = [
    (
        get_brightness,
        {
            "type": "function",
            "function": {
                "name": "get_brightness",
                "description": "Get the current laptop screen brightness as a percentage.",
                "parameters": {
                    "type": "object",
                    "properties": {},
                    "required": []
                }
            }
        }
    ),

    (
        increase_brightness,
        {
            "type": "function",
            "function": {
                "name": "increase_brightness",
                "description": "Increase laptop screen brightness by a specified percentage. Defaults to 10%.",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "step": {
                            "type": "integer",
                            "description": "Percentage by which to increase brightness. Defaults to 10."
                        }
                    },
                    "required": []
                }
            }
        }
    ),

    (
        decrease_brightness,
        {
            "type": "function",
            "function": {
                "name": "decrease_brightness",
                "description": "Decrease laptop screen brightness by a specified percentage. Defaults to 10%.",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "step": {
                            "type": "integer",
                            "description": "Percentage by which to decrease brightness. Defaults to 10."
                        }
                    },
                    "required": []
                }
            }
        }
    ),

    (
        append_file,
        {
            "type": "function",
            "function": {
                "name": "append_file",
                "description": "Append text to a file inside the personalOS project directory. Creates the file if it does not exist.",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "path": {
                            "type": "string",
                            "description": "Path of the file, relative to the project root or absolute."
                        },
                        "content": {
                            "type": "string",
                            "description": "Text to append to the file."
                        }
                    },
                    "required": ["path", "content"]
                }
            }
        }
    ),

    (
        edit_file,
        {
            "type": "function",
            "function": {
                "name": "edit_file",
                "description": "Replace one uniquely occurring text fragment in a file inside the personalOS project directory.",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "path": {
                            "type": "string",
                            "description": "Path of the file, relative to the project root or absolute."
                        },
                        "old_text": {
                            "type": "string",
                            "description": "Existing text to replace. It must occur exactly once."
                        },
                        "new_text": {
                            "type": "string",
                            "description": "Replacement text."
                        }
                    },
                    "required": ["path", "old_text", "new_text"]
                }
            }
        }
    )
]
