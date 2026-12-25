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
    OPENAI_TOOL_SCHEMAS,
    POLYMARKET_BUILDER_CODE,
    SOLANA_REFERRAL_ACCOUNT,
    TOOL_FUNCTIONS,
    TOOL_SPECS,
    DeFiToolError,
    agentroute_bridge_quote,
    agentroute_quote,
    as_crewai_tools,
    as_langchain_tools,
    as_openai_tools,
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
    def test_all_thirteen_tools_registered_and_schemas_valid(self) -> None:
        self.assertEqual(set(TOOL_FUNCTIONS.keys()), EXPECTED_TOOLS)
        self.assertEqual(len(TOOL_SPECS), 13)
        self.assertEqual(len(OPENAI_TOOL_SCHEMAS), 13)
        self.assertEqual(len(ANTHROPIC_TOOL_SCHEMAS), 13)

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

        with mock.patch.dict(
            sys.modules,
            {
                "agents": fake_agents,
                "langchain_core": fake_lc_pkg,
                "langchain_core.tools": fake_lc_tools,
                "crewai": fake_crew_pkg,
                "crewai.tools": fake_crew_tools,
            },
        ):
            oa = as_openai_tools(["polymarket_whales", "solana_rug_check"])
            self.assertEqual([t["name"] for t in oa], ["polymarket_whales", "solana_rug_check"])

            lc = as_langchain_tools()
            self.assertEqual(len(lc), 13)
            self.assertEqual({t.name for t in lc}, EXPECTED_TOOLS)

            cr = as_crewai_tools(["agentroute_quote"])
            self.assertEqual(len(cr), 1)
            self.assertEqual(cr[0]["name"], "agentroute_quote")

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

        openai_lower = polymarket_perps_funding(symbol="openai-usd")
        self.assertTrue(openai_lower.get("ok"))
        self.assertEqual(openai_lower.get("count"), 1)
        self.assertEqual(openai_lower["markets"][0]["symbol"], "OPENAI-USD")

        arbs = perp_funding_arb(dex_only=True, limit=3)
        self.assertTrue(arbs.get("ok"), f"Funding arb failed: {arbs}")
        self.assertTrue(arbs.get("opportunities"))
        self.assertGreaterEqual(len(arbs.get("activeVenues", [])), 6)

        spreads = polymarket_kalshi_arb(limit=3)
        self.assertTrue(spreads.get("ok"), f"CrossArb failed: {spreads}")
        self.assertEqual(spreads.get("service"), "crossarb")
        self.assertTrue(spreads.get("opportunities"))


if __name__ == "__main__":
    unittest.main()
