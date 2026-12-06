"""Account 7: IBS mean reversion on SPY and QQQ (paper simulation only).

Recomputes the account from its opening at the Fri Nov 20 2026 close through the
newest row in data/SPY.csv and data/QQQ.csv, and prints the trades, the current
positions and the equity. Standard library only; reads nothing but this repo.

Rule, per symbol (each symbol has its own $5,000 sleeve):
  IBS = (close - low) / (high - low), from the raw session close, high and low.
  Entry: flat and IBS < 0.2 -> buy at that day's close with the whole sleeve.
  Exit: the first close above the previous day's high, or at the close of the
        5th trading day after entry if that hasn't happened.
  No stop, no fees, cash earns 0%. A day with high == low gives no signal.
Signals use the raw close/high/low; fills and valuation use adj_close, the same
price the other six accounts use.

Usage: python3 stocks-paper/ibs_account.py [--json]
"""
import csv
import math
import json
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
START = "2026-11-20"
END = "2026-12-18"
SYMBOLS = ("SPY", "QQQ")
SLEEVE = 5000.0
IBS_ENTRY = 0.2
MAX_DAYS = 5


def load(sym):
    rows = []
    with open(ROOT / "data" / f"{sym}.csv", newline="") as f:
        for r in csv.DictReader(f):
            if "high" not in r or "low" not in r or not r["high"] or not r["low"]:
                raise SystemExit(f"data/{sym}.csv has no high/low columns yet; the IBS account can't run")
            rows.append({k: (r[k] if k == "date" else float(r[k])) for k in ("date", "close", "adj_close", "high", "low")})
    return rows


def run_symbol(sym):
    rows = load(sym)
    idx = [i for i, r in enumerate(rows) if START <= r["date"] <= END]
    cash, shares, trades = SLEEVE, 0.0, []
    entry = None  # (row index, adj fill)
    for i in idx:
        r, prev = rows[i], rows[i - 1]
        rng = r["high"] - r["low"]
        ibs = (r["close"] - r["low"]) / rng if rng > 0 else None
        if shares:
            held = i - entry[0]
            above = r["close"] > prev["high"]
            if above or held >= MAX_DAYS:
                cash = round(shares * r["adj_close"], 2)
                trades.append({"symbol": sym, "side": "sell", "date": r["date"], "price": r["adj_close"],
                               "shares": shares, "reason": "close above prior high" if above else f"{MAX_DAYS}-day exit",
                               "pnl": round(cash - entry[2], 2)})
                shares, entry = 0.0, None
                continue  # no re-entry on the exit day
        if not shares and ibs is not None and ibs < IBS_ENTRY:
            shares = math.floor(cash / r["adj_close"] * 10000) / 10000  # never spend more than the sleeve
            cost = round(shares * r["adj_close"], 2)
            entry = (i, r["adj_close"], cost)
            cash = round(cash - cost, 2)
            trades.append({"symbol": sym, "side": "buy", "date": r["date"], "price": r["adj_close"],
                           "shares": shares, "ibs": round(ibs, 3)})
    last = rows[idx[-1]]
    value = round(cash + shares * last["adj_close"], 2)
    pos = None
    if shares:
        pos = {"shares": shares, "entry_date": rows[entry[0]]["date"], "entry_price": entry[1],
               "days_held": idx[-1] - entry[0], "exit_trigger_tomorrow": f"close above {last['high']}"}
    last_ibs = (last["close"] - last["low"]) / (last["high"] - last["low"]) if last["high"] > last["low"] else None
    return {"symbol": sym, "as_of": last["date"], "cash": cash, "value": value, "position": pos,
            "last_ibs": None if last_ibs is None else round(last_ibs, 3), "trades": trades}


def main():
    legs = [run_symbol(s) for s in SYMBOLS]
    equity = round(sum(l["value"] for l in legs), 2)
    out = {"account": 7, "name": "IBS mean reversion (SPY + QQQ)", "opened": START,
           "start_equity": 2 * SLEEVE, "equity": equity,
           "return_pct": round((equity / (2 * SLEEVE) - 1) * 100, 2), "legs": legs}
    if "--json" in sys.argv:
        print(json.dumps(out, indent=2))
        return
    print(f"Account 7, {out['name']}: equity ${equity:,.2f} ({out['return_pct']:+.2f}%) as of {legs[0]['as_of']}")
    for l in legs:
        p = l["position"]
        state = (f"holding {p['shares']} sh since {p['entry_date']} at {p['entry_price']} ({p['days_held']} days); "
                 f"exits at the first {p['exit_trigger_tomorrow']} or day {MAX_DAYS}") if p else "flat (cash)"
        print(f"  {l['symbol']}: ${l['value']:,.2f}, {state}; last IBS {l['last_ibs']}")
        for t in l["trades"]:
            extra = f" IBS {t['ibs']}" if t["side"] == "buy" else f" {t['reason']}, P&L ${t['pnl']:+,.2f}"
            print(f"    {t['date']} {t['side']} {t['shares']} {t['symbol']} at {t['price']}{extra}")


if __name__ == "__main__":
    main()
