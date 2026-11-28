# 🛡️ Scam Coin Detector

**Type a coin name. Get a Low / Medium / High scam-risk verdict with plain-English reasons, powered by live CoinMarketCap API data.**

A project by [Crypto Man MAB](https://x.com/MabMan338) · Built for **Build with CMC: API Hackathon, Round 2** · Track: **AI Agents and Automation** · `#BuildwithCMC`

🌐 **Live app:** https://mabozdar.github.io/cmc-scam-detector/
💻 **Code:** https://github.com/mabozdar/cmc-scam-detector

<p align="center"><img src="assets/screenshot-desktop.png" width="620" alt="Desktop screenshot"> <img src="assets/screenshot-mobile.png" width="200" alt="Mobile screenshot"></p>

## What it does

Most crypto scams share the same fingerprints: a tiny market cap, almost no real volume, a wild pump, a brand-new listing, a handful of markets and no website. This project turns those fingerprints into an automated risk check that anyone can read.

1. **Website:** search any of the ~2,200 coins scanned (top 2,000 by rank plus the 300 newest listings) and get a verdict card: score 0-100, Low / Medium / High, reasons with 🚩 ⚠️ ✅ icons, key stats, a "Share on X" button and a live **"Riskiest coins right now"** list.
2. **Automation:** a GitHub Actions workflow runs every 2 hours, calls the CMC API, scores every coin and commits fresh `data/*.json`. The API key lives only in a GitHub secret, never in the frontend.
3. **AI agent tool (MCP):** a zero-dependency MCP server lets any AI agent (Claude, Cursor, etc.) call `check_coin_risk("PEPE")` and get a live CMC-based verdict as structured JSON plus a one-paragraph answer.

No paid LLM key is needed. The agent's reasoning is a transparent rule engine, so every verdict is explainable and reproducible.

## Risk signals

| Signal | What triggers it |
|---|---|
| Size | Market cap under $10M (more under $1M / $100K), or no verified market cap (self-reported supply only) |
| Liquidity | 24h volume under $250K (more under $50K / $10K) |
| Wash-trading hint | 24h volume more than 2x (5x) the market cap |
| Pump / dump | 24h change over +50% / +100% or under -30% / -50%; 7d over +100% / +300% or under -50% / -70% |
| Age | Listed on CMC less than 7 / 30 / 90 days ago (`date_added`) |
| Market spread | 15 or fewer market pairs (`num_market_pairs`) |
| Rank | Missing or low `cmc_rank` |
| Supply | Fully diluted market cap over 3x / 10x the market cap |
| Transparency | No website, X account, whitepaper, source code or description on CMC; a CMC `notice` on the coin |
| Trust signals (lower the score) | Top-100 / top-300 rank, 3+ years on CMC, 100+ market pairs |
| Market context | Fear & Greed index shown with every verdict |

Score under 25 = **Low**, 25-49 = **Medium**, 50+ = **High**. Stablecoins and tokenized stocks/ETFs are not scored on price swings. See [`scripts/scoring.py`](scripts/scoring.py), the whole engine is about 150 lines.

## CMC API endpoints used

| Endpoint | Used for | Works on our plan |
|---|---|---|
| `GET /v1/cryptocurrency/listings/latest` | Top 2,000 by rank, and the 300 newest (`sort=date_added`). Price, market cap, volume, 1h/24h/7d change, `date_added`, `num_market_pairs`, `cmc_rank`, supply, tags | ✅ |
| `GET /v2/cryptocurrency/info` | Website, X, whitepaper, source code, description and CMC notices (transparency check). Cached, only new coins are fetched | ✅ |
| `GET /v2/cryptocurrency/quotes/latest` | Live single-coin lookup in the MCP tool | ✅ |
| `GET /v3/fear-and-greed/latest` | Market mood context | ✅ |
| `GET /v1/global-metrics/quotes/latest` | Total market cap, BTC dominance | ✅ |
| `GET /v1/key/info` | Checking plan limits and credits | ✅ |
| `GET /v1/cryptocurrency/trending/latest`, `/trending/gainers-losers`, `/v2/cryptocurrency/market-pairs/latest` | Not available on the free plan (HTTP 403), so the project works without them | ❌ |

Credits: about 12 per scheduled run (about 4,300 per month on a 15,000-credit plan), plus 2 per live MCP check.

### Sample real request

```bash
curl -H "X-CMC_PRO_API_KEY: $CMC_API_KEY" \
  "https://pro-api.coinmarketcap.com/v2/cryptocurrency/quotes/latest?symbol=PEPE"
```

Trimmed response (real data from our run on 2026-11-28):

```json
{
  "id": 24478,
  "name": "Pepe",
  "symbol": "PEPE",
  "slug": "pepe",
  "date_added": "2023-04-17T06:18:08.000Z",
  "num_market_pairs": 733,
  "cmc_rank": 43,
  "quote": {
    "USD": {
      "price": 3.4518e-06,
      "volume_24h": 270920690.30,
      "percent_change_24h": -3.78,
      "percent_change_7d": 7.08,
      "market_cap": 1428259004.18,
      "fully_diluted_market_cap": 1428259004.18
    }
  }
}
```

Resulting verdict: **Low risk (0/100)**: top-50 coin, 3 years of history, 733 markets. The only note is that CMC lists no whitepaper or source code.

## What the API made possible, and where it got in the way

**What it made possible**
- One `listings/latest` call returns everything a scam check needs for 200 coins at once (volume, market cap, age, pairs, rank, changes), so we can scan the whole market for ~10 credits.
- `sort=date_added` gives us the newest coins directly, which is exactly where most scams live.
- `/v2/cryptocurrency/info` makes a transparency check possible (no website, no X, no whitepaper, CMC notices) with data nobody else bundles.
- `self_reported_market_cap` vs `market_cap` reveals coins whose supply CMC has not verified.
- The Fear & Greed endpoint gives every verdict real market context.

**Where it got in the way**
- **CORS:** CMC blocks browser calls and the API key cannot be exposed, so a pure static site cannot call it. We solved it with a scheduled GitHub Action that pre-computes JSON, plus the MCP server for live checks.
- **Plan limits:** `trending`, `gainers-losers` and `market-pairs` return 403 on the free plan, so we use `num_market_pairs`, 24h/7d changes and `date_added` instead.
- **Duplicate symbols:** 33 coins are called PEPE. The MCP tool picks the highest-ranked and lists the other slugs so the agent can ask for a specific one.
- **Inconsistent tags:** the quotes endpoint returns tags as objects while listings returns strings, and some tokenized stocks lack the `tokenized-stock` tag, so we also match on the name.
- **Credit cost:** `/info` is 1 credit per 100 coins, so we cache it and only refresh new coins.

## How to run

Requires Python 3.9+ (standard library only, nothing to install).

```bash
export CMC_API_KEY=your-key            # get one free at https://pro.coinmarketcap.com
python3 scripts/fetch_data.py          # writes data/coins.json, data/meta.json
python3 -m http.server 8000            # open http://localhost:8000
```

### Deploy your own copy (free)

1. Fork or upload this repo to GitHub as `cmc-scam-detector` (public).
2. **Settings → Secrets and variables → Actions → New repository secret**: name `CMC_API_KEY`, value is your key.
3. **Settings → Actions → General → Workflow permissions → Read and write permissions → Save.**
4. **Settings → Pages → Source: Deploy from a branch → `main` / `/ (root)` → Save.**
5. **Actions → Update CMC data → Run workflow** once. After that it refreshes every 2 hours.

## MCP server for AI agents

`mcp/server.py` is a stdio [Model Context Protocol](https://modelcontextprotocol.io) server written with only the Python standard library.

**Tools**

| Tool | What it does |
|---|---|
| `check_coin_risk` | Input `symbol` (e.g. `PEPE`) or `slug`. Calls CMC live (`quotes/latest` + `info`), returns verdict, score, reasons, stats, Fear & Greed and a plain-English summary. 2 credits per call. |
| `get_market_mood` | Fear & Greed index plus global market stats. |

**Add it to Claude Desktop / Cursor / any MCP client** (`claude_desktop_config.json` or `.cursor/mcp.json`):

```json
{
  "mcpServers": {
    "scam-coin-detector": {
      "command": "python3",
      "args": ["/absolute/path/to/cmc-scam-detector/mcp/server.py"],
      "env": { "CMC_API_KEY": "your-own-cmc-key" }
    }
  }
}
```

Restart the client, then ask: *"Is ANT a scam coin?"* or *"Check the risk of PEPE using Scam Coin Detector."*

**Test it from a terminal**

```bash
export CMC_API_KEY=your-key
printf '%s\n' '{"jsonrpc":"2.0","id":1,"method":"initialize","params":{}}' \
  '{"jsonrpc":"2.0","id":2,"method":"tools/call","params":{"name":"check_coin_risk","arguments":{"symbol":"PEPE"}}}' \
  | python3 mcp/server.py
```

## Project structure

```
index.html, style.css, app.js     Static frontend (no build step, no API key)
data/coins.json, meta.json        Generated by the workflow (scored coins, market mood)
data/info_cache.json              Cached /info transparency flags
scripts/scoring.py                Rule-based risk engine (shared)
scripts/fetch_data.py             CMC fetch + scoring pipeline
mcp/server.py                     MCP server (check_coin_risk, get_market_mood)
.github/workflows/update-data.yml Scheduled data refresh
```

## Disclaimer

⚠️ **Not financial advice.** Scam Coin Detector is an automated screening heuristic based on public CoinMarketCap data. A Low verdict does not mean a coin is safe, and a High verdict does not prove a scam. Always do your own research.

---
Built by [Crypto Man MAB](https://x.com/MabMan338) · Data by [CoinMarketCap API](https://coinmarketcap.com/api/)
