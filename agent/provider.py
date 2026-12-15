import json
import os
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen


class ModelError(RuntimeError):
    """Raised when a configured model cannot produce a response."""


class OpenAICompatibleProvider:
    """Connect to OpenAI-compatible APIs, including Ollama's /v1 endpoint."""

    def __init__(
        self,
        base_url: str,
        model: str,
        api_key_env: str = "",
        timeout: int = 120,
    ) -> None:
        self.endpoint = base_url.rstrip("/") + "/chat/completions"
        self.model = model
        self.api_key_env = api_key_env
        self.timeout = timeout

    def chat(
        self, messages: list[dict[str, Any]], tools: list[dict[str, Any]]
    ) -> dict[str, Any]:
        payload: dict[str, Any] = {"model": self.model, "messages": messages}
        if tools:
            payload["tools"] = tools
            payload["tool_choice"] = "auto"
        headers = {"Content-Type": "application/json"}
        api_key = os.environ.get(self.api_key_env) if self.api_key_env else None
        if self.api_key_env and not api_key:
            raise ModelError(
                f"API key environment variable '{self.api_key_env}' is not set."
            )
        if api_key:
            headers["Authorization"] = f"Bearer {api_key}"
        request = Request(
            self.endpoint,
            data=json.dumps(payload).encode(),
            headers=headers,
            method="POST",
        )
        try:
            with urlopen(request, timeout=self.timeout) as response:
                body = json.loads(response.read())
        except HTTPError as exc:
            detail = exc.read().decode(errors="replace")
            raise ModelError(f"Model API returned HTTP {exc.code}: {detail}") from exc
        except (URLError, TimeoutError, json.JSONDecodeError) as exc:
            raise ModelError(f"Could not get a response from the model: {exc}") from exc
        except OSError as exc:
            raise ModelError(f"Could not connect to the model: {exc}") from exc
        try:
            return body["choices"][0]["message"]
        except (KeyError, IndexError, TypeError) as exc:
            raise ModelError("The model API returned an unexpected response.") from exc
