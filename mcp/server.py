#!/usr/bin/env python3
"""Scam Coin Detector MCP server (stdio, Python stdlib only, no pip install).

Tools for any MCP-capable AI agent (Claude Desktop, Cursor, Cline, ...):
  - check_coin_risk(symbol | slug): live CMC data -> Low/Medium/High verdict + reasons
  - get_market_mood(): Fear & Greed index + global market stats
Needs env var CMC_API_KEY. The key is read from the environment and never logged.
Credits: check_coin_risk = 2 (quotes + info), get_market_mood = 2.
"""
import json, os, sys, urllib.parse, urllib.request, urllib.error

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "scripts"))
from scoring import score_coin, slim_info, summarize

BASE = "https://pro-api.coinmarketcap.com"


def cmc(path, params=None):
    key = os.environ.get("CMC_API_KEY")
    if not key:
        raise RuntimeError("CMC_API_KEY environment variable is not set")
    url = BASE + path + ("?" + urllib.parse.urlencode(params) if params else "")
    req = urllib.request.Request(url, headers={"X-CMC_PRO_API_KEY": key, "Accept": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            return json.load(r)["data"]
    except urllib.error.HTTPError as e:
        try:
            msg = json.load(e)["status"]["error_message"]
        except Exception:
            msg = ""
        raise RuntimeError(f"CMC API error {e.code}: {msg}")


def fear_greed():
    try:
        d = cmc("/v3/fear-and-greed/latest")
        return {"value": d["value"], "value_classification": d["value_classification"]}
    except Exception:
        return None


def check_coin_risk(args):
    sym, slug = (args.get("symbol") or "").strip(), (args.get("slug") or "").strip()
    if not sym and not slug:
        raise ValueError("Provide 'symbol' (e.g. PEPE) or 'slug' (e.g. pepe)")
    data = cmc("/v2/cryptocurrency/quotes/latest", {"slug": slug.lower()} if slug else {"symbol": sym.upper()})
    coins = [x for v in data.values() for x in (v if isinstance(v, list) else [v])]
    coins.sort(key=lambda x: (x.get("cmc_rank") is None, x.get("cmc_rank") or 0))
    if not coins:
        raise ValueError("Coin not found on CoinMarketCap")
    c = coins[0]
    info = cmc("/v2/cryptocurrency/info", {"id": c["id"], "aux": "urls,description,notice"})
    info = info.get(str(c["id"]))
    info = info[0] if isinstance(info, list) else info
    res = score_coin(c, slim_info(info))
    fng = fear_greed()
    q = c["quote"]["USD"]
    out = {
        "name": c["name"], "symbol": c["symbol"], "cmc_rank": c.get("cmc_rank"), "verdict": res["verdict"] + " risk",
        "risk_score_0_100": res["score"], "summary": summarize(c, res, fng), "reasons": res["reasons"],
        "stats": {"price_usd": q["price"], "market_cap_usd": q.get("market_cap"), "volume_24h_usd": q.get("volume_24h"),
                  "change_24h_pct": q.get("percent_change_24h"), "change_7d_pct": q.get("percent_change_7d"),
                  "date_added": c.get("date_added"), "market_pairs": c.get("num_market_pairs")},
        "fear_and_greed": fng, "source": "CoinMarketCap API (live)",
        "disclaimer": "Heuristic screening, not financial advice.",
    }
    if len(coins) > 1:
        out["note"] = f"{len(coins)} coins share the symbol {c['symbol']}. Showing the highest ranked. Pass 'slug' to pick another: " + ", ".join(x["slug"] for x in coins[1:6])
    return out


def get_market_mood(_):
    g = cmc("/v1/global-metrics/quotes/latest")
    return {"fear_and_greed": fear_greed(), "total_market_cap_usd": g["quote"]["USD"]["total_market_cap"],
            "total_volume_24h_usd": g["quote"]["USD"]["total_volume_24h"], "btc_dominance_pct": g["btc_dominance"]}


TOOLS = {
    "check_coin_risk": (check_coin_risk, "Check how risky a cryptocurrency looks (possible scam, rug pull, pump and dump) using live CoinMarketCap data. Returns a Low/Medium/High verdict with plain-English reasons.",
                        {"type": "object", "properties": {"symbol": {"type": "string", "description": "Ticker, e.g. PEPE"}, "slug": {"type": "string", "description": "CMC slug, e.g. pepe (use if the symbol is ambiguous)"}}}),
    "get_market_mood": (get_market_mood, "Current crypto market mood: CMC Fear & Greed index and global market stats.", {"type": "object", "properties": {}}),
}


def reply(i, result=None, error=None):
    m = {"jsonrpc": "2.0", "id": i}
    m.update({"error": error} if error else {"result": result})
    sys.stdout.write(json.dumps(m) + "\n"); sys.stdout.flush()


def main():
    for line in sys.stdin:
        if not line.strip():
            continue
        try:
            msg = json.loads(line)
        except ValueError:
            continue
        m, i = msg.get("method"), msg.get("id")
        if i is None:  # notification
            continue
        if m == "initialize":
            reply(i, {"protocolVersion": msg.get("params", {}).get("protocolVersion", "2024-11-05"), "capabilities": {"tools": {}},
                      "serverInfo": {"name": "scam-coin-detector", "version": "1.0.0"}})
        elif m == "tools/list":
            reply(i, {"tools": [{"name": n, "description": d, "inputSchema": s} for n, (_, d, s) in TOOLS.items()]})
        elif m == "tools/call":
            p = msg.get("params", {})
            try:
                if p.get("name") not in TOOLS:
                    raise ValueError("Unknown tool")
                out = TOOLS[p["name"]][0](p.get("arguments") or {})
                reply(i, {"content": [{"type": "text", "text": json.dumps(out, indent=2)}]})
            except Exception as e:
                reply(i, {"content": [{"type": "text", "text": f"Error: {e}"}], "isError": True})
        elif m == "ping":
            reply(i, {})
        else:
            reply(i, error={"code": -32601, "message": "Method not found"})


if __name__ == "__main__":
    main()
