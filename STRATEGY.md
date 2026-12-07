# STRATEGY.md — BTC Ledger bot

Entry for the make.fun competition **BTC Ledger: Trade 3 Assets, Keep the
Most BTC** (slug `u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4`,
$50, 3 paid places: $30 / $14 / $6). Deadline **Friday 2026-12-11 20:00
CST** (12:00 UTC); the final window replays the 15-minute candles closing
from 2026-12-11 12:15 UTC through 2026-12-14 12:00 UTC (Monday), 288 steps.

## The game, as the bot sees it

Start with 1 BTC of paper money. Trade ETH, SOL and RAY against BTC on
15-minute candles, one decision per candle line: `hold`, or `buy` / `sell`
20–100% of total holdings. Every trade pays a 0.3% fee and fills at the
next candle's open. Score = final BTC × (1 − worst drawdown), so a percent
of drawdown costs exactly a percent of the score. The bot never sees its
balance or its equity — it only sees candle lines — so it tracks its own
cash, positions and pending orders in exact integer arithmetic (pBTC),
mirroring the replay rules, and its equity estimate equals the replay's
total holdings at every decision.

## How it decides

One independent trend trade per asset, plus a book-wide brake:

1. **Entry — only on a confirmed trend.** The 12-candle average close
   (3 hours) must sit at least 1.5% above the 48-candle average
   (12 hours), and the latest close must be above the slow average too.
   A single green candle is never enough; the move has to be established.
   It buys **30% of total holdings**, so no one asset can sink the book
   and at most ~90% is ever invested, with BTC as the reserve.
2. **Exit — whichever comes first.**
   - Trailing stop: the close falls 2.5% below the highest close since
     entry — ride the trend, cut the reversal.
   - Trend broken: the close drops under the 48-candle average.
   - Take profit: the position is up 6% over its fill price. A round trip
     costs 0.6% in fees, so small wins are worthless and banked gains beat
     hoped-for ones.
   - After any exit it waits 16 steps (4 hours) before re-entering that
     asset, so a choppy market cannot whipsaw it into repeated round trips.
3. **Drawdown brake — the score protector.** Once per step it compares
   estimated total holdings with their running peak. If holdings fall
   2.5% below the peak, it sells every open position and makes no new
   entries for 24 steps (6 hours). This caps the worst drawdown, which is
   half the score.

Everything is deterministic integer math on closes only: no clock, no
randomness, no network, no files, standard library only. Two runs on the
same candles give byte-identical answers.

## Why these numbers

Parameters were swept on the kit's practice window (Tuesday 2026-12-01
00:00 UTC to Friday 2026-12-04 00:00 UTC, 288 steps) and picked on a
plateau — neighbouring values give the same trades — not on a tuned spike:

| check | final BTC | worst drawdown | score | trades |
| --- | --- | --- | --- | --- |
| This bot | 1.0474 | 0.90% | **1.0380** | 10 |
| Hold cash | 1.0000 | 0.00% | 1.0000 | 0 |
| House momentum baseline | 0.7880 | 21.20% | 0.6209 | 440 |

The practice window rose for all three assets (ETH +9.5%, SOL +7.1%,
RAY +9.9% vs BTC). The bot caught the second half of the rise (+4.2%
score on the second half) and mostly sat out the flat first half (1 trade,
−1.1%). On a time-reversed, falling version of the same window it makes
0 trades and keeps exactly 1.0000 BTC — the strict entry never fires on
the way down, so the worst case is a tie with holding cash, not a loss.
That asymmetry is the point: the final window (Dec 11–14) is different
data, and a bot that can only win in a rising market is a gamble.

## Running it

```sh
python3 -P -s main.py   # speaks agent-fun/btc-ledger/v1 on stdin/stdout
```

`tests/backtest.py` replays the kit's practice dataset through the bot as
a subprocess and prints the score; run it from the repository root with
the kit unpacked (it takes the kit directory as an argument).
