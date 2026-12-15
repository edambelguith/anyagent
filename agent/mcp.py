import json
import os
import re
import subprocess
import threading
from dataclasses import dataclass, field
from typing import Any


class MCPError(RuntimeError):
    """Raised for MCP server startup or protocol errors."""


@dataclass
class MCPConnection:
    name: str
    process: subprocess.Popen[str]
    request_id: int = 0
    lock: threading.Lock = field(default_factory=threading.Lock)

    def request(self, method: str, params: dict[str, Any] | None = None) -> Any:
        with self.lock:
            self.request_id += 1
            request_id = self.request_id
            message = {
                "jsonrpc": "2.0",
                "id": request_id,
                "method": method,
                "params": params or {},
            }
            if self.process.stdin is None or self.process.stdout is None:
                raise MCPError(f"MCP server '{self.name}' has no stdio pipes.")
            self.process.stdin.write(json.dumps(message) + "\n")
            self.process.stdin.flush()
            while True:
                line = self.process.stdout.readline()
                if not line:
                    raise MCPError(f"MCP server '{self.name}' exited unexpectedly.")
                try:
                    response = json.loads(line)
                except json.JSONDecodeError:
                    continue
                if response.get("id") != request_id:
                    continue
                if "error" in response:
                    raise MCPError(
                        f"MCP server '{self.name}': {response['error']}"
                    )
                return response.get("result")

    def notify(self, method: str) -> None:
        if self.process.stdin is None:
            return
        self.process.stdin.write(json.dumps({
            "jsonrpc": "2.0", "method": method, "params": {},
        }) + "\n")
        self.process.stdin.flush()

    def close(self) -> None:
        if self.process.stdin is not None:
            self.process.stdin.close()
        if self.process.poll() is None:
            try:
                self.process.wait(timeout=1)
            except subprocess.TimeoutExpired:
                self.process.terminate()
                try:
                    self.process.wait(timeout=3)
                except subprocess.TimeoutExpired:
                    self.process.kill()
                    self.process.wait()
        if self.process.stdout is not None:
            self.process.stdout.close()


class MCPTools:
    """Start configured stdio MCP servers and expose their tools to the model."""

    def __init__(self, server_configs: list[dict[str, Any]]) -> None:
        self.connections: dict[str, MCPConnection] = {}
        self.tools: dict[str, tuple[MCPConnection, str]] = {}
        self.tool_specs: dict[str, dict[str, Any]] = {}
        try:
            for config in server_configs:
                self._connect(config)
        except Exception:
            self.close()
            raise

    def _connect(self, config: dict[str, Any]) -> None:
        name = config.get("name")
        command = config.get("command")
        if not isinstance(name, str) or not re.fullmatch(r"[A-Za-z0-9_-]+", name):
            raise MCPError("Each MCP server needs a simple name (letters, digits, _ or -).")
        if name in self.connections:
            raise MCPError(f"Duplicate MCP server name: {name}")
        if not isinstance(command, list) or not command or not all(
            isinstance(part, str) for part in command
        ):
            raise MCPError(f"MCP server '{name}' needs a command array.")
        env = dict(os.environ)
        env.update(config.get("env", {}))
        process = subprocess.Popen(
            command, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
            stderr=None, text=True, bufsize=1, env=env,
        )
        connection = MCPConnection(name=name, process=process)
        self.connections[name] = connection
        connection.request("initialize", {
            "protocolVersion": "2024-11-05",
            "capabilities": {},
            "clientInfo": {"name": "anyagent", "version": "0.1.0"},
        })
        connection.notify("notifications/initialized")
        result = connection.request("tools/list")
        for tool in (result or {}).get("tools", []):
            original_name = tool.get("name")
            if not isinstance(original_name, str):
                continue
            safe_name = re.sub(r"[^A-Za-z0-9_-]", "_", original_name)
            exposed_name = f"{name}__{safe_name}"
            if len(exposed_name) > 64:
                raise MCPError(f"MCP tool name is too long: {exposed_name}")
            if exposed_name in self.tools:
                raise MCPError(f"Duplicate MCP tool name: {exposed_name}")
            self.tools[exposed_name] = (connection, original_name)
            self.tool_specs[exposed_name] = tool

    def definitions(self) -> list[dict[str, Any]]:
        definitions = []
        for exposed_name, (connection, _) in self.tools.items():
            tool = self.tool_specs[exposed_name]
            definitions.append({
                "type": "function",
                "function": {
                    "name": exposed_name,
                    "description": (
                        f"[{connection.name}] {tool.get('description', '')}"
                    )[:1024],
                    "parameters": tool.get(
                        "inputSchema", {"type": "object", "properties": {}}
                    ),
                },
            })
        return definitions

    def call(self, exposed_name: str, arguments: dict[str, Any]) -> str:
        if exposed_name not in self.tools:
            raise MCPError(f"Unknown tool: {exposed_name}")
        connection, original_name = self.tools[exposed_name]
        result = connection.request("tools/call", {
            "name": original_name,
            "arguments": arguments,
        })
        content = result.get("content", []) if isinstance(result, dict) else []
        text = "\n".join(
            item.get("text", "") for item in content if item.get("type") == "text"
        )
        if result.get("isError"):
            return f"Tool reported an error: {text}"
        return text or json.dumps(result, ensure_ascii=False)

    def close(self) -> None:
        for connection in self.connections.values():
            connection.close()
