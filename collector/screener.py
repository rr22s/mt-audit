# fetchers only (prefix of the CRM screener)
"""Liquidity screener: all USDT spot pairs on 7 exchanges -> spread, +-2% depth, volume, risk flags.
Writes data/screener.json (per pair + per token) and a daily snapshot in data/screener_hist/ for trends."""
import json, os, re, time, csv, datetime as dt, urllib.request, urllib.parse, concurrent.futures as cf
D = os.path.expanduser("~/bd/data/"); H = D + "screener_hist/"; os.makedirs(H, exist_ok=True)
NOW = time.time()

RELAY_KEY = open(os.path.expanduser("~/bd/.relay_key")).read().strip() if os.path.exists(os.path.expanduser("~/bd/.relay_key")) else ""
def j(u, t=40, tries=2):
    h = {"user-agent": "Mozilla/5.0 bd-crm"}
    if RELAY_KEY and u.startswith("https://api.bybit.com/"):  # 14.12: Bybit geo-blocks the UAE IP, go via the mt-relay worker (Frankfurt)
        u = "https://mt-relay.howtoroma22.workers.dev/?u=" + urllib.parse.quote(u, safe=""); h["x-key"] = RELAY_KEY
    for i in range(tries):
        try:
            with urllib.request.urlopen(urllib.request.Request(u, headers=h), timeout=t) as r:
                return json.load(r)
        except Exception:
            time.sleep(1.5)
    return None
f = lambda x: float(x) if x not in (None, "", "--") else 0.0
STABLE = re.compile(r"^(USDC|USDT|FDUSD|DAI|TUSD|USDE|USDD|PYUSD|USD1|EUR|EURC|EURI|USDP|BUSD|USDS|USDX|RLUSD|USDQ|XAUT|PAXG|WBTC|WETH|STETH|CBBTC|USDG|USD0|BFUSD)$")
LEVER = re.compile(r"(\d+[LS]|UP|DOWN|BULL|BEAR)$")

# ---- tickers + flags per exchange -> {base: {bid, ask, last, vol}}
def mexc():
    t = j("https://api.mexc.com/api/v3/ticker/24hr") or []
    info = {s["symbol"]: s for s in (j("https://api.mexc.com/api/v3/exchangeInfo") or {}).get("symbols", [])}
    out = {}
    for x in t:
        s = x["symbol"]
        if not s.endswith("USDT"): continue
        i = info.get(s, {}); plates = i.get("conceptPlates") or []
        if "Tokenized Stocks" in plates: continue
        out[s[:-4]] = dict(sym=s, bid=f(x.get("bidPrice")), ask=f(x.get("askPrice")), vol=f(x.get("quoteVolume")), name=i.get("fullName", ""),
                           flags=(["MEXC Assessment Zone"] if "Assessment" in plates else []) + (["MEXC ST"] if i.get("st") else []),
                           listed=int(i.get("firstOpenTime") or 0) // 1000)
    return out
def gate():
    t = j("https://api.gateio.ws/api/v4/spot/tickers") or []
    pairs = {p["id"]: p for p in (j("https://api.gateio.ws/api/v4/spot/currency_pairs") or [])}
    out = {}
    for x in t:
        s = x["currency_pair"]
        if not s.endswith("_USDT"): continue
        p = pairs.get(s, {})
        out[s[:-5]] = dict(sym=s, bid=f(x.get("highest_bid")), ask=f(x.get("lowest_ask")), vol=f(x.get("quote_volume")), name=p.get("base_name", ""),
                           flags=["Gate ST"] if p.get("st_tag") else [], listed=int(p.get("buy_start") or 0))
    return out
def bingx():
    t = (j(f"https://open-api.bingx.com/openApi/spot/v1/ticker/24hr?timestamp={int(NOW*1000)}") or {}).get("data", [])
    sy = {s["symbol"]: s for s in ((j("https://open-api.bingx.com/openApi/spot/v1/common/symbols") or {}).get("data") or {}).get("symbols", [])}
    out = {}
    for x in t:
        s = x["symbol"]
        if not s.endswith("-USDT"): continue
        i = sy.get(s, {})
        out[s[:-5]] = dict(sym=s, bid=f(x.get("bidPrice")), ask=f(x.get("askPrice")), vol=f(x.get("quoteVolume")), name="",
                           flags=["BingX delisting scheduled"] if i.get("offTime") else [], listed=int(i.get("timeOnline") or 0) // 1000)
    return out
def kucoin():
    t = ((j("https://api.kucoin.com/api/v1/market/allTickers") or {}).get("data") or {}).get("ticker", [])
    sy = {s["symbol"]: s for s in (j("https://api.kucoin.com/api/v2/symbols") or {}).get("data", [])}
    out = {}
    for x in t:
        s = x["symbol"]
        if not s.endswith("-USDT"): continue
        i = sy.get(s, {})
        out[s[:-5]] = dict(sym=s, bid=f(x.get("buy")), ask=f(x.get("sell")), vol=f(x.get("volValue")), name="",
                           flags=["KuCoin ST"] if i.get("st") else [], listed=int(i.get("tradingStartTime") or 0) // 1000)
    return out
def bybit():
    t = ((j("https://api.bybit.com/v5/market/tickers?category=spot") or {}).get("result") or {}).get("list", [])
    sy = {s["symbol"]: s for s in ((j("https://api.bybit.com/v5/market/instruments-info?category=spot&limit=1000") or {}).get("result") or {}).get("list", [])}
    out = {}
    for x in t:
        s = x["symbol"]
        if not s.endswith("USDT"): continue
        i = sy.get(s, {})
        out[s[:-4]] = dict(sym=s, bid=f(x.get("bid1Price")), ask=f(x.get("ask1Price")), vol=f(x.get("turnover24h")), name="",
                           flags=["Bybit ST"] if i.get("stTag") == "1" else [], listed=0)
    return out
def okx():
    t = (j("https://www.okx.com/api/v5/market/tickers?instType=SPOT") or {}).get("data", [])
    sy = {s["instId"]: s for s in (j("https://www.okx.com/api/v5/public/instruments?instType=SPOT") or {}).get("data", [])}
    out = {}
    for x in t:
        s = x["instId"]
        if not s.endswith("-USDT"): continue
        i = sy.get(s, {})
        out[s[:-5]] = dict(sym=s, bid=f(x.get("bidPx")), ask=f(x.get("askPx")), vol=f(x.get("volCcy24h")), name="", flags=[],
                           listed=int(i.get("listTime") or 0) // 1000)
    return out
def lbank():
    t = (j("https://api.lbkex.com/v2/ticker/24hr.do?symbol=all", 60, 1) or {}).get("data", [])
    out = {}
    for x in t:
        s = x["symbol"]
        if not s.endswith("_usdt"): continue
        tk = x.get("ticker", {})
        out[s[:-5].upper()] = dict(sym=s, bid=0.0, ask=0.0, vol=f(tk.get("turnover")), name="", flags=[], listed=0)
    return out
def bitget():
    t = (j("https://api.bitget.com/api/v2/spot/market/tickers") or {}).get("data", [])
    sy = {s["symbol"]: s for s in (j("https://api.bitget.com/api/v2/spot/public/symbols") or {}).get("data", [])}
    out = {}
    for x in t:
        s = x["symbol"]
        if not s.endswith("USDT"): continue
        i = sy.get(s, {})
        if i.get("status") not in (None, "online"): continue
        if re.match(r"^r[A-Z0-9]", i.get("baseCoin", "")): continue  # rXXXX = tokenized stocks
        out[s[:-4]] = dict(sym=s, bid=f(x.get("bidPr")), ask=f(x.get("askPr")), vol=f(x.get("usdtVolume") or x.get("quoteVolume")), name="",
                           flags=["Bitget delisting scheduled"] if i.get("offTime") else [], listed=int(i.get("openTime") or 0) // 1000)
    return out
def xt():
    t = {x["s"]: x for x in (j("https://sapi.xt.com/v4/public/ticker/24h") or {}).get("result", [])}
    bk = {x["s"]: x for x in (j("https://sapi.xt.com/v4/public/ticker/book") or {}).get("result", [])}
    sy = {s["symbol"]: s for s in ((j("https://sapi.xt.com/v4/public/symbol") or {}).get("result") or {}).get("symbols", [])}
    out = {}
    for s, x in t.items():
        if not s.endswith("_usdt"): continue
        i = sy.get(s, {}); b = bk.get(s, {})
        if i.get("state") not in (None, "ONLINE"): continue
        out[s[:-5].upper()] = dict(sym=s, bid=f(b.get("bp")), ask=f(b.get("ap")), vol=f(x.get("v")), name="",
                                   flags=["XT delisting scheduled"] if i.get("nextState") in ("DELISTED", "OFFLINE") else [], listed=0)
    return out
def weex():
    t = j("https://api-spot.weex.com/api/v3/market/ticker/24hr") or []
    out = {}
    for x in t:
        s = x["symbol"]
        if not s.endswith("USDT"): continue
        out[s[:-4]] = dict(sym=s, bid=f(x.get("bidPrice")), ask=f(x.get("askPrice")), vol=f(x.get("quoteVolume")), name="", flags=[], listed=0)
    return out
def biconomy():
    t = (j("https://www.biconomy.com/api/v1/tickers") or {}).get("ticker", [])
    out = {}
    for x in t:
        s = x["symbol"]
        if not s.endswith("_USDT"): continue
        out[s[:-5]] = dict(sym=s, bid=f(x.get("buy")), ask=f(x.get("sell")), vol=f(x.get("deal")), name="", flags=[], listed=0)
    return out

DEPTH = {  # -> (bids, asks) as [[price, qty], ...]
    "MEXC": lambda s: (lambda d: (d.get("bids", []), d.get("asks", [])))(j(f"https://api.mexc.com/api/v3/depth?symbol={s}&limit=200") or {}),
    "Gate": lambda s: (lambda d: (d.get("bids", []), d.get("asks", [])))(j(f"https://api.gateio.ws/api/v4/spot/order_book?currency_pair={s}&limit=100") or {}),
    "BingX": lambda s: (lambda d: (d.get("bids", []), d.get("asks", [])))((j(f"https://open-api.bingx.com/openApi/spot/v1/market/depth?symbol={s}&limit=100&timestamp={int(time.time()*1000)}") or {}).get("data") or {}),
    "KuCoin": lambda s: (lambda d: (d.get("bids", []), d.get("asks", [])))((j(f"https://api.kucoin.com/api/v1/market/orderbook/level2_100?symbol={s}") or {}).get("data") or {}),
    "Bybit": lambda s: (lambda d: (d.get("b", []), d.get("a", [])))(((j(f"https://api.bybit.com/v5/market/orderbook?category=spot&symbol={s}&limit=200") or {}).get("result") or {})),
    "OKX": lambda s: (lambda d: ([r[:2] for r in d.get("bids", [])], [r[:2] for r in d.get("asks", [])]))(((j(f"https://www.okx.com/api/v5/market/books?instId={s}&sz=200") or {}).get("data") or [{}])[0]),
    "LBank": lambda s: (lambda d: (d.get("bids", []), d.get("asks", [])))((j(f"https://api.lbkex.com/v2/depth.do?symbol={s}&size=100", 8, 1) or {}).get("data") or {}),
    "Bitget": lambda s: (lambda d: (d.get("bids", []), d.get("asks", [])))((j(f"https://api.bitget.com/api/v2/spot/market/orderbook?symbol={s}&type=step0&limit=150") or {}).get("data") or {}),
    "XT": lambda s: (lambda d: (d.get("bids", []), d.get("asks", [])))((j(f"https://sapi.xt.com/v4/public/depth?symbol={s}&limit=200") or {}).get("result") or {}),
    "WEEX": lambda s: (lambda d: (d.get("bids", []), d.get("asks", [])))(j(f"https://api-spot.weex.com/api/v3/market/depth?symbol={s}&limit=200") or {}),
    "Biconomy": lambda s: (lambda d: (d.get("bids", []), d.get("asks", [])))(j(f"https://www.biconomy.com/api/v1/depth?symbol={s}&size=100") or {}),
}
SOURCES = {"MEXC": mexc, "Gate": gate, "BingX": bingx, "KuCoin": kucoin, "Bybit": bybit, "OKX": okx, "LBank": lbank,
           "Bitget": bitget, "XT": xt, "WEEX": weex, "Biconomy": biconomy}
MAX_DEPTH = 220  # per exchange per run
BUDGET = 150    # seconds of depth calls per exchange

def book(ex, s):
    try:
        bids, asks = DEPTH[ex](s)
        bids = [(f(p), f(q)) for p, q in bids]; asks = [(f(p), f(q)) for p, q in asks]
        if not bids or not asks: return None
        bb, ba = max(p for p, _ in bids), min(p for p, _ in asks)
        mid = (bb + ba) / 2
        return dict(bid=bb, ask=ba, spread=round((ba - bb) / mid * 100, 2),
                    d_bid=round(sum(p * q for p, q in bids if p >= mid * 0.98)), d_ask=round(sum(p * q for p, q in asks if p <= mid * 1.02)))
    except Exception:
        return None

def run_exchange(ex):
    try: tk = SOURCES[ex]()
    except Exception as e: print(ex, "ticker error", e); return ex, {}
    for base, r in list(tk.items()):
        if STABLE.match(base) or LEVER.search(base) or r["vol"] <= 0: del tk[base]; continue
        r["spread"] = round((r["ask"] - r["bid"]) / ((r["ask"] + r["bid"]) / 2) * 100, 2) if r["bid"] > 0 and r["ask"] > 0 else None
    # depth for the pairs an MM retainer fits: not majors, not dead
    has_quotes = any(r["bid"] > 0 for r in tk.values())  # LBank tickers carry no bid/ask
    cand = [b for b, r in tk.items() if 3_000 <= r["vol"] <= 8_000_000 and (not has_quotes or (r["bid"] > 0 and r["ask"] > 0))]
    cand.sort(key=lambda b: (-(tk[b]["spread"] or 5) - (10 if tk[b]["flags"] else 0), tk[b]["vol"]))
    cand = cand[:MAX_DEPTH]
    t0 = time.time()
    for b in cand:
        if time.time() - t0 > BUDGET: break  # time cap per exchange so one slow API can't stall the run
        bk = book(ex, tk[b]["sym"]); time.sleep(0.12)
        if bk: tk[b].update(bk)
    print(f"{ex}: {len(tk)} pairs, depth for {sum(1 for r in tk.values() if 'd_bid' in r)}", flush=True)
    return ex, tk

