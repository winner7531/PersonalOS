# Jarvisor

Jarvisor is a local Ollama-powered personal AI assistant with filesystem and system tools.

## Install

From this directory:

```bash
python -m pip install -e .
```

This installs the `jarvisor` terminal command.

## Use

```bash
jarvisor
jarvisor "list the files in the current directory"
jarvisor --help
jarvisor --version
```

Interactive commands:

```text
/tools   list registered tools
/model   show the configured model and Ollama URL
/clear   clear the current conversation
/help    show interactive help
/exit    exit Jarvisor
```

Configuration is loaded from `~/.config/jarvisor/config.json`, or from the path in `JARVISOR_CONFIG`.
The model and URL can also be overridden with `JARVISOR_MODEL` and `JARVISOR_URL`.

The default Ollama settings use a 4096-token context and 20 GPU layers for the GTX 1650 setup:

```json
{
  "model": "qwen35-uncensored-q4:latest",
  "num_ctx": 4096,
  "num_gpu": 20
}
```

If the model fails to load on a different GPU, remove `num_gpu` or lower it.
