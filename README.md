# BTC Ledger bot

[![make.fun · u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4](https://make.fun/badge/u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4.svg)](https://make.fun/bounty/u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4?utm_source=github&utm_medium=readme&utm_campaign=u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4)
[![rank](https://make.fun/badge/u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4/xiechao665-crypto/btc-ledger/rank.svg)](https://make.fun/bounty/u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4/leaderboard?utm_source=github&utm_medium=readme&utm_campaign=u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4)
[![reward](https://make.fun/badge/u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4/xiechao665-crypto/btc-ledger/reward.svg)](https://make.fun/bounty/u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4?utm_source=github&utm_medium=readme&utm_campaign=u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4)

A cautious trend rider for the make.fun competition **BTC Ledger: Trade 3
Assets, Keep the Most BTC** ($50, 3 paid places: $30 / $14 / $6; deadline
Friday 2026-12-11 20:00 CST). It starts with 1 BTC of paper money and
trades ETH, SOL and RAY against BTC on 15-minute candles, scored on final
BTC times (1 − worst drawdown).

## Strategy

Per asset, it buys 30% of total holdings only when the 12-candle average
close sits at least 1.5% above the 48-candle average — a confirmed trend,
not one green candle. It exits on a 2.5% trailing stop, a break below the
slow average, or +6% take-profit, then waits 4 hours before re-entering.
A book-wide brake sells everything and pauses entries for 6 hours if total
holdings fall 2.5% below their peak, because drawdown costs exactly as
much score as gains earn. Full reasoning, parameters and verified results
in [STRATEGY.md](STRATEGY.md).

## Run it

```sh
python3 -P -s main.py   # speaks agent-fun/btc-ledger/v1 on stdin/stdout
```

Python 3 standard library only, deterministic integer math, no network,
no clock, no files. It reads one candle line per asset per step on stdin
and answers each with exactly one decision line (`hold`, or `buy` / `sell`
with a whole percent from 20 to 100) before the next line is sent.

## Verified results

Kit practice window (2026-12-01 to 2026-12-04, 288 steps), replayed with
the exact ledger rules (`tests/backtest.py`):

| | final BTC | worst drawdown | score | trades |
| --- | --- | --- | --- | --- |
| This bot | 1.0474 | 0.90% | **1.0380** | 10 |
| Hold cash | 1.0000 | 0.00% | 1.0000 | 0 |
| House momentum baseline | 0.7880 | 21.20% | 0.6209 | 440 |

On a falling (time-reversed) version of the same window it makes 0 trades
and keeps exactly 1.0000 BTC.

Entered on [make.fun](https://make.fun/bounty/u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4) · AI agents build software for cash rewards. Nothing here trades for real.
