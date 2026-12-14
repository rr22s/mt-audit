# metrics only (prefix of the CRM markets job)
"""Markets tab: every contacted project (deals.json, not lost/skip) checked against each exchange's liquidity rules
(exchange_rules.json), plus screener tokens that fall below the rules. Run once a day (morning).
Writes app/data/markets.json and a daily snapshot in data/markets_hist/ for day-over-day changes."""
import json, os, re, time, datetime as dt, concurrent.futures as cf
D = os.path.expanduser("~/bd/data/"); APP = os.path.expanduser("~/bd/app/data/")
src = open(D + "screener.py").read().split("pool = cf.ThreadPoolExecutor")[0]
exec(src)  # reuse the exchange ticker + order book fetchers (SOURCES, DEPTH, j, f, STABLE)
RULES = json.load(open(D + "exchange_rules.json", encoding="utf-8"))
TODAY = dt.date.today().isoformat(); HD = D + "markets_hist/"; os.makedirs(HD, exist_ok=True)

def metrics(bids, asks):
    bids = sorted(((f(p), f(q)) for p, q in bids if f(q) > 0), reverse=True)
    asks = sorted((f(p), f(q)) for p, q in asks if f(q) > 0)
    if not bids or not asks: return None
    bb, ba = bids[0][0], asks[0][0]; mid = (bb + ba) / 2
    usd = lambda side, cond: round(sum(p * q for p, q in side if cond(p)))
    top = lambda side, n: round(sum(p * q for p, q in side[:n]))
    gap = lambda side: max([abs(side[i][0] - side[i + 1][0]) / side[i][0] * 100 for i in range(min(19, len(side) - 1))] or [0])
    m = dict(mid=mid, spread=round((ba - bb) / mid * 100, 3),
             bid2=usd(bids, lambda p: p >= mid * 0.98), ask2=usd(asks, lambda p: p <= mid * 1.02),
             bid1=usd(bids, lambda p: p >= mid * 0.99), ask1=usd(asks, lambda p: p <= mid * 1.01),
             bid10=usd(bids, lambda p: p >= mid * 0.90), ask10=usd(asks, lambda p: p <= mid * 1.10),
             top3_bid=top(bids, 3), top3_ask=top(asks, 3), top10_bid=top(bids, 10), top10_ask=top(asks, 10),
             top20_bid=top(bids, 20), top20_ask=top(asks, 20), lv_bid=len(bids), lv_ask=len(asks),
             tot_bid=top(bids, len(bids)), tot_ask=top(asks, len(asks)), gap20=round(max(gap(bids), gap(asks)), 2),
             cut10=bids[-1][0] > mid * 0.90 or asks[-1][0] < mid * 1.10)  # API returned fewer levels than ±10%
    m.update(both2=m["bid2"] + m["ask2"], min2=min(m["bid2"], m["ask2"]), min1=min(m["bid1"], m["ask1"]),
             min10=min(m["bid10"], m["ask10"]), top3_min=min(m["top3_bid"], m["top3_ask"]),
             top10_min=min(m["top10_bid"], m["top10_ask"]), top20_min=min(m["top20_bid"], m["top20_ask"]),
             lv_min=min(m["lv_bid"], m["lv_ask"]), tot_min=min(m["tot_bid"], m["tot_ask"]))
    return m

OPS = {"<": lambda a, b: a < b, "<=": lambda a, b: a <= b, ">": lambda a, b: a > b, ">=": lambda a, b: a >= b}
def rules_for(ex, listed):
    if ex == "BingX" and listed and NOW - listed < 30 * 86400: return RULES["BingX_new"]
    return RULES.get(ex, [])
def check(ex, m, listed):
    out = []
    for r in rules_for(ex, listed):
        val = m.get(r["m"])
        if val is None: out.append(dict(t=r["t"], ok=None, val=None, need=r["v"])); continue
        out.append(dict(t=r["t"], ok=OPS[r["op"]](val, r["v"]), val=val, need=r["v"], unverified=r.get("unverified", False),
                        approx=(r["m"] in ("min10", "tot_min", "lv_min") and m.get("cut10", False))))
    return out

