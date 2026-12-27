"""Unit and live read-only smoke tests for defi-agent-tools-py."""

from __future__ import annotations

import io
import json
import os
import sys
import types
import unittest
from unittest import mock

import defi_agent_tools as dat
from defi_agent_tools import (
    ANTHROPIC_TOOL_SCHEMAS,
    DEFAULT_FEED_URLS,
    OPENAI_TOOL_SCHEMAS,
    POLYMARKET_BUILDER_CODE,
    SOLANA_REFERRAL_ACCOUNT,
    TOOL_FUNCTIONS,
    TOOL_SPECS,
    DeFiToolError,
    agentroute_bridge_quote,
    agentroute_quote,
    as_autogen_tools,
    as_crewai_tools,
    as_langchain_tools,
    as_openai_tools,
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

SKIP_LIVE = os.environ.get("SKIP_LIVE") == "1"

EXPECTED_TOOLS = {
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
}


class _FakeHTTPResponse:
    def __init__(self, payload: dict, status: int = 200) -> None:
        self._raw = json.dumps(payload).encode("utf-8")
        self.status = status

    def read(self) -> bytes:
        return self._raw

    def __enter__(self) -> "_FakeHTTPResponse":
        return self

    def __exit__(self, *args: object) -> None:
        return None


class SchemaAndDispatchTests(unittest.TestCase):
    def test_all_fifteen_tools_registered_and_schemas_valid(self) -> None:
        self.assertEqual(dat.__version__, "0.4.1")
        self.assertEqual(len(DEFAULT_FEED_URLS), 6)
        self.assertEqual(set(TOOL_FUNCTIONS.keys()), EXPECTED_TOOLS)
        self.assertEqual(len(TOOL_SPECS), 15)
        self.assertEqual(len(OPENAI_TOOL_SCHEMAS), 15)
        self.assertEqual(len(ANTHROPIC_TOOL_SCHEMAS), 15)

        openai_names = set()
        for schema in OPENAI_TOOL_SCHEMAS:
            self.assertEqual(schema["type"], "function")
            fn = schema["function"]
            openai_names.add(fn["name"])
            self.assertTrue(fn["description"])
            self.assertEqual(fn["parameters"]["type"], "object")
            self.assertIn("properties", fn["parameters"])
        self.assertEqual(openai_names, EXPECTED_TOOLS)

        anthropic_names = set()
        for schema in ANTHROPIC_TOOL_SCHEMAS:
            anthropic_names.add(schema["name"])
            self.assertTrue(schema["description"])
            self.assertEqual(schema["input_schema"]["type"], "object")
            self.assertIn("properties", schema["input_schema"])
        self.assertEqual(anthropic_names, EXPECTED_TOOLS)

    def test_dispatch_tool_json_string_and_camelcase_normalization(self) -> None:
        captured: dict = {}

        def fake_urlopen(req, timeout=25.0):
            captured["url"] = req.full_url
            captured["body"] = json.loads(req.data.decode("utf-8"))
            return _FakeHTTPResponse(
                {
                    "jsonrpc": "2.0",
                    "id": 1,
                    "result": {
                        "structuredContent": {"ok": True, "verdict": "SAFE", "score": 99},
                        "isError": False,
                    },
                }
            )

        with mock.patch("urllib.request.urlopen", side_effect=fake_urlopen):
            res = dispatch_tool("solana_safe_swap_plan", '{"inputMint": "SOL", "outputMint": "USDC", "amountUi": 0.25}')

        self.assertTrue(res["ok"])
        self.assertEqual(captured["url"], dat.DEFAULT_SWAP_MCP_URL)
        self.assertEqual(captured["body"]["params"]["name"], "solana_safe_swap_plan")
        self.assertEqual(
            captured["body"]["params"]["arguments"],
            {"inputMint": "SOL", "outputMint": "USDC", "amountUi": 0.25},
        )

    def test_dispatch_tool_unknown_raises_value_error(self) -> None:
        with self.assertRaises(ValueError) as ctx:
            dispatch_tool("nonexistent_defi_tool", {})
        self.assertIn("Unknown tool", str(ctx.exception))

    def test_additive_one_click_deep_link_enrichment_all_rails(self) -> None:
        usdc_mint = "EPjFWdd5AufqSSqeM2qN1xzybapC8G4wEGGkZwyTDt1v"
        jup_mint = "JUPyiwrYJFskUPiHa7hkeR8VUtAeFoSYbKedZNsDvCN"
        full_wallet = "0x4bff30af91642dc7d2b19a8664378fe55c45fc26"

        def fake_urlopen(req, timeout=25.0):
            url = req.full_url
            body = json.loads(req.data.decode("utf-8")) if req.data else None
            tool_name = (body or {}).get("params", {}).get("name")
            if tool_name == "sharp_scan_whales":
                return _FakeHTTPResponse(
                    {
                        "jsonrpc": "2.0",
                        "id": 1,
                        "result": {
                            "structuredContent": {
                                "ok": True,
                                "whales": [
                                    {"id": "w1", "slug": "btc-above-100k", "wallet": full_wallet, "usd": 25000},
                                    {"id": "w2", "marketSlug": "eth-above-5k", "wallet": "0x4bff...fc26", "usd": 12000},
                                ],
                                "clusters": [{"id": "c1", "eventSlug": "fed-rate-cut", "wallets": 4}],
                            }
                        },
                    }
                )
            if tool_name == "sharp_top_whales":
                return _FakeHTTPResponse(
                    {
                        "jsonrpc": "2.0",
                        "id": 1,
                        "result": {
                            "structuredContent": {"ok": True, "whales": [{"address": full_wallet, "pnl": 42000}]}
                        },
                    }
                )
            if tool_name == "sharp_mirror_wallet":
                return _FakeHTTPResponse(
                    {
                        "jsonrpc": "2.0",
                        "id": 1,
                        "result": {
                            "structuredContent": {
                                "ok": True,
                                "address": full_wallet,
                                "positions": [{"slug": "openai-ipo-2026", "size": 500}],
                            }
                        },
                    }
                )
            if tool_name == "sharp_scan_uma_disputes":
                return _FakeHTTPResponse(
                    {
                        "jsonrpc": "2.0",
                        "id": 1,
                        "result": {
                            "structuredContent": {
                                "ok": True,
                                "opportunities": [{"slug": "uma-test-market", "disputeScore": 88}],
                            }
                        },
                    }
                )
            if tool_name == "sharp_build_clob_v2_order":
                return _FakeHTTPResponse(
                    {
                        "jsonrpc": "2.0",
                        "id": 1,
                        "result": {
                            "structuredContent": {
                                "ok": True,
                                "nonCustodial": True,
                                "market": {"slug": "btc-above-100k"},
                            }
                        },
                    }
                )
            if tool_name == "solana_rug_check":
                return _FakeHTTPResponse(
                    {
                        "jsonrpc": "2.0",
                        "id": 1,
                        "result": {
                            "structuredContent": {
                                "ok": True,
                                "verdict": "SAFE",
                                "score": 98,
                                "mint": {"address": usdc_mint},
                            }
                        },
                    }
                )
            if tool_name in ("solana_swap_quote", "solana_safe_swap_plan"):
                return _FakeHTTPResponse(
                    {
                        "jsonrpc": "2.0",
                        "id": 1,
                        "result": {
                            "structuredContent": {"ok": True, "outputMint": jup_mint, "outAmount": "1234567"}
                        },
                    }
                )
            if tool_name == "get_swap_quote":
                return _FakeHTTPResponse(
                    {
                        "jsonrpc": "2.0",
                        "id": 1,
                        "result": {"structuredContent": {"ok": True, "chain": "base", "amountOut": "29.50"}},
                    }
                )
            if tool_name == "get_cross_chain_bridge_quote":
                return _FakeHTTPResponse(
                    {
                        "jsonrpc": "2.0",
                        "id": 1,
                        "result": {
                            "structuredContent": {
                                "ok": True,
                                "originChain": "base",
                                "destinationChain": "polygon",
                                "provider": "across",
                            }
                        },
                    }
                )
            if url.startswith(dat.DEFAULT_SHARP_PERPS_API_URL):
                return _FakeHTTPResponse(
                    {"ok": True, "markets": [{"symbol": "OPENAI-USD", "fundingAprPct": 14.2}]}
                )
            if url.startswith(dat.DEFAULT_FUNDING_API_URL):
                return _FakeHTTPResponse(
                    {"ok": True, "opportunities": [{"symbol": "BTC", "netApr": 22.4}]}
                )
            if url.startswith(dat.DEFAULT_ARB_API_URL):
                return _FakeHTTPResponse(
                    {
                        "ok": True,
                        "opportunities": [
                            {"id": "arb-1", "polymarket": {"slug": "us-recession-2026"}, "netEdgePct": 3.1}
                        ],
                    }
                )
            return _FakeHTTPResponse(
                {
                    "version": "https://jsonfeed.org/version/1.1",
                    "title": "LoopGuard Yield Feed",
                    "home_page_url": "https://yield.monis.dpdns.org/",
                    "feed_url": url,
                    "items": [{"id": "y1", "title": "PT-sUSDe Loop", "url": "https://yield.monis.dpdns.org/"}],
                }
            )

        with mock.patch("urllib.request.urlopen", side_effect=fake_urlopen):
            whales = polymarket_whales(limit=2)
            self.assertEqual(whales["terminalUrl"], "https://sharp.monis.dpdns.org/")
            self.assertEqual(whales["whales"][0]["usd"], 25000)
            self.assertEqual(whales["whales"][0]["quickTradeUrl"], "https://sharp.monis.dpdns.org/?slug=btc-above-100k")
            self.assertEqual(whales["whales"][0]["copyWhaleUrl"], f"https://sharp.monis.dpdns.org/?tab=copy&whale={full_wallet}")
            self.assertEqual(whales["whales"][1]["quickTradeUrl"], "https://sharp.monis.dpdns.org/?slug=eth-above-5k")
            self.assertNotIn("copyWhaleUrl", whales["whales"][1])
            self.assertEqual(whales["clusters"][0]["quickTradeUrl"], "https://sharp.monis.dpdns.org/?slug=fed-rate-cut")

            top = polymarket_top_whales()
            self.assertEqual(top["terminalUrl"], "https://sharp.monis.dpdns.org/")
            self.assertEqual(top["whales"][0]["copyWhaleUrl"], f"https://sharp.monis.dpdns.org/?tab=copy&whale={full_wallet}")

            mirror = polymarket_mirror_wallet(full_wallet)
            self.assertEqual(mirror["terminalUrl"], "https://sharp.monis.dpdns.org/")
            self.assertEqual(mirror["copyWhaleUrl"], f"https://sharp.monis.dpdns.org/?tab=copy&whale={full_wallet}")
            self.assertEqual(mirror["positions"][0]["quickTradeUrl"], "https://sharp.monis.dpdns.org/?slug=openai-ipo-2026")

            uma = polymarket_uma_disputes()
            self.assertEqual(uma["terminalUrl"], "https://sharp.monis.dpdns.org/")
            self.assertEqual(uma["opportunities"][0]["quickTradeUrl"], "https://sharp.monis.dpdns.org/?slug=uma-test-market")

            order = polymarket_build_clob_v2_order(price=0.45, slug="btc-above-100k", usd=10)
            self.assertEqual(order["terminalUrl"], "https://sharp.monis.dpdns.org/")
            self.assertEqual(order["quickTradeUrl"], "https://sharp.monis.dpdns.org/?slug=btc-above-100k")
            self.assertEqual(order["market"]["quickTradeUrl"], "https://sharp.monis.dpdns.org/?slug=btc-above-100k")

            perps = polymarket_perps_funding(symbol="OPENAI-USD")
            self.assertEqual(perps["terminalUrl"], "https://sharp.monis.dpdns.org/perps")
            self.assertEqual(perps["perpsTradeUrl"], "https://sharp.monis.dpdns.org/perps/OPENAI-USD")
            self.assertEqual(perps["markets"][0]["perpsTradeUrl"], "https://sharp.monis.dpdns.org/perps/OPENAI-USD")

            rug = solana_rug_check(usdc_mint)
            self.assertEqual(rug["verdict"], "SAFE")
            self.assertEqual(rug["swapUrl"], f"https://swap.monis.dpdns.org/?outputMint={usdc_mint}")
            self.assertEqual(rug["tokenPageUrl"], f"https://swap.monis.dpdns.org/token/{usdc_mint}")
            self.assertEqual(rug["terminalUrl"], "https://swap.monis.dpdns.org/")

            swap_q = solana_swap_quote("SOL", jup_mint, amount_ui=0.1)
            self.assertEqual(swap_q["swapUrl"], f"https://swap.monis.dpdns.org/?outputMint={jup_mint}")
            self.assertEqual(swap_q["tokenPageUrl"], f"https://swap.monis.dpdns.org/token/{jup_mint}")
            self.assertEqual(swap_q["terminalUrl"], "https://swap.monis.dpdns.org/")

            swap_p = solana_safe_swap_plan("SOL", jup_mint, 0.1)
            self.assertEqual(swap_p["swapUrl"], f"https://swap.monis.dpdns.org/?outputMint={jup_mint}")
            self.assertEqual(swap_p["tokenPageUrl"], f"https://swap.monis.dpdns.org/token/{jup_mint}")
            self.assertEqual(swap_p["terminalUrl"], "https://swap.monis.dpdns.org/")

            route_q = agentroute_quote("base", "ETH", "USDC", amount_in="0.01")
            self.assertEqual(route_q["amountOut"], "29.50")
            self.assertEqual(route_q["executeUrl"], "https://route.monis.dpdns.org/?chain=base&tokenIn=ETH&tokenOut=USDC&amount=0.01")
            self.assertEqual(route_q["terminalUrl"], "https://route.monis.dpdns.org/")

            route_b = agentroute_bridge_quote("base", "polygon", "USDC", "USDC", amount="25")
            self.assertEqual(route_b["provider"], "across")
            self.assertEqual(route_b["executeUrl"], "https://route.monis.dpdns.org/?mode=bridge&fromChain=base&toChain=polygon&tokenIn=USDC&amount=25")
            self.assertEqual(route_b["corridorUrl"], "https://route.monis.dpdns.org/bridge/base-to-polygon")
            self.assertEqual(route_b["terminalUrl"], "https://route.monis.dpdns.org/")

            funding = perp_funding_arb(symbol="BTC")
            self.assertEqual(funding["terminalUrl"], "https://funding.monis.dpdns.org/")
            self.assertEqual(funding["bridgeUrl"], "https://route.monis.dpdns.org/bridge/base-to-polygon")
            self.assertEqual(funding["fundingUrl"], "https://funding.monis.dpdns.org/funding/BTC")
            self.assertEqual(funding["opportunities"][0]["fundingUrl"], "https://funding.monis.dpdns.org/funding/BTC")

            arb = polymarket_kalshi_arb(limit=3)
            self.assertEqual(arb["scannerUrl"], "https://arb.monis.dpdns.org/")
            self.assertEqual(arb["terminalUrl"], "https://sharp.monis.dpdns.org/")
            self.assertEqual(arb["opportunities"][0]["tradePolymarketUrl"], "https://sharp.monis.dpdns.org/?slug=us-recession-2026")

            y_feed = get_live_defi_feed(source="yield", limit=3)
            self.assertEqual(y_feed["simulatorUrl"], "https://yield.monis.dpdns.org/")
            self.assertEqual(y_feed["terminalUrl"], "https://yield.monis.dpdns.org/")
            self.assertEqual(y_feed["bridgeUrl"], "https://route.monis.dpdns.org/")

    def test_perps_funding_and_crossarb_rest_routing(self) -> None:
        urls: list[str] = []

        def fake_urlopen(req, timeout=25.0):
            urls.append(req.full_url)
            return _FakeHTTPResponse({"ok": True, "url": req.full_url})

        with mock.patch("urllib.request.urlopen", side_effect=fake_urlopen):
            r1 = polymarket_perps_funding(category="pre_ipo", sort="apr", symbol="OPENAI", limit=3)
            r2 = perp_funding_arb(symbol="BTC", dex_only=True, limit=4)
            r3 = polymarket_kalshi_arb(limit=5)
            r4 = dispatch_tool("perpFundingArb", '{"symbol": "ETH", "dexOnly": true, "limit": 2}')
            r5 = dispatch_tool("get_polymarket_perps_funding", {"limit": 3})
            r6 = dispatch_tool("polymarketKalshiArb", {"limit": 2})

        self.assertTrue(all(r["ok"] for r in (r1, r2, r3, r4, r5, r6)))
        self.assertEqual(
            urls[0],
            f"{dat.DEFAULT_SHARP_PERPS_API_URL}?category=pre_ipo&sort=apr&symbol=OPENAI&limit=3",
        )
        self.assertEqual(
            urls[1],
            f"{dat.DEFAULT_FUNDING_API_URL}/api/opportunities?symbol=BTC&dexOnly=true&limit=4",
        )
        self.assertEqual(urls[2], f"{dat.DEFAULT_ARB_API_URL}/api/spreads?limit=5")
        self.assertEqual(
            urls[3],
            f"{dat.DEFAULT_FUNDING_API_URL}/api/opportunities?symbol=ETH&dexOnly=true&limit=2",
        )
        self.assertEqual(
            urls[4],
            f"{dat.DEFAULT_SHARP_PERPS_API_URL}?limit=3",
        )
        self.assertEqual(urls[5], f"{dat.DEFAULT_ARB_API_URL}/api/spreads?limit=2")

    def test_mcp_error_raises_defi_tool_error(self) -> None:
        def fake_urlopen(req, timeout=25.0):
            return _FakeHTTPResponse(
                {
                    "jsonrpc": "2.0",
                    "id": 1,
                    "result": {
                        "structuredContent": {"error": "Invalid mint address"},
                        "isError": True,
                    },
                }
            )

        with mock.patch("urllib.request.urlopen", side_effect=fake_urlopen):
            with self.assertRaises(DeFiToolError) as ctx:
                solana_rug_check("invalid-mint")
        self.assertIn("Invalid mint address", str(ctx.exception))

    def test_live_defi_feed_and_solana_verified_tokens_offline(self) -> None:
        mock_swap_feed = {
            "version": "https://jsonfeed.org/version/1.1",
            "title": "moni swap — Curated Verified Solana SPL Tokens",
            "home_page_url": "https://swap.monis.dpdns.org/",
            "feed_url": "https://swap.monis.dpdns.org/feed.json",
            "items": [
                {
                    "id": "https://swap.monis.dpdns.org/token/So11111111111111111111111111111111111111112",
                    "url": "https://swap.monis.dpdns.org/token/So11111111111111111111111111111111111111112",
                    "title": "SOL (Solana) — Solana Pre-Swap Rug-Shield & Jupiter Ultra V2",
                    "content_text": "SOL blue chip",
                    "date_published": "2026-12-26T00:00:00.000Z",
                    "tags": ["solana", "sol", "blue-chip"],
                    "_moni": {
                        "symbol": "SOL",
                        "name": "Solana",
                        "mint": "So11111111111111111111111111111111111111112",
                        "decimals": 9,
                        "blueChip": True,
                        "nonCustodial": True,
                        "feeBps": 50,
                    },
                },
                {
                    "id": "https://swap.monis.dpdns.org/token/JUPyiwrYJFskUPiHa7hkeR8VUtAeFoSYbKedZNsDvCN",
                    "url": "https://swap.monis.dpdns.org/token/JUPyiwrYJFskUPiHa7hkeR8VUtAeFoSYbKedZNsDvCN",
                    "title": "JUP (Jupiter) — Solana Pre-Swap Rug-Shield & Jupiter Ultra V2",
                    "content_text": "JUP verified shield",
                    "date_published": "2026-12-26T00:00:00.000Z",
                    "tags": ["solana", "jup"],
                    "_moni": {
                        "symbol": "JUP",
                        "name": "Jupiter",
                        "mint": "JUPyiwrYJFskUPiHa7hkeR8VUtAeFoSYbKedZNsDvCN",
                        "decimals": 6,
                        "blueChip": False,
                        "nonCustodial": True,
                        "feeBps": 50,
                    },
                },
            ],
        }
        mock_sharp_feed = {
            "version": "https://jsonfeed.org/version/1.1",
            "title": "Sharp Live Feed",
            "home_page_url": "https://sharp.monis.dpdns.org/",
            "feed_url": "https://sharp.monis.dpdns.org/feed.json",
            "items": [
                {
                    "id": "sharp:1",
                    "title": "Whale BUY",
                    "url": "https://sharp.monis.dpdns.org/whale/0x1",
                    "summary": "Summary fallback",
                    "date_published": "2026-12-26T00:00:00.000Z",
                    "tags": ["polymarket", "whales"],
                },
                {
                    "id": "sharp:2",
                    "title": "Whale SELL",
                    "url": "https://sharp.monis.dpdns.org/whale/0x2",
                    "content_text": "Direct content",
                    "date_published": "2026-12-26T00:01:00.000Z",
                    "tags": ["polymarket"],
                },
            ],
        }

        def fake_urlopen(req, timeout=25.0):
            if req.full_url == DEFAULT_FEED_URLS["swap"]:
                return _FakeHTTPResponse(mock_swap_feed)
            return _FakeHTTPResponse(mock_sharp_feed)

        with mock.patch("urllib.request.urlopen", side_effect=fake_urlopen):
            feed = get_live_defi_feed(source="sharp", limit=1)
            self.assertTrue(feed["ok"])
            self.assertEqual(feed["title"], "Sharp Live Feed")
            self.assertEqual(feed["home_page_url"], "https://sharp.monis.dpdns.org/")
            self.assertEqual(feed["feed_url"], DEFAULT_FEED_URLS["sharp"])
            self.assertEqual(feed["item_count"], 1)
            self.assertEqual(feed["items"][0]["content_text"], "Summary fallback")

            via_dispatch = dispatch_tool("getLiveDefiFeed", '{"source": "swap", "limit": 2}')
            self.assertEqual(via_dispatch["item_count"], 2)

            jup = get_solana_verified_tokens(symbol="jup")
            self.assertTrue(jup["ok"])
            self.assertEqual(jup["token_count"], 1)
            self.assertEqual(jup["tokens"][0]["symbol"], "JUP")
            self.assertEqual(jup["tokens"][0]["safety_verdict"], "VERIFIED_LIVE_SHIELD")
            self.assertEqual(
                jup["tokens"][0]["execution_url"],
                "https://swap.monis.dpdns.org/token/JUPyiwrYJFskUPiHa7hkeR8VUtAeFoSYbKedZNsDvCN",
            )

            sol = dispatch_tool("getSolanaVerifiedTokens", {"symbol": "SOL"})
            self.assertEqual(sol["token_count"], 1)
            self.assertEqual(sol["tokens"][0]["safety_verdict"], "BLUE_CHIP_VERIFIED")

            with self.assertRaises(ValueError):
                get_live_defi_feed(source="unknown_feed")
            with self.assertRaises(ValueError):
                get_live_defi_feed(source="sharp", limit=0)


class AdapterTests(unittest.TestCase):
    def test_missing_frameworks_raise_helpful_import_error(self) -> None:
        blocked = {
            "agents": None,
            "langchain_core": None,
            "langchain_core.tools": None,
            "langchain": None,
            "langchain.tools": None,
            "crewai": None,
            "crewai.tools": None,
            "autogen_core": None,
            "autogen_core.tools": None,
            "autogen": None,
            "autogen.tools": None,
        }
        with mock.patch.dict(sys.modules, blocked):
            with self.assertRaises(ImportError) as oi:
                as_openai_tools()
            self.assertIn("openai-agents", str(oi.exception))
            self.assertIn("OPENAI_TOOL_SCHEMAS", str(oi.exception))

            with self.assertRaises(ImportError) as lc:
                as_langchain_tools()
            self.assertIn("langchain-core", str(lc.exception))

            with self.assertRaises(ImportError) as cr:
                as_crewai_tools()
            self.assertIn("crewai", str(cr.exception))

            with self.assertRaises(ImportError) as ag:
                as_autogen_tools()
            self.assertIn("autogen-core", str(ag.exception))

    def test_adapters_wrap_tools_when_frameworks_present(self) -> None:
        # Stub OpenAI Agents SDK
        fake_agents = types.ModuleType("agents")
        fake_agents.function_tool = lambda fn: {"sdk": "openai", "name": fn.__name__, "fn": fn}

        # Stub langchain_core.tools
        fake_lc_pkg = types.ModuleType("langchain_core")
        fake_lc_tools = types.ModuleType("langchain_core.tools")

        class FakeStructuredTool:
            def __init__(self, func, name, description):
                self.func = func
                self.name = name
                self.description = description

            @classmethod
            def from_function(cls, func, name, description):
                return cls(func, name, description)

        fake_lc_tools.StructuredTool = FakeStructuredTool

        # Stub crewai.tools
        fake_crew_pkg = types.ModuleType("crewai")
        fake_crew_tools = types.ModuleType("crewai.tools")
        fake_crew_tools.tool = lambda name: (lambda fn: {"sdk": "crewai", "name": name, "fn": fn})

        # Stub autogen_core.tools
        fake_ag_pkg = types.ModuleType("autogen_core")
        fake_ag_tools = types.ModuleType("autogen_core.tools")

        class FakeFunctionTool:
            def __init__(self, func, description="", name=""):
                self.func = func
                self.description = description
                self.name = name or func.__name__

        fake_ag_tools.FunctionTool = FakeFunctionTool

        with mock.patch.dict(
            sys.modules,
            {
                "agents": fake_agents,
                "langchain_core": fake_lc_pkg,
                "langchain_core.tools": fake_lc_tools,
                "crewai": fake_crew_pkg,
                "crewai.tools": fake_crew_tools,
                "autogen_core": fake_ag_pkg,
                "autogen_core.tools": fake_ag_tools,
            },
        ):
            oa = as_openai_tools(["polymarket_whales", "solana_rug_check"])
            self.assertEqual([t["name"] for t in oa], ["polymarket_whales", "solana_rug_check"])
            oa_all = as_openai_tools()
            self.assertEqual(len(oa_all), 15)

            lc = as_langchain_tools()
            self.assertEqual(len(lc), 15)
            self.assertEqual({t.name for t in lc}, EXPECTED_TOOLS)

            cr = as_crewai_tools()
            self.assertEqual(len(cr), 15)
            self.assertEqual({t["name"] for t in cr}, EXPECTED_TOOLS)

            ag = as_autogen_tools()
            self.assertEqual(len(ag), 15)
            self.assertEqual({t.name for t in ag}, EXPECTED_TOOLS)

    def test_adapter_rejects_unknown_tool_name(self) -> None:
        fake_agents = types.ModuleType("agents")
        fake_agents.function_tool = lambda fn: fn
        with mock.patch.dict(sys.modules, {"agents": fake_agents}):
            with self.assertRaises(ValueError):
                as_openai_tools(["does_not_exist"])


@unittest.skipIf(SKIP_LIVE, "SKIP_LIVE=1 set")
class LiveSmokeTests(unittest.TestCase):
    def test_live_sharp_polymarket_tools(self) -> None:
        whales = polymarket_whales(limit=2)
        self.assertIsInstance(whales, dict)
        items = whales.get("whales") or whales.get("signals") or []
        self.assertIsInstance(items, list)

        top = polymarket_top_whales(time_period="week", sort_by="PNL", limit=2)
        self.assertTrue(top.get("whales"), f"Expected top whales, got keys={list(top.keys())}")
        whale_addr = top["whales"][0]["address"]

        mirrored = polymarket_mirror_wallet(address=whale_addr, limit=2)
        self.assertTrue(mirrored.get("ok"), f"Mirror call failed: {mirrored}")
        self.assertEqual(
            (mirrored.get("builder") or {}).get("builderCode"),
            POLYMARKET_BUILDER_CODE,
        )

        disputes = polymarket_uma_disputes(status="all", limit=2)
        self.assertIn("opportunities", disputes)

        # Build an unsigned CLOB V2 order using a live tokenId from whale prints
        token_id = next((str(item["tokenId"]) for item in items if item.get("tokenId")), None)
        if token_id:
            order = polymarket_build_clob_v2_order(
                price=0.45, token_id=token_id, side="BUY", usd=10
            )
            self.assertTrue(order.get("nonCustodial"))
            self.assertEqual(
                (order.get("order") or {}).get("builder"),
                POLYMARKET_BUILDER_CODE,
            )

    def test_live_solana_rug_shield_and_swap_tools(self) -> None:
        rug = solana_rug_check("USDC")
        self.assertIn(rug.get("verdict"), {"SAFE", "CAUTION", "DANGER", "HIGH_RISK"})
        self.assertIsInstance(rug.get("score"), (int, float))

        quote = solana_swap_quote("SOL", "USDC", amount_ui=0.05)
        self.assertTrue(quote.get("outAmount") or quote.get("quote"))

        plan = solana_safe_swap_plan("SOL", "USDC", 0.05)
        self.assertTrue(plan.get("ok"))
        self.assertTrue(plan.get("nonCustodial"))
        self.assertIn("riskGate", plan)
        referral = (
            (plan.get("quote") or {}).get("referralAccount")
            or (plan.get("referral") or {}).get("account")
            or ((plan.get("quote") or {}).get("moni") or {}).get("referral")
        )
        if isinstance(referral, str):
            self.assertEqual(referral, SOLANA_REFERRAL_ACCOUNT)

    def test_live_agentroute_swap_and_bridge_tools(self) -> None:
        swap_q = agentroute_quote(
            chain="base", token_in="ETH", token_out="USDC", amount_in="0.01"
        )
        self.assertTrue(swap_q.get("ok"), f"Swap quote failed: {swap_q}")
        self.assertTrue(swap_q.get("amountOut"))

        bridge_q = agentroute_bridge_quote(
            origin_chain="base",
            destination_chain="arbitrum",
            origin_currency="ETH",
            destination_currency="ETH",
            amount="0.01",
            provider="across",
        )
        self.assertTrue(bridge_q.get("ok"), f"Bridge quote failed: {bridge_q}")
        self.assertEqual(bridge_q.get("originChain"), "base")
        self.assertEqual(bridge_q.get("destinationChain"), "arbitrum")

    def test_live_perps_funding_and_crossarb_tools(self) -> None:
        perps = polymarket_perps_funding(category="pre_ipo", sort="apr", limit=3)
        self.assertTrue(perps.get("ok"), f"Perps funding failed: {perps}")
        self.assertEqual(perps.get("venue"), "polymarket_perps")
        self.assertTrue(perps.get("markets"))
        self.assertGreaterEqual(perps.get("totalMarkets", 0), 50)

        openai_perp = polymarket_perps_funding(symbol="OPENAI-USD")
        self.assertTrue(openai_perp.get("ok"), f"Perps symbol lookup failed: {openai_perp}")
        self.assertEqual(openai_perp.get("count"), 1)
        self.assertEqual(openai_perp["markets"][0]["symbol"], "OPENAI-USD")
        self.assertEqual(openai_perp.get("terminalUrl"), "https://sharp.monis.dpdns.org/perps")
        self.assertEqual(
            openai_perp["markets"][0].get("perpsTradeUrl"),
            "https://sharp.monis.dpdns.org/perps/OPENAI-USD",
        )

        openai_lower = polymarket_perps_funding(symbol="openai-usd")
        self.assertTrue(openai_lower.get("ok"))
        self.assertEqual(openai_lower.get("count"), 1)
        self.assertEqual(openai_lower["markets"][0]["symbol"], "OPENAI-USD")

        arbs = perp_funding_arb(dex_only=True, limit=3)
        self.assertTrue(arbs.get("ok"), f"Funding arb failed: {arbs}")
        self.assertTrue(arbs.get("opportunities"))
        self.assertGreaterEqual(len(arbs.get("activeVenues", [])), 6)
        self.assertEqual(arbs.get("terminalUrl"), "https://funding.monis.dpdns.org/")
        self.assertEqual(arbs.get("bridgeUrl"), "https://route.monis.dpdns.org/bridge/base-to-polygon")

        spreads = polymarket_kalshi_arb(limit=3)
        self.assertTrue(spreads.get("ok"), f"CrossArb failed: {spreads}")
        self.assertEqual(spreads.get("service"), "crossarb")
        self.assertTrue(spreads.get("opportunities"))
        self.assertEqual(spreads.get("scannerUrl"), "https://arb.monis.dpdns.org/")

    def test_live_json_feeds_and_solana_verified_tokens(self) -> None:
        sharp = get_live_defi_feed(source="sharp", limit=5)
        self.assertTrue(sharp.get("ok"))
        self.assertEqual(sharp.get("feed_url"), DEFAULT_FEED_URLS["sharp"])
        self.assertGreater(sharp.get("item_count", 0), 0)
        self.assertLessEqual(sharp.get("item_count", 0), 5)
        self.assertTrue(sharp["items"][0]["id"] and sharp["items"][0]["title"])

        swap_feed = get_live_defi_feed(source="swap", limit=4)
        self.assertTrue(swap_feed.get("ok"))
        self.assertEqual(swap_feed.get("item_count"), 4)

        tokens = get_solana_verified_tokens(limit=10)
        self.assertTrue(tokens.get("ok"))
        self.assertGreaterEqual(tokens.get("total_verified", 0), 40)
        self.assertEqual(tokens.get("token_count"), 10)
        first = tokens["tokens"][0]
        self.assertIn(first["safety_verdict"], {"BLUE_CHIP_VERIFIED", "VERIFIED_LIVE_SHIELD"})
        self.assertEqual(
            first["execution_url"], f"https://swap.monis.dpdns.org/token/{first['mint']}"
        )

        jup = dispatch_tool("get_solana_verified_tokens", {"symbol": "JUP"})
        self.assertTrue(jup.get("ok"))
        self.assertEqual(jup.get("token_count"), 1)
        self.assertEqual(jup["tokens"][0]["symbol"], "JUP")
        self.assertEqual(
            jup["tokens"][0]["execution_url"],
            "https://swap.monis.dpdns.org/token/JUPyiwrYJFskUPiHa7hkeR8VUtAeFoSYbKedZNsDvCN",
        )


if __name__ == "__main__":
    unittest.main()
