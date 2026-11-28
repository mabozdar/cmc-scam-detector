#!/usr/bin/env python3
"""Fetch CoinMarketCap data and write data/coins.json + data/meta.json.

Needs env var CMC_API_KEY (a repo secret in GitHub Actions). Python stdlib only.
Credits per run: ~10 (top 2000 listings) + 2 (300 newest listings) + 1 (Fear & Greed)
+ 1 (global metrics) + ~1 per 100 coins whose /info is not cached yet.
"""
import json, os, sys, time, urllib.parse, urllib.request, urllib.error
from datetime import datetime, timezone

sys.path.insert(0, os.path.dirname(__file__))
from scoring import score_coin, slim_info, is_tokenized

BASE = "https://pro-api.coinmarketcap.com"
ROOT = os.path.join(os.path.dirname(__file__), "..")
DATA = os.path.join(ROOT, "data")
TOP_N, NEW_N, INFO_REFRESH_DAYS, INFO_REFRESH_MAX = 2000, 300, 14, 150
credits = 0


def call(path, params=None, optional=False):
    global credits
    url = BASE + path + ("?" + urllib.parse.urlencode(params) if params else "")
    req = urllib.request.Request(url, headers={"X-CMC_PRO_API_KEY": os.environ["CMC_API_KEY"], "Accept": "application/json"})
    for attempt in range(3):
        try:
            with urllib.request.urlopen(req, timeout=60) as r:
                j = json.load(r)
            credits += j["status"].get("credit_count", 0)
            return j["data"]
        except urllib.error.HTTPError as e:
            if e.code == 429 and attempt < 2:
                time.sleep(20); continue
            if optional:
                print(f"  skipped {path}: HTTP {e.code}"); return None
            raise
    return None


def load(name, default):
    try:
        with open(os.path.join(DATA, name)) as f:
            return json.load(f)
    except FileNotFoundError:
        return default


def main():
    os.makedirs(DATA, exist_ok=True)
    now = datetime.now(timezone.utc)
    ts = int(now.timestamp())

    print("Listings (top by rank)...")
    coins = {c["id"]: c for c in call("/v1/cryptocurrency/listings/latest", {"limit": TOP_N, "convert": "USD"})}
    print("Listings (newest)...")
    for c in call("/v1/cryptocurrency/listings/latest", {"limit": NEW_N, "sort": "date_added", "sort_dir": "desc", "convert": "USD"}):
        coins.setdefault(c["id"], c)

    print("Fear & Greed + global metrics...")
    fng = call("/v3/fear-and-greed/latest", optional=True)
    gm = call("/v1/global-metrics/quotes/latest", optional=True)

    # /v2/cryptocurrency/info is cached: only new coins (and a few stale ones) are fetched.
    cache = load("info_cache.json", {})
    stale = sorted((k for k, v in cache.items() if ts - v["t"] > INFO_REFRESH_DAYS * 86400), key=lambda k: cache[k]["t"])[:INFO_REFRESH_MAX]
    need = [str(i) for i in coins if str(i) not in cache] + stale
    print(f"Info for {len(need)} coins...")
    for i in range(0, len(need), 100):
        batch = call("/v2/cryptocurrency/info", {"id": ",".join(need[i:i + 100]), "skip_invalid": "true", "aux": "urls,description,notice"}, optional=True) or {}
        for k, v in batch.items():
            cache[str(k)] = {"t": ts, **slim_info(v)}
    cache = {k: v for k, v in cache.items() if int(k) in coins}  # drop coins that left the list

    out = []
    for cid, c in coins.items():
        q = c["quote"]["USD"]
        info = cache.get(str(cid))
        res = score_coin(c, info, now)
        out.append({
            "id": cid, "n": c["name"], "s": c["symbol"], "slug": c["slug"], "r": c.get("cmc_rank"),
            "p": q.get("price"), "mc": q.get("market_cap") or 0, "v": q.get("volume_24h") or 0,
            "c1": q.get("percent_change_1h"), "c24": q.get("percent_change_24h"), "c7": q.get("percent_change_7d"),
            "pairs": c.get("num_market_pairs"), "added": (c.get("date_added") or "")[:10],
            "info": bool(info), "stable": "stablecoin" in (c.get("tags") or []),
            "tok": is_tokenized(c),
            "score": res["score"], "verdict": res["verdict"], "why": res["reasons"],
        })
    out.sort(key=lambda x: (x["r"] is None, x["r"] or 0))

    meta = {
        "updated": now.strftime("%Y-%m-%dT%H:%M:%SZ"), "count": len(out),
        "fear_greed": {"value": fng["value"], "label": fng["value_classification"]} if fng else None,
        "global": {
            "total_market_cap": gm["quote"]["USD"]["total_market_cap"], "total_volume_24h": gm["quote"]["USD"]["total_volume_24h"],
            "btc_dominance": gm["btc_dominance"], "active_coins": gm.get("active_cryptocurrencies"),
        } if gm else None,
        "credits_used_this_run": credits,
    }
    with open(os.path.join(DATA, "coins.json"), "w") as f:
        json.dump(out, f, separators=(",", ":"))
    with open(os.path.join(DATA, "meta.json"), "w") as f:
        json.dump(meta, f, indent=1)
    with open(os.path.join(DATA, "info_cache.json"), "w") as f:
        json.dump(cache, f, separators=(",", ":"))
    print(f"Done: {len(out)} coins, {credits} credits used.")


if __name__ == "__main__":
    main()
