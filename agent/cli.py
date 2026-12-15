import argparse
import json
import sys
from pathlib import Path
from typing import Any

from agent.config import config_path, load_config
from agent.core import Agent
from agent.mcp import MCPTools


def confirm(name: str, arguments: dict[str, Any]) -> bool:
    print(f"\nRequested action: {name}")
    print(json.dumps(arguments, indent=2, ensure_ascii=False))
    while True:
        answer = input("Allow this action? [y/N] ").strip().lower()
        if answer in {"y", "yes"}:
            return True
        if answer in {"", "n", "no"}:
            return False
        print("Please answer y or n.")


def main() -> None:
    parser = argparse.ArgumentParser(
        prog="anyagent",
        description="A cross-platform AI agent powered by APIs, local models, and MCP.",
    )
    parser.add_argument("prompt", nargs="?", help="Request to send to the agent")
    parser.add_argument("--config", help="Path to a JSON configuration file")
    args = parser.parse_args()
    try:
        config = load_config(
            Path(args.config).expanduser() if args.config else config_path()
        )
        if args.prompt:
            prompt = args.prompt
        else:
            prompt = input("You: ").strip()
            if not prompt:
                return
        tools = MCPTools(config["mcp_servers"])
        try:
            response = Agent(config, tools, confirm).respond(prompt)
            print(f"\nAgent: {response}")
        finally:
            tools.close()
    except (OSError, ValueError, RuntimeError) as exc:
        print(f"anyagent: {exc}", file=sys.stderr)
        raise SystemExit(1) from exc


if __name__ == "__main__":
    main()
