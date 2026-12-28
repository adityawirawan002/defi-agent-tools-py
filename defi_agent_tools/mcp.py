"""Zero-dependency MCP 2025-03-26 / 2024-11-05 Stdio Server & JSON-RPC 2.0 Handler.

Exposes all 15 keyless, non-custodial DeFi & prediction market tools from
`defi-agent-tools-py` over newline-delimited JSON-RPC 2.0 stdio (with automatic
fallback support for legacy `Content-Length:` framed JSON-RPC messages).

Run directly:
    python3 -m defi_agent_tools.mcp
    defi-agent-tools-mcp
"""

from __future__ import annotations

import copy
import json
import os
import socket
import sys
from typing import Any, Iterable, TextIO

from .adapters import _select_specs
from .tools import (
    _CAMEL_TO_SNAKE_ALIASES,
    _TOOL_NAME_ALIASES,
    TOOL_SPECS,
    dispatch_tool,
)

MCP_PROTOCOL_VERSION = "2025-03-26"
SUPPORTED_MCP_PROTOCOL_VERSIONS: tuple[str, ...] = (
    "2025-03-26",
    "2024-11-05",
)
DEFAULT_SERVER_NAME = "defi-agent-tools-py"
DEFAULT_TOOL_ANNOTATIONS: dict[str, bool] = {
    "readOnlyHint": True,
    "destructiveHint": False,
    "idempotentHint": True,
    "openWorldHint": True,
}

_EXTRA_TOOL_ALIASES: dict[str, str] = {
    "polymarketWhales": "polymarket_whales",
    "polymarketTopWhales": "polymarket_top_whales",
    "polymarketMirrorWallet": "polymarket_mirror_wallet",
    "polymarketUmaDisputes": "polymarket_uma_disputes",
    "polymarketBuildClobV2Order": "polymarket_build_clob_v2_order",
    "solanaRugCheck": "solana_rug_check",
    "solanaSwapQuote": "solana_swap_quote",
    "solanaSafeSwapPlan": "solana_safe_swap_plan",
    "agentRouteQuote": "agentroute_quote",
    "agentRouteBridgeQuote": "agentroute_bridge_quote",
}

_IPV4_PATCHED = False
_ORIG_GETADDRINFO = socket.getaddrinfo


def _get_package_version() -> str:
    from . import __version__

    return __version__


def _install_ipv4_preference() -> None:
    """Prefer IPv4 (`socket.AF_INET`) resolution for outbound HTTP calls.

    Avoids IPv6 connect stalls on hosts with broken IPv6 routes while still
    falling back cleanly to the original resolver if an IPv4 record is absent.
    Set `DEFI_TOOLS_FORCE_IPV4=0` to disable.
    """
    global _IPV4_PATCHED
    if _IPV4_PATCHED or os.environ.get("DEFI_TOOLS_FORCE_IPV4") == "0":
        return

    def _ipv4_first_getaddrinfo(
        host: Any,
        port: Any,
        family: int = 0,
        type: int = 0,
        proto: int = 0,
        flags: int = 0,
    ) -> list[Any]:
        if family in (0, socket.AF_UNSPEC):
            try:
                res = _ORIG_GETADDRINFO(host, port, socket.AF_INET, type, proto, flags)
                if res:
                    return res
            except socket.gaierror:
                pass
        return _ORIG_GETADDRINFO(host, port, family, type, proto, flags)

    socket.getaddrinfo = _ipv4_first_getaddrinfo  # type: ignore[assignment]
    _IPV4_PATCHED = True


def _rpc_ok(req_id: Any, result: dict[str, Any]) -> dict[str, Any]:
    return {
        "jsonrpc": "2.0",
        "id": req_id,
        "result": result,
    }


def _rpc_err(
    req_id: Any,
    code: int,
    message: str,
    data: Any = None,
) -> dict[str, Any]:
    err: dict[str, Any] = {"code": code, "message": message}
    if data is not None:
        err["data"] = data
    return {
        "jsonrpc": "2.0",
        "id": req_id,
        "error": err,
    }


def _resolve_canonical_tool_name(raw_name: str, allowed_names: set[str]) -> str | None:
    if raw_name in allowed_names:
        return raw_name
    alias = _TOOL_NAME_ALIASES.get(raw_name) or _EXTRA_TOOL_ALIASES.get(raw_name)
    if alias and alias in allowed_names:
        return alias
    return None


def _normalize_tool_args(arguments: dict[str, Any]) -> dict[str, Any]:
    normalized: dict[str, Any] = {}
    for key, value in arguments.items():
        normalized[_CAMEL_TO_SNAKE_ALIASES.get(key, key)] = value
    return normalized


def _invoke_tool(
    canonical_name: str,
    arguments: dict[str, Any],
    client: Any = None,
) -> Any:
    """Invoke a tool via an injected `client` or the default `dispatch_tool`."""
    if client is None:
        return dispatch_tool(canonical_name, arguments)

    if callable(client):
        return client(canonical_name, arguments)

    if isinstance(client, dict):
        fn = client.get(canonical_name)
        if fn is None:
            return dispatch_tool(canonical_name, arguments)
        return fn(**_normalize_tool_args(arguments))

    dispatch_fn = getattr(client, "dispatch_tool", None)
    if callable(dispatch_fn):
        return dispatch_fn(canonical_name, arguments)

    call_tool_fn = getattr(client, "call_tool", None)
    if callable(call_tool_fn):
        return call_tool_fn(canonical_name, arguments)

    method = getattr(client, canonical_name, None)
    if callable(method):
        return method(**_normalize_tool_args(arguments))

    raise TypeError(
        "Unsupported MCP client object: expected None, callable(name, args), "
        "dict[str, Callable], or object exposing dispatch_tool/call_tool/<tool_name>."
    )


def _build_mcp_tool_list(specs: list[dict[str, Any]]) -> list[dict[str, Any]]:
    tools: list[dict[str, Any]] = []
    for spec in specs:
        tools.append(
            {
                "name": spec["name"],
                "description": spec["description"],
                "inputSchema": copy.deepcopy(spec["parameters"]),
                "annotations": dict(DEFAULT_TOOL_ANNOTATIONS),
            }
        )
    return tools


def _handle_single_request(
    req_obj: Any,
    *,
    client: Any,
    specs: list[dict[str, Any]],
    allowed_names: set[str],
    server_name: str,
    server_version: str,
) -> dict[str, Any] | None:
    if not isinstance(req_obj, dict):
        return _rpc_err(None, -32600, "Invalid Request")

    has_id = "id" in req_obj
    req_id = req_obj.get("id")
    method = req_obj.get("method")
    params = req_obj.get("params")

    if not isinstance(method, str) or not method.strip():
        return _rpc_err(req_id, -32600, "Invalid Request: method must be a non-empty string.")

    if (
        method == "notifications/initialized"
        or method == "notifications/cancelled"
        or (method.startswith("notifications/") and not has_id)
    ):
        return None

    if method == "initialize":
        requested_version = (
            params.get("protocolVersion") if isinstance(params, dict) else None
        )
        protocol_version = (
            requested_version
            if isinstance(requested_version, str)
            and requested_version in SUPPORTED_MCP_PROTOCOL_VERSIONS
            else MCP_PROTOCOL_VERSION
        )
        return _rpc_ok(
            req_id,
            {
                "protocolVersion": protocol_version,
                "capabilities": {
                    "tools": {},
                },
                "serverInfo": {
                    "name": server_name,
                    "version": server_version,
                },
            },
        )

    if method == "ping":
        return _rpc_ok(req_id, {})

    if method == "tools/list":
        return _rpc_ok(
            req_id,
            {
                "tools": _build_mcp_tool_list(specs),
            },
        )

    if method == "tools/call":
        if not isinstance(params, dict):
            return _rpc_err(
                req_id,
                -32602,
                "Invalid params: expected an object with tool name.",
            )

        raw_name = params.get("name")
        if not isinstance(raw_name, str) or not raw_name.strip():
            return _rpc_err(
                req_id,
                -32602,
                "Invalid params: tool name must be a non-empty string.",
            )
        raw_name = raw_name.strip()

        canonical_name = _resolve_canonical_tool_name(raw_name, allowed_names)
        if canonical_name is None:
            return _rpc_err(req_id, -32602, f"Unknown tool: {raw_name}")

        raw_args = params.get("arguments")
        if raw_args is None:
            tool_args: dict[str, Any] = {}
        elif isinstance(raw_args, dict):
            tool_args = raw_args
        else:
            return _rpc_err(
                req_id,
                -32602,
                f'Invalid params: arguments for tool "{canonical_name}" must be a JSON object.',
            )

        try:
            res = _invoke_tool(canonical_name, tool_args, client=client)
            safe_res: dict[str, Any] = (
                res if isinstance(res, dict) else {"value": res}
            )
            return _rpc_ok(
                req_id,
                {
                    "content": [
                        {
                            "type": "text",
                            "text": json.dumps(safe_res, indent=2),
                        }
                    ],
                    "structuredContent": safe_res,
                    "isError": False,
                },
            )
        except Exception as exc:  # noqa: BLE001 - isolate tool errors cleanly from JSON-RPC stream
            error_payload = {
                "ok": False,
                "tool": canonical_name,
                "error": str(exc),
            }
            return _rpc_ok(
                req_id,
                {
                    "content": [
                        {
                            "type": "text",
                            "text": json.dumps(error_payload, indent=2),
                        }
                    ],
                    "structuredContent": error_payload,
                    "isError": True,
                },
            )

    if not has_id:
        return None
    return _rpc_err(req_id, -32601, f"Method not found: {method}")


def handle_mcp_request(
    req_obj: Any,
    client: Any = None,
    *,
    tool_names: Iterable[str] | None = None,
    server_name: str = DEFAULT_SERVER_NAME,
    server_version: str | None = None,
) -> dict[str, Any] | list[dict[str, Any]] | None:
    """Handle a single JSON-RPC 2.0 MCP request or batch array.

    Supports MCP `2025-03-26` and `2024-11-05`:
    - `initialize`
    - `notifications/initialized` (returns `None`)
    - `ping`
    - `tools/list` (all 15 DeFi tools with exact `inputSchema` from `TOOL_SPECS`)
    - `tools/call` (returns `content`, `structuredContent`, and `isError`)
    """
    specs = _select_specs(tool_names)
    allowed_names = {spec["name"] for spec in specs}
    resolved_name = (
        server_name.strip()
        if isinstance(server_name, str) and server_name.strip()
        else DEFAULT_SERVER_NAME
    )
    resolved_version = (
        server_version.strip()
        if isinstance(server_version, str) and server_version.strip()
        else _get_package_version()
    )

    if isinstance(req_obj, list):
        if not req_obj:
            return _rpc_err(None, -32600, "Invalid Request: empty batch.")
        responses: list[dict[str, Any]] = []
        for item in req_obj:
            resp = _handle_single_request(
                item,
                client=client,
                specs=specs,
                allowed_names=allowed_names,
                server_name=resolved_name,
                server_version=resolved_version,
            )
            if resp is not None:
                responses.append(resp)
        return responses if responses else None

    return _handle_single_request(
        req_obj,
        client=client,
        specs=specs,
        allowed_names=allowed_names,
        server_name=resolved_name,
        server_version=resolved_version,
    )


def _write_json_response(
    output: TextIO,
    response: dict[str, Any] | list[dict[str, Any]],
    *,
    use_content_length: bool = False,
) -> None:
    payload = json.dumps(response, separators=(",", ":"))
    if use_content_length:
        byte_len = len(payload.encode("utf-8"))
        output.write(f"Content-Length: {byte_len}\r\n\r\n{payload}")
    else:
        output.write(f"{payload}\n")
    output.flush()


def run_stdio_mcp_server(
    stdin: TextIO | None = None,
    stdout: TextIO | None = None,
    stderr: TextIO | None = None,
    *,
    client: Any = None,
    tool_names: Iterable[str] | None = None,
    server_name: str = DEFAULT_SERVER_NAME,
    server_version: str | None = None,
    prefer_ipv4: bool = True,
) -> None:
    """Run the zero-dependency JSON-RPC 2.0 MCP server over stdio streams.

    Supports newline-delimited JSON-RPC 2.0 (MCP stdio standard) as well as
    legacy `Content-Length:` framed JSON-RPC messages. Never writes diagnostic
    output to `stdout`.
    """
    if prefer_ipv4:
        _install_ipv4_preference()

    in_stream = stdin if stdin is not None else sys.stdin
    out_stream = stdout if stdout is not None else sys.stdout
    err_stream = stderr if stderr is not None else sys.stderr

    def _dispatch_raw(raw_payload: str, *, use_content_length: bool) -> None:
        trimmed = raw_payload.strip()
        if not trimmed:
            return
        try:
            parsed = json.loads(trimmed)
        except json.JSONDecodeError:
            _write_json_response(
                out_stream,
                _rpc_err(None, -32700, "Parse error"),
                use_content_length=use_content_length,
            )
            return

        try:
            response = handle_mcp_request(
                parsed,
                client=client,
                tool_names=tool_names,
                server_name=server_name,
                server_version=server_version,
            )
            if response is not None:
                _write_json_response(
                    out_stream,
                    response,
                    use_content_length=use_content_length,
                )
        except Exception as exc:  # noqa: BLE001
            err_stream.write(f"[defi-agent-tools-py] internal MCP error: {exc}\n")
            err_stream.flush()
            fallback_id = parsed.get("id") if isinstance(parsed, dict) else None
            _write_json_response(
                out_stream,
                _rpc_err(fallback_id, -32603, f"Internal error: {exc}"),
                use_content_length=use_content_length,
            )

    try:
        while True:
            line = in_stream.readline()
            if line == "":
                break

            stripped = line.strip()
            if not stripped:
                continue

            if stripped.lower().startswith("content-length:"):
                try:
                    content_length = int(stripped.split(":", 1)[1].strip())
                except ValueError:
                    _write_json_response(
                        out_stream,
                        _rpc_err(None, -32700, "Parse error: invalid Content-Length"),
                        use_content_length=True,
                    )
                    continue

                # Consume remaining headers until blank separator line
                while True:
                    hdr_line = in_stream.readline()
                    if hdr_line == "" or hdr_line in ("\r\n", "\n"):
                        break

                if content_length < 0:
                    _write_json_response(
                        out_stream,
                        _rpc_err(None, -32700, "Parse error: negative Content-Length"),
                        use_content_length=True,
                    )
                    continue

                body = in_stream.read(content_length)
                if not body:
                    break
                _dispatch_raw(body, use_content_length=True)
                continue

            _dispatch_raw(stripped, use_content_length=False)
    except KeyboardInterrupt:
        return


def _format_help() -> str:
    version = _get_package_version()
    tool_names = ", ".join(spec["name"] for spec in TOOL_SPECS)
    return "\n".join(
        [
            f"defi-agent-tools-py v{version} — 15-Tool Non-Custodial DeFi & Prediction Market Stdio MCP Server",
            "",
            "Usage:",
            "  python3 -m defi_agent_tools.mcp            Start stdio MCP server (JSON-RPC 2.0, MCP 2025-03-26 / 2024-11-05)",
            "  defi-agent-tools-mcp                       Start stdio MCP server via installed console script",
            "  python3 -m defi_agent_tools.mcp --version  Print package version",
            "  python3 -m defi_agent_tools.mcp --help     Print this help message",
            "",
            f"Tools ({len(TOOL_SPECS)}):",
            f"  {tool_names}",
            "",
            "Zero external dependencies, zero API keys, zero private keys, 100% non-custodial.",
            "Repository: https://github.com/adityawirawan002/defi-agent-tools-py",
            "",
        ]
    )


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint for `python3 -m defi_agent_tools.mcp` and `defi-agent-tools-mcp`."""
    args = list(sys.argv[1:] if argv is None else argv)
    if "--version" in args or "-v" in args:
        sys.stdout.write(f"defi-agent-tools-py v{_get_package_version()}\n")
        sys.stdout.flush()
        return 0
    if "--help" in args or "-h" in args:
        sys.stdout.write(_format_help())
        sys.stdout.flush()
        return 0
    if not args or (len(args) == 1 and args[0] in ("mcp", "stdio")):
        run_stdio_mcp_server()
        return 0

    sys.stderr.write(
        f"Unknown argument(s): {' '.join(args)}\n"
        "Run 'python3 -m defi_agent_tools.mcp --help' for usage.\n"
    )
    sys.stderr.flush()
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
