
from pathlib import Path
from datetime import datetime


def get_current_directory():
    """Return the current working directory."""
    return str(Path.cwd())


def list_directory(path: str = "."):
    """List files and folders in a directory."""

    directory = Path(path).expanduser().resolve()

    if not directory.exists():
        return {"error": "Directory does not exist"}

    if not directory.is_dir():
        return {"error": "Path is not a directory"}

    results = []

    try:
        for item in sorted(directory.iterdir()):
            results.append({
                "name": item.name,
                "type": "directory" if item.is_dir() else "file",
                "path": str(item),
                "hidden": item.name.startswith(".")
            })

        return {
            "directory": str(directory),
            "count": len(results),
            "contents": results
        }

    except PermissionError:
        return {"error": "Permission denied"}


def get_file_info(path: str):
    """Return basic information about a file or directory."""

    target = Path(path).expanduser().resolve()

    if not target.exists():
        return {"error": "Path does not exist"}

    stat = target.stat()

    return {
        "name": target.name,
        "path": str(target),
        "type": "directory" if target.is_dir() else "file",
        "size_bytes": stat.st_size,
        "modified": datetime.fromtimestamp(
            stat.st_mtime
        ).isoformat()
    }


def search_files(query: str, directory: str = "."):
    """Search filenames recursively."""

    root = Path(directory).expanduser().resolve()

    if not root.is_dir():
        return {"error": "Invalid directory"}

    matches = []

    try:
        for item in root.rglob("*"):
            if query.lower() in item.name.lower():
                matches.append(str(item))

            if len(matches) >= 100:
                break

        return {
            "query": query,
            "matches": matches,
            "count": len(matches)
        }

    except PermissionError:
        return {"error": "Permission denied"}


from pathlib import Path

PROJECT_ROOT = Path("/home/panda/personalOS").resolve()

def read_file(path: str, max_chars: int = 8000) -> dict:
    """
    Read a text file inside the Jarvisor project directory.

    Returns:
        Success: {"success": True, "content": ..., "truncated": ...}
        Failure: {"success": False, "error": ...}
    """

    try:
        # 1. Resolve requested path
        requested_path = Path(path).expanduser()

        if not requested_path.is_absolute():
            requested_path = PROJECT_ROOT / requested_path

        resolved_path = requested_path.resolve()

        # 2. Enforce project directory boundary
        if not resolved_path.is_relative_to(PROJECT_ROOT):
            return {
                "success": False,
                "error": "Access denied: File is outside the project directory."
            }

        # 3. Check existence
        if not resolved_path.exists():
            matches = [
                str(match.relative_to(PROJECT_ROOT))
                for match in PROJECT_ROOT.rglob(resolved_path.name)
                if match.is_file()
            ]

            if matches:
                return {
                    "success": False,
                    "error": f"File does not exist. Did you mean: {', '.join(matches[:3])}?",
                    "suggestions": matches[:5]
                }

            return {
                "success": False,
                "error": "File does not exist. No matching filename found."
            }
        # 4. Reject directories
        if not resolved_path.is_file():
            return {
                "success": False,
                "error": "Path is not a regular file."
            }

        # 5. Reject known binary extensions
        if resolved_path.suffix.lower() in {
            ".pyc", ".pyo", ".exe", ".dll", ".so",
            ".bin", ".png", ".jpg", ".jpeg", ".pdf",
            ".zip", ".db"
        }:
            return {
                "success": False,
                "error": "Binary or unsupported file type."
            }

        # 6. Read file with a character limit
        with resolved_path.open("r", encoding="utf-8") as file:
            content = file.read(max_chars + 1)

        truncated = len(content) > max_chars

        if truncated:
            content = content[:max_chars]

        return {
            "success": True,
            "path": str(resolved_path.relative_to(PROJECT_ROOT)),
            "content": content,
            "truncated": truncated,
            "message": (
                f"File truncated to {max_chars} characters."
                if truncated else "File read successfully."
            )
        }

    except PermissionError:
        return {
            "success": False,
            "error": "Permission denied: Cannot read this file."
        }

    except UnicodeDecodeError:
        return {
            "success": False,
            "error": "Cannot read file: It appears to be binary or non-UTF-8."
        }

    except OSError as e:
        return {
            "success": False,
            "error": f"File system error: {str(e)}"
        }

def write_file(path: str, content: str, overwrite: bool = False) -> dict:
    """Create a new file or overwrite an existing text file."""

    try:
        target = Path(path).expanduser()

        # Resolve relative paths from the project root
        if not target.is_absolute():
            target = PROJECT_ROOT / target

        target = target.resolve()

        # Security: prevent writing outside the project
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

        # Prevent accidental overwriting
        if target.exists() and not overwrite:
            return {
                "success": False,
                "error": "File already exists. Set overwrite=True to replace its contents."
            }

        if target.exists() and not target.is_file():
            return {
                "success": False,
                "error": "The specified path is not a file."
            }

        # Write content
        target.write_text(content, encoding="utf-8")

        return {
            "success": True,
            "path": str(target),
            "message": "File written successfully."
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

TOOLS = [
    (list_directory, {
        "type": "function",
        "function": {
            "name": "list_directory",
            "description": "List files and folders in a directory.",
            "parameters": {
                "type": "object",
                "properties": {
                    "path": {
                        "type": "string",
                        "description": "Directory path to list."
                    }
                },
                "required": []
            }
        }
    }),
    (get_current_directory, {
        "type": "function",
        "function": {
            "name": "get_current_directory",
            "description": "Get the current working directory.",
            "parameters": {
                "type": "object",
                "properties": {},
                "required": []
            }
        }
    }),
    (search_files, {
        "type": "function",
        "function": {
            "name": "search_files",
            "description": "search filename recursively",
            "parameters": {
                "type": "object",
                "properties": {
                    "query": {
                        "type": "string",
                        "description": "filename or part of filename to search for"
                    },
                    "directory": {
                        "type": "string",
                        "description": "Directory to search in. Defaults to the current directory."
                    }
                },
                "required": ["query"]
            }
        }
    }),
    (read_file, {
        "type": "function",
        "function": {
            "name": "read_files",
            "description": "Read the contents of a text file inside the project directory. Reads up to 8000 characters and reports whether the content was truncated. Cannot read directories, binary files, or files outside the project directory.",
            "parameters": {
                "type": "object",
                "properties": {
                    "path": {
                        "type": "string",
                        "description": "Path of the file to read. Can be an absolute or project-relative path."
                    },
                    "max_chars":{
                        "type": "integer",
                        "description": "Maximum number of characters to read. Defaults to 8000."
                    }
                },
                "required": ["path"]
            }
        }
    }),
    (write_file,{
        "type": "function",
        "function": {
            "name": "write_file",
            "description": (
                "Create a new text file or update an existing file "
                "inside the personalOS project directory. "
                "Updating replaces the entire existing file content. "
                "Set overwrite to true when intentionally replacing a file."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "path": {
                        "type": "string",
                        "description": "Path of the file, relative to the project root or absolute."
                    },
                    "content": {
                        "type": "string",
                        "description": "Complete text content to write into the file."
                    },
                    "overwrite": {
                        "type": "boolean",
                        "description": "Whether to replace an existing file. Defaults to false."
                    }
                },
                "required": ["path", "content"]
            }
        }
    })
]