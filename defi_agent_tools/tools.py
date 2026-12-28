"""Zero-dependency DeFi tool functions, JSON Schemas, and tool dispatcher.

All calls target live, keyless, zero-KYC, non-custodial Streamable HTTP MCP
endpoints backed by Cloudflare Workers:
- Polymarket CLOB V2 (Sharp): https://sharp.monis.dpdns.org/mcp
- Solana Rug-Shield + Jupiter Ultra V2: https://swap.monis.dpdns.org/mcp
- 59-Chain AgentRoute Swap & Bridge: https://route.monis.dpdns.org/mcp

No private keys are ever accepted, transmitted, or stored by this package.
"""

from __future__ import annotations

import json
import os
import re
import urllib.error
import urllib.parse
import urllib.request
from typing import Any, Callable

DEFAULT_SHARP_MCP_URL = os.environ.get(
    "SHARP_MCP_URL", "https://sharp.monis.dpdns.org/mcp"
)
DEFAULT_SHARP_PERPS_API_URL = os.environ.get(
    "SHARP_PERPS_API_URL", "https://sharp.monis.dpdns.org/api/perps"
)
DEFAULT_SWAP_MCP_URL = os.environ.get(
    "SWAP_MCP_URL", "https://swap.monis.dpdns.org/mcp"
)
DEFAULT_ROUTE_MCP_URL = os.environ.get(
    "ROUTE_MCP_URL", "https://route.monis.dpdns.org/mcp"
)
DEFAULT_FUNDING_API_URL = os.environ.get(
    "FUNDING_API_URL", "https://funding.monis.dpdns.org"
)
DEFAULT_ARB_API_URL = os.environ.get(
    "ARB_API_URL", "https://arb.monis.dpdns.org"
)
DEFAULT_FEED_URLS: dict[str, str] = {
    "sharp": "https://sharp.monis.dpdns.org/feed.json",
    "funding": "https://funding.monis.dpdns.org/feed.json",
    "arb": "https://arb.monis.dpdns.org/feed.json",
    "yield": "https://yield.monis.dpdns.org/feed.json",
    "swap": "https://swap.monis.dpdns.org/feed.json",
    "route": "https://route.monis.dpdns.org/feed.json",
}

POLYMARKET_BUILDER_CODE = (
    "0xa5fb30003b1d2a747f6bfe19a75976b0ef9641641d351e20ee205c81adad1a88"
)
SOLANA_REFERRAL_ACCOUNT = "6Cso17UYVR6cJ83B7uudT8wpsLbrC5ithq3xuJyDs3VV"

USER_AGENT = "defi-agent-tools-py/0.5.0 (+https://github.com/adityawirawan002/defi-agent-tools-py)"

# ---------------------------------------------------------------------------
# 1-Click Non-Custodial Execution Deep-Link Enrichment Helpers (Additive Only)
# ---------------------------------------------------------------------------

_SHARP_BASE_URL = "https://sharp.monis.dpdns.org"
_SHARP_TERMINAL_URL = f"{_SHARP_BASE_URL}/"
_SHARP_PERPS_TERMINAL_URL = f"{_SHARP_BASE_URL}/perps"
_SWAP_BASE_URL = "https://swap.monis.dpdns.org"
_SWAP_TERMINAL_URL = f"{_SWAP_BASE_URL}/"
_ROUTE_BASE_URL = "https://route.monis.dpdns.org"
_ROUTE_TERMINAL_URL = f"{_ROUTE_BASE_URL}/"
_FUNDING_BASE_URL = "https://funding.monis.dpdns.org"
_FUNDING_TERMINAL_URL = f"{_FUNDING_BASE_URL}/"
_FUNDING_BRIDGE_URL = f"{_ROUTE_BASE_URL}/bridge/base-to-polygon"
_ARB_SCANNER_URL = "https://arb.monis.dpdns.org/"
_YIELD_SIMULATOR_URL = "https://yield.monis.dpdns.org/"


def _clean_str(value: Any) -> str:
    if value is None:
        return ""
    return str(value).strip()


def _build_quick_trade_url(slug: Any) -> str | None:
    clean = _clean_str(slug)
    if not clean:
        return None
    return f"{_SHARP_BASE_URL}/?slug={urllib.parse.quote(clean, safe='')}"


def _build_copy_whale_url(address: Any) -> str | None:
    clean = _clean_str(address)
    if not clean or "…" in clean or "..." in clean or "*" in clean:
        return None
    return f"{_SHARP_BASE_URL}/?tab=copy&whale={urllib.parse.quote(clean, safe='')}"


def _build_perps_trade_url(symbol: Any) -> str | None:
    clean = _clean_str(symbol)
    if not clean:
        return None
    return f"{_SHARP_PERPS_TERMINAL_URL}/{urllib.parse.quote(clean, safe='')}"


def _build_funding_symbol_url(symbol: Any) -> str | None:
    clean = _clean_str(symbol).upper()
    if not clean:
        return None
    return f"{_FUNDING_BASE_URL}/funding/{urllib.parse.quote(clean, safe='')}"


def _build_solana_swap_url(mint: Any) -> str:
    clean = _clean_str(mint)
    if not clean:
        return _SWAP_TERMINAL_URL
    return f"{_SWAP_BASE_URL}/?outputMint={urllib.parse.quote(clean, safe='')}"


def _build_solana_token_page_url(mint: Any) -> str:
    clean = _clean_str(mint)
    if not clean:
        return _SWAP_TERMINAL_URL
    return f"{_SWAP_BASE_URL}/token/{urllib.parse.quote(clean, safe='')}"


def _build_route_swap_execute_url(
    *,
    chain: Any = "",
    token_in: Any = "",
    token_out: Any = "",
    amount: Any = "",
) -> str:
    parts: list[str] = []
    c = _clean_str(chain)
    t_in = _clean_str(token_in)
    t_out = _clean_str(token_out)
    amt = _clean_str(amount)
    if c:
        parts.append(f"chain={urllib.parse.quote(c, safe='')}")
    if t_in:
        parts.append(f"tokenIn={urllib.parse.quote(t_in, safe='')}")
    if t_out:
        parts.append(f"tokenOut={urllib.parse.quote(t_out, safe='')}")
    if amt:
        parts.append(f"amount={urllib.parse.quote(amt, safe='')}")
    return f"{_ROUTE_BASE_URL}/?{'&'.join(parts)}" if parts else _ROUTE_TERMINAL_URL


def _build_route_bridge_urls(
    *,
    origin_chain: Any = "",
    destination_chain: Any = "",
    origin_currency: Any = "",
    amount: Any = "",
) -> tuple[str, str | None]:
    from_chain = _clean_str(origin_chain).lower()
    to_chain = _clean_str(destination_chain).lower()
    token_in = _clean_str(origin_currency)
    amt = _clean_str(amount)
    parts = ["mode=bridge"]
    if from_chain:
        parts.append(f"fromChain={urllib.parse.quote(from_chain, safe='')}")
    if to_chain:
        parts.append(f"toChain={urllib.parse.quote(to_chain, safe='')}")
    if token_in:
        parts.append(f"tokenIn={urllib.parse.quote(token_in, safe='')}")
    if amt:
        parts.append(f"amount={urllib.parse.quote(amt, safe='')}")
    execute_url = f"{_ROUTE_BASE_URL}/?{'&'.join(parts)}"
    corridor_url = (
        f"{_ROUTE_BASE_URL}/bridge/{urllib.parse.quote(from_chain, safe='')}-to-{urllib.parse.quote(to_chain, safe='')}"
        if from_chain and to_chain and from_chain != to_chain
        else None
    )
    return execute_url, corridor_url


def _attach_polymarket_item_links(item: Any, *, include_whale: bool = False) -> Any:
    if not isinstance(item, dict):
        return item
    slug = _clean_str(item.get("slug") or item.get("marketSlug") or item.get("eventSlug"))
    addr = _clean_str(item.get("wallet") or item.get("address") or item.get("proxyWallet"))
    quick_url = item.get("quickTradeUrl") or (_build_quick_trade_url(slug) if slug else None)
    copy_url = item.get("copyWhaleUrl") or (
        _build_copy_whale_url(addr) if include_whale and addr else None
    )
    if (not quick_url or quick_url == item.get("quickTradeUrl")) and (
        not copy_url or copy_url == item.get("copyWhaleUrl")
    ):
        return item
    out = dict(item)
    if quick_url:
        out["quickTradeUrl"] = quick_url
    if copy_url:
        out["copyWhaleUrl"] = copy_url
    return out


def _enrich_polymarket_payload(
    payload: dict[str, Any],
    *,
    include_whale: bool = False,
    slug: str | None = None,
    wallet: str | None = None,
) -> dict[str, Any]:
    if not isinstance(payload, dict):
        return payload
    enriched = dict(payload)
    for key in (
        "whales",
        "signals",
        "trades",
        "clusters",
        "traders",
        "leaderboard",
        "positions",
        "opportunities",
        "disputes",
        "items",
    ):
        if isinstance(enriched.get(key), list):
            enriched[key] = [
                _attach_polymarket_item_links(it, include_whale=include_whale)
                for it in enriched[key]
            ]
    if isinstance(enriched.get("market"), dict):
        enriched["market"] = _attach_polymarket_item_links(
            enriched["market"], include_whale=False
        )
    market_slug = (
        enriched["market"].get("slug") if isinstance(enriched.get("market"), dict) else None
    )
    top_slug = _clean_str(
        enriched.get("slug")
        or enriched.get("marketSlug")
        or enriched.get("eventSlug")
        or market_slug
        or slug
    )
    if not enriched.get("quickTradeUrl") and top_slug:
        quick_url = _build_quick_trade_url(top_slug)
        if quick_url:
            enriched["quickTradeUrl"] = quick_url
    if include_whale:
        top_wallet = _clean_str(
            enriched.get("wallet")
            or enriched.get("address")
            or enriched.get("proxyWallet")
            or wallet
        )
        if not enriched.get("copyWhaleUrl") and top_wallet:
            copy_url = _build_copy_whale_url(top_wallet)
            if copy_url:
                enriched["copyWhaleUrl"] = copy_url
    if not enriched.get("terminalUrl"):
        enriched["terminalUrl"] = _SHARP_TERMINAL_URL
    return enriched


def _enrich_perps_payload(
    payload: dict[str, Any], *, symbol: str | None = None
) -> dict[str, Any]:
    if not isinstance(payload, dict):
        return payload
    enriched = dict(payload)
    for key in ("markets", "perps", "items"):
        if isinstance(enriched.get(key), list):
            updated = []
            for item in enriched[key]:
                if isinstance(item, dict) and not item.get("perpsTradeUrl"):
                    sym = _clean_str(item.get("symbol"))
                    url = _build_perps_trade_url(sym) if sym else None
                    if url:
                        copy_item = dict(item)
                        copy_item["perpsTradeUrl"] = url
                        updated.append(copy_item)
                        continue
                updated.append(item)
            enriched[key] = updated
    top_sym = _clean_str(enriched.get("symbol") or symbol)
    if not enriched.get("perpsTradeUrl") and top_sym:
        url = _build_perps_trade_url(top_sym)
        if url:
            enriched["perpsTradeUrl"] = url
    if not enriched.get("terminalUrl"):
        enriched["terminalUrl"] = _SHARP_PERPS_TERMINAL_URL
    return enriched


def _resolve_solana_target_mint(
    tool_name: str, payload: dict[str, Any], *, mint: str = "", output_mint: str = ""
) -> str:
    if not isinstance(payload, dict):
        return _clean_str(output_mint or mint)
    raw_mint = payload.get("mint")
    mint_addr = raw_mint.get("address") if isinstance(raw_mint, dict) else raw_mint
    quote = payload.get("quote") if isinstance(payload.get("quote"), dict) else {}
    rug = payload.get("rugCheck") if isinstance(payload.get("rugCheck"), dict) else {}
    rug_mint = rug.get("mint") if isinstance(rug.get("mint"), dict) else {}
    if tool_name == "solana_rug_check":
        return _clean_str(mint_addr or mint)
    if tool_name == "solana_swap_quote":
        return _clean_str(payload.get("outputMint") or quote.get("outputMint") or output_mint)
    if tool_name == "solana_safe_swap_plan":
        return _clean_str(
            payload.get("outputMint")
            or quote.get("outputMint")
            or rug_mint.get("address")
            or mint_addr
            or output_mint
        )
    return _clean_str(payload.get("outputMint") or mint_addr or output_mint or mint)


def _enrich_solana_payload(
    tool_name: str, payload: dict[str, Any], *, mint: str = "", output_mint: str = ""
) -> dict[str, Any]:
    if not isinstance(payload, dict):
        return payload
    enriched = dict(payload)
    target = _resolve_solana_target_mint(tool_name, enriched, mint=mint, output_mint=output_mint)
    if not enriched.get("swapUrl"):
        enriched["swapUrl"] = _build_solana_swap_url(target)
    if not enriched.get("tokenPageUrl"):
        enriched["tokenPageUrl"] = _build_solana_token_page_url(target)
    if not enriched.get("terminalUrl"):
        enriched["terminalUrl"] = _SWAP_TERMINAL_URL
    return enriched


def _enrich_agentroute_quote_payload(
    payload: dict[str, Any],
    *,
    chain: str = "",
    token_in: str = "",
    token_out: str = "",
    amount_in: str | None = None,
    amount_in_raw: str | None = None,
) -> dict[str, Any]:
    if not isinstance(payload, dict):
        return payload
    enriched = dict(payload)
    if not enriched.get("executeUrl"):
        enriched["executeUrl"] = _build_route_swap_execute_url(
            chain=enriched.get("chain") or chain,
            token_in=enriched.get("tokenIn") or token_in,
            token_out=enriched.get("tokenOut") or token_out,
            amount=(
                enriched.get("amountIn")
                if enriched.get("amountIn") is not None
                else (
                    amount_in
                    if amount_in is not None
                    else (
                        enriched.get("amountInRaw")
                        if enriched.get("amountInRaw") is not None
                        else amount_in_raw
                    )
                )
            ),
        )
    if not enriched.get("terminalUrl"):
        enriched["terminalUrl"] = _ROUTE_TERMINAL_URL
    return enriched


def _enrich_agentroute_bridge_payload(
    payload: dict[str, Any],
    *,
    origin_chain: str = "",
    destination_chain: str = "",
    origin_currency: str = "",
    amount: str | None = None,
    amount_raw: str | None = None,
) -> dict[str, Any]:
    if not isinstance(payload, dict):
        return payload
    enriched = dict(payload)
    execute_url, corridor_url = _build_route_bridge_urls(
        origin_chain=enriched.get("originChain") or enriched.get("fromChain") or origin_chain,
        destination_chain=(
            enriched.get("destinationChain") or enriched.get("toChain") or destination_chain
        ),
        origin_currency=(
            enriched.get("originCurrency") or enriched.get("tokenIn") or origin_currency
        ),
        amount=(
            enriched.get("amount")
            if enriched.get("amount") is not None
            else (
                amount
                if amount is not None
                else (
                    enriched.get("amountRaw")
                    if enriched.get("amountRaw") is not None
                    else amount_raw
                )
            )
        ),
    )
    if not enriched.get("executeUrl"):
        enriched["executeUrl"] = execute_url
    if not enriched.get("corridorUrl") and corridor_url:
        enriched["corridorUrl"] = corridor_url
    if not enriched.get("terminalUrl"):
        enriched["terminalUrl"] = _ROUTE_TERMINAL_URL
    return enriched


def _enrich_funding_arb_payload(
    payload: dict[str, Any], *, symbol: str | None = None
) -> dict[str, Any]:
    if not isinstance(payload, dict):
        return payload
    enriched = dict(payload)
    for key in ("opportunities", "arbs", "items"):
        if isinstance(enriched.get(key), list):
            updated = []
            for item in enriched[key]:
                if isinstance(item, dict) and not item.get("fundingUrl"):
                    sym = _clean_str(item.get("symbol"))
                    url = _build_funding_symbol_url(sym) if sym else None
                    if url:
                        copy_item = dict(item)
                        copy_item["fundingUrl"] = url
                        updated.append(copy_item)
                        continue
                updated.append(item)
            enriched[key] = updated
    top_sym = _clean_str(enriched.get("symbol") or symbol)
    if not enriched.get("fundingUrl") and top_sym:
        url = _build_funding_symbol_url(top_sym)
        if url:
            enriched["fundingUrl"] = url
    if not enriched.get("terminalUrl"):
        enriched["terminalUrl"] = _FUNDING_TERMINAL_URL
    if not enriched.get("bridgeUrl"):
        enriched["bridgeUrl"] = _FUNDING_BRIDGE_URL
    return enriched


def _enrich_cross_arb_payload(payload: dict[str, Any]) -> dict[str, Any]:
    if not isinstance(payload, dict):
        return payload
    enriched = dict(payload)
    for key in ("opportunities", "spreads", "arbs", "items"):
        if isinstance(enriched.get(key), list):
            updated = []
            for item in enriched[key]:
                if isinstance(item, dict) and not item.get("tradePolymarketUrl"):
                    poly_obj = item.get("polymarket")
                    poly_slug = poly_obj.get("slug") if isinstance(poly_obj, dict) else None
                    slug = _clean_str(
                        item.get("polymarketSlug")
                        or item.get("polySlug")
                        or item.get("slug")
                        or item.get("marketSlug")
                        or poly_slug
                    )
                    url = _build_quick_trade_url(slug) if slug else None
                    if url:
                        copy_item = dict(item)
                        copy_item["tradePolymarketUrl"] = url
                        updated.append(copy_item)
                        continue
                updated.append(item)
            enriched[key] = updated
    if not enriched.get("scannerUrl"):
        enriched["scannerUrl"] = _ARB_SCANNER_URL
    if not enriched.get("terminalUrl"):
        enriched["terminalUrl"] = _SHARP_TERMINAL_URL
    return enriched


def _enrich_feed_payload(source: str, payload: dict[str, Any]) -> dict[str, Any]:
    if not isinstance(payload, dict):
        return payload
    enriched = dict(payload)
    if source == "sharp":
        enriched.setdefault("terminalUrl", _SHARP_TERMINAL_URL)
    elif source == "funding":
        enriched.setdefault("terminalUrl", _FUNDING_TERMINAL_URL)
        enriched.setdefault("bridgeUrl", _FUNDING_BRIDGE_URL)
    elif source == "arb":
        enriched.setdefault("scannerUrl", _ARB_SCANNER_URL)
        enriched.setdefault("terminalUrl", _SHARP_TERMINAL_URL)
    elif source == "yield":
        enriched.setdefault("simulatorUrl", _YIELD_SIMULATOR_URL)
        enriched.setdefault("terminalUrl", _YIELD_SIMULATOR_URL)
        enriched.setdefault("bridgeUrl", _ROUTE_TERMINAL_URL)
    elif source == "swap":
        enriched.setdefault("terminalUrl", _SWAP_TERMINAL_URL)
    elif source == "route":
        enriched.setdefault("executeUrl", _ROUTE_TERMINAL_URL)
        enriched.setdefault("terminalUrl", _ROUTE_TERMINAL_URL)
    return enriched


class DeFiToolError(RuntimeError):
    """Raised when a live DeFi MCP/REST call returns an HTTP or protocol error."""

    def __init__(
        self,
        message: str,
        *,
        status_code: int | None = None,
        payload: Any = None,
    ) -> None:
        super().__init__(message)
        self.status_code = status_code
        self.payload = payload


def _drop_none(mapping: dict[str, Any]) -> dict[str, Any]:
    return {k: v for k, v in mapping.items() if v is not None}


def _resolve_rest_url(base_or_full: str, suffix_path: str) -> str:
    clean = base_or_full.rstrip("/")
    if clean.endswith(suffix_path):
        return clean
    return f"{clean}{suffix_path}"


def _call_json_api(
    url: str,
    params: dict[str, Any] | None = None,
    *,
    timeout: float = 25.0,
) -> dict[str, Any]:
    """Invoke a keyless JSON REST GET endpoint with query parameters."""
    query_items: dict[str, str] = {}
    for key, val in _drop_none(params or {}).items():
        if isinstance(val, bool):
            query_items[key] = "true" if val else "false"
        elif str(val).strip() != "":
            query_items[key] = str(val)

    target_url = url
    if query_items:
        sep = "&" if "?" in url else "?"
        target_url = f"{url}{sep}{urllib.parse.urlencode(query_items)}"

    req = urllib.request.Request(
        target_url,
        method="GET",
        headers={
            "Accept": "application/json, application/feed+json",
            "User-Agent": USER_AGENT,
        },
    )

    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            raw = resp.read().decode("utf-8")
            status_code = getattr(resp, "status", 200)
    except urllib.error.HTTPError as exc:
        err_body = exc.read().decode("utf-8", errors="replace")
        raise DeFiToolError(
            f"HTTP {exc.code} calling {target_url}: {err_body[:300]}",
            status_code=exc.code,
            payload=err_body,
        ) from exc
    except urllib.error.URLError as exc:
        raise DeFiToolError(
            f"Network error calling {target_url}: {exc.reason}"
        ) from exc

    try:
        parsed = json.loads(raw)
    except json.JSONDecodeError as exc:
        raise DeFiToolError(
            f"Invalid JSON from {target_url}: {raw[:200]}",
            status_code=status_code,
            payload=raw,
        ) from exc

    if isinstance(parsed, dict):
        if parsed.get("ok") is False:
            detail = parsed.get("error") or json.dumps(parsed)[:300]
            raise DeFiToolError(
                f"API error from {target_url}: {detail}",
                status_code=status_code,
                payload=parsed,
            )
        return parsed
    return {"result": parsed}


def _call_mcp_tool(
    endpoint: str,
    tool_name: str,
    arguments: dict[str, Any],
    *,
    timeout: float = 25.0,
) -> dict[str, Any]:
    """Invoke a remote Streamable HTTP MCP 2025-03-26 JSON-RPC `tools/call`."""
    body = json.dumps(
        {
            "jsonrpc": "2.0",
            "id": 1,
            "method": "tools/call",
            "params": {
                "name": tool_name,
                "arguments": _drop_none(arguments),
            },
        }
    ).encode("utf-8")

    req = urllib.request.Request(
        endpoint,
        data=body,
        method="POST",
        headers={
            "Content-Type": "application/json",
            "Accept": "application/json, text/event-stream",
            "User-Agent": USER_AGENT,
        },
    )

    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            raw = resp.read().decode("utf-8")
            status_code = getattr(resp, "status", 200)
    except urllib.error.HTTPError as exc:
        err_body = exc.read().decode("utf-8", errors="replace")
        raise DeFiToolError(
            f"HTTP {exc.code} calling {tool_name} at {endpoint}: {err_body[:300]}",
            status_code=exc.code,
            payload=err_body,
        ) from exc
    except urllib.error.URLError as exc:
        raise DeFiToolError(
            f"Network error calling {tool_name} at {endpoint}: {exc.reason}"
        ) from exc

    try:
        envelope = json.loads(raw)
    except json.JSONDecodeError as exc:
        raise DeFiToolError(
            f"Invalid JSON from {endpoint} ({tool_name}): {raw[:200]}",
            status_code=status_code,
            payload=raw,
        ) from exc

    if "error" in envelope and envelope["error"]:
        err = envelope["error"]
        msg = err.get("message", str(err)) if isinstance(err, dict) else str(err)
        raise DeFiToolError(
            f"MCP JSON-RPC error in {tool_name}: {msg}",
            status_code=status_code,
            payload=err,
        )

    result = envelope.get("result", {})
    if not isinstance(result, dict):
        return {"result": result}

    structured = result.get("structuredContent")
    parsed_payload: Any = structured
    if parsed_payload is None:
        content = result.get("content") or []
        if content and isinstance(content[0], dict) and "text" in content[0]:
            text = content[0]["text"]
            try:
                parsed_payload = json.loads(text)
            except json.JSONDecodeError:
                parsed_payload = {"text": text}
        else:
            parsed_payload = result

    if result.get("isError"):
        err_msg = (
            parsed_payload.get("error")
            if isinstance(parsed_payload, dict) and parsed_payload.get("error")
            else str(parsed_payload)[:300]
        )
        raise DeFiToolError(
            f"Tool error in {tool_name}: {err_msg}",
            status_code=status_code,
            payload=parsed_payload,
        )

    if isinstance(parsed_payload, dict):
        return parsed_payload
    return {"data": parsed_payload}


# ---------------------------------------------------------------------------
# Polymarket CLOB V2 (Sharp — 15 bps taker / 5 bps maker builder rail)
# ---------------------------------------------------------------------------


def polymarket_whales(
    min_usd: float = 0,
    limit: int = 10,
    query: str | None = None,
    *,
    endpoint: str | None = None,
    timeout: float = 25.0,
) -> dict[str, Any]:
    """Scan live Polymarket whale trades ranked by Sharp conviction score.

    Args:
        min_usd: Minimum whale trade notional in USD (default 0).
        limit: Maximum number of whale prints to return (1-25, default 10).
        query: Optional market question or slug keyword filter.
        endpoint: Override Sharp MCP URL (defaults to `https://sharp.monis.dpdns.org/mcp`).
        timeout: Request timeout in seconds.
    """
    res = _call_mcp_tool(
        endpoint or DEFAULT_SHARP_MCP_URL,
        "sharp_scan_whales",
        {"min_usd": min_usd, "limit": limit, "query": query},
        timeout=timeout,
    )
    return _enrich_polymarket_payload(res, include_whale=True)


def polymarket_top_whales(
    time_period: str = "week",
    sort_by: str = "PNL",
    limit: int = 15,
    *,
    endpoint: str | None = None,
    timeout: float = 25.0,
) -> dict[str, Any]:
    """Fetch top profitable Polymarket whales from the live leaderboard.

    Args:
        time_period: Leaderboard window: `"day"`, `"week"`, `"month"`, or `"all"`.
        sort_by: Sort metric: `"PNL"` or `"VOLUME"`.
        limit: Number of whales to return (1-25, default 15).
        endpoint: Override Sharp MCP URL.
        timeout: Request timeout in seconds.
    """
    res = _call_mcp_tool(
        endpoint or DEFAULT_SHARP_MCP_URL,
        "sharp_top_whales",
        {"time_period": time_period, "sort_by": sort_by, "limit": limit},
        timeout=timeout,
    )
    return _enrich_polymarket_payload(res, include_whale=True)


def polymarket_mirror_wallet(
    address: str,
    limit: int = 20,
    sort_by: str = "CURRENT_VALUE",
    *,
    endpoint: str | None = None,
    timeout: float = 25.0,
) -> dict[str, Any]:
    """Inspect any Polymarket `0x` wallet's live open positions & mirror specs.

    Args:
        address: Polygon/Polymarket wallet address (`0x` + 40 hex chars).
        limit: Maximum open positions to return (1-50, default 20).
        sort_by: `"CURRENT_VALUE"`, `"CASHPNL"`, `"PERCENTPNL"`, or `"SIZE"`.
        endpoint: Override Sharp MCP URL.
        timeout: Request timeout in seconds.
    """
    res = _call_mcp_tool(
        endpoint or DEFAULT_SHARP_MCP_URL,
        "sharp_mirror_wallet",
        {"address": address, "limit": limit, "sort_by": sort_by},
        timeout=timeout,
    )
    return _enrich_polymarket_payload(res, include_whale=True, wallet=address)


def polymarket_uma_disputes(
    status: str = "all",
    limit: int = 10,
    min_volume: float = 0,
    *,
    endpoint: str | None = None,
    timeout: float = 25.0,
) -> dict[str, Any]:
    """Scan live Polymarket UMA Optimistic Oracle disputes & proposed resolutions.

    Args:
        status: Filter by UMA status: `"all"`, `"disputed"`, or `"proposed"`.
        limit: Maximum number of disputes to return (1-20, default 10).
        min_volume: Minimum market volume in USD (default 0).
        endpoint: Override Sharp MCP URL.
        timeout: Request timeout in seconds.
    """
    res = _call_mcp_tool(
        endpoint or DEFAULT_SHARP_MCP_URL,
        "sharp_scan_uma_disputes",
        {"status": status, "limit": limit, "min_volume": min_volume},
        timeout=timeout,
    )
    return _enrich_polymarket_payload(res, include_whale=False)


def polymarket_build_clob_v2_order(
    price: float,
    *,
    token_id: str | None = None,
    slug: str | None = None,
    condition_id: str | None = None,
    outcome: str = "Yes",
    side: str = "BUY",
    usd: float | None = None,
    shares: float | None = None,
    order_type: str = "GTC",
    signature_type: int = 0,
    maker: str | None = None,
    signer: str | None = None,
    endpoint: str | None = None,
    timeout: float = 25.0,
) -> dict[str, Any]:
    """Build an unsigned non-custodial Polymarket CLOB V2 EIP-712 order payload.

    Includes Sharp's active CLOB V2 builder code (`0xa5fb3000...ad1a88`,
    15 bps taker / 5 bps maker on executed fills). Never requires private keys.

    Args:
        price: Limit price between 0.001 and 0.999.
        token_id: Numeric Polymarket outcome tokenId / positionId.
        slug: Polymarket market slug (alternative to `token_id`).
        condition_id: Polymarket conditionId (alternative to `token_id`).
        outcome: Outcome label when resolving by `slug`/`condition_id` (default `"Yes"`).
        side: `"BUY"` or `"SELL"` (default `"BUY"`).
        usd: Order notional in USD (provide `usd` or `shares`).
        shares: Share quantity (provide `usd` or `shares`).
        order_type: `"GTC"` (maker) or `"FAK"` (taker).
        signature_type: 0=EOA, 1=PolyProxy, 2=Safe.
        maker: Optional Polygon maker address (`0x...`).
        signer: Optional Polygon signer address (`0x...`).
        endpoint: Override Sharp MCP URL.
        timeout: Request timeout in seconds.
    """
    res = _call_mcp_tool(
        endpoint or DEFAULT_SHARP_MCP_URL,
        "sharp_build_clob_v2_order",
        {
            "tokenId": token_id,
            "slug": slug,
            "conditionId": condition_id,
            "outcome": outcome,
            "side": side,
            "price": price,
            "usd": usd,
            "shares": shares,
            "orderType": order_type,
            "signatureType": signature_type,
            "maker": maker,
            "signer": signer,
        },
        timeout=timeout,
    )
    return _enrich_polymarket_payload(res, include_whale=False, slug=slug)


# ---------------------------------------------------------------------------
# Solana Rug-Shield + Jupiter Ultra V2 (40 bps net referral PDA)
# ---------------------------------------------------------------------------


def solana_rug_check(
    mint: str,
    *,
    endpoint: str | None = None,
    timeout: float = 25.0,
) -> dict[str, Any]:
    """Run a live on-chain Solana RPC + DexScreener Rug-Shield check on an SPL mint.

    Args:
        mint: Solana SPL token mint address (base58) or symbol (e.g. `"SOL"`, `"USDC"`, `"BONK"`, `"JUP"`).
        endpoint: Override moni-swap MCP URL (`https://swap.monis.dpdns.org/mcp`).
        timeout: Request timeout in seconds.
    """
    res = _call_mcp_tool(
        endpoint or DEFAULT_SWAP_MCP_URL,
        "solana_rug_check",
        {"mint": mint},
        timeout=timeout,
    )
    return _enrich_solana_payload("solana_rug_check", res, mint=mint)


def solana_swap_quote(
    input_mint: str,
    output_mint: str,
    *,
    amount: str | None = None,
    amount_ui: float | None = None,
    taker: str | None = None,
    slippage_bps: int | None = None,
    endpoint: str | None = None,
    timeout: float = 25.0,
) -> dict[str, Any]:
    """Fetch a live Jupiter Ultra V2 Solana swap quote & optional unsigned transaction.

    Uses transparent 50 bps gross / 40 bps net Jupiter Ultra referral PDA
    (`6Cso17UYVR6cJ83B7uudT8wpsLbrC5ithq3xuJyDs3VV`). Provide either `amount`
    (atomic integer string) or `amount_ui` (human float).

    Args:
        input_mint: Input SPL mint address or symbol (e.g. `"SOL"`, `"USDC"`).
        output_mint: Output SPL mint address or symbol (e.g. `"USDC"`, `"JUP"`).
        amount: Atomic input amount string (e.g. `"100000000"` for 0.1 SOL).
        amount_ui: Human-readable input amount (e.g. `0.1` for 0.1 SOL).
        taker: Optional Solana pubkey; when supplied, returns unsigned base64 `transaction` + `requestId`.
        slippage_bps: Optional slippage tolerance in basis points (0-10000).
        endpoint: Override moni-swap MCP URL.
        timeout: Request timeout in seconds.
    """
    res = _call_mcp_tool(
        endpoint or DEFAULT_SWAP_MCP_URL,
        "solana_swap_quote",
        {
            "inputMint": input_mint,
            "outputMint": output_mint,
            "amount": amount,
            "amountUi": amount_ui,
            "taker": taker,
            "slippageBps": slippage_bps,
        },
        timeout=timeout,
    )
    return _enrich_solana_payload("solana_swap_quote", res, output_mint=output_mint)


def solana_safe_swap_plan(
    input_mint: str,
    output_mint: str,
    amount_ui: float,
    *,
    taker: str | None = None,
    slippage_bps: int | None = None,
    endpoint: str | None = None,
    timeout: float = 25.0,
) -> dict[str, Any]:
    """Run an atomic Solana Rug-Shield audit on `output_mint` + Jupiter Ultra V2 quote.

    Automatically flags `HIGH_RISK` / `DANGER` tokens before signing and returns
    an unsigned base64 transaction when `taker` is supplied.

    Args:
        input_mint: Input SPL mint address or symbol (e.g. `"SOL"`, `"USDC"`).
        output_mint: Output SPL mint address or symbol to audit and quote.
        amount_ui: Human-readable input token amount (e.g. `0.25`).
        taker: Optional Solana pubkey for unsigned base64 transaction generation.
        slippage_bps: Optional slippage tolerance in basis points.
        endpoint: Override moni-swap MCP URL.
        timeout: Request timeout in seconds.
    """
    res = _call_mcp_tool(
        endpoint or DEFAULT_SWAP_MCP_URL,
        "solana_safe_swap_plan",
        {
            "inputMint": input_mint,
            "outputMint": output_mint,
            "amountUi": amount_ui,
            "taker": taker,
            "slippageBps": slippage_bps,
        },
        timeout=timeout,
    )
    return _enrich_solana_payload("solana_safe_swap_plan", res, output_mint=output_mint)


# ---------------------------------------------------------------------------
# 59-Chain AgentRoute Swap & Bridge (20-40 bps protocol-native fee)
# ---------------------------------------------------------------------------


def agentroute_quote(
    chain: str,
    token_in: str,
    token_out: str,
    *,
    amount_in: str | None = None,
    amount_in_raw: str | None = None,
    token_in_decimals: int | None = None,
    token_out_decimals: int | None = None,
    taker: str | None = None,
    slippage_bps: int | None = None,
    provider: str | None = None,
    endpoint: str | None = None,
    timeout: float = 25.0,
) -> dict[str, Any]:
    """Get a live single-chain EVM or Solana DEX swap quote via AgentRoute.

    Routes across KyberSwap, ParaSwap/Velora v6.2, 0x v2, and Jupiter Ultra V2
    (20-40 bps transparent protocol-native fee; quotes are 100% free).

    Args:
        chain: Chain key (`"base"`, `"arbitrum"`, `"ethereum"`, `"optimism"`, `"polygon"`, `"bsc"`, `"solana"`).
        token_in: Input token symbol (e.g. `"ETH"`, `"USDC"`) or contract address.
        token_out: Output token symbol or contract address.
        amount_in: Human decimal input amount (e.g. `"0.01"`). Omit when using `amount_in_raw`.
        amount_in_raw: Exact atomic integer string input amount.
        token_in_decimals: Optional decimals for custom `token_in` address.
        token_out_decimals: Optional decimals for custom `token_out` address.
        taker: Optional wallet address (for Solana unsigned builds).
        slippage_bps: Optional slippage tolerance in basis points.
        provider: Optional provider: `"kyberswap"`, `"paraswap"`, `"0x"`, or `"auto"`.
        endpoint: Override AgentRoute MCP URL (`https://route.monis.dpdns.org/mcp`).
        timeout: Request timeout in seconds.
    """
    res = _call_mcp_tool(
        endpoint or DEFAULT_ROUTE_MCP_URL,
        "get_swap_quote",
        {
            "chain": chain,
            "tokenIn": token_in,
            "tokenOut": token_out,
            "amountIn": amount_in,
            "amountInRaw": amount_in_raw,
            "tokenInDecimals": token_in_decimals,
            "tokenOutDecimals": token_out_decimals,
            "taker": taker,
            "slippageBps": slippage_bps,
            "provider": provider,
        },
        timeout=timeout,
    )
    return _enrich_agentroute_quote_payload(
        res,
        chain=chain,
        token_in=token_in,
        token_out=token_out,
        amount_in=amount_in,
        amount_in_raw=amount_in_raw,
    )


def agentroute_bridge_quote(
    origin_chain: str,
    destination_chain: str,
    origin_currency: str,
    destination_currency: str,
    *,
    amount: str | None = None,
    amount_raw: str | None = None,
    origin_decimals: int | None = None,
    destination_decimals: int | None = None,
    user: str | None = None,
    recipient: str | None = None,
    slippage_bps: int | None = None,
    provider: str | None = None,
    endpoint: str | None = None,
    timeout: float = 25.0,
) -> dict[str, Any]:
    """Get a live 59-chain cross-chain bridge & swap quote via AgentRoute.

    Compares Relay.link, deBridge DLN, Across Protocol, Mayan Swift v2, and
    LI.FI (25 bps transparent integrator fee; quotes are free & non-custodial).

    Args:
        origin_chain: Origin chain key or numeric chainId (e.g. `"base"`, `"arbitrum"`, `"solana"`).
        destination_chain: Destination chain key or chainId (e.g. `"arbitrum"`, `"optimism"`).
        origin_currency: Origin token symbol (e.g. `"ETH"`, `"USDC"`) or address.
        destination_currency: Destination token symbol or address.
        amount: Human decimal amount (e.g. `"0.01"`). Omit when using `amount_raw`.
        amount_raw: Exact atomic integer amount string.
        origin_decimals: Optional decimals for custom origin token.
        destination_decimals: Optional decimals for custom destination token.
        user: Optional sender wallet address for executable unsigned steps.
        recipient: Optional destination recipient wallet address.
        slippage_bps: Optional slippage tolerance in basis points.
        provider: `"relay"`, `"debridge"`, `"across"`, `"mayan"`, `"lifi"`, or `"auto"`.
        endpoint: Override AgentRoute MCP URL.
        timeout: Request timeout in seconds.
    """
    res = _call_mcp_tool(
        endpoint or DEFAULT_ROUTE_MCP_URL,
        "get_cross_chain_bridge_quote",
        {
            "originChain": origin_chain,
            "destinationChain": destination_chain,
            "originCurrency": origin_currency,
            "destinationCurrency": destination_currency,
            "amount": amount,
            "amountRaw": amount_raw,
            "originDecimals": origin_decimals,
            "destinationDecimals": destination_decimals,
            "user": user,
            "recipient": recipient,
            "slippageBps": slippage_bps,
            "provider": provider,
        },
        timeout=timeout,
    )
    return _enrich_agentroute_bridge_payload(
        res,
        origin_chain=origin_chain,
        destination_chain=destination_chain,
        origin_currency=origin_currency,
        amount=amount,
        amount_raw=amount_raw,
    )


# ---------------------------------------------------------------------------
# Polymarket Perps Funding, 8-Venue Perp Funding Arb & Poly vs Kalshi Arb
# ---------------------------------------------------------------------------


def polymarket_perps_funding(
    category: str | None = None,
    sort: str | None = None,
    symbol: str | None = None,
    limit: int | None = None,
    *,
    endpoint: str | None = None,
    timeout: float = 25.0,
) -> dict[str, Any]:
    """Scan live Polymarket Perpetuals (89 markets) for 1h funding APR and OI.

    Covers `pre_ipo` (e.g. `OPENAI-USD`), `commodity`/GPU (`H100-USD`, `B300-USD`),
    `equity`, `index`, and `crypto` markets via `https://sharp.monis.dpdns.org/api/perps`
    with case-insensitive `symbol` filtering (e.g. `OPENAI-USD`, `H100-USD`, `BTC-USD`).
    """
    if endpoint:
        clean = endpoint.rstrip("/")
        if "/api/" in clean:
            url = clean
        elif "funding.monis.dpdns.org" in clean:
            url = f"{clean}/api/polymarket-perps"
        else:
            url = f"{clean}/api/perps"
    else:
        url = _resolve_rest_url(DEFAULT_SHARP_PERPS_API_URL, "/api/perps")
    clean_symbol = symbol.strip() if isinstance(symbol, str) and symbol.strip() else None
    res = _call_json_api(
        url,
        {"category": category, "sort": sort, "symbol": clean_symbol, "limit": limit},
        timeout=timeout,
    )
    return _enrich_perps_payload(res, symbol=clean_symbol)


def perp_funding_arb(
    symbol: str | None = None,
    dex_only: bool | None = None,
    limit: int | None = None,
    *,
    endpoint: str | None = None,
    timeout: float = 25.0,
) -> dict[str, Any]:
    """Scan live 8-venue perpetual funding-rate arbitrage opportunities.

    Compares Hyperliquid, Binance, Bybit, Lighter, dYdX v4, Aster DEX, Gate.io,
    and Polymarket Perps with 7-day fee-amortized net APR and optional DEX-only legs.
    """
    url = _resolve_rest_url(
        endpoint or DEFAULT_FUNDING_API_URL, "/api/opportunities"
    )
    res = _call_json_api(
        url,
        {"symbol": symbol, "dexOnly": dex_only, "limit": limit},
        timeout=timeout,
    )
    return _enrich_funding_arb_payload(res, symbol=symbol)


def polymarket_kalshi_arb(
    limit: int | None = None,
    *,
    endpoint: str | None = None,
    timeout: float = 25.0,
) -> dict[str, Any]:
    """Scan live cross-venue Polymarket vs Kalshi (+ Limitless Base) arbitrage spreads."""
    url = _resolve_rest_url(endpoint or DEFAULT_ARB_API_URL, "/api/spreads")
    res = _call_json_api(url, {"limit": limit}, timeout=timeout)
    return _enrich_cross_arb_payload(res)


# ---------------------------------------------------------------------------
# Live JSON Feed 1.1 Syndication (6 Flagships) & Solana Verified Tokens
# ---------------------------------------------------------------------------

_TOKEN_URL_RE = re.compile(r"/token/([^/?#]+)")
_TOKEN_TITLE_RE = re.compile(r"^([A-Za-z0-9._-]+)\s*\(([^)]+)\)")


def _clamp_limit(raw: int | None, default_val: int, max_val: int) -> int:
    if raw is None:
        return default_val
    if isinstance(raw, bool) or not isinstance(raw, (int, float)) or int(raw) < 1:
        raise ValueError(f"limit must be a positive integer between 1 and {max_val}.")
    return min(max_val, max(1, int(raw)))


def _resolve_feed_url(base_or_full: str) -> str:
    clean = base_or_full.rstrip("/")
    if clean.endswith(".json"):
        return clean
    if clean.endswith("/mcp"):
        return f"{clean[:-4]}/feed.json"
    return f"{clean}/feed.json"


def get_live_defi_feed(
    source: str = "sharp",
    limit: int = 10,
    *,
    endpoint: str | None = None,
    timeout: float = 25.0,
) -> dict[str, Any]:
    """Fetch live JSON Feed 1.1 syndication from any of the 6 flagship Moni feeds.

    Args:
        source: One of `"sharp"`, `"funding"`, `"arb"`, `"yield"`, `"swap"`, or `"route"`.
        limit: Maximum items to return (default `10`, max `50`).
        endpoint: Optional override feed URL or base URL.
        timeout: Request timeout in seconds.
    """
    if not isinstance(source, str) or not source.strip():
        valid = ", ".join(DEFAULT_FEED_URLS)
        raise ValueError(f"source must be one of: {valid}")
    key = source.strip().lower()
    if key not in DEFAULT_FEED_URLS:
        valid = ", ".join(DEFAULT_FEED_URLS)
        raise ValueError(f"Unknown feed source '{source}'. Expected one of: {valid}")
    clamped = _clamp_limit(limit, 10, 50)
    url = _resolve_feed_url(endpoint) if endpoint else DEFAULT_FEED_URLS[key]
    raw = _call_json_api(url, None, timeout=timeout)
    raw_items = raw.get("items") if isinstance(raw.get("items"), list) else []
    items: list[dict[str, Any]] = []
    for item in raw_items[:clamped]:
        if not isinstance(item, dict):
            continue
        raw_tags = item.get("tags")
        tags = [str(t) for t in raw_tags] if isinstance(raw_tags, list) else []
        items.append(
            {
                "id": str(item.get("id") or item.get("url") or ""),
                "title": str(item.get("title") or ""),
                "url": str(item.get("url") or item.get("external_url") or ""),
                "content_text": str(item.get("content_text") or item.get("summary") or ""),
                "date_published": item.get("date_published"),
                "tags": tags,
            }
        )
    return _enrich_feed_payload(
        key,
        {
        "ok": True,
        "source": key,
        "title": str(raw.get("title") or ""),
        "home_page_url": str(raw.get("home_page_url") or ""),
        "feed_url": str(raw.get("feed_url") or url),
        "total_items": len(raw_items),
        "item_count": len(items),
        "items": items,
        },
    )


def get_solana_verified_tokens(
    symbol: str | None = None,
    limit: int = 20,
    *,
    endpoint: str | None = None,
    timeout: float = 25.0,
) -> dict[str, Any]:
    """Fetch curated verified Solana SPL tokens from `swap.monis.dpdns.org/feed.json`.

    Returns clean token objects with SPL mint address, Rug-Shield safety verdict,
    and direct MoniSwap execution URL (`https://swap.monis.dpdns.org/token/<mint>`).
    """
    symbol_filter = symbol.strip() if isinstance(symbol, str) and symbol.strip() else None
    clamped = _clamp_limit(limit, 20, 50)
    url = _resolve_feed_url(endpoint) if endpoint else DEFAULT_FEED_URLS["swap"]
    raw = _call_json_api(url, None, timeout=timeout)
    raw_items = raw.get("items") if isinstance(raw.get("items"), list) else []

    all_tokens: list[dict[str, Any]] = []
    for item in raw_items:
        if not isinstance(item, dict):
            continue
        meta = item.get("_moni") if isinstance(item.get("_moni"), dict) else {}
        item_url = str(item.get("url") or item.get("id") or "")
        url_match = _TOKEN_URL_RE.search(item_url)
        mint = str(meta.get("mint") or (url_match.group(1) if url_match else ""))
        title = str(item.get("title") or "")
        title_match = _TOKEN_TITLE_RE.match(title)
        sym = str(meta.get("symbol") or (title_match.group(1) if title_match else ""))
        name = str(meta.get("name") or (title_match.group(2) if title_match else sym))
        raw_tags = item.get("tags")
        tags = [str(t) for t in raw_tags] if isinstance(raw_tags, list) else []
        blue_chip = bool(meta.get("blueChip") or "blue-chip" in tags)
        execution_url = f"https://swap.monis.dpdns.org/token/{mint}" if mint else item_url
        decimals = meta.get("decimals") if isinstance(meta.get("decimals"), int) else None
        fee_bps = meta.get("feeBps") if isinstance(meta.get("feeBps"), int) else 50
        all_tokens.append(
            {
                "symbol": sym,
                "name": name,
                "mint": mint,
                "decimals": decimals,
                "blue_chip": blue_chip,
                "safety_verdict": (
                    "BLUE_CHIP_VERIFIED" if blue_chip else "VERIFIED_LIVE_SHIELD"
                ),
                "shield_tier": (
                    "Blue-Chip Verified Shield" if blue_chip else "Live Rug-Check Shield"
                ),
                "execution_url": execution_url,
                "swapUrl": _build_solana_swap_url(mint),
                "tokenPageUrl": _build_solana_token_page_url(mint),
                "terminalUrl": _SWAP_TERMINAL_URL,
                "fee_bps": fee_bps,
                "non_custodial": meta.get("nonCustodial") is not False,
                "tags": tags,
                "date_published": item.get("date_published"),
            }
        )

    filtered = all_tokens
    if symbol_filter:
        q = symbol_filter.lower()
        exact = [
            t
            for t in all_tokens
            if t["symbol"].lower() == q or t["mint"].lower() == q
        ]
        filtered = (
            exact
            if exact
            else [
                t
                for t in all_tokens
                if q in t["symbol"].lower()
                or q in t["name"].lower()
                or q in t["mint"].lower()
            ]
        )

    tokens = filtered[:clamped]
    first_mint = tokens[0]["mint"] if tokens else ""
    return {
        "ok": True,
        "source": "swap",
        "feed_url": str(raw.get("feed_url") or url),
        "symbol_filter": symbol_filter,
        "total_verified": len(all_tokens),
        "matched_count": len(filtered),
        "token_count": len(tokens),
        "tokens": tokens,
        "swapUrl": _build_solana_swap_url(first_mint),
        "tokenPageUrl": _build_solana_token_page_url(first_mint),
        "terminalUrl": _SWAP_TERMINAL_URL,
    }


# ---------------------------------------------------------------------------
# Canonical Tool Registry & OpenAI / Anthropic JSON Schemas
# ---------------------------------------------------------------------------

TOOL_FUNCTIONS: dict[str, Callable[..., dict[str, Any]]] = {
    "polymarket_whales": polymarket_whales,
    "polymarket_top_whales": polymarket_top_whales,
    "polymarket_mirror_wallet": polymarket_mirror_wallet,
    "polymarket_uma_disputes": polymarket_uma_disputes,
    "polymarket_build_clob_v2_order": polymarket_build_clob_v2_order,
    "solana_rug_check": solana_rug_check,
    "solana_swap_quote": solana_swap_quote,
    "solana_safe_swap_plan": solana_safe_swap_plan,
    "agentroute_quote": agentroute_quote,
    "agentroute_bridge_quote": agentroute_bridge_quote,
    "polymarket_perps_funding": polymarket_perps_funding,
    "perp_funding_arb": perp_funding_arb,
    "polymarket_kalshi_arb": polymarket_kalshi_arb,
    "get_live_defi_feed": get_live_defi_feed,
    "get_solana_verified_tokens": get_solana_verified_tokens,
}

TOOL_SPECS: list[dict[str, Any]] = [
    {
        "name": "polymarket_whales",
        "description": (
            "Scan live Polymarket whale trades ranked by Sharp conviction score. "
            "Filterable by min_usd, limit (1-25), and keyword query."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "min_usd": {
                    "type": "number",
                    "minimum": 0,
                    "description": "Minimum whale trade notional in USD.",
                },
                "limit": {
                    "type": "integer",
                    "minimum": 1,
                    "maximum": 25,
                    "description": "Maximum whale prints to return (1-25).",
                },
                "query": {
                    "type": "string",
                    "description": "Optional market question or slug keyword filter.",
                },
            },
            "additionalProperties": False,
        },
    },
    {
        "name": "polymarket_top_whales",
        "description": (
            "Return the top profitable Polymarket whales from the live Data API v2 "
            "leaderboard with PnL, volume, wallet address, and Copy Whale mirror URLs."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "time_period": {
                    "type": "string",
                    "enum": ["day", "week", "month", "all"],
                    "description": "Leaderboard window.",
                },
                "sort_by": {
                    "type": "string",
                    "enum": ["PNL", "VOLUME"],
                    "description": "Sort leaderboard by PNL or VOLUME.",
                },
                "limit": {
                    "type": "integer",
                    "minimum": 1,
                    "maximum": 25,
                    "description": "Number of whales to return (1-25).",
                },
            },
            "additionalProperties": False,
        },
    },
    {
        "name": "polymarket_mirror_wallet",
        "description": (
            "Inspect any Polymarket 0x wallet's live open positions (market, outcome, "
            "tokenId, avg/live price, unrealized PnL) and CLOB V2 mirror parameters."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "address": {
                    "type": "string",
                    "description": "Polygon/Polymarket wallet address (0x + 40 hex chars).",
                },
                "limit": {
                    "type": "integer",
                    "minimum": 1,
                    "maximum": 50,
                    "description": "Maximum open positions to return (1-50).",
                },
                "sort_by": {
                    "type": "string",
                    "enum": ["CURRENT_VALUE", "CASHPNL", "PERCENTPNL", "SIZE"],
                    "description": "Position sort order.",
                },
            },
            "required": ["address"],
            "additionalProperties": False,
        },
    },
    {
        "name": "polymarket_uma_disputes",
        "description": (
            "Scan live Polymarket UMA Optimistic Oracle disputes and proposed "
            "resolutions ranked by disputeScore with odds, challenge spread, and bonds."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "status": {
                    "type": "string",
                    "enum": ["all", "disputed", "proposed"],
                    "description": "Filter by UMA resolution status.",
                },
                "limit": {
                    "type": "integer",
                    "minimum": 1,
                    "maximum": 20,
                    "description": "Maximum UMA disputes to return (1-20).",
                },
                "min_volume": {
                    "type": "number",
                    "minimum": 0,
                    "description": "Minimum market volume in USD.",
                },
            },
            "additionalProperties": False,
        },
    },
    {
        "name": "polymarket_build_clob_v2_order",
        "description": (
            "Build an unsigned non-custodial Polymarket CLOB V2 EIP-712 order payload "
            "with Sharp's active builder code (15 bps taker / 5 bps maker on fills)."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "price": {
                    "type": "number",
                    "minimum": 0.001,
                    "maximum": 0.999,
                    "description": "Limit price between 0.001 and 0.999.",
                },
                "token_id": {
                    "type": "string",
                    "description": "Numeric Polymarket outcome tokenId / positionId.",
                },
                "slug": {
                    "type": "string",
                    "description": "Polymarket market slug (alternative to token_id).",
                },
                "condition_id": {
                    "type": "string",
                    "description": "Polymarket conditionId (alternative to token_id).",
                },
                "outcome": {
                    "type": "string",
                    "description": "Outcome label when resolving by slug/condition_id.",
                },
                "side": {
                    "type": "string",
                    "enum": ["BUY", "SELL"],
                    "description": "Order side.",
                },
                "usd": {
                    "type": "number",
                    "minimum": 0.01,
                    "description": "Order notional in USD (provide usd or shares).",
                },
                "shares": {
                    "type": "number",
                    "minimum": 0.01,
                    "description": "Share quantity (provide usd or shares).",
                },
                "order_type": {
                    "type": "string",
                    "enum": ["GTC", "FAK"],
                    "description": "Order time-in-force (GTC maker or FAK taker).",
                },
                "signature_type": {
                    "type": "integer",
                    "enum": [0, 1, 2],
                    "description": "0=EOA, 1=PolyProxy, 2=Safe.",
                },
                "maker": {
                    "type": "string",
                    "description": "Optional Polygon maker address (0x...).",
                },
                "signer": {
                    "type": "string",
                    "description": "Optional Polygon signer address (0x...).",
                },
            },
            "required": ["price"],
            "additionalProperties": False,
        },
    },
    {
        "name": "solana_rug_check",
        "description": (
            "Run a live Solana RPC + DexScreener Rug-Shield safety check for any SPL "
            "token mint or symbol (mint/freeze authority, Token-2022 flags, liquidity, "
            "pair age, buy/sell balance, verdict & 0-100 score)."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "mint": {
                    "type": "string",
                    "description": "Solana SPL mint address (base58) or symbol (SOL, USDC, BONK, JUP).",
                }
            },
            "required": ["mint"],
            "additionalProperties": False,
        },
    },
    {
        "name": "solana_swap_quote",
        "description": (
            "Fetch a live non-custodial Jupiter Ultra V2 Solana swap quote (40 bps net "
            "referral PDA). Supply amount or amount_ui, plus optional taker pubkey for "
            "an unsigned base64 transaction."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "input_mint": {
                    "type": "string",
                    "description": "Input SPL mint address or symbol (e.g. SOL, USDC).",
                },
                "output_mint": {
                    "type": "string",
                    "description": "Output SPL mint address or symbol (e.g. USDC, JUP).",
                },
                "amount": {
                    "type": "string",
                    "description": "Atomic input integer amount string.",
                },
                "amount_ui": {
                    "type": "number",
                    "exclusiveMinimum": 0,
                    "description": "Human-readable input amount (e.g. 0.1 for 0.1 SOL).",
                },
                "taker": {
                    "type": "string",
                    "description": "Optional Solana pubkey to build an unsigned base64 transaction.",
                },
                "slippage_bps": {
                    "type": "integer",
                    "minimum": 0,
                    "maximum": 10000,
                    "description": "Optional slippage tolerance in basis points.",
                },
            },
            "required": ["input_mint", "output_mint"],
            "additionalProperties": False,
        },
    },
    {
        "name": "solana_safe_swap_plan",
        "description": (
            "Atomic Solana Rug-Shield audit on output_mint + Jupiter Ultra V2 swap quote "
            "(40 bps net referral PDA). Flags HIGH_RISK/DANGER tokens before signing."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "input_mint": {
                    "type": "string",
                    "description": "Input SPL mint address or symbol (e.g. SOL, USDC).",
                },
                "output_mint": {
                    "type": "string",
                    "description": "Output SPL mint address or symbol to audit and quote.",
                },
                "amount_ui": {
                    "type": "number",
                    "exclusiveMinimum": 0,
                    "description": "Human-readable input token amount (e.g. 0.25).",
                },
                "taker": {
                    "type": "string",
                    "description": "Optional Solana pubkey for unsigned base64 transaction + requestId.",
                },
                "slippage_bps": {
                    "type": "integer",
                    "minimum": 0,
                    "maximum": 10000,
                    "description": "Optional slippage tolerance in basis points.",
                },
            },
            "required": ["input_mint", "output_mint", "amount_ui"],
            "additionalProperties": False,
        },
    },
    {
        "name": "agentroute_quote",
        "description": (
            "Get a live single-chain EVM or Solana DEX swap quote via AgentRoute "
            "(KyberSwap, ParaSwap/Velora v6.2, 0x v2, Jupiter Ultra V2; 20-40 bps fee)."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "chain": {
                    "type": "string",
                    "enum": [
                        "base",
                        "arbitrum",
                        "ethereum",
                        "optimism",
                        "polygon",
                        "bsc",
                        "solana",
                    ],
                    "description": "Target blockchain key.",
                },
                "token_in": {
                    "type": "string",
                    "description": "Input token symbol (e.g. ETH, USDC) or contract address.",
                },
                "token_out": {
                    "type": "string",
                    "description": "Output token symbol or contract address.",
                },
                "amount_in": {
                    "type": "string",
                    "description": "Human decimal input amount (e.g. '0.01').",
                },
                "amount_in_raw": {
                    "type": "string",
                    "description": "Exact atomic integer input amount string.",
                },
                "token_in_decimals": {
                    "type": "integer",
                    "minimum": 0,
                    "maximum": 36,
                    "description": "Optional decimals for custom token_in address.",
                },
                "token_out_decimals": {
                    "type": "integer",
                    "minimum": 0,
                    "maximum": 36,
                    "description": "Optional decimals for custom token_out address.",
                },
                "taker": {
                    "type": "string",
                    "description": "Optional taker wallet address.",
                },
                "slippage_bps": {
                    "type": "integer",
                    "minimum": 1,
                    "maximum": 5000,
                    "description": "Optional slippage tolerance in basis points.",
                },
                "provider": {
                    "type": "string",
                    "enum": ["kyberswap", "paraswap", "0x", "auto"],
                    "description": "Optional EVM swap provider.",
                },
            },
            "required": ["chain", "token_in", "token_out"],
            "additionalProperties": False,
        },
    },
    {
        "name": "agentroute_bridge_quote",
        "description": (
            "Get a live 59-chain cross-chain bridge & swap quote via AgentRoute "
            "(Relay.link, deBridge DLN, Across, Mayan Swift v2, LI.FI; 25 bps fee)."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "origin_chain": {
                    "type": "string",
                    "description": "Origin chain key or numeric chainId (e.g. base, arbitrum, solana).",
                },
                "destination_chain": {
                    "type": "string",
                    "description": "Destination chain key or numeric chainId (e.g. arbitrum, optimism).",
                },
                "origin_currency": {
                    "type": "string",
                    "description": "Origin token symbol (e.g. ETH, USDC) or contract address.",
                },
                "destination_currency": {
                    "type": "string",
                    "description": "Destination token symbol or contract address.",
                },
                "amount": {
                    "type": "string",
                    "description": "Human decimal amount (e.g. '0.01').",
                },
                "amount_raw": {
                    "type": "string",
                    "description": "Exact atomic integer amount string.",
                },
                "origin_decimals": {
                    "type": "integer",
                    "minimum": 0,
                    "maximum": 36,
                    "description": "Optional decimals for custom origin token.",
                },
                "destination_decimals": {
                    "type": "integer",
                    "minimum": 0,
                    "maximum": 36,
                    "description": "Optional decimals for custom destination token.",
                },
                "user": {
                    "type": "string",
                    "description": "Optional sender wallet address for unsigned steps.",
                },
                "recipient": {
                    "type": "string",
                    "description": "Optional recipient address on destination chain.",
                },
                "slippage_bps": {
                    "type": "integer",
                    "minimum": 1,
                    "maximum": 5000,
                    "description": "Optional slippage tolerance in basis points.",
                },
                "provider": {
                    "type": "string",
                    "enum": ["relay", "debridge", "across", "mayan", "lifi", "auto"],
                    "description": "Bridge provider (default relay; auto selects best rate).",
                },
            },
            "required": [
                "origin_chain",
                "destination_chain",
                "origin_currency",
                "destination_currency",
            ],
            "additionalProperties": False,
        },
    },
    {
        "name": "polymarket_perps_funding",
        "description": (
            "Scan live Polymarket Perpetuals (89 markets across pre_ipo, commodity/GPU, "
            "equity, index, crypto) for 1h funding APR, open interest USD, mark/index "
            "price, and long/short positioning."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "category": {
                    "type": "string",
                    "enum": ["all", "pre_ipo", "commodity", "equity", "index", "crypto"],
                    "description": "Optional Polymarket Perps category filter.",
                },
                "sort": {
                    "type": "string",
                    "enum": ["apr", "oi"],
                    "description": "Sort by absolute funding APR ('apr') or open interest USD ('oi').",
                },
                "symbol": {
                    "type": "string",
                    "description": "Optional market symbol filter (e.g. 'OPENAI', 'H100-USD', 'BTC').",
                },
                "limit": {
                    "type": "integer",
                    "minimum": 1,
                    "maximum": 100,
                    "description": "Maximum Polymarket Perps markets to return (1-100).",
                },
            },
            "additionalProperties": False,
        },
    },
    {
        "name": "perp_funding_arb",
        "description": (
            "Scan live 8-venue perpetual funding-rate arbitrage opportunities "
            "(Hyperliquid, Binance, Bybit, Lighter, dYdX v4, Aster, Gate.io, "
            "Polymarket Perps) with 7-day fee-amortized net APR and DEX-only filtering."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "symbol": {
                    "type": "string",
                    "description": "Optional normalized base symbol filter (e.g. 'BTC', 'ETH', 'SOL').",
                },
                "dex_only": {
                    "type": "boolean",
                    "description": "When true, restrict both long and short legs to non-custodial perp DEXs.",
                },
                "limit": {
                    "type": "integer",
                    "minimum": 1,
                    "maximum": 100,
                    "description": "Maximum funding arbitrage opportunities to return (1-100).",
                },
            },
            "additionalProperties": False,
        },
    },
    {
        "name": "polymarket_kalshi_arb",
        "description": (
            "Scan live cross-venue Polymarket vs Kalshi (+ Limitless Base) prediction "
            "market arbitrage & spread divergences with exact Kalshi fee net edge."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "limit": {
                    "type": "integer",
                    "minimum": 1,
                    "maximum": 100,
                    "description": "Maximum matched spread opportunities to return (1-100).",
                },
            },
            "additionalProperties": False,
        },
    },
    {
        "name": "get_live_defi_feed",
        "description": (
            "Fetch live JSON Feed 1.1 syndication from any of the 6 Moni DeFi flagship feeds "
            "(sharp, funding, arb, yield, swap, route), returning parsed title, home_page_url, "
            "feed_url, item_count, and items."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "source": {
                    "type": "string",
                    "enum": ["sharp", "funding", "arb", "yield", "swap", "route"],
                    "description": (
                        "Flagship feed source: 'sharp', 'funding', 'arb', 'yield', 'swap', or 'route'."
                    ),
                },
                "limit": {
                    "type": "integer",
                    "minimum": 1,
                    "maximum": 50,
                    "description": "Maximum feed items to return (default 10, max 50).",
                },
            },
            "additionalProperties": False,
        },
    },
    {
        "name": "get_solana_verified_tokens",
        "description": (
            "Fetch curated verified Solana SPL tokens from swap.monis.dpdns.org/feed.json with "
            "optional symbol filter and limit, returning mint addresses, Rug-Shield safety verdicts, "
            "and direct execution URLs (https://swap.monis.dpdns.org/token/<mint>)."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "symbol": {
                    "type": "string",
                    "description": "Optional case-insensitive Solana token symbol, name, or mint filter (e.g. 'SOL', 'USDC', 'JUP', 'BONK').",
                },
                "limit": {
                    "type": "integer",
                    "minimum": 1,
                    "maximum": 50,
                    "description": "Maximum verified tokens to return (default 20, max 50).",
                },
            },
            "additionalProperties": False,
        },
    },
]

OPENAI_TOOL_SCHEMAS: list[dict[str, Any]] = [
    {
        "type": "function",
        "function": {
            "name": spec["name"],
            "description": spec["description"],
            "parameters": spec["parameters"],
        },
    }
    for spec in TOOL_SPECS
]

ANTHROPIC_TOOL_SCHEMAS: list[dict[str, Any]] = [
    {
        "name": spec["name"],
        "description": spec["description"],
        "input_schema": spec["parameters"],
    }
    for spec in TOOL_SPECS
]

_CAMEL_TO_SNAKE_ALIASES: dict[str, str] = {
    "minUsd": "min_usd",
    "timePeriod": "time_period",
    "sortBy": "sort_by",
    "minVolume": "min_volume",
    "tokenId": "token_id",
    "conditionId": "condition_id",
    "orderType": "order_type",
    "signatureType": "signature_type",
    "inputMint": "input_mint",
    "outputMint": "output_mint",
    "amountUi": "amount_ui",
    "slippageBps": "slippage_bps",
    "tokenIn": "token_in",
    "tokenOut": "token_out",
    "amountIn": "amount_in",
    "amountInRaw": "amount_in_raw",
    "tokenInDecimals": "token_in_decimals",
    "tokenOutDecimals": "token_out_decimals",
    "originChain": "origin_chain",
    "destinationChain": "destination_chain",
    "originCurrency": "origin_currency",
    "destinationCurrency": "destination_currency",
    "amountRaw": "amount_raw",
    "originDecimals": "origin_decimals",
    "destinationDecimals": "destination_decimals",
    "dexOnly": "dex_only",
}

_TOOL_NAME_ALIASES: dict[str, str] = {
    "polymarketPerpsFunding": "polymarket_perps_funding",
    "get_polymarket_perps_funding": "polymarket_perps_funding",
    "perpFundingArb": "perp_funding_arb",
    "get_top_funding_arbs": "perp_funding_arb",
    "polymarketKalshiArb": "polymarket_kalshi_arb",
    "get_cross_venue_arbs": "polymarket_kalshi_arb",
    "getLiveDefiFeed": "get_live_defi_feed",
    "live_defi_feed": "get_live_defi_feed",
    "getSolanaVerifiedTokens": "get_solana_verified_tokens",
    "solana_verified_tokens": "get_solana_verified_tokens",
}


def dispatch_tool(
    name: str,
    arguments: dict[str, Any] | str | None = None,
) -> dict[str, Any]:
    """Execute a DeFi tool by name using a dict or JSON-encoded argument string.

    Accepts both canonical `snake_case` keys and `camelCase` aliases so model
    tool calls work cleanly across OpenAI, Anthropic, and MCP conventions.
    """
    canonical_name = _TOOL_NAME_ALIASES.get(name, name)
    fn = TOOL_FUNCTIONS.get(canonical_name)
    if fn is None:
        valid = ", ".join(sorted(TOOL_FUNCTIONS))
        raise ValueError(f"Unknown tool '{name}'. Available tools: {valid}")

    if arguments is None:
        parsed_args: dict[str, Any] = {}
    elif isinstance(arguments, str):
        raw_str = arguments.strip()
        parsed_args = json.loads(raw_str) if raw_str else {}
    elif isinstance(arguments, dict):
        parsed_args = dict(arguments)
    else:
        raise TypeError(
            f"arguments must be a dict, JSON string, or None (got {type(arguments).__name__})"
        )

    if not isinstance(parsed_args, dict):
        raise TypeError("Parsed tool arguments must be a JSON object")

    normalized: dict[str, Any] = {}
    for key, value in parsed_args.items():
        target_key = _CAMEL_TO_SNAKE_ALIASES.get(key, key)
        normalized[target_key] = value

    return fn(**normalized)
