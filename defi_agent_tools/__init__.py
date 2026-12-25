"""Zero-dependency Python DeFi toolpack for AI agents.

Exposes 13 typed, non-custodial functions covering:
- Polymarket CLOB V2 whale radar, leaderboard, wallet mirror, UMA disputes & unsigned order building
- Polymarket Perps (89 markets) funding/OI & 8-venue perpetual funding-rate arbitrage
- Polymarket vs Kalshi (+ Limitless Base) cross-venue arbitrage & spread divergence scanning
- Solana Rug-Shield pre-trade safety checks & Jupiter Ultra V2 swap quotes/plans
- 59-chain AgentRoute EVM/Solana DEX swaps & cross-chain bridge quotes

Includes OpenAI & Anthropic JSON schemas, a universal `dispatch_tool()` router,
and lazy optional adapters for OpenAI Agents SDK, LangChain, and CrewAI.
"""

from .adapters import as_crewai_tools, as_langchain_tools, as_openai_tools
from .tools import (
    ANTHROPIC_TOOL_SCHEMAS,
    DEFAULT_ARB_API_URL,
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

__version__ = "0.3.0"

__all__ = [
    "__version__",
    "DeFiToolError",
    "DEFAULT_SHARP_MCP_URL",
    "DEFAULT_SHARP_PERPS_API_URL",
    "DEFAULT_SWAP_MCP_URL",
    "DEFAULT_ROUTE_MCP_URL",
    "DEFAULT_FUNDING_API_URL",
    "DEFAULT_ARB_API_URL",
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
    "TOOL_FUNCTIONS",
    "TOOL_SPECS",
    "OPENAI_TOOL_SCHEMAS",
    "ANTHROPIC_TOOL_SCHEMAS",
    "dispatch_tool",
    "as_openai_tools",
    "as_langchain_tools",
    "as_crewai_tools",
]
