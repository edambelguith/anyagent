import json
import sys
import unittest
from unittest.mock import patch

from agent.core import Agent, load_skills
from agent.mcp import MCPTools
from agent.provider import OpenAICompatibleProvider


class FakeTools:
    def __init__(self):
        self.calls = []

    def definitions(self):
        return [{
            "type": "function",
            "function": {
                "name": "browser__visit",
                "description": "Open a page",
                "parameters": {"type": "object", "properties": {}},
            },
        }]

    def call(self, name, arguments):
        self.calls.append((name, arguments))
        return "Page opened"


class CoreTests(unittest.TestCase):
    def test_skills_are_loaded_in_name_order(self):
        from pathlib import Path
        from tempfile import TemporaryDirectory

        with TemporaryDirectory() as directory:
            Path(directory, "z.md").write_text("last", encoding="utf-8")
            Path(directory, "a.md").write_text("first", encoding="utf-8")
            result = load_skills(directory)
        self.assertLess(result.index("### a"), result.index("### z"))

    def test_agent_requests_approval_before_calling_tool(self):
        tools = FakeTools()
        approvals = []
        agent = Agent(
            {
                "base_url": "http://localhost:1234/v1",
                "model": "test",
                "api_key_env": "",
                "system_prompt": "test",
                "skills_dir": "",
                "require_approval": True,
                "max_tool_rounds": 2,
            },
            tools,
            lambda name, arguments: approvals.append((name, arguments)) or True,
        )
        messages = [
            {
                "role": "assistant",
                "tool_calls": [{
                    "id": "call-1",
                    "function": {
                        "name": "browser__visit",
                        "arguments": '{"url":"https://example.com"}',
                    },
                }],
            },
            {"role": "assistant", "content": "Done"},
        ]
        with patch.object(agent.provider, "chat", side_effect=messages):
            answer = agent.respond("Open the site")
        self.assertEqual(answer, "Done")
        self.assertEqual(len(approvals), 1)
        self.assertEqual(len(tools.calls), 1)

    def test_provider_sends_tool_schemas_and_reads_answer(self):
        provider = OpenAICompatibleProvider("http://localhost/v1", "test")
        response_data = {"choices": [{"message": {"role": "assistant", "content": "hi"}}]}

        class Response:
            def __enter__(self):
                return self

            def __exit__(self, *_):
                return False

            def read(self):
                return json.dumps(response_data).encode()

        with patch("agent.provider.urlopen", return_value=Response()) as urlopen:
            answer = provider.chat([{"role": "user", "content": "hello"}], [])
        self.assertEqual(answer["content"], "hi")
        self.assertEqual(urlopen.call_args.args[0].full_url, "http://localhost/v1/chat/completions")

    def test_mcp_server_discovers_and_calls_tools(self):
        from pathlib import Path
        from tempfile import TemporaryDirectory

        with TemporaryDirectory() as directory:
            script = Path(directory, "server.py")
            script.write_text(
                "import json, sys\n"
                "for line in sys.stdin:\n"
                " m=json.loads(line)\n"
                " if 'id' not in m: continue\n"
                " method=m['method']\n"
                " if method == 'initialize': result={'protocolVersion':'2024-11-05','capabilities':{},'serverInfo':{'name':'fake','version':'1'}}\n"
                " elif method == 'tools/list': result={'tools':[{'name':'hello.world','description':'hello','inputSchema':{'type':'object','properties':{}}}]}\n"
                " elif method == 'tools/call': result={'content':[{'type':'text','text':'called'}]}\n"
                " else: result={}\n"
                " print(json.dumps({'jsonrpc':'2.0','id':m['id'],'result':result}), flush=True)\n",
                encoding="utf-8",
            )
            tools = MCPTools([{
                "name": "sample",
                "command": [sys.executable, str(script)],
            }])
            try:
                definition = tools.definitions()[0]
                self.assertEqual(definition["function"]["name"], "sample__hello_world")
                self.assertEqual(tools.call("sample__hello_world", {}), "called")
            finally:
                tools.close()


if __name__ == "__main__":
    unittest.main()
