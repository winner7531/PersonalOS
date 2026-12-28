# Jarvisor Before the CLI Conversion

## Overview

Before Jarvisor became an installable CLI application, it was a single-run Python harness.

The user started `main.py`, typed one request, and the script sent that request to Ollama. Ollama decided whether to answer directly or call one of the registered Python tools. Jarvisor executed the tool, sent the result back to Ollama, and repeated that process until the model returned a normal answer or the maximum tool-call loop was reached.

The old architecture was:

```text
User starts main.py
        |
        v
input("YOU: ")
        |
        v
main.py sends messages + tools to Ollama
        |
        v
Ollama returns text or tool_calls
        |
        +--> normal text: print answer and exit
        |
        +--> tool call: execute Python function
                              |
                              v
                       append tool result to messages
                              |
                              v
                       send full conversation to Ollama again
```

## Old project structure

```text
personalOS/
├── main.py
├── tools/
│   ├── filesystem.py
│   ├── registry.py
│   ├── system.py
│   └── __pycache__/
├── logs/
│   └── jarvisor.log
├── harness/                  # Empty experimental directory
├── qwen_document.md          # Design notes and project history
├── hello_world.txt           # File-operation test file
├── test.txt                  # Write-file test file
└── canyoureadit              # Read/write test file
```

## `main.py`

The old `main.py` contained almost the entire application:

- Imported `requests`, logging, socket helpers, and the tool registry.
- Forced IPv4 because IPv6 was broken on the local network.
- Configured `logs/jarvisor.log` and console logging.
- Selected the model:

  ```python
  MODEL = "qwen35-uncensored-q4:latest"
  ```

- Read exactly one prompt with `input("YOU: ")`.
- Created the initial system and user messages.
- Sent requests to:

  ```text
  http://localhost:11434/api/chat
  ```

- Sent the available tool schemas in the request.
- Executed returned Python functions.
- Sent tool results back to Ollama.
- Allowed up to 10 loop iterations.

The old script was not a persistent chat application. Every time `main.py` was launched, it created a new conversation from scratch.

## How the old conversation worked

The conversation was stored in a Python list called `messages`:

```python
messages = [
    {"role": "system", "content": "..."},
    {"role": "user", "content": user_input},
]
```

When Ollama requested a tool, Jarvisor appended the assistant tool-call message and then appended a tool result message. The next request sent the entire updated list back to Ollama.

For example:

```text
1. system: You are Jarvisor...
2. user: Read hello_world.txt
3. assistant: call read_files(path="hello_world.txt")
4. tool: file contents
5. assistant: call edit_file(...)
6. tool: edit succeeded
7. assistant: final explanation
```

Ollama itself did not permanently remember these messages. The Python process remembered them in RAM and resubmitted them on every request.

If the script exited, the conversation disappeared. The log file recorded events, but the log was not used as conversation memory.

## Tool registry

`tools/registry.py` combined tools from the filesystem and system modules:

```python
ALL = filesystem.TOOLS + system.TOOLS
TOOL_MAP = {schema["function"]["name"]: func for func, schema in ALL}
TOOLS = [schema for _, schema in ALL]
```

There were two outputs from the registry:

1. `TOOLS` — JSON schemas sent to Ollama so the model knew which tools existed.
2. `TOOL_MAP` — Python functions Jarvisor used after receiving a tool name.

Both sides were required. A function could exist in Python but remain unavailable to the model if it was not included in `TOOLS`.

## Filesystem tools

`tools/filesystem.py` contained:

### `get_current_directory()`

Returns the process working directory.

### `list_directory(path=".")`

Lists files and directories in a given directory. It returns names, types, paths, and whether each item is hidden.

### `get_file_info(path)`

Returns basic metadata such as file name, path, type, size, and modification time.

### `search_files(query, directory=".")`

Recursively searches filenames. It does not search inside file contents.

### `read_file(path, max_chars=8000)`

Reads text files inside `/home/panda/personalOS`.

It:

- Resolves relative paths from the project root.
- Rejects paths outside the project root.
- Rejects directories.
- Rejects several known binary extensions.
- Limits output to 8,000 characters by default.
- Returns a `truncated` flag.

The function itself is named `read_file`, but its tool schema exposed the model-facing name `read_files`.

### `write_file(path, content, overwrite=False)`

Creates a new text file or writes complete replacement content to an existing file when `overwrite=True`.

It:

- Restricts writes to the project root.
- Refuses to overwrite by default.
- Requires the parent directory to exist.
- Returns a structured success/error dictionary.

## System tools

`tools/system.py` contained screen-brightness tools:

- `get_brightness()`
- `increase_brightness(step=10)`
- `decrease_brightness(step=10)`

It also contained:

- `append_file(path, content)`
- `edit_file(path, old_text, new_text)`

Those functions were later fixed and registered. `append_file` appends content and creates the file if needed. `edit_file` requires the requested text to occur exactly once before replacing it.

## Tool-call limit in the old application

The old script used:

```python
MAX_ITERATIONS = 10
```

This did not mean “only 10 total tools.” It meant “perform at most 10 request/response loop rounds.”

Each Ollama response could contain multiple tool calls:

```python
for tool_call in tool_calls:
    ...
```

Therefore, one loop iteration could execute several tools. In theory, more than 10 tools could run if Ollama returned multiple calls in several iterations.

There was no limit of 5 in the old code. If it appeared to use more than 5 tools, that was because the configured limit was 10 and/or one response contained multiple tool calls.

## Logging

The old script logged to:

```text
logs/jarvisor.log
```

The logs recorded:

- User prompts.
- Model name.
- Available tools.
- Tool requests.
- Tool arguments.
- Tool results.
- HTTP failures.
- Python exceptions.
- Maximum-iteration warnings.

The logs were diagnostics only. They were not sent back to Ollama and were not used as chat memory.

## Known old limitations

- The script had to be started for every request.
- There was no `/clear`, `/exit`, or `/tools` command system.
- Conversation state lasted only for one process execution.
- Configuration was hard-coded in Python.
- API errors were caught at the outer level, but the process still ended after a failed request.
- The model sometimes generated malformed JSON for large `write_file` calls.
- Large code-generation edits were fragile because Python code had to be placed inside a tool-call JSON string.
