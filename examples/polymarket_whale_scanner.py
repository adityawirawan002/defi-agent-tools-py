"""Zero-dependency live Polymarket whale scanner & CLOB V2 dry-run order builder.

Fetches:
1. Top weekly profitable Polymarket whales
2. Recent high-notional whale prints
3. Active UMA Optimistic Oracle disputes
4. An unsigned non-custodial CLOB V2 EIP-712 order payload (dry-run only)
"""

from __future__ import annotations

from defi_agent_tools import (
    polymarket_build_clob_v2_order,
    polymarket_top_whales,
    polymarket_uma_disputes,
    polymarket_whales,
)


def main() -> None:
    top = polymarket_top_whales(time_period="week", sort_by="PNL", limit=5)
    print("=== Top 5 Polymarket Whales (7d PnL) ===")
    for w in top.get("whales", [])[:5]:
        print(
            f"  #{w.get('rank')} {w.get('name') or w.get('shortAddress')} "
            f"PnL=${w.get('pnlUsd', 0):,.2f} Vol=${w.get('volumeUsd', 0):,.0f}"
        )

    prints = polymarket_whales(min_usd=1000, limit=5)
    whales = prints.get("whales") or prints.get("signals") or []
    print(f"\n=== Recent Whale Prints ({len(whales)} returned) ===")
    sample_token_id = None
    for item in whales[:5]:
        question = (item.get("market") or {}).get("question") or item.get("slug")
        print(
            f"  {item.get('side')} {item.get('outcome')} @ {item.get('price')} | {question}"
        )
        if not sample_token_id and item.get("tokenId"):
            sample_token_id = str(item["tokenId"])

    disputes = polymarket_uma_disputes(status="all", limit=3)
    opps = disputes.get("opportunities") or []
    print(f"\n=== Active UMA Disputes ({len(opps)} returned) ===")
    for opp in opps[:3]:
        print(f"  [{opp.get('status')}] {opp.get('question') or opp.get('slug')}")

    if sample_token_id:
        order = polymarket_build_clob_v2_order(
            token_id=sample_token_id,
            side="BUY",
            price=0.45,
            usd=10,
            order_type="GTC",
        )
        print("\n=== Unsigned CLOB V2 Order (Non-Custodial Dry-Run) ===")
        print("  builder:", (order.get("order") or {}).get("builder"))
        print("  amounts:", order.get("amounts"))


if __name__ == "__main__":
    main()
