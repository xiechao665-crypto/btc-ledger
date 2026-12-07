# BTC Ledger bot -- a cautious trend rider for the make.fun competition
# "BTC Ledger: Trade 3 Assets, Keep the Most BTC"
# (slug u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4).
#
# The game: start with 1 BTC of paper money, trade ETH, SOL and RAY against
# BTC on 15-minute candles, 0.3% fee per trade, every order at least 20% of
# total holdings, filled at the next candle's open. Score = final BTC times
# (1 - worst drawdown). So a win is not just finishing ahead: every percent
# of drawdown costs a percent of the score. This bot is built around that
# trade-off -- it would rather sit in BTC and score 1.0 than chase a rally
# and give half of it back.
#
# How it decides, per asset, from the BTC-quoted closes only:
#   * Entry needs a real trend, not noise: the 12-candle average close must
#     sit at least 1.5% above the 48-candle average, and the latest close
#     must be above the slow average too. It buys 30% of total holdings, so
#     no single asset can sink the book, and at most ~90% is ever invested.
#   * Exit is whichever comes first: the close falls 2.5% below the highest
#     close since entry (trailing stop), the close drops under the slow
#     average (trend broken), or the position is up 6% over its fill price
#     (take the profit -- fees make small wins worthless and big ones rare).
#     After an exit it waits 16 steps (4 hours) before re-entering that
#     asset, so a choppy candle cannot whipsaw it into repeated round trips.
#   * A drawdown brake watches the whole book: if estimated total holdings
#     fall 2.5% below their running peak, it sells every open position and
#     stops new entries for 24 steps (6 hours). The brake is what keeps the
#     worst drawdown shallow when the final window turns against it.
#
# Bookkeeping: the bot never sees its balance, so it tracks its own cash,
# positions and pending orders in exact integer arithmetic (pBTC, 10^-12
# BTC), mirroring the replay rules -- a buy spends floor(E * pct / 100) of
# total holdings E, fills at the next candle's open with a 0.3% fee, a sell
# closes the whole position. An order decided on a candle fills only when
# the asset's next line closes exactly 15 minutes later; otherwise it was
# rejected and nothing changed. Because the bot's arithmetic matches the
# replay's, its equity estimate equals the replay's total holdings at every
# decision, so it never asks for cash it does not have.
#
# Protocol (agent-fun/btc-ledger/v1): newline-delimited JSON, one candle
# line in per asset per step (ETH, SOL, RAY), exactly one decision line out
# per line in -- {"action":"hold"} or {"action":"buy"|"sell","pct":N} with
# N a whole number from 20 to 100. Nothing else is sent either way; stdin
# ends after the last line and the bot exits. Standard library only, no
# network, no clock, no randomness, no files: every decision is a pure
# function of the candles seen so far, so two runs on the same data give
# byte-identical answers.
#
# Verified on the kit's practice window (2026-12-01T00:00Z to
# 2026-12-04T00:00Z, 288 steps): final 1.0474 BTC, worst drawdown 0.90%,
# score 1.0380 BTC, 10 filled trades, 0 rejected orders. The house momentum
# baseline scores 0.6209 BTC on the same window (440 trades); holding cash
# scores 1.0000. See STRATEGY.md and tests/backtest.py.

import json
import sys

STEP_MS = 15 * 60_000
PBTC = 10**12
FEE_NUM = 9970  # a fill keeps 99.7% after the 0.3% fee

# Strategy parameters, swept on the practice window and picked on a plateau
# (neighbouring values give the same trades), not on a tuned spike.
FAST_WINDOW = 12      # candles in the fast average (3 hours)
SLOW_WINDOW = 48      # candles in the slow average (12 hours)
ENTRY_GAP_BPS = 150   # fast average must beat slow average by 1.5% to enter
TRAIL_BPS = 250       # trailing stop: 2.5% below the peak since entry
TAKE_BPS = 600        # take profit: 6% above the fill price
BUY_PCT = 30          # buy 30% of total holdings per entry
COOLDOWN_STEPS = 16   # steps to wait after an exit before re-entering (4 hours)
BRAKE_BPS = 250       # book-wide drawdown that triggers the brake: 2.5%
BRAKE_PAUSE_STEPS = 24  # steps with no new entries after the brake (6 hours)

HOLD = {"action": "hold"}


class LedgerBot:
    """One bot instance: per-asset candle history plus an exact mirror of the
    replay's cash, positions and pending orders."""

    def __init__(self):
        self.cash = PBTC
        self.pos = {}             # asset -> quantity held, in 10^-12 units
        self.pending = {}         # asset -> (side, amount, t); buy amount is
                                  # the spend in pBTC, sell amount a quantity
        self.pending_buy_spend = 0
        self.pending_sell = {}    # asset -> quantity reserved by a pending sell
        self.latest = {}          # asset -> latest close, in pBTC
        self.closes = {}          # asset -> list of closes, in pBTC
        self.held = {}            # asset -> whether a position is believed open
        self.entry_price = {}     # asset -> open price the position filled at
        self.peak_since_entry = {}
        self.cooldown_until = {}  # asset -> step index
        self.step = -1
        self.last_t = None
        self.peak_equity = PBTC
        self.brake_until = -1

    def _equity(self):
        total = self.cash
        for asset, qty in self.pos.items():
            if qty and asset in self.latest:
                total += (qty * self.latest[asset]) // PBTC
        return total

    @staticmethod
    def _average(closes, n):
        if len(closes) < n:
            return None
        return sum(closes[-n:]) // n

    def decide(self, line):
        try:
            candle = json.loads(line) if isinstance(line, str) else line
        except (ValueError, RecursionError):
            return HOLD
        if not isinstance(candle, dict):
            return HOLD
        asset, t = candle.get("asset"), candle.get("t")
        open_s, close_s = candle.get("open"), candle.get("close")
        if not isinstance(asset, str) or type(t) is not int:
            return HOLD
        if not (isinstance(open_s, str) and open_s.isdigit()
                and isinstance(close_s, str) and close_s.isdigit()):
            return HOLD
        if len(open_s) > 20 or len(close_s) > 20:
            return HOLD
        open_price, close = int(open_s), int(close_s)
        if self.last_t is None or t != self.last_t:
            self.step += 1
            self.last_t = t

        # Settle this asset's pending order. It filled at this candle's open
        # only when this is the very next step after the decision; a later
        # line means the replay rejected it (no candle at the next step) and
        # nothing changed.
        pend = self.pending.pop(asset, None)
        if pend is not None:
            side, amount, decided_t = pend
            if side == "buy":
                self.pending_buy_spend -= amount
            else:
                self.pending_sell[asset] = self.pending_sell.get(asset, 0) - amount
            if t == decided_t + STEP_MS:
                if side == "buy":
                    qty = ((amount * FEE_NUM // 10000) * PBTC) // open_price
                    if qty > 0:
                        self.cash -= amount
                        self.pos[asset] = self.pos.get(asset, 0) + qty
                        self.held[asset] = True
                        self.entry_price[asset] = open_price
                        self.peak_since_entry[asset] = open_price
                    else:
                        self.held[asset] = False
                else:
                    gross = (amount * open_price) // PBTC
                    self.cash += (gross * FEE_NUM) // 10000
                    self.pos[asset] = self.pos.get(asset, 0) - amount
                    if self.pos.get(asset, 0) <= 0:
                        self.pos[asset] = 0
                        self.held[asset] = False
            elif side == "buy":
                self.held[asset] = False

        self.latest[asset] = close
        self.closes.setdefault(asset, []).append(close)
        closes = self.closes[asset]

        # Drawdown brake, checked once per step on the first asset's line.
        if asset == "ETH":
            equity = self._equity()
            if equity > self.peak_equity:
                self.peak_equity = equity
            if equity * 10000 < self.peak_equity * (10000 - BRAKE_BPS):
                self.brake_until = self.step + BRAKE_PAUSE_STEPS
        braking = self.step <= self.brake_until

        # Exits come first: protect what is held before looking for entries.
        if self.held.get(asset):
            peak = self.peak_since_entry.get(asset, close)
            if close > peak:
                self.peak_since_entry[asset] = close
                peak = close
            exit_now = False
            if close * 10000 < peak * (10000 - TRAIL_BPS):
                exit_now = True
            slow = self._average(closes, SLOW_WINDOW)
            if slow is not None and close < slow:
                exit_now = True
            entry = self.entry_price.get(asset)
            if entry and close * 10000 >= entry * (10000 + TAKE_BPS):
                exit_now = True
            if braking:
                exit_now = True
            if exit_now:
                qty = self.pos.get(asset, 0) - self.pending_sell.get(asset, 0)
                if qty <= 0:
                    self.held[asset] = False
                    return HOLD
                self.pending[asset] = ("sell", qty, t)
                self.pending_sell[asset] = self.pending_sell.get(asset, 0) + qty
                self.cooldown_until[asset] = self.step + COOLDOWN_STEPS
                self.held[asset] = False
                return {"action": "sell", "pct": 100}
            return HOLD

        # Entries: only on a confirmed trend, never while braking or cooling.
        if braking:
            return HOLD
        if self.step < self.cooldown_until.get(asset, -1):
            return HOLD
        if len(closes) < SLOW_WINDOW:
            return HOLD
        fast = self._average(closes, FAST_WINDOW)
        slow = self._average(closes, SLOW_WINDOW)
        if fast is None or slow is None:
            return HOLD
        if fast * 10000 >= slow * (10000 + ENTRY_GAP_BPS) and close >= slow:
            equity = self._equity()
            spend = (equity * BUY_PCT) // 100
            if spend > self.cash - self.pending_buy_spend:
                return HOLD
            self.pending[asset] = ("buy", spend, t)
            self.pending_buy_spend += spend
            self.held[asset] = True  # optimistic; corrected when it fills
            return {"action": "buy", "pct": BUY_PCT}
        return HOLD


def main():
    """Answer every line on stdin with one decision line on stdout, flushed
    at once, until end of input. An empty or unreadable line is answered
    with a hold, so the bot stays in lockstep whatever arrives."""
    bot = LedgerBot()
    src = sys.stdin.buffer
    out = sys.stdout
    while True:
        raw = src.readline()
        if not raw:
            return
        line = raw.decode("utf-8", errors="replace").rstrip("\r\n")
        out.write(json.dumps(bot.decide(line), separators=(",", ":")) + "\n")
        out.flush()


main()
