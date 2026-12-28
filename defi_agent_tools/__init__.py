"""Zero-dependency Python DeFi toolpack for AI agents.

Exposes 15 typed, non-custodial functions covering:
- Polymarket CLOB V2 whale radar, leaderboard, wallet mirror, UMA disputes & unsigned order building
- Polymarket Perps (89 markets) funding/OI & 8-venue perpetual funding-rate arbitrage
- Polymarket vs Kalshi (+ Limitless Base) cross-venue arbitrage & spread divergence scanning
- Solana verified token directory, Rug-Shield pre-trade safety checks & Jupiter Ultra V2 swap quotes/plans
- 59-chain AgentRoute EVM/Solana DEX swaps & cross-chain bridge quotes
- 6x live JSON Feed 1.1 syndication across Sharp, FundingRadar, CrossArb, LoopGuard, MoniSwap & AgentRoute

Includes OpenAI & Anthropic JSON schemas, a universal `dispatch_tool()` router,
a zero-dependency 15-tool stdio MCP server (`python3 -m defi_agent_tools.mcp`),
and lazy optional adapters for OpenAI Agents SDK, LangChain, CrewAI, and AutoGen.
"""

from __future__ import annotations

from typing import Any

from .adapters import (
    as_autogen_tools,
    as_crewai_tools,
    as_langchain_tools,
    as_openai_tools,
)
from .tools import (
    ANTHROPIC_TOOL_SCHEMAS,
    DEFAULT_ARB_API_URL,
    DEFAULT_FEED_URLS,
    DEFAULT_FUNDING_API_URL,
    DEFAULT_ROUTE_MCP_URL,
    DEFAULT_SHARP_MCP_URL,
    DEFAULT_SHARP_PERPS_API_URL,
    DEFAULT_SWAP_MCP_URL,
    OPENAI_TOOL_SCHEMAS,
    POLYMARKET_BUILDER_CODE,
    SOLANA_REFERRAL_ACCOUNT,
    TOOL_FUNCTIONS,
    TOOL_SPECS,
    DeFiToolError,
    agentroute_bridge_quote,
    agentroute_quote,
    dispatch_tool,
    get_live_defi_feed,
    get_solana_verified_tokens,
    perp_funding_arb,
    polymarket_build_clob_v2_order,
    polymarket_kalshi_arb,
    polymarket_mirror_wallet,
    polymarket_perps_funding,
    polymarket_top_whales,
    polymarket_uma_disputes,
    polymarket_whales,
    solana_rug_check,
    solana_safe_swap_plan,
    solana_swap_quote,
)

__version__ = "0.5.0"

_LAZY_MCP_EXPORTS = frozenset(
    {
        "MCP_PROTOCOL_VERSION",
        "SUPPORTED_MCP_PROTOCOL_VERSIONS",
        "handle_mcp_request",
        "run_stdio_mcp_server",
    }
)


def __getattr__(name: str) -> Any:
    if name in _LAZY_MCP_EXPORTS:
        from . import mcp as _mcp

        val = getattr(_mcp, name)
        globals()[name] = val
        return val
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")


def __dir__() -> list[str]:
    return sorted(set(globals()) | set(__all__))


__all__ = [
    "__version__",
    "DeFiToolError",
    "DEFAULT_SHARP_MCP_URL",
    "DEFAULT_SHARP_PERPS_API_URL",
    "DEFAULT_SWAP_MCP_URL",
    "DEFAULT_ROUTE_MCP_URL",
    "DEFAULT_FUNDING_API_URL",
    "DEFAULT_ARB_API_URL",
    "DEFAULT_FEED_URLS",
    "POLYMARKET_BUILDER_CODE",
    "SOLANA_REFERRAL_ACCOUNT",
    "polymarket_whales",
    "polymarket_top_whales",
    "polymarket_mirror_wallet",
    "polymarket_uma_disputes",
    "polymarket_build_clob_v2_order",
    "solana_rug_check",
    "solana_swap_quote",
    "solana_safe_swap_plan",
    "agentroute_quote",
    "agentroute_bridge_quote",
    "polymarket_perps_funding",
    "perp_funding_arb",
    "polymarket_kalshi_arb",
    "get_live_defi_feed",
    "get_solana_verified_tokens",
    "TOOL_FUNCTIONS",
    "TOOL_SPECS",
    "OPENAI_TOOL_SCHEMAS",
    "ANTHROPIC_TOOL_SCHEMAS",
    "dispatch_tool",
    "MCP_PROTOCOL_VERSION",
    "SUPPORTED_MCP_PROTOCOL_VERSIONS",
    "handle_mcp_request",
    "run_stdio_mcp_server",
    "as_openai_tools",
    "as_langchain_tools",
    "as_crewai_tools",
    "as_autogen_tools",
]
