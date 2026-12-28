# `defi-agent-tools-py`

Zero-dependency Python 3.9+ AI-agent toolpack & **built-in 15-tool stdio MCP server** (`v0.5.0`) for **non-custodial DeFi & prediction market execution** across **Claude Desktop, Cursor, Windsurf, OpenAI Agents SDK, LangChain, CrewAI, AutoGen, Anthropic Claude**, and raw function calling.

- **Zero mandatory dependencies** — pure Python standard library (`urllib` + `json`).
- **Zero API keys, zero KYC, zero custody** — private keys never enter this library or its backing servers.
- **Built-in 15-tool Stdio MCP Server (`v0.5.0`)** — run `python3 -m defi_agent_tools.mcp` (or `defi-agent-tools-mcp`) for newline-delimited JSON-RPC 2.0 (`MCP 2025-03-26` & `2024-11-05`) with zero third-party packages.
- **15 live, typed tools** backed by 6 production Cloudflare Worker MCP, REST & JSON Feed 1.1 rails:
  - **Polymarket CLOB V2 (`sharp.monis.dpdns.org`)** — whale prints, top-whales leaderboard, wallet position mirror, UMA Optimistic Oracle disputes, unsigned EIP-712 CLOB V2 order builder.
  - **Polymarket Perps (89 Markets) & 8-Venue FundingRadar (`sharp.monis.dpdns.org/perps` & `funding.monis.dpdns.org`)** — live Polymarket Perpetual 1h funding APR & OI across 89 SSR per-market pages (`pre_ipo` e.g. [OPENAI-USD](https://sharp.monis.dpdns.org/perps/OPENAI-USD), `commodity`/GPU e.g. [H100-USD](https://sharp.monis.dpdns.org/perps/H100-USD), `equity`, `index`, `crypto` e.g. [BTC-USD](https://sharp.monis.dpdns.org/perps/BTC-USD)), plus 8-venue perp funding-rate arbitrage (Hyperliquid, Binance, Bybit, Lighter, dYdX v4, Aster, Gate.io, Polymarket Perps).
  - **Polymarket vs Kalshi CrossArb (`arb.monis.dpdns.org`)** — live cross-venue prediction market arbitrage & spread divergences with exact Kalshi fee net edge.
  - **Solana Rug-Shield + Jupiter Ultra V2 (`swap.monis.dpdns.org`)** — on-chain SPL/Token-2022 rug check, curated verified Solana SPL token directory (`get_solana_verified_tokens`), Jupiter Ultra V2 swap quotes, atomic pre-trade safe swap plans.
  - **59-Chain AgentRoute (`route.monis.dpdns.org`)** — multi-DEX EVM/Solana quotes & 59-chain cross-chain bridge quotes (Relay, Across, deBridge DLN, LI.FI, Mayan Swift).
  - **6× Live JSON Feed 1.1 Syndication (`get_live_defi_feed`)** — unified JSON Feed 1.1 reader for `sharp`, `funding`, `arb`, `yield`, `swap`, and `route`.

---

## 1-Command Python Stdio MCP Server (15 Tools, Zero Dependencies)

Launch all 15 DeFi tools directly over stdio MCP (`2025-03-26` / `2024-11-05`) with zero external packages:

```bash
python3 -m defi_agent_tools.mcp
# or after `pip install`:
defi-agent-tools-mcp
```

Add to **Claude Desktop**, **Cursor**, or **Windsurf** (`mcpServers` config):

```json
{
  "mcpServers": {
    "defi-agent-tools-py": {
      "command": "python3",
      "args": ["-m", "defi_agent_tools.mcp"]
    }
  }
}
```

Programmatic usage:

```python
from defi_agent_tools import handle_mcp_request, run_stdio_mcp_server

resp = handle_mcp_request({"jsonrpc": "2.0", "id": 1, "method": "tools/list"})
print(len(resp["result"]["tools"]))  # 15
```

---

## Install

```bash
pip install git+https://github.com/adityawirawan002/defi-agent-tools-py.git
```

Optional framework extras (not required for core usage or raw OpenAI/Anthropic function calling):

```bash
pip install "defi-agent-tools[openai] @ git+https://github.com/adityawirawan002/defi-agent-tools-py.git"
pip install "defi-agent-tools[langchain] @ git+https://github.com/adityawirawan002/defi-agent-tools-py.git"
pip install "defi-agent-tools[crewai] @ git+https://github.com/adityawirawan002/defi-agent-tools-py.git"
pip install "defi-agent-tools[autogen] @ git+https://github.com/adityawirawan002/defi-agent-tools-py.git"
```

---

## Quick Start

### 1. Direct Python (Zero Dependencies)

```python
from defi_agent_tools import (
    polymarket_top_whales,
    polymarket_perps_funding,
    perp_funding_arb,
    polymarket_kalshi_arb,
    get_live_defi_feed,
    get_solana_verified_tokens,
    solana_safe_swap_plan,
    agentroute_bridge_quote,
)

whales = polymarket_top_whales(time_period="week", limit=5)
perps = polymarket_perps_funding(category="pre_ipo", sort="apr", limit=5)
openai_perp = polymarket_perps_funding(symbol="OPENAI-USD")
funding_arbs = perp_funding_arb(dex_only=True, limit=5)
poly_kalshi = polymarket_kalshi_arb(limit=5)
sharp_feed = get_live_defi_feed(source="sharp", limit=5)
jup_token = get_solana_verified_tokens(symbol="JUP")
sol_plan = solana_safe_swap_plan("SOL", "USDC", amount_ui=0.25)
bridge = agentroute_bridge_quote(
    "base", "arbitrum", "ETH", "ETH", amount="0.05", provider="auto"
)
```

### 2. OpenAI Agents SDK & Raw Function Calling

```python
# OpenAI Agents SDK (`pip install openai-agents`)
from agents import Agent
from defi_agent_tools import as_openai_tools

agent = Agent(
    name="DeFi Quant Agent",
    instructions="Audit tokens before quoting swaps and never request private keys.",
    tools=as_openai_tools(),
)
```

```python
# Raw OpenAI Chat Completions (zero framework dependencies)
from defi_agent_tools import OPENAI_TOOL_SCHEMAS, dispatch_tool

# Pass `tools=OPENAI_TOOL_SCHEMAS` to client.chat.completions.create(...)
result = dispatch_tool("solana_rug_check", '{"mint": "USDC"}')
```

### 3. LangChain

```python
from defi_agent_tools import as_langchain_tools

tools = as_langchain_tools([
    "polymarket_whales",
    "polymarket_mirror_wallet",
    "solana_safe_swap_plan",
    "agentroute_quote",
])
```

### 4. CrewAI

```python
from crewai import Agent
from defi_agent_tools import as_crewai_tools

researcher = Agent(
    role="On-Chain Flow Analyst",
    goal="Track Polymarket whales and verify Solana token safety before swaps",
    backstory="Non-custodial DeFi quant specialist.",
    tools=as_crewai_tools(),
)
```

### 4b. Microsoft AutoGen

```python
from defi_agent_tools import as_autogen_tools

tools = as_autogen_tools([
    "get_live_defi_feed",
    "get_solana_verified_tokens",
    "solana_safe_swap_plan",
])
```

### 5. Anthropic Claude & Official MCP Servers

```python
from defi_agent_tools import ANTHROPIC_TOOL_SCHEMAS, dispatch_tool

# Pass `tools=ANTHROPIC_TOOL_SCHEMAS` to anthropic.Anthropic().messages.create(...)
result = dispatch_tool("polymarket_uma_disputes", {"status": "disputed", "limit": 5})
```

Prefer native MCP? Connect directly to our Official MCP Registry servers:

```json
{
  "mcpServers": {
    "sharp-polymarket": { "url": "https://sharp.monis.dpdns.org/mcp" },
    "solana-rug-swap": { "url": "https://swap.monis.dpdns.org/mcp" },
    "agentroute": { "url": "https://route.monis.dpdns.org/mcp" }
  }
}
```

- `io.github.adityawirawan002/sharp-polymarket` (`npx @moni73/sharp-poly-cli@1.4.2`, 11 tools)
- `io.github.adityawirawan002/solana-rug-swap` (`npx @moni73/solana-rug-swap-mcp@1.0.2`)
- `io.github.adityawirawan002/agentroute` (`npx @moni73/swap-widget@1.1.0`)
- **TypeScript / ESM Twin & Official MCP Registry (`io.github.adityawirawan002/defi-agent-tools`):** [`@moni73/defi-agent-tools@1.4.0`](https://www.npmjs.com/package/@moni73/defi-agent-tools) (`npx -y @moni73/defi-agent-tools`)
- **Hugging Face Open Datasets (2):** [`Moni73/polymarket-whale-uma-perps-snapshot`](https://huggingface.co/datasets/Moni73/polymarket-whale-uma-perps-snapshot) · [`Moni73/solana-rug-safety-and-defi-funding-snapshot`](https://huggingface.co/datasets/Moni73/solana-rug-safety-and-defi-funding-snapshot)

---

## Tool Catalog (15 Functions)

| Function | Backing Rail | Purpose |
|---|---|---|
| `polymarket_whales` | Sharp (`sharp.monis.dpdns.org`) | Live whale prints ranked by conviction score |
| `polymarket_top_whales` | Sharp (`sharp.monis.dpdns.org`) | Weekly/daily/monthly/all-time profitable whale leaderboard |
| `polymarket_mirror_wallet` | Sharp (`sharp.monis.dpdns.org`) | Live open positions & CLOB V2 mirror specs for any `0x` wallet |
| `polymarket_uma_disputes` | Sharp (`sharp.monis.dpdns.org`) | Active UMA Optimistic Oracle disputes & challenge spreads |
| `polymarket_build_clob_v2_order` | Sharp (`sharp.monis.dpdns.org`) | Unsigned EIP-712 CLOB V2 order payload for local signing |
| `polymarket_perps_funding` | Sharp Perps (`sharp.monis.dpdns.org/api/perps`) | 89-market Polymarket Perps 1h funding APR, OI & single-symbol lookup (`OPENAI-USD`, `H100-USD`, `BTC-USD`, `pre_ipo`, `commodity`/GPU, `equity`, `index`, `crypto`) |
| `perp_funding_arb` | FundingRadar (`funding.monis.dpdns.org`) | 8-venue perp funding-rate arbitrage (Hyperliquid, Binance, Bybit, Lighter, dYdX, Aster, Gate, Polymarket Perps) |
| `polymarket_kalshi_arb` | CrossArb (`arb.monis.dpdns.org`) | Cross-venue Polymarket vs Kalshi (+ Limitless Base) prediction market spreads & net arbs |
| `solana_rug_check` | moni-swap (`swap.monis.dpdns.org`) | On-chain SPL/Token-2022 authority + DexScreener Rug-Shield audit |
| `solana_swap_quote` | moni-swap (`swap.monis.dpdns.org`) | Jupiter Ultra V2 swap quote + optional unsigned base64 tx |
| `solana_safe_swap_plan` | moni-swap (`swap.monis.dpdns.org`) | Atomic Rug-Shield check + Jupiter Ultra V2 swap plan |
| `agentroute_quote` | AgentRoute (`route.monis.dpdns.org`) | Single-chain EVM/Solana DEX quote (KyberSwap, ParaSwap, 0x, Jupiter) |
| `agentroute_bridge_quote` | AgentRoute (`route.monis.dpdns.org`) | 59-chain cross-chain bridge quote (Relay, Across, deBridge, LI.FI, Mayan) |
| `get_live_defi_feed` | 6× JSON Feed 1.1 (`{sharp,funding,arb,yield,swap,route}.monis.dpdns.org/feed.json`) | Live JSON Feed 1.1 syndication across all 6 Moni DeFi flagships (`source`, `limit` 1–50) |
| `get_solana_verified_tokens` | moni-swap (`swap.monis.dpdns.org/feed.json`) | Curated verified Solana SPL tokens with mint address, Rug-Shield safety verdict, and direct `/token/<mint>` execution URL |

Starting in `v0.4.1`, all 15 tool outputs are additively enriched with 1-click non-custodial execution deep links (`quickTradeUrl`, `copyWhaleUrl`, `perpsTradeUrl`, `swapUrl`, `tokenPageUrl`, `executeUrl`, `corridorUrl`, `tradePolymarketUrl`, `scannerUrl`, `terminalUrl`, `simulatorUrl`, `bridgeUrl`).
Starting in `v0.5.0`, the package ships with a built-in zero-dependency 15-tool stdio MCP server (`python3 -m defi_agent_tools.mcp` / `defi-agent-tools-mcp`).

---

## Transparent Non-Custodial Fee Schedule

All data scans, whale feeds, UMA dispute lookups, Rug-Shield checks, quotes, and unsigned order builds are **100% free**. Protocol-native integrator fees apply **only** when a user signs and executes an on-chain order or swap in their own wallet:

| Rail | Executed Trade Fee | On-Chain Identifier | Live Web / Demo |
|---|---|---|---|
| **Polymarket CLOB V2 (Sharp)** | **15 bps taker / 5 bps maker** | Builder code `0xa5fb30003b1d2a747f6bfe19a75976b0ef9641641d351e20ee205c81adad1a88` | [sharp.monis.dpdns.org](https://sharp.monis.dpdns.org) |
| **Solana Rug-Shield + Jupiter Ultra V2** | **50 bps gross / 40 bps net** | Jupiter Referral PDA `6Cso17UYVR6cJ83B7uudT8wpsLbrC5ithq3xuJyDs3VV` | [swap.monis.dpdns.org](https://swap.monis.dpdns.org) |
| **59-Chain AgentRoute Swap & Bridge** | **20–40 bps** | Protocol-native integrator fee (Relay/Across/deBridge/LI.FI/KyberSwap/ParaSwap/0x/CoW) | [route.monis.dpdns.org](https://route.monis.dpdns.org) |

---

## Live 89-Perps Pages & 10-Domain Moni Ecosystem

- **89 Polymarket Perps SSR Market Pages:** [sharp.monis.dpdns.org/perps](https://sharp.monis.dpdns.org/perps) — direct per-symbol pages including [OPENAI-USD](https://sharp.monis.dpdns.org/perps/OPENAI-USD), [H100-USD](https://sharp.monis.dpdns.org/perps/H100-USD), [BTC-USD](https://sharp.monis.dpdns.org/perps/BTC-USD) (`npx @moni73/sharp-poly-cli perps --symbol OPENAI-USD`)

| Domain | Role |
|---|---|
| [monis.dpdns.org](https://monis.dpdns.org) | Moni Ecosystem Hub & Agent Directory |
| [sharp.monis.dpdns.org](https://sharp.monis.dpdns.org) | Sharp — Polymarket CLOB V2 Whales, Copy Whales, UMA OracleWatch & 89 Perps (`/perps/<SYM>`) |
| [swap.monis.dpdns.org](https://swap.monis.dpdns.org) | Solana Rug-Shield & Jupiter Ultra V2 Safe Swap |
| [route.monis.dpdns.org](https://route.monis.dpdns.org) | AgentRoute — 59-Chain EVM/Solana DEX & Cross-Chain Bridge Router |
| [funding.monis.dpdns.org](https://funding.monis.dpdns.org) | FundingRadar — 8-Venue Perp Funding-Rate Arbitrage & Per-Asset `/funding/<BASE>` |
| [arb.monis.dpdns.org](https://arb.monis.dpdns.org) | CrossArb — Polymarket vs Kalshi (+ Limitless Base) Prediction Arbitrage |
| [yield.monis.dpdns.org](https://yield.monis.dpdns.org) | LoopGuard — DeFi Stablecoin Yield & Looping Risk Scanner |
| [tools.monis.dpdns.org](https://tools.monis.dpdns.org) | Moni Developer & Agent Tooling Suite |
| [x402.monis.dpdns.org](https://x402.monis.dpdns.org) | SolQuant-402 — Pay-Per-Call x402 Intelligence & MCP API |
| [monitor.monis.dpdns.org](https://monitor.monis.dpdns.org) | Live Ecosystem Status & Uptime Monitor |

---

## Tests & Examples

```bash
# Run full unit + live read-only smoke test suite
python3 -m unittest discover -s tests -v

# Offline unit tests only
SKIP_LIVE=1 python3 -m unittest discover -s tests -v

# Run zero-dependency examples
python3 examples/polymarket_whale_scanner.py
python3 examples/openai_function_calling.py
```

## License

MIT — see [LICENSE](./LICENSE).
