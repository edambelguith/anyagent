# AnyAgent

AnyAgent is a small, cross-platform agent runtime. It connects to a cloud or
local model through an OpenAI-compatible chat-completions API and gets browser,
desktop-app, game, and other integrations from MCP servers. Add markdown skills
to extend its instructions without changing the runtime.

## Requirements

- Python 3.11 or newer
- A model endpoint (for example Ollama locally, or a hosted OpenAI-compatible
  API)
- Optional: one or more stdio MCP servers for browser, desktop, game, or other
  tools

## Install and run

```sh
python -m pip install -e .
anyagent "Open my browser and search for today's weather"
```

By default, configuration is read from `~/.config/anyagent/config.json` (on
Windows, the same path under the user's home directory). Set
`AI_AGENT_CONFIG` or pass `--config` to select another file.

Example configuration for Ollama:

```json
{
  "provider": "openai-compatible",
  "base_url": "http://localhost:11434/v1",
  "model": "qwen2.5",
  "api_key_env": "",
  "require_approval": true,
  "max_tool_rounds": 8,
  "skills_dir": "~/.config/anyagent/skills",
  "mcp_servers": []
}
```

For a hosted API, use its OpenAI-compatible base URL, set the model name, and
put the name of the API-key environment variable in `api_key_env`. The key
itself stays in the environment and is never written to the config. For
example, set `OPENAI_API_KEY` and use `"api_key_env": "OPENAI_API_KEY"`.

## Add tools and skills

Configure MCP servers using their stdio command and optional environment:

```json
{
  "name": "browser",
  "command": ["npx", "-y", "your-browser-mcp-server"],
  "env": {}
}
```

Add that object to `mcp_servers`. Tools are exposed to the model as
`browser__tool_name`; each requested tool action requires interactive approval
by default. Use MCP servers that match your operating system and install them
separately. Skills are `.md` files in `skills_dir`; all top-level markdown files
are added to the agent's system instructions.

AnyAgent does not directly control the desktop or games and cannot invoke this
chat session as a remote service. Those capabilities need an MCP connector and
an accessible model API. This keeps integrations replaceable across Windows,
macOS, and Linux. Treat third-party MCP servers and skill files as trusted
software/instructions only after reviewing them.

## Current scope

The MVP supports one request per process, one OpenAI-compatible model endpoint,
local markdown skills, and stdio MCP tools. It does not yet include a graphical
interface, built-in browser automation, multi-provider routing, or persistent
conversation memory.
