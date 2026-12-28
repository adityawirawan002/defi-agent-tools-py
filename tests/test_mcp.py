"""Unit and real subprocess stdio tests for the built-in 15-tool MCP server."""

from __future__ import annotations

import io
import json
import os
import subprocess
import sys
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from typing import Any

import defi_agent_tools as dat
from defi_agent_tools import (
    MCP_PROTOCOL_VERSION,
    SUPPORTED_MCP_PROTOCOL_VERSIONS,
    TOOL_SPECS,
    DeFiToolError,
    handle_mcp_request,
    run_stdio_mcp_server,
)
from defi_agent_tools.mcp import main as mcp_main

REPO_ROOT = Path(__file__).resolve().parent.parent


class McpRequestHandlerTests(unittest.TestCase):
    def test_initialize_protocol_negotiation_and_notifications(self) -> None:
        init_latest = handle_mcp_request(
            {
                "jsonrpc": "2.0",
                "id": 1,
                "method": "initialize",
                "params": {"protocolVersion": "2025-03-26"},
            }
        )
        assert isinstance(init_latest, dict)
        self.assertEqual(init_latest["jsonrpc"], "2.0")
        self.assertEqual(init_latest["id"], 1)
        self.assertEqual(init_latest["result"]["protocolVersion"], "2025-03-26")
        self.assertEqual(init_latest["result"]["serverInfo"]["version"], dat.__version__)
        self.assertEqual(init_latest["result"]["serverInfo"]["name"], "defi-agent-tools-py")
        self.assertIn("tools", init_latest["result"]["capabilities"])

        init_legacy = handle_mcp_request(
            {
                "jsonrpc": "2.0",
                "id": "init-legacy",
                "method": "initialize",
                "params": {"protocolVersion": "2024-11-05"},
            }
        )
        assert isinstance(init_legacy, dict)
        self.assertEqual(init_legacy["result"]["protocolVersion"], "2024-11-05")

        init_fallback = handle_mcp_request(
            {
                "jsonrpc": "2.0",
                "id": 2,
                "method": "initialize",
                "params": {"protocolVersion": "1999-01-01"},
            }
        )
        assert isinstance(init_fallback, dict)
        self.assertEqual(init_fallback["result"]["protocolVersion"], MCP_PROTOCOL_VERSION)
        self.assertEqual(SUPPORTED_MCP_PROTOCOL_VERSIONS, ("2025-03-26", "2024-11-05"))

        notif = handle_mcp_request(
            {"jsonrpc": "2.0", "method": "notifications/initialized"}
        )
        self.assertIsNone(notif)

        ping = handle_mcp_request({"jsonrpc": "2.0", "id": 3, "method": "ping"})
        self.assertEqual(ping, {"jsonrpc": "2.0", "id": 3, "result": {}})

    def test_tools_list_exposes_all_fifteen_tools_with_exact_schemas(self) -> None:
        resp = handle_mcp_request({"jsonrpc": "2.0", "id": 10, "method": "tools/list"})
        assert isinstance(resp, dict)
        tools = resp["result"]["tools"]
        self.assertEqual(len(tools), 15)

        by_name = {t["name"]: t for t in tools}
        for spec in TOOL_SPECS:
            self.assertIn(spec["name"], by_name)
            entry = by_name[spec["name"]]
            self.assertEqual(entry["description"], spec["description"])
            self.assertEqual(entry["inputSchema"], spec["parameters"])
            self.assertEqual(entry["annotations"]["readOnlyHint"], True)
            self.assertEqual(entry["annotations"]["destructiveHint"], False)

        # Mutating returned inputSchema must not mutate TOOL_SPECS
        tools[0]["inputSchema"]["properties"]["__mutated"] = {"type": "string"}
        self.assertNotIn("__mutated", TOOL_SPECS[0]["parameters"]["properties"])

    def test_tools_call_with_mock_client_callable_and_dict_and_error_handling(self) -> None:
        seen: list[tuple[str, dict[str, Any]]] = []

        def fake_client(name: str, args: dict[str, Any]) -> dict[str, Any]:
            seen.append((name, args))
            return {
                "ok": True,
                "tool": name,
                "mint": args.get("mint", "USDC"),
                "verdict": "SAFE",
                "score": 95,
            }

        resp = handle_mcp_request(
            {
                "jsonrpc": "2.0",
                "id": 21,
                "method": "tools/call",
                "params": {
                    "name": "solana_rug_check",
                    "arguments": {"mint": "USDC"},
                },
            },
            client=fake_client,
        )
        assert isinstance(resp, dict)
        self.assertEqual(seen, [("solana_rug_check", {"mint": "USDC"})])
        result = resp["result"]
        self.assertIs(result["isError"], False)
        self.assertEqual(result["structuredContent"]["verdict"], "SAFE")
        self.assertEqual(result["content"][0]["type"], "text")
        self.assertEqual(
            json.loads(result["content"][0]["text"]),
            result["structuredContent"],
        )

        # CamelCase tool alias + dict client with camelCase arg normalization
        def fake_perps(symbol: str | None = None, limit: int = 10) -> dict[str, Any]:
            return {"ok": True, "symbol": symbol, "limit": limit}

        alias_resp = handle_mcp_request(
            {
                "jsonrpc": "2.0",
                "id": 22,
                "method": "tools/call",
                "params": {
                    "name": "polymarketPerpsFunding",
                    "arguments": {"symbol": "OPENAI-USD", "limit": 3},
                },
            },
            client={"polymarket_perps_funding": fake_perps},
        )
        assert isinstance(alias_resp, dict)
        self.assertIs(alias_resp["result"]["isError"], False)
        self.assertEqual(
            alias_resp["result"]["structuredContent"],
            {"ok": True, "symbol": "OPENAI-USD", "limit": 3},
        )

        # Tool runtime error returns MCP isError=True without crashing JSON-RPC
        def failing_client(name: str, args: dict[str, Any]) -> dict[str, Any]:
            raise DeFiToolError("Upstream 503 temporary error", status_code=503)

        err_resp = handle_mcp_request(
            {
                "jsonrpc": "2.0",
                "id": 23,
                "method": "tools/call",
                "params": {"name": "polymarket_whales", "arguments": {"limit": 2}},
            },
            client=failing_client,
        )
        assert isinstance(err_resp, dict)
        self.assertIs(err_resp["result"]["isError"], True)
        self.assertEqual(err_resp["result"]["structuredContent"]["ok"], False)
        self.assertEqual(err_resp["result"]["structuredContent"]["tool"], "polymarket_whales")
        self.assertIn("Upstream 503", err_resp["result"]["structuredContent"]["error"])

    def test_unknown_tool_invalid_params_unknown_method_and_batch(self) -> None:
        unknown_tool = handle_mcp_request(
            {
                "jsonrpc": "2.0",
                "id": 31,
                "method": "tools/call",
                "params": {"name": "nonexistent_tool", "arguments": {}},
            }
        )
        assert isinstance(unknown_tool, dict)
        self.assertEqual(unknown_tool["error"]["code"], -32602)
        self.assertIn("Unknown tool", unknown_tool["error"]["message"])

        bad_args = handle_mcp_request(
            {
                "jsonrpc": "2.0",
                "id": 32,
                "method": "tools/call",
                "params": {"name": "solana_rug_check", "arguments": ["not-an-object"]},
            }
        )
        assert isinstance(bad_args, dict)
        self.assertEqual(bad_args["error"]["code"], -32602)

        unknown_method = handle_mcp_request(
            {"jsonrpc": "2.0", "id": 33, "method": "resources/list"}
        )
        assert isinstance(unknown_method, dict)
        self.assertEqual(unknown_method["error"]["code"], -32601)

        batch = handle_mcp_request(
            [
                {"jsonrpc": "2.0", "method": "notifications/initialized"},
                {"jsonrpc": "2.0", "id": 40, "method": "ping"},
            ]
        )
        self.assertEqual(batch, [{"jsonrpc": "2.0", "id": 40, "result": {}}])

        empty_batch = handle_mcp_request([])
        assert isinstance(empty_batch, dict)
        self.assertEqual(empty_batch["error"]["code"], -32600)

    def test_run_stdio_mcp_server_in_memory_ndjson_and_content_length(self) -> None:
        def mock_client(name: str, args: dict[str, Any]) -> dict[str, Any]:
            return {"ok": True, "called": name, "args": args}

        stdin_buf = io.StringIO(
            "\n".join(
                [
                    json.dumps({"jsonrpc": "2.0", "id": 1, "method": "initialize"}),
                    json.dumps({"jsonrpc": "2.0", "method": "notifications/initialized"}),
                    "{not valid json",
                    json.dumps(
                        {
                            "jsonrpc": "2.0",
                            "id": 2,
                            "method": "tools/call",
                            "params": {
                                "name": "get_solana_verified_tokens",
                                "arguments": {"symbol": "JUP"},
                            },
                        }
                    ),
                ]
            )
            + "\n"
        )
        stdout_buf = io.StringIO()
        stderr_buf = io.StringIO()

        run_stdio_mcp_server(
            stdin=stdin_buf,
            stdout=stdout_buf,
            stderr=stderr_buf,
            client=mock_client,
        )

        lines = [ln for ln in stdout_buf.getvalue().splitlines() if ln.strip()]
        self.assertEqual(len(lines), 3)
        r1, r_err, r2 = [json.loads(ln) for ln in lines]
        self.assertEqual(r1["id"], 1)
        self.assertEqual(r1["result"]["protocolVersion"], "2025-03-26")
        self.assertEqual(r_err["error"]["code"], -32700)
        self.assertEqual(r2["id"], 2)
        self.assertIs(r2["result"]["isError"], False)
        self.assertEqual(
            r2["result"]["structuredContent"],
            {"ok": True, "called": "get_solana_verified_tokens", "args": {"symbol": "JUP"}},
        )
        self.assertEqual(stderr_buf.getvalue(), "")

        # Legacy Content-Length framing
        cl_body = json.dumps({"jsonrpc": "2.0", "id": 9, "method": "ping"})
        cl_in = io.StringIO(f"Content-Length: {len(cl_body.encode('utf-8'))}\r\n\r\n{cl_body}")
        cl_out = io.StringIO()
        run_stdio_mcp_server(stdin=cl_in, stdout=cl_out, stderr=io.StringIO())
        raw_cl_out = cl_out.getvalue()
        self.assertTrue(raw_cl_out.startswith("Content-Length: "))
        header, body = raw_cl_out.split("\r\n\r\n", 1)
        self.assertEqual(json.loads(body), {"jsonrpc": "2.0", "id": 9, "result": {}})
        self.assertEqual(int(header.split(":", 1)[1].strip()), len(body.encode("utf-8")))


class McpSubprocessStdioTests(unittest.TestCase):
    def _subprocess_env(self) -> dict[str, str]:
        env = dict(os.environ)
        existing = env.get("PYTHONPATH", "")
        env["PYTHONPATH"] = (
            f"{REPO_ROOT}{os.pathsep}{existing}" if existing else str(REPO_ROOT)
        )
        return env

    def test_cli_version_help_and_unknown_flag(self) -> None:
        ver = subprocess.run(
            [sys.executable, "-m", "defi_agent_tools.mcp", "--version"],
            capture_output=True,
            text=True,
            cwd=str(REPO_ROOT),
            env=self._subprocess_env(),
            timeout=15,
            check=False,
        )
        self.assertEqual(ver.returncode, 0)
        self.assertIn(dat.__version__, ver.stdout)
        self.assertEqual(ver.stderr, "")

        hlp = subprocess.run(
            [sys.executable, "-m", "defi_agent_tools.mcp", "--help"],
            capture_output=True,
            text=True,
            cwd=str(REPO_ROOT),
            env=self._subprocess_env(),
            timeout=15,
            check=False,
        )
        self.assertEqual(hlp.returncode, 0)
        self.assertIn("python3 -m defi_agent_tools.mcp", hlp.stdout)
        for spec in TOOL_SPECS:
            self.assertIn(spec["name"], hlp.stdout)

        bad = subprocess.run(
            [sys.executable, "-m", "defi_agent_tools.mcp", "--unknown-flag"],
            capture_output=True,
            text=True,
            cwd=str(REPO_ROOT),
            env=self._subprocess_env(),
            timeout=15,
            check=False,
        )
        self.assertEqual(bad.returncode, 1)
        self.assertEqual(bad.stdout, "")
        self.assertIn("Unknown argument", bad.stderr)

    def test_real_subprocess_stdio_jsonrpc_session(self) -> None:
        requests = [
            {
                "jsonrpc": "2.0",
                "id": 1,
                "method": "initialize",
                "params": {"protocolVersion": "2025-03-26"},
            },
            {"jsonrpc": "2.0", "method": "notifications/initialized"},
            {"jsonrpc": "2.0", "id": 2, "method": "ping"},
            {"jsonrpc": "2.0", "id": 3, "method": "tools/list"},
            {
                "jsonrpc": "2.0",
                "id": 4,
                "method": "tools/call",
                "params": {"name": "does_not_exist", "arguments": {}},
            },
        ]
        stdin_payload = "\n".join(json.dumps(r) for r in requests) + "\n"

        proc = subprocess.run(
            [sys.executable, "-m", "defi_agent_tools.mcp"],
            input=stdin_payload,
            capture_output=True,
            text=True,
            cwd=str(REPO_ROOT),
            env=self._subprocess_env(),
            timeout=20,
            check=False,
        )
        self.assertEqual(proc.returncode, 0, msg=f"stderr={proc.stderr}")
        self.assertEqual(proc.stderr, "")

        lines = [ln for ln in proc.stdout.splitlines() if ln.strip()]
        self.assertEqual(len(lines), 4)
        responses = [json.loads(ln) for ln in lines]

        self.assertEqual(responses[0]["id"], 1)
        self.assertEqual(responses[0]["result"]["protocolVersion"], "2025-03-26")
        self.assertEqual(responses[0]["result"]["serverInfo"]["version"], dat.__version__)

        self.assertEqual(responses[1], {"jsonrpc": "2.0", "id": 2, "result": {}})

        self.assertEqual(responses[2]["id"], 3)
        listed_tools = responses[2]["result"]["tools"]
        self.assertEqual(len(listed_tools), 15)
        self.assertEqual(
            [t["name"] for t in listed_tools],
            [s["name"] for s in TOOL_SPECS],
        )

        self.assertEqual(responses[3]["id"], 4)
        self.assertEqual(responses[3]["error"]["code"], -32602)
        self.assertIn("Unknown tool: does_not_exist", responses[3]["error"]["message"])

    def test_real_subprocess_stdio_mock_tools_call(self) -> None:
        runner_code = (
            "from defi_agent_tools.mcp import run_stdio_mcp_server\n"
            "def fake_client(name, args):\n"
            "    return {'ok': True, 'tool': name, 'symbol': args.get('symbol'), 'verdict': 'SAFE'}\n"
            "run_stdio_mcp_server(client=fake_client)\n"
        )
        stdin_payload = (
            json.dumps(
                {
                    "jsonrpc": "2.0",
                    "id": 101,
                    "method": "tools/call",
                    "params": {
                        "name": "polymarket_perps_funding",
                        "arguments": {"symbol": "OPENAI-USD"},
                    },
                }
            )
            + "\n"
        )
        proc = subprocess.run(
            [sys.executable, "-c", runner_code],
            input=stdin_payload,
            capture_output=True,
            text=True,
            cwd=str(REPO_ROOT),
            env=self._subprocess_env(),
            timeout=15,
            check=False,
        )
        self.assertEqual(proc.returncode, 0, msg=f"stderr={proc.stderr}")
        self.assertEqual(proc.stderr, "")
        resp = json.loads(proc.stdout.strip())
        self.assertEqual(resp["id"], 101)
        self.assertIs(resp["result"]["isError"], False)
        self.assertEqual(
            resp["result"]["structuredContent"],
            {
                "ok": True,
                "tool": "polymarket_perps_funding",
                "symbol": "OPENAI-USD",
                "verdict": "SAFE",
            },
        )
        self.assertEqual(
            json.loads(resp["result"]["content"][0]["text"]),
            resp["result"]["structuredContent"],
        )

    def test_main_entrypoint_direct_exit_code(self) -> None:
        buf = io.StringIO()
        with redirect_stdout(buf):
            rc = mcp_main(["--version"])
        self.assertEqual(rc, 0)
        self.assertIn(dat.__version__, buf.getvalue())


if __name__ == "__main__":
    unittest.main()
