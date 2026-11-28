"""Scam Coin Detector - rule-based risk engine.

One small, dependency-free module shared by the data pipeline (scripts/fetch_data.py)
and the MCP server (mcp/server.py). Input is a CoinMarketCap listing/quote object plus
an optional /v2/cryptocurrency/info object. Output is a 0-100 risk score, a verdict and
plain-English reasons. It is a screening heuristic, NOT financial advice.
"""
from datetime import datetime, timezone

LOW_MAX, MEDIUM_MAX = 24, 49  # score <=24 Low, 25-49 Medium, >=50 High


def usd(n):
    if n is None:
        return "n/a"
    n = float(n)
    for lim, s in ((1e12, "T"), (1e9, "B"), (1e6, "M"), (1e3, "K")):
        if abs(n) >= lim:
            return f"${n / lim:.2f}{s}"
    return f"${n:,.0f}"


def age_days(date_added, now=None):
    if not date_added:
        return None
    now = now or datetime.now(timezone.utc)
    d = datetime.fromisoformat(date_added.replace("Z", "+00:00"))
    return max((now - d).days, 0)


def slim_info(info):
    """Reduce a /v2/cryptocurrency/info entry to the few fields the engine needs."""
    if not info:
        return None
    u = info.get("urls") or {}
    return {
        "website": bool(u.get("website")),
        "twitter": bool(u.get("twitter")),
        "doc": bool(u.get("technical_doc")),
        "code": bool(u.get("source_code")),
        "chat": bool(u.get("chat") or u.get("reddit") or u.get("message_board")),
        "desc": len(info.get("description") or "") > 120,
        "notice": (info.get("notice") or "").strip()[:200],
    }


def is_tokenized(c):
    tags = {t["slug"] if isinstance(t, dict) else t for t in (c.get("tags") or [])}
    n = (c.get("name") or "").lower()
    return bool(tags & {"tokenized-stock", "tokenized-assets", "tokenized-etfs"}) or "tokenized" in n or "bstocks" in n


def score_coin(c, info=None, now=None):
    """Return dict(score, verdict, reasons=[{sev,text}]). sev: bad | warn | good."""
    q = (c.get("quote") or {}).get("USD") or {}
    tags = {t["slug"] if isinstance(t, dict) else t for t in (c.get("tags") or [])}  # listings: strings, quotes: objects
    tokenized = is_tokenized(c)
    stable = "stablecoin" in tags or tokenized  # price moves are not scored for pegged / real-world-asset tokens
    rank = c.get("cmc_rank")
    mcap = q.get("market_cap") or 0
    vol = q.get("volume_24h") or 0
    pairs = c.get("num_market_pairs")
    age = age_days(c.get("date_added"), now)
    ch24, ch7 = q.get("percent_change_24h"), q.get("percent_change_7d")
    pts, R = 0, []

    def add(p, sev, text):
        nonlocal pts
        pts += p
        R.append({"sev": sev, "text": text})

    # 1. Size
    mc = mcap or (c.get("self_reported_market_cap") or 0)
    if mcap == 0:
        if c.get("self_reported_market_cap"):
            add(10, "bad", f"CMC does not verify this coin's supply. The {usd(c['self_reported_market_cap'])} market cap is self-reported by the project.")
        else:
            add(12, "bad", "No market cap is available, so the coin's real size cannot be checked.")
    elif mcap < 1e5:
        add(18, "bad", f"Tiny market cap of {usd(mcap)}. Prices can be moved by a single trade.")
    elif mcap < 1e6:
        add(12, "bad", f"Very small market cap of {usd(mcap)}. Easy to manipulate.")
    elif mcap < 1e7:
        add(5, "warn", f"Small market cap of {usd(mcap)}.")

    # 2. Liquidity and wash-trading hints
    if vol < 1e4:
        add(14, "bad", f"Almost no trading: only {usd(vol)} volume in 24h. You may not be able to sell.")
    elif vol < 5e4:
        add(9, "bad", f"Very thin trading: {usd(vol)} volume in 24h.")
    elif vol < 2.5e5:
        add(4, "warn", f"Low trading volume: {usd(vol)} in 24h.")
    if mcap > 0 and not stable:
        ratio = vol / mcap
        if ratio > 5:
            add(14, "bad", f"Volume is {ratio:.1f}x the market cap in one day. That is a classic wash-trading or hype pattern.")
        elif ratio > 2:
            add(8, "warn", f"Volume is {ratio:.1f}x the market cap in 24h, unusually high. Could be hype or fake volume.")
        elif ratio < 0.001 and mcap > 1e6:
            add(6, "warn", f"Volume is only {ratio * 100:.3f}% of the market cap, so it is hard to exit a position.")

    # 3. Pumps and dumps
    if not stable:
        if ch24 is not None:
            if ch24 >= 100:
                add(14, "bad", f"Price jumped {ch24:.0f}% in 24h. Extreme pumps often reverse.")
            elif ch24 >= 50:
                add(9, "warn", f"Price is up {ch24:.0f}% in 24h, a sharp pump.")
            elif ch24 <= -50:
                add(14, "bad", f"Price crashed {abs(ch24):.0f}% in 24h. Possible dump or rug pull.")
            elif ch24 <= -30:
                add(8, "warn", f"Price dropped {abs(ch24):.0f}% in 24h.")
        if ch7 is not None:
            if ch7 >= 300:
                add(14, "bad", f"Price is up {ch7:.0f}% in 7 days. Parabolic moves rarely hold.")
            elif ch7 >= 100:
                add(8, "warn", f"Price is up {ch7:.0f}% in 7 days.")
            elif ch7 <= -70:
                add(12, "bad", f"Price collapsed {abs(ch7):.0f}% in 7 days.")
            elif ch7 <= -50:
                add(7, "warn", f"Price fell {abs(ch7):.0f}% in 7 days.")

    # 4. Age
    if age is not None:
        if age < 7:
            add(14, "bad", f"Brand new on CMC: listed {age} day(s) ago. No track record yet.")
        elif age < 30:
            add(9, "warn", f"Very new: listed on CMC {age} days ago.")
        elif age < 90:
            add(4, "warn", f"Young coin: listed {age} days ago.")

    # 5. Market spread
    if pairs is not None:
        if pairs <= 2:
            add(12, "bad", f"Only {pairs} market pair(s). Very few places to trade or exit.")
        elif pairs <= 5:
            add(7, "warn", f"Only {pairs} market pairs.")
        elif pairs <= 15:
            add(3, "warn", f"Limited availability: {pairs} market pairs.")

    # 6. Rank
    if rank is None:
        add(10, "bad", "No CMC rank, because the coin is too small or too illiquid to rank.")
    elif rank > 1500:
        add(6, "warn", f"Low CMC rank (#{rank}).")
    elif rank > 800:
        add(3, "warn", f"Lower-tier CMC rank (#{rank}).")

    # 7. Supply structure
    fdv = q.get("fully_diluted_market_cap") or 0
    if mcap > 0 and fdv / mcap > 10:
        add(6, "warn", f"Fully diluted value is {fdv / mcap:.0f}x the market cap. Large future token unlocks could dilute holders.")
    elif mcap > 0 and fdv / mcap > 3:
        add(3, "warn", f"Fully diluted value is {fdv / mcap:.1f}x the market cap.")

    # 8. Transparency (from /v2/cryptocurrency/info)
    if info:
        miss = []
        info_pts = 0
        if not info.get("website"):
            info_pts += 10; miss.append("website")
        if not info.get("twitter"):
            info_pts += 6; miss.append("X/Twitter account")
        if not info.get("doc"):
            info_pts += 3; miss.append("whitepaper")
        if not info.get("code"):
            info_pts += 3; miss.append("public source code")
        if not info.get("desc"):
            info_pts += 2; miss.append("real description")
        if miss:
            add(min(info_pts, 20), "bad" if info_pts >= 10 else "warn", "Missing on CMC: " + ", ".join(miss) + ".")
        else:
            add(0, "good", "Has a website, X account, whitepaper and public source code listed.")
        if info.get("notice"):
            add(10, "bad", f"CMC notice on this coin: \"{info['notice']}\"")

    # Mitigating factors
    if rank is not None and rank <= 100:
        pts -= 25; R.append({"sev": "good", "text": f"Top-100 coin (#{rank}) with deep liquidity."})
    elif rank is not None and rank <= 300:
        pts -= 12; R.append({"sev": "good", "text": f"Established mid/large cap (#{rank})."})
    if age is not None and age >= 1095:
        pts -= 8; R.append({"sev": "good", "text": f"Long track record: on CMC for {age // 365} years."})
    if pairs is not None and pairs >= 100:
        pts -= 6; R.append({"sev": "good", "text": f"Widely traded on {pairs:,} market pairs."})
    if tokenized:
        R.append({"sev": "warn", "text": "Tokenized real-world asset (stock/ETF). Its price follows an off-chain asset, so pump/dump and volume signals are not scored. Check the issuer, redemption rules and liquidity."})
    elif stable:
        R.append({"sev": "good", "text": "Tagged as a stablecoin, so price swings are not scored. Check the issuer separately."})

    score = max(0, min(100, pts))
    verdict = "Low" if score <= LOW_MAX else "Medium" if score <= MEDIUM_MAX else "High"
    order = {"bad": 0, "warn": 1, "good": 2}
    R.sort(key=lambda r: order[r["sev"]])
    return {"score": score, "verdict": verdict, "reasons": R}


def summarize(c, res, fng=None):
    """One-paragraph plain-English answer for agents/chat."""
    q = c["quote"]["USD"]
    bad = [r["text"] for r in res["reasons"] if r["sev"] == "bad"][:3]
    warn = [r["text"] for r in res["reasons"] if r["sev"] == "warn"][:2]
    flags = bad + warn
    s = f"{c['name']} ({c['symbol']}): {res['verdict'].upper()} risk, score {res['score']}/100. "
    s += f"Price ${q['price']:.6g}, market cap {usd(q.get('market_cap'))}, 24h volume {usd(q.get('volume_24h'))}. "
    s += (("Main red flags: " if res["verdict"] != "Low" else "Worth noting: ") + " ".join(flags)) if flags else "No major red flags found in the CMC data."
    if fng:
        s += f" Market mood: Fear & Greed {fng['value']} ({fng['value_classification']})."
    return s + " Screening heuristic only, not financial advice."
