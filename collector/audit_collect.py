"""One hourly order-book sample for the audit tab: every token from the list, on every exchange it trades on.
Shared by data/audit.py on the Mac (fallback) and the GitHub Actions job rr22s/mt-audit (main, every hour).
Runner mode (python3 audit_collect.py): token list from mt-relay, sample back to mt-relay KV (10 days)."""
import json, os, time, urllib.request, datetime as dt, concurrent.futures as cf
D = os.path.expanduser("~/bd/data/")
exec(open(D + "markets.py").read().split("# 1) tickers")[0])  # SOURCES, DEPTH, metrics (+ Bybit via mt-relay in j())
exec(open(D + "audit_extra.py").read()); SOURCES = {**SOURCES, **XSOURCES}; DEPTH = {**DEPTH, **XDEPTH}
KEEP = ("spread", "bid2", "ask2", "both2", "min2", "min1", "min10", "top3_min", "top10_min", "top20_min", "lv_min", "tot_min", "gap20", "vol")
RELAY = "https://mt-relay.howtoroma22.workers.dev"

def collect(tokens):
    """-> {BASE: {exchange: row}}; row = KEEP metrics + nobook/cut10 + sym/flags/listed."""
    TK = {}
    with cf.ThreadPoolExecutor(len(SOURCES)) as pool:
        futs = {ex: pool.submit(SOURCES[ex]) for ex in SOURCES}
        for ex, fu in futs.items():
            try: TK[ex] = fu.result(timeout=120)
            except Exception as e: TK[ex] = {}; print(ex, "tickers failed", str(e)[:60])
    OUT = {ex: {} for ex in SOURCES}; stop = []  # 15.12: a slow exchange (MEXC from the Mac) keeps what it got instead of being dropped
    def scan(ex):
        out = OUT[ex]
        for b in tokens:
            if stop: break
            r = TK.get(ex, {}).get(b)
            if not r: continue
            try: bids, asks = DEPTH[ex](r["sym"])
            except Exception: bids, asks = [], []
            m = metrics(bids, asks); time.sleep(0.12)
            row = dict(vol=round(r["vol"]), flags=r.get("flags", []), listed=r.get("listed", 0), sym=r["sym"])
            if m: m["vol"] = row["vol"]; row.update({k: m[k] for k in KEEP if k in m}); row["cut10"] = m.get("cut10", False); row["mid"] = m["mid"]
            else: row["nobook"] = True
            out[b] = row
        return ex, out
    pool = cf.ThreadPoolExecutor(len(SOURCES))
    futs = {pool.submit(scan, ex): ex for ex in SOURCES}
    done, late = cf.wait(futs, timeout=1500)
    stop.append(1); pool.shutdown(wait=False)
    SC = {ex: dict(o) for ex, o in OUT.items()}
    if late: print("late (partial):", ", ".join(f"{futs[f]} {len(OUT[futs[f]])}" for f in late), flush=True)
    res = {}
    for b in tokens:
        s = {ex: SC[ex][b] for ex in SC if b in SC[ex]}
        ref = sorted(r["mid"] for ex, r in s.items() if ex not in XSOURCES and r.get("mid"))
        if ref:  # extra exchanges: same ticker can be a different coin; drop pairs priced >25% away from the main venues
            med = ref[len(ref) // 2]
            s = {ex: r for ex, r in s.items() if ex not in XSOURCES or (r.get("mid") and abs(r["mid"] / med - 1) <= 0.25)}
        else: s = {ex: r for ex, r in s.items() if ex not in XSOURCES}
        if s: res[b] = {ex: {k: v for k, v in r.items() if k != "mid"} for ex, r in s.items()}
    return res

def relay(path, data=None, method="GET"):
    req = urllib.request.Request(RELAY + path, data=data, method=method, headers={"x-key": RELAY_KEY, "content-type": "application/json", "user-agent": "Mozilla/5.0 bd-crm"})
    with urllib.request.urlopen(req, timeout=60) as r: return json.load(r)

if __name__ == "__main__":
    T = dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M")
    tokens = relay("/tokens")
    res = collect(tokens)
    relay("/sample?t=" + T, json.dumps(res, separators=(",", ":")).encode(), "PUT")
    print("sample", T, len(res), "tokens,", sum(len(v) for v in res.values()), "pairs")
