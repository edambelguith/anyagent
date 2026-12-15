import json
from pathlib import Path
from typing import Any, Callable

from agent.mcp import MCPTools
from agent.provider import OpenAICompatibleProvider


Approval = Callable[[str, dict[str, Any]], bool]


def load_skills(directory: str) -> str:
    path = Path(directory).expanduser()
    if not path.is_dir():
        return ""
    skill_files = sorted(path.glob("*.md"))
    sections = []
    for skill in skill_files:
        sections.append(f"### {skill.stem}\n{skill.read_text(encoding='utf-8')}")
    if not sections:
        return ""
    return "\n\nAvailable user skills:\n" + "\n\n".join(sections)


class Agent:
    def __init__(
        self,
        config: dict[str, Any],
        tools: MCPTools,
        approval: Approval,
    ) -> None:
        self.config = config
        self.tools = tools
        self.approval = approval
        self.provider = OpenAICompatibleProvider(
            base_url=config["base_url"],
            model=config["model"],
            api_key_env=config.get("api_key_env", ""),
        )
        self.system_prompt = (
            config["system_prompt"] + load_skills(config.get("skills_dir", ""))
        )

    def respond(self, prompt: str) -> str:
        messages: list[dict[str, Any]] = [
            {"role": "system", "content": self.system_prompt},
            {"role": "user", "content": prompt},
        ]
        definitions = self.tools.definitions()
        for _ in range(int(self.config.get("max_tool_rounds", 8))):
            message = self.provider.chat(messages, definitions)
            tool_calls = message.get("tool_calls") or []
            if not tool_calls:
                content = message.get("content")
                return content if isinstance(content, str) else ""
            messages.append(message)
            for tool_call in tool_calls:
                function = tool_call.get("function", {})
                name = function.get("name", "")
                call_id = tool_call.get("id", "")
                try:
                    arguments = json.loads(function.get("arguments") or "{}")
                    if not isinstance(arguments, dict):
                        raise ValueError("tool arguments must be a JSON object")
                    if self.config.get("require_approval", True) and not self.approval(
                        name, arguments
                    ):
                        output = "Action cancelled by the user."
                    else:
                        output = self.tools.call(name, arguments)
                except (json.JSONDecodeError, ValueError) as exc:
                    output = f"Invalid tool arguments: {exc}"
                except Exception as exc:
                    output = f"Tool failed: {exc}"
                messages.append({
                    "role": "tool", "tool_call_id": call_id, "content": output,
                })
        return "I reached the tool-call limit. Please narrow the request and try again."
