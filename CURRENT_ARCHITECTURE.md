# Current Jarvisor CLI Architecture

## Overview

Jarvisor is now an installable command-line application. The CLI keeps one conversation alive while it is running, exposes interactive commands, loads configuration, logs activity, and delegates the Ollama/tool loop to a reusable client class.

The current architecture is:

```text
jarvisor command
      |
      v
jarvisor.cli
      |
      +--> load configuration
      +--> configure logging
      +--> create JarvisorClient
      |
      v
interactive loop or one-shot task
      |
      v
JarvisorClient.messages stores session history
      |
      v
POST /api/chat to Ollama
      |
      +--> final assistant text
      |
      +--> one or more tool calls
                    |
                    v
              TOOL_MAP executes Python functions
                    |
                    v
              tool results append to messages
                    |
                    v
              full history sent to Ollama again
```

## Current project structure

```text
personalOS/
├── jarvisor/
│   ├── __init__.py
│   ├── __main__.py
│   ├── cli.py
│   ├── client.py
│   └── config.py
├── tools/
│   ├── __init__.py
│   ├── filesystem.py
│   ├── registry.py
│   ├── system.py
│   └── __pycache__/
├── logs/
│   └── jarvisor.log
├── main.py
├── pyproject.toml
├── README.md
├── OLD_ARCHITECTURE.md
├── CURRENT_ARCHITECTURE.md
├── qwen_document.md
├── hello_world.txt
├── test.txt
└── canyoureadit
```

## `main.py`

`main.py` is now a compatibility launcher:

```python
from jarvisor.cli import main

if __name__ == "__main__":
    raise SystemExit(main())
```

This is why it is only a few lines long. The application was not removed; its responsibilities were moved into the `jarvisor/` package.

Both of these work:

```bash
python main.py
python -m jarvisor
```

After installation, the preferred command is:

```bash
jarvisor
```

## `jarvisor/cli.py`

This module owns the user-facing command-line interface.

### Starting interactive mode

Running:

```bash
jarvisor
```

starts a loop that repeatedly displays:

```text
YOU:
```

After a prompt is submitted, Jarvisor prints:

```text
Jarvisor: ...
```

The loop continues until `/exit`, `/quit`, Ctrl+C, or Ctrl+D.

### One-shot mode

Running:

```bash
jarvisor "list the files in the current directory"
```

executes one task and exits. The conversation for that task still supports multiple tool rounds.

### Interactive commands

#### `/tools`

Lists the names currently registered in `TOOL_MAP`.

#### `/model`

Displays the current model and Ollama URL.

#### `/clear`

Removes all user, assistant, and tool messages while preserving the system message. The next prompt starts a fresh conversation.

#### `/help`

Displays interactive command help.

#### `/exit`

Leaves interactive mode cleanly.

### Top-level CLI options

```bash
jarvisor --help
jarvisor --version
jarvisor --model MODEL_NAME
jarvisor --url http://localhost:11434/api/chat
jarvisor --config /path/to/config.json
```

`--model` and `--url` override settings for that launch. They do not currently save themselves automatically to the config file.

## `jarvisor/client.py`

This is the application’s model client and orchestration loop.

### Conversation storage

The client creates:

```python
self.messages = [
    {
        "role": "system",
        "content": "You are Jarvisor..."
    }
]
```

When the user asks something, the client appends:

```python
{"role": "user", "content": prompt}
```

When Ollama responds, the assistant message is appended. If the assistant requested tools, each tool result is appended as another message.

The next request sends the whole `self.messages` list again:

```python
{
    "model": self.model,
    "messages": self.messages,
    "tools": TOOLS,
    "stream": False,
    "think": False,
    "options": {
        "num_ctx": self.num_ctx,
        "num_gpu": self.num_gpu,
    },
}
```

### Does Ollama remember previous chats?

Not by itself in this application.

During one running CLI session, Jarvisor remembers previous messages in the Python process. Ollama receives those messages every time, so the model can see the conversation.

When Jarvisor exits:

- `self.messages` disappears from memory.
- The next launch starts with only the system message.
- The log file remains, but it is not automatically loaded into the conversation.

The current application has session memory, not persistent chat memory.

The model is not secretly querying `logs/jarvisor.log` to remember things. The Python client explicitly sends the history in the `messages` field.

### Tool execution flow

For each assistant response:

1. The client reads `message.tool_calls`.
2. It appends the assistant message to history.
3. It loops through every tool call in that response.
4. It finds the Python function in `TOOL_MAP`.
5. It normalizes the arguments.
6. It executes the function.
7. It prints and logs the tool result.
8. It appends a `role="tool"` message.
9. It sends the updated complete history to Ollama.

If Ollama returns normal text with no tool calls, the request ends.

## Why Jarvisor can use more than five tools in one task

The current code uses:

```python
ask(prompt, max_iterations=10)
```

The limit is 10 request/response rounds, not 5 tools.

For each round, the code does:

```python
for tool_call in tool_calls:
    execute_tool(tool_call)
```

Therefore there are two separate quantities:

### Iteration limit

At most 10 calls back to Ollama after the initial request cycle.

### Tool-call count

Each Ollama response can contain multiple tool calls. If it returns three tool calls in one response, all three are executed during one iteration.

The theoretical number of tools is therefore greater than 10:

```text
10 iterations × multiple tool calls per response
```

There is no configured limit of 5 in the current code. The practical limit is determined by:

- `max_iterations=10`.
- How many tool calls Ollama returns per response.
- API/model errors.
- Tool execution time.
- Conversation context size.

If exactly five total tool executions are desired, the client needs a separate tool-call counter. The current implementation limits rounds, not total tools.

## Current GPU settings

The current default configuration is:

```text
model: qwen35-uncensored-q4:latest
num_ctx: 4096
num_gpu: 20
```

`num_ctx` limits the context window used for each request. A smaller context requires less memory.

`num_gpu` requests a target number of model layers to offload to the GPU. With the GTX 1650, 20 layers produced approximately:

```text
40% CPU / 60% GPU
```

The model is larger than the available 4 GiB of VRAM, so it cannot run fully on the GPU. GPU utilization percentage can also fluctuate during generation; the `CPU/GPU` percentage shown by `ollama ps` describes the model placement split, not constant GPU workload.

## `jarvisor/config.py`

Configuration is loaded from:

```text
~/.config/jarvisor/config.json
```

The location can be changed with:

```bash
JARVISOR_CONFIG=/path/to/config.json jarvisor
```

Environment overrides:

```bash
JARVISOR_MODEL=qwen3:4b jarvisor
JARVISOR_URL=http://localhost:11434/api/chat jarvisor
```

Recognized configuration values include:

```json
{
  "model": "qwen35-uncensored-q4:latest",
  "url": "http://localhost:11434/api/chat",
  "request_timeout": 600,
  "num_ctx": 4096,
  "num_gpu": 20,
  "log_level": "INFO"
}
```

## `tools/filesystem.py`

This module contains filesystem operations and their Ollama schemas.

### Read and inspection tools

- `get_current_directory()` — returns the current process directory.
- `list_directory(path)` — lists directory entries.
- `get_file_info(path)` — returns file metadata.
- `search_files(query, directory)` — searches filenames recursively.
- `read_files(path, max_chars)` — model-facing name for the `read_file` Python function.

### Modification tools

- `write_file(path, content, overwrite=False)` — creates a new file or replaces a complete file when explicitly allowed.

`append_file` and `edit_file` are implemented and registered from `tools/system.py`, but they are part of the Jarvisor file-operation tool set:

- `append_file(path, content)` — appends text and creates the file if it does not exist.
- `edit_file(path, old_text, new_text)` — replaces exactly one occurrence of existing text.

File reads and writes are restricted to `/home/panda/personalOS` by the protected tools.

## `tools/system.py`

This module contains:

- Brightness inspection and adjustment using `brightnessctl`.
- `append_file` and `edit_file` implementations.
- The corresponding tool schemas.

The tool registry imports both `filesystem.TOOLS` and `system.TOOLS`, so the model receives all registered filesystem and brightness operations together.

## `tools/registry.py`

This module is the bridge between Python implementations and model-visible schemas.

```python
ALL = filesystem.TOOLS + system.TOOLS
TOOL_MAP = {schema["function"]["name"]: func for func, schema in ALL}
TOOLS = [schema for _, schema in ALL]
```

For a tool to work, it must be present in both parts of a tuple:

```python
(python_function, ollama_schema)
```

The schema tells the model how to call the tool. The map tells Jarvisor which Python function to execute.

## Error handling

The current client handles:

- HTTP errors from Ollama.
- Connection failures.
- Invalid JSON model responses.
- Invalid tool argument formats.
- Python exceptions raised by individual tools.
- Maximum tool-iteration exhaustion.

Tool failures are converted into structured error messages and returned to the model, allowing the conversation to continue where possible.

## Logging and visible tool output

Logs are written to:

```text
logs/jarvisor.log
```

The log contains prompts, model requests, tool calls, tool results, HTTP failures, and tracebacks.

During interactive use, tool activity is also printed directly:

```text
[tool] read_files {"path": "hello_world.txt"}
[tool result] {"success": true, ...}
```

Logging is separate from conversation memory. The model does not receive log entries unless a tool explicitly reads the log file and returns them.

## Installation and execution

Install the package from the project directory:

```bash
python -m pip install -e .
```

Then use:

```bash
jarvisor
jarvisor "read hello_world.txt"
jarvisor --help
jarvisor --version
```

Without installation:

```bash
python -m jarvisor
python main.py
```

Ollama must be running at the configured URL, normally:

```text
http://localhost:11434/api/chat
```

## Important current limitations

- Conversation history is lost when the CLI exits.
- The logs are not a persistent memory database.
- The loop limit is 10 iterations, not 5 total tools.
- Multiple tool calls can be returned in one Ollama response.
- `--model` and `--url` override settings for one launch but are not automatically saved.
- The `qwen35-uncensored-q4:latest` model is too large to fit entirely in the GTX 1650’s VRAM.
- Large code-generation writes can still be fragile if the model tries to place a large file inside one JSON tool argument.
