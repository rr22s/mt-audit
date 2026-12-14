"""Extra exchanges for the audit tab only (Roman 14.12: Ourbit, Toobit, Bitrue, HTX, WhiteBIT, CoinW, Hotcoin, Coinstore).
No rules in exchange_rules.json yet, so these show metrics without a pass/fail status until Roman sends requirements.
Defines XSOURCES (ex -> fn() -> {BASE: {sym, vol, flags, listed}}) and XDEPTH (ex -> fn(sym) -> (bids, asks))."""
import json, urllib.request

def _j(u):
    r = urllib.request.Request(u, headers={"User-Agent": "Mozilla/5.0"})
    return json.load(urllib.request.urlopen(r, timeout=20))
def _f(x):
    try: return float(x or 0)
    except Exception: return 0.0
def _row(sym, vol): return dict(sym=sym, vol=vol, flags=[], listed=0)

def t_htx():
    return {x["symbol"][:-4].upper(): _row(x["symbol"], _f(x.get("vol")))
            for x in _j("https://api.huobi.pro/market/tickers").get("data", []) if x["symbol"].endswith("usdt")}
def d_htx(s):
    t = _j(f"https://api.huobi.pro/market/depth?symbol={s}&type=step0")["tick"]; return t["bids"], t["asks"]

def t_ourbit():
    return {x["symbol"][:-4]: _row(x["symbol"], _f(x.get("quoteVolume")))
            for x in _j("https://api.ourbit.com/api/v3/ticker/24hr") if x["symbol"].endswith("USDT")}
def d_ourbit(s):
    d = _j(f"https://api.ourbit.com/api/v3/depth?symbol={s}&limit=200"); return d["bids"], d["asks"]

def t_toobit():
    return {x["s"][:-4]: _row(x["s"], _f(x.get("qv")))
            for x in _j("https://api.toobit.com/quote/v1/ticker/24hr") if x.get("s", "").endswith("USDT")}
def d_toobit(s):
    d = _j(f"https://api.toobit.com/quote/v1/depth?symbol={s}&limit=200"); return d["b"], d["a"]

def t_bitrue():
    return {x["symbol"][:-4]: _row(x["symbol"], _f(x.get("quoteVolume")))
            for x in _j("https://openapi.bitrue.com/api/v1/ticker/24hr") if x["symbol"].endswith("USDT")}
def d_bitrue(s):
    d = _j(f"https://openapi.bitrue.com/api/v1/depth?symbol={s}&limit=100"); return [x[:2] for x in d["bids"]], [x[:2] for x in d["asks"]]

def t_whitebit():
    return {k[:-5]: _row(k, _f(x.get("quote_volume")))
            for k, x in _j("https://whitebit.com/api/v4/public/ticker").items() if k.endswith("_USDT")}
def d_whitebit(s):
    d = _j(f"https://whitebit.com/api/v4/public/orderbook/{s}?limit=100&level=0"); return d["bids"], d["asks"]

def t_coinw():  # CoinW baseVolume is already the USDT volume
    d = _j("https://api.coinw.com/api/v1/public?command=returnTicker").get("data") or {}
    return {k[:-5]: _row(k, _f(x.get("baseVolume"))) for k, x in d.items() if k.endswith("_USDT")}
def d_coinw(s):
    d = _j(f"https://api.coinw.com/api/v1/public?command=returnOrderBook&symbol={s}&size=50")["data"]
    return [(x["price"], x["quantity"]) if isinstance(x, dict) else x for x in d["bids"]], \
           [(x["price"], x["quantity"]) if isinstance(x, dict) else x for x in d["asks"]]

def t_hotcoin():
    return {x["symbol"][:-5].upper(): _row(x["symbol"], _f(x.get("vol")) * _f(x.get("last")))
            for x in _j("https://api.hotcoinfin.com/v1/market/ticker").get("ticker", []) if x.get("symbol", "").endswith("_usdt")}
def d_hotcoin(s):
    d = _j(f"https://api.hotcoinfin.com/v1/depth?symbol={s}&step=60")["data"]["depth"]; return d["bids"], d["asks"]

def t_coinstore():
    return {x["symbol"][:-4].upper(): _row(x["symbol"], _f(x.get("amount")))
            for x in _j("https://api.coinstore.com/api/v1/market/tickers").get("data", []) if x.get("symbol", "").upper().endswith("USDT")}
def d_coinstore(s):
    d = _j(f"https://api.coinstore.com/api/v1/market/depth/{s}?depth=100")["data"]
    return [x[:2] for x in d.get("b") or d.get("bids") or []], [x[:2] for x in d.get("a") or d.get("asks") or []]

def t_binance():  # data-api.binance.vision: Binance public market data, not geo-blocked from the Mac (api.binance.com is, 451)
    return {x["symbol"][:-4]: _row(x["symbol"], _f(x.get("quoteVolume")))
            for x in _j("https://data-api.binance.vision/api/v3/ticker/24hr") if x["symbol"].endswith("USDT") and _f(x.get("quoteVolume")) > 0}
def d_binance(s):
    d = _j(f"https://data-api.binance.vision/api/v3/depth?symbol={s}&limit=500"); return d["bids"], d["asks"]

XSOURCES = dict(Binance=t_binance, HTX=t_htx, Ourbit=t_ourbit, Toobit=t_toobit, Bitrue=t_bitrue, WhiteBIT=t_whitebit, CoinW=t_coinw,
                Hotcoin=t_hotcoin, Coinstore=t_coinstore)
XDEPTH = dict(Binance=d_binance, HTX=d_htx, Ourbit=d_ourbit, Toobit=d_toobit, Bitrue=d_bitrue, WhiteBIT=d_whitebit, CoinW=d_coinw,
              Hotcoin=d_hotcoin, Coinstore=d_coinstore)
