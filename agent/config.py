import json
import os
from pathlib import Path
from typing import Any


DEFAULT_CONFIG = {
    "provider": "openai-compatible",
    "base_url": "http://localhost:11434/v1",
    "model": "qwen2.5",
    "api_key_env": "",
    "system_prompt": (
        "You are AnyAgent, a helpful assistant. Use connected tools when useful. "
        "Ask for clarification when a request is ambiguous."
    ),
    "require_approval": True,
    "max_tool_rounds": 8,
    "skills_dir": "~/.config/anyagent/skills",
    "mcp_servers": [],
}


def config_path() -> Path:
    return Path(os.environ.get(
        "AI_AGENT_CONFIG", "~/.config/anyagent/config.json"
    )).expanduser()


def load_config(path: Path | None = None) -> dict[str, Any]:
    path = path or config_path()
    if not path.exists():
        return DEFAULT_CONFIG.copy()
    with path.open(encoding="utf-8") as file:
        config = json.load(file)
    if not isinstance(config, dict):
        raise ValueError(f"Configuration must be a JSON object: {path}")
    result = DEFAULT_CONFIG.copy()
    result.update(config)
    if result["provider"] != "openai-compatible":
        raise ValueError("provider must be 'openai-compatible'")
    if not isinstance(result["mcp_servers"], list):
        raise ValueError("mcp_servers must be a list")
    return result
