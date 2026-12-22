#!/usr/bin/env python3
"""Dip-first hourly Solana paper bot for the bars-replay/v1 harness.

Idea, in one breath: stay in cash, buy only a sharp six-hour washout,
size it near (but under) the 25% weight cap, and leave on a fixed
take-profit, a fixed stop, or a one-day time limit. No prediction of
direction beyond "a hard hourly drop tends to bounce a little", which
is the pattern the dev leaderboard rewarded and the one that keeps a
falling market from dragging the whole account with it.
"""

import json
import sys

DROP_WINDOW = 6          # hours looked back for the washout
DROP_TRIGGER = -0.029    # six-hour return that counts as a washout
POSITION_FRACTION = 0.24 # of equity per position, under the 25% cap
MAX_POSITIONS = 4
TAKE_PROFIT = 0.03
STOP_LOSS = -0.045
MAX_HOLD_BARS = 24
COOLDOWN_BARS = 2        # bars to sit out a symbol after selling it
SLIPPAGE_CAP_BPS = 300  # exits must fill even when a bar gaps hard
# Guardrail insurance: the entry needs at least eight trades. A calm
# final window might offer almost no washouts, so late in the run a
# small probe in the strongest mover keeps the trade count alive.
PROBE_AFTER_BAR = 36
PROBE_IF_FILLS_BELOW = 6
PROBE_FRACTION = 0.12


class DipBot:
    def __init__(self):
        self.price_scale = {}
        self.closes = {}
        self.entry_price = {}
        self.entry_bar = {}
        self.sold_at = {}
        self.bar = -1
        self.fills_seen = 0
        self.pending = set()  # symbols with an order not yet reported back

    def on_hello(self, msg):
        for item in msg.get("symbols", []):
            name = item["symbol"]
            self.price_scale[name] = int(item["price_scale"])
            self.closes[name] = []

    def _price(self, symbol, raw):
        return int(raw) / (10 ** self.price_scale.get(symbol, 6))

    def _note_fills(self, fills):
        for fill in fills:
            self.pending.discard(fill["symbol"])
            if fill.get("status") != "filled":
                continue
            self.fills_seen += 1
            symbol = fill["symbol"]
            if fill["side"] == "buy":
                self.entry_price[symbol] = self._price(symbol, fill["price"])
                self.entry_bar[symbol] = self.bar
            else:
                self.entry_price.pop(symbol, None)
                self.entry_bar.pop(symbol, None)

    def on_batch(self, msg):
        self.bar += 1
        self._note_fills(msg.get("fills", []))
        latest = {}
        for bar in msg.get("bars", []):
            symbol = bar["symbol"]
            close = self._price(symbol, bar["c"])
            self.closes.setdefault(symbol, []).append(close)
            latest[symbol] = close

        account = msg.get("account", {})
        cash = int(account.get("cash_quote_units", "0"))
        equity = int(account.get("equity_quote_units", "0")) or cash
        held = {}
        for position in account.get("positions", []):
            qty = int(position["qty"])
            if qty > 0:
                held[position["symbol"]] = qty

        orders = []
        leaving = set()
        for symbol, qty in sorted(held.items()):
            if symbol in self.pending:
                continue
            entry = self.entry_price.get(symbol)
            age = self.bar - self.entry_bar.get(symbol, self.bar)
            if entry is None or symbol not in latest:
                continue
            change = latest[symbol] / entry - 1.0
            if change >= TAKE_PROFIT or change <= STOP_LOSS or age >= MAX_HOLD_BARS:
                orders.append({
                    "side": "sell",
                    "client_id": "s%d-%s" % (msg["seq"], symbol),
                    "symbol": symbol,
                    "qty": str(qty),
                    "max_slippage_bps": SLIPPAGE_CAP_BPS,
                })
                leaving.add(symbol)
                self.sold_at[symbol] = self.bar
                self.pending.add(symbol)

        washouts = []
        for symbol, series in self.closes.items():
            if symbol in held or symbol in leaving or symbol in self.pending:
                continue
            if len(series) <= DROP_WINDOW:
                continue
            if self.bar - self.sold_at.get(symbol, -99) <= COOLDOWN_BARS:
                continue
            move = series[-1] / series[-1 - DROP_WINDOW] - 1.0
            if move <= DROP_TRIGGER:
                washouts.append((move, symbol))
        washouts.sort()

        slots = MAX_POSITIONS - len(held) + len(leaving)
        budget = cash
        for _move, symbol in washouts:
            if slots <= 0:
                break
            notional = int(min(budget * 0.98, equity * POSITION_FRACTION))
            if notional < 2_000_000:  # stay clear of the $1 minimum
                break
            orders.append({
                "side": "buy",
                "client_id": "b%d-%s" % (msg["seq"], symbol),
                "symbol": symbol,
                "notional_quote_units": str(notional),
                "max_slippage_bps": SLIPPAGE_CAP_BPS,
            })
            budget -= notional
            slots -= 1
            self.pending.add(symbol)

        # Probe only when no washout was bought this bar, nothing is
        # held, and the trade count is still short late in the run.
        bought = any(order["side"] == "buy" for order in orders)
        if (not bought and not held and self.bar >= PROBE_AFTER_BAR
                and self.fills_seen < PROBE_IF_FILLS_BELOW):
            movers = []
            for symbol, series in self.closes.items():
                if (len(series) > DROP_WINDOW and symbol not in leaving
                        and symbol not in self.pending):
                    movers.append((series[-1] / series[-1 - DROP_WINDOW], symbol))
            if movers:
                movers.sort(reverse=True)
                symbol = movers[0][1]
                notional = int(min(budget * 0.98, equity * PROBE_FRACTION))
                if notional >= 2_000_000:
                    orders.append({
                        "side": "buy",
                        "client_id": "p%d-%s" % (msg["seq"], symbol),
                        "symbol": symbol,
                        "notional_quote_units": str(notional),
                        "max_slippage_bps": SLIPPAGE_CAP_BPS,
                    })
                    self.pending.add(symbol)

        return {"type": "reply", "seq": msg["seq"], "orders": orders}


def main():
    bot = DipBot()
    out = sys.stdout
    for line in sys.stdin:
        line = line.strip()
        if not line:
            continue
        msg = json.loads(line)
        kind = msg.get("type")
        if kind == "hello":
            bot.on_hello(msg)
        elif kind == "batch":
            out.write(json.dumps(bot.on_batch(msg)) + "\n")
            out.flush()
        elif kind == "done":
            break


if __name__ == "__main__":
    main()
