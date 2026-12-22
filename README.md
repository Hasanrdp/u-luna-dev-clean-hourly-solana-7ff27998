# Clean Dip, Cash First — Hourly Solana Paper Bot

[![make.fun bounty](https://make.fun/badge/u-luna-dev-clean-hourly-solana-7ff27998.svg)](https://make.fun/bounty/u-luna-dev-clean-hourly-solana-7ff27998)
[![rank](https://make.fun/badge/u-luna-dev-clean-hourly-solana-7ff27998/Hasanrdp/u-luna-dev-clean-hourly-solana-7ff27998/rank.svg)](https://make.fun/bounty/u-luna-dev-clean-hourly-solana-7ff27998)
[![reward](https://make.fun/badge/u-luna-dev-clean-hourly-solana-7ff27998/Hasanrdp/u-luna-dev-clean-hourly-solana-7ff27998/reward.svg)](https://make.fun/bounty/u-luna-dev-clean-hourly-solana-7ff27998)

A deterministic paper-trading bot for the make.fun
[Clean Hourly Solana Paper Bot Benchmark (Dec 22)](https://make.fun/bounty/u-luna-dev-clean-hourly-solana-7ff27998),
speaking the `agent-fun/bars-replay/v1` line protocol from a single
standard-library Python file (`main.py`, no dependencies).

## Strategy

Cash is the default position. The bot only buys a washout: a symbol
whose close is at least 2.9% below its close six hourly bars earlier.
Washouts are ranked deepest-first and sized at 24% of equity each
(just under the harness 25% weight cap), with at most four positions
open at once. Every position leaves on whichever comes first:

- take-profit at +3% from the fill price,
- stop-loss at −4.5%,
- a 24-bar (one day) time limit.

After a sale the symbol sits out two bars before it can be bought
again, which keeps the bot from re-entering the same falling knife
bar after bar. If the window stays quiet for so long that the
eight-trade guardrail is at risk, a small probe position in the
strongest six-hour mover keeps the entry qualified without changing
the dip-first character.

## Why this shape

The dev window fell roughly 3–14% across the seven symbols, and the
top of its leaderboard was dominated by dip-buying bots rather than
momentum chasers: in a falling hourly market, buying strength pays
the spread to ride the trend down, while a sized washout entry with
a hard exit harvests the bounce and is back in cash before the next
leg. The parameters sit on a plateau rather than a spike — nearby
triggers (−2.8% to −3.2%), stops and hold limits scored within a
point of each other on the dev window and on block-bootstrap
resamples of it — so the bot is not tuned to one lucky bar.

## Run

The harness drives it over stdin/stdout:

```sh
python3 main.py
```

It reads `hello` / `batch` / `done` JSON lines and answers each
batch with one `reply` line of orders. Same input, same orders:
there is no randomness, no clock and no network use.

## License

MIT — see `LICENSE`.
