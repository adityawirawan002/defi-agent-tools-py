"""OpenAI function calling example using zero-dependency schemas & dispatcher.

Runs out of the box with zero third-party packages. When `OPENAI_API_KEY` and
the `openai` SDK are present, executes a real Chat Completions tool-call loop;
otherwise demonstrates local tool dispatch directly against live DeFi rails.
"""

from __future__ import annotations

import json
import os

from defi_agent_tools import OPENAI_TOOL_SCHEMAS, dispatch_tool


def run_zero_dep_demo() -> None:
    print(f"Loaded {len(OPENAI_TOOL_SCHEMAS)} OpenAI function-calling schemas.")
    sample_calls = [
        ("polymarket_top_whales", '{"time_period": "week", "limit": 3}'),
        ("solana_rug_check", '{"mint": "USDC"}'),
        (
            "agentroute_quote",
            '{"chain": "base", "token_in": "ETH", "token_out": "USDC", "amount_in": "0.01"}',
        ),
    ]
    for name, raw_args in sample_calls:
        result = dispatch_tool(name, raw_args)
        print(f"\n=== {name} ===")
        print(json.dumps(result, indent=2)[:700])


def run_live_openai_loop() -> None:
    from openai import OpenAI  # type: ignore[import-not-found]

    client = OpenAI()
    messages = [
        {
            "role": "user",
            "content": (
                "Check if Solana USDC is safe via Rug-Shield and quote swapping "
                "0.05 SOL to USDC, then list the top 3 Polymarket whales this week."
            ),
        }
    ]
    resp = client.chat.completions.create(
        model=os.environ.get("OPENAI_MODEL", "gpt-4.1-mini"),
        messages=messages,
        tools=OPENAI_TOOL_SCHEMAS,
    )
    msg = resp.choices[0].message
    messages.append(msg)
    for call in msg.tool_calls or []:
        tool_result = dispatch_tool(call.function.name, call.function.arguments)
        messages.append(
            {
                "role": "tool",
                "tool_call_id": call.id,
                "content": json.dumps(tool_result),
            }
        )
    final = client.chat.completions.create(
        model=os.environ.get("OPENAI_MODEL", "gpt-4.1-mini"),
        messages=messages,
    )
    print(final.choices[0].message.content)


if __name__ == "__main__":
    if os.environ.get("OPENAI_API_KEY"):
        try:
            run_live_openai_loop()
        except ImportError:
            print("`openai` package not installed; running zero-dependency dispatch demo.")
            run_zero_dep_demo()
    else:
        run_zero_dep_demo()
