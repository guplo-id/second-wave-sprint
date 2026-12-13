"""Second-wave momentum paper bot for the pump.fun 6h sprint.

Most fresh mints die in their first minutes, so this bot never buys a
launch. It waits until a coin has survived at least 25 trades with its
curve price above where it started, then takes one 0.08 SOL position.
Winners are sold into strength at +90%; losers are cut at -35% so one
rug cannot eat the sprint. Paper money only.
"""

import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "vendor"))

import makefun_bot  # noqa: E402

STAKE = makefun_bot.LAMPORTS_PER_SOL * 8 // 100
MIN_TRADES = 25  # proof a second wave exists
TAKE_PROFIT = 1.90
STOP_LOSS = 0.65

seen_price = {}
bought = set()
sold = set()


def price(curve):
    if curve.virtual_token_reserves <= 0:
        return 0.0
    return curve.virtual_quote_reserves / curve.virtual_token_reserves


def on_batch(state, batch):
    caps = state.hello["caps"]
    tx = state.tx_fee_lamports()
    free = state.free_cash_lamports()
    slots = caps["max_open_positions"] - state.committed_position_count()
    orders = []

    # Exits first: bank strength, cut damage.
    for mint, holding in list(state.positions.items()):
        if mint in sold or holding.token_amount <= 0:
            continue
        curve = state.curves.get(mint)
        if curve is None or curve.complete:
            continue
        value = price(curve) * holding.token_amount
        if holding.cost_lamports and (
            value >= holding.cost_lamports * TAKE_PROFIT
            or value <= holding.cost_lamports * STOP_LOSS
        ):
            if len(orders) < caps["max_orders_per_batch"]:
                orders.append({
                    "side": "sell",
                    "mint": mint,
                    "token_amount": holding.token_amount,
                    "max_slippage_bps": 3000,
                })
                sold.add(mint)

    # Entries: only coins that already proved a second wave exists.
    for event in batch["events"]:
        mint = event["mint"]
        curve = state.curves.get(mint)
        if curve is None or curve.complete:
            continue
        p = price(curve)
        if mint not in seen_price and p > 0:
            seen_price[mint] = p
        if mint in bought or mint in state.positions:
            continue
        if curve.trades < MIN_TRADES or p <= seen_price.get(mint, p):
            continue
        cap = state.max_buy_lamports(mint)
        amount = min(cap, STAKE)
        if amount < makefun_bot.LAMPORTS_PER_SOL // 100:
            continue
        if len(orders) >= caps["max_orders_per_batch"] or slots <= 0:
            continue
        if free < amount + tx:
            continue
        orders.append({
            "side": "buy",
            "mint": mint,
            "quote_lamports": amount,
            "max_slippage_bps": 3000,
        })
        bought.add(mint)
        free -= amount + tx
        slots -= 1
    return orders


if __name__ == "__main__":
    makefun_bot.run(on_batch)
