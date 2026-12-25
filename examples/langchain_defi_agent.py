"""LangChain DeFi agent example using `as_langchain_tools()`.

Install optional LangChain dependencies to bind with a chat model:
    pip install 'defi-agent-tools[langchain]' langchain-openai
"""

from __future__ import annotations

import os

from defi_agent_tools import as_langchain_tools


def main() -> None:
    tools = as_langchain_tools(
        [
            "polymarket_whales",
            "polymarket_top_whales",
            "solana_safe_swap_plan",
            "agentroute_bridge_quote",
        ]
    )
    print("Registered LangChain tools:", [t.name for t in tools])

    if not os.environ.get("OPENAI_API_KEY"):
        print("Set OPENAI_API_KEY (and install langchain-openai) to run an LLM loop.")
        return

    from langchain_openai import ChatOpenAI  # type: ignore[import-not-found]

    llm = ChatOpenAI(model=os.environ.get("OPENAI_MODEL", "gpt-4.1-mini")).bind_tools(
        tools
    )
    response = llm.invoke(
        "Run a Solana safe swap plan for 0.1 SOL to USDC and show top 3 Polymarket whales."
    )
    print(response)


if __name__ == "__main__":
    main()
