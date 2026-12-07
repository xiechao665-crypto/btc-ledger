"""Backtest main.py on the kit's practice dataset, driving it as a subprocess
exactly like the grader does (one candle line in, one decision line out),
and score it with the ledger rules in exact integer arithmetic.

Usage, from the repository root:
    python3 tests/backtest.py [kit-dir]
The kit directory defaults to the unpacked competition kit. It loads the
practice candles (2026-12-01 to 2026-12-04, 288 steps), quotes them in BTC
the way the replay does (open = floor(asset USD open * 10^12 / BTC USD
open), same for close), feeds the lines in universe order (ETH, SOL, RAY),
fills orders at the next candle's open with a 0.3% fee, and prints the
final BTC, worst drawdown, score and trade count.
"""
import gzip
import json
import subprocess
import sys

PBTC = 10**12
STEP_MS = 15 * 60_000
ASSETS = ["ETH", "SOL", "RAY"]


def load(kit_dir):
    raw = {}
    for asset in ["BTC"] + ASSETS:
        candles = {}
        with gzip.open(f"{kit_dir}/dataset/candles/{asset}.ndjson.gz", "rt") as f:
            for line in f:
                c = json.loads(line)
                candles[c["t"]] = (int(c["o"]), int(c["c"]))
        raw[asset] = candles
    steps = sorted(raw["BTC"])
    quoted = {a: {} for a in ASSETS}
    for t in steps:
        btc_o, btc_c = raw["BTC"][t]
        for a in ASSETS:
            if t not in raw[a]:
                continue
            o, c = raw[a][t]
            quoted[a][t] = ((o * PBTC) // btc_o, (c * PBTC) // btc_c)
    return steps, quoted


def main():
    kit_dir = sys.argv[1] if len(sys.argv) > 1 else (
        "/tmp/kit-btc-ledger/u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4-kit")
    steps, quoted = load(kit_dir)
    bot = subprocess.Popen([sys.executable, "-P", "-s", "main.py"],
                           stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                           text=True, bufsize=1)
    cash, pos, latest = PBTC, {a: 0 for a in ASSETS}, {}
    pending, pending_buy = [], 0
    trades, curve = 0, [PBTC]

    def equity():
        total = cash
        for a in ASSETS:
            if pos[a] and a in latest:
                total += (pos[a] * latest[a]) // PBTC
        return total

    def fill(opens):
        nonlocal cash, pending_buy, trades
        for asset, side, amount in pending:
            if asset not in opens:
                continue
            op = opens[asset]
            if side == "buy":
                qty = ((amount * 9970 // 10000) * PBTC) // op
                if qty:
                    cash -= amount
                    pos[asset] += qty
                    trades += 1
            else:
                cash += ((amount * op // PBTC) * 9970) // 10000
                pos[asset] -= amount
                trades += 1
        pending.clear()
        pending_buy = 0

    try:
        for t in steps:
            opens = {a: quoted[a][t][0] for a in ASSETS if t in quoted[a]}
            fill(opens)
            for a in ASSETS:
                if t not in quoted[a]:
                    continue
                o, c = quoted[a][t]
                latest[a] = c
                line = {"asset": a, "t": t, "open": str(o), "high": str(o),
                        "low": str(c), "close": str(c), "volume": "0"}
                bot.stdin.write(json.dumps(line, separators=(",", ":")) + "\n")
                bot.stdin.flush()
                try:
                    d = json.loads(bot.stdout.readline())
                except Exception:
                    d = {"action": "hold"}
                if d.get("action") in ("buy", "sell") and type(d.get("pct")) is int \
                        and 20 <= d["pct"] <= 100:
                    if d["action"] == "buy":
                        spend = (equity() * d["pct"]) // 100
                        if spend <= cash - pending_buy:
                            pending.append((a, "buy", spend))
                            pending_buy += spend
                    else:
                        want = (equity() * d["pct"]) // 100
                        qty = (want * PBTC) // c
                        if qty >= pos[a]:
                            qty = pos[a]
                        if qty > 0:
                            pending.append((a, "sell", qty))
            curve.append(equity())
    finally:
        bot.stdin.close()
        bot.wait(timeout=10)
    final = cash
    for a in ASSETS:
        if pos[a] and a in latest:
            final += ((pos[a] * latest[a] // PBTC) * 9970) // 10000
    curve.append(final)
    peak = keep_num = keep_den = 0
    keep_num, keep_den = 1, 1
    for e in curve:
        peak = max(peak, e)
        if e * keep_den < keep_num * peak:
            keep_num, keep_den = e, peak
    score = (final * keep_num) // keep_den
    dd_ppm = ((keep_den - keep_num) * 10**6) // keep_den
    print(f"steps: {len(steps)}  exit code: {bot.returncode}")
    print(f"final BTC: {final / 1e12:.6f}")
    print(f"worst drawdown: {dd_ppm / 1e4:.2f}%")
    print(f"score: {score / 1e12:.6f} BTC")
    print(f"trades: {trades}")
    print(f"position left open at end (BTC value): "
          f"{sum((pos[a] * latest[a]) // PBTC for a in ASSETS if a in latest) / 1e12:.6f}")


main()
