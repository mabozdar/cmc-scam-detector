(function () {
  "use strict";
  const $ = (id) => document.getElementById(id);
  const esc = (s) => String(s).replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  let coins = [], meta = null, minMc = 100000;
  const bySlug = {};

  const usd = (n) => {
    if (n == null) return "n/a";
    for (const [l, s] of [[1e12, "T"], [1e9, "B"], [1e6, "M"], [1e3, "K"]]) if (Math.abs(n) >= l) return "$" + (n / l).toFixed(2) + s;
    return "$" + Math.round(n).toLocaleString();
  };
  const price = (p) => (p == null ? "n/a" : p >= 1 ? "$" + p.toLocaleString(undefined, { maximumFractionDigits: 2 }) : "$" + Number(p.toPrecision(4)));
  const pct = (v) => (v == null ? "n/a" : `<span class="${v >= 0 ? "up" : "dn"}">${v >= 0 ? "+" : ""}${v.toFixed(1)}%</span>`);
  const logo = (id) => `https://s2.coinmarketcap.com/static/img/coins/64x64/${id}.png`;
  const ageText = (d) => {
    if (!d) return "n/a";
    const days = Math.floor((Date.now() - new Date(d)) / 864e5);
    return days < 60 ? days + " days" : days < 730 ? Math.round(days / 30) + " months" : (days / 365).toFixed(1) + " years";
  };

  function renderMarket() {
    if (!meta) return;
    const fg = meta.fear_greed, g = meta.global;
    const hi = coins.filter((c) => c.verdict === "High").length;
    const up = new Date(meta.updated);
    $("market").innerHTML = [
      ["Fear & Greed", fg ? `${fg.value} · ${esc(fg.label)}` : "n/a"],
      ["Total market cap", g ? usd(g.total_market_cap) : "n/a"],
      ["Coins scanned", `${meta.count.toLocaleString()} (${hi} high risk)`],
      ["Data updated", up.toLocaleString(undefined, { month: "short", day: "numeric", hour: "2-digit", minute: "2-digit" })],
    ].map(([k, v]) => `<div class="m"><small>${k}</small><b>${v}</b></div>`).join("");
  }

  function renderCard(c) {
    const ratio = c.mc > 0 ? (c.v / c.mc).toFixed(2) + "x" : "n/a";
    const icon = { bad: "🚩", warn: "⚠️", good: "✅" };
    const fg = meta && meta.fear_greed ? `Market mood: Fear & Greed is ${meta.fear_greed.value} (${esc(meta.fear_greed.label)}). ${meta.fear_greed.value <= 25 ? "In fearful markets, small coins tend to fall hardest." : meta.fear_greed.value >= 75 ? "In greedy markets, pumps and rugs are more common." : ""}` : "";
    const tweet = encodeURIComponent(`I checked ${c.n} ($${c.s}) with Scam Coin Detector: ${c.verdict.toUpperCase()} risk (${c.score}/100).\n\nCheck any coin with live CoinMarketCap data 👇\nhttps://mabozdar.github.io/cmc-scam-detector/?coin=${c.slug}\n\nBy @MabMan338 #BuildwithCMC`);
    $("result").innerHTML = `<article class="card ${c.verdict}">
      <div class="head">
        <div class="coin"><img src="${logo(c.id)}" alt="" onerror="this.style.visibility='hidden'"><div><h3>${esc(c.n)} <span>${esc(c.s)}</span></h3><span>${c.r ? "CMC rank #" + c.r : "Unranked on CMC"}</span></div></div>
        <div class="verdict"><div class="ring" style="--p:${c.score}"><i>${c.score}</i></div><div class="vt">Risk verdict<b>${c.verdict} risk</b></div></div>
      </div>
      <ul class="reasons">${c.why.map((w) => `<li class="${w.sev}"><span>${icon[w.sev]}</span><span>${esc(w.text)}</span></li>`).join("")}</ul>
      <div class="stats">
        <div class="st"><small>Price</small><b>${price(c.p)}</b></div><div class="st"><small>Market cap</small><b>${usd(c.mc)}</b></div>
        <div class="st"><small>24h volume</small><b>${usd(c.v)}</b></div><div class="st"><small>Volume / market cap</small><b>${ratio}</b></div>
        <div class="st"><small>24h change</small><b>${pct(c.c24)}</b></div><div class="st"><small>7d change</small><b>${pct(c.c7)}</b></div>
        <div class="st"><small>Listed on CMC</small><b>${ageText(c.added)}</b></div><div class="st"><small>Market pairs</small><b>${c.pairs == null ? "n/a" : c.pairs.toLocaleString()}</b></div>
      </div>
      <p class="note">${fg}</p>
      <div class="actions"><a class="btn" target="_blank" rel="noopener" href="https://x.com/intent/tweet?text=${tweet}">Share on X</a>
      <a class="btn ghost" target="_blank" rel="noopener" href="https://coinmarketcap.com/currencies/${encodeURIComponent(c.slug)}/">View on CoinMarketCap</a></div>
      <p class="note">Not financial advice. Automated screening based on CoinMarketCap data, not a guarantee.</p>
    </article>`;
    history.replaceState(null, "", "?coin=" + encodeURIComponent(c.slug));
    $("result").scrollIntoView({ behavior: "smooth", block: "start" });
  }

  function search(t) {
    t = t.trim().toLowerCase();
    if (!t) return [];
    const sc = (c) => {
      const s = c.s.toLowerCase(), n = c.n.toLowerCase();
      if (s === t || c.slug === t) return 0;
      if (n === t) return 1;
      if (s.startsWith(t)) return 2;
      if (n.startsWith(t)) return 3;
      if (n.includes(t) || s.includes(t)) return 4;
      return 9;
    };
    return coins.map((c) => [sc(c), c]).filter((x) => x[0] < 9).sort((a, b) => a[0] - b[0] || (a[1].r || 1e9) - (b[1].r || 1e9)).slice(0, 7).map((x) => x[1]);
  }

  function showSugg(list) {
    const ul = $("sugg");
    if (!list.length) { ul.hidden = !$("q").value.trim(); ul.innerHTML = $("q").value.trim() ? `<li class="s">Not in the ${meta ? meta.count.toLocaleString() : ""} coins scanned. Very new or tiny coins can be checked live with the MCP tool below.</li>` : ""; return; }
    ul.hidden = false;
    ul.innerHTML = list.map((c, i) => `<li data-i="${i}"><img src="${logo(c.id)}" alt="" onerror="this.style.visibility='hidden'"><div><b>${esc(c.n)}</b> <span class="s">${esc(c.s)}</span></div><span class="rk">${c.r ? "#" + c.r : "unranked"}</span></li>`).join("");
    ul.querySelectorAll("li[data-i]").forEach((li) => li.addEventListener("mousedown", (e) => { e.preventDefault(); pick(list[li.dataset.i]); }));
  }

  function pick(c) { $("sugg").hidden = true; $("q").value = c.n; $("q").blur(); renderCard(c); }

  function renderRisky() {
    const list = coins.filter((c) => c.mc >= minMc && c.r && !c.stable && !c.tok).sort((a, b) => b.score - a.score || b.mc - a.mc).slice(0, 12);
    $("riskyNote").textContent = `Highest risk scores among ranked coins with a market cap of ${minMc ? usd(minMc) + " or more" : "any size"}. Tap one to see why.`;
    $("risky").innerHTML = list.length ? list.map((c, i) => `<li data-i="${i}"><img src="${logo(c.id)}" alt="" width="32" height="32" style="border-radius:50%" onerror="this.style.visibility='hidden'"><div class="n"><b>${esc(c.n)} <small>${esc(c.s)}</small></b><small>${usd(c.mc)} mcap · ${esc((c.why.find((w) => w.sev === "bad") || c.why[0]).text.slice(0, 70))}</small></div><span class="pill ${c.verdict}">${c.score} · ${c.verdict}</span></li>`).join("") : `<li class="empty">No coins match.</li>`;
    $("risky").querySelectorAll("li[data-i]").forEach((li) => li.addEventListener("click", () => renderCard(list[li.dataset.i])));
  }

  async function init() {
    try {
      const [c, m] = await Promise.all([fetch("data/coins.json").then((r) => r.json()), fetch("data/meta.json").then((r) => r.json())]);
      coins = c; meta = m;
    } catch (e) {
      $("result").innerHTML = `<div class="panel empty">Could not load the data. Please refresh.</div>`; return;
    }
    coins.forEach((c) => (bySlug[c.slug] = c));
    renderMarket(); renderRisky();
    $("quick").innerHTML = ["BTC", "SOL", "PEPE", "SHIB"].map((s) => `<button data-s="${s}">${s}</button>`).join("") + `<button data-r="1">🎲 Random risky coin</button>`;
    $("quick").addEventListener("click", (e) => {
      const b = e.target.closest("button"); if (!b) return;
      if (b.dataset.r) { const pool = coins.filter((c) => c.verdict === "High" && c.mc >= 1e5); renderCard(pool[Math.floor(Math.random() * pool.length)]); }
      else { const c = search(b.dataset.s)[0]; if (c) pick(c); }
    });
    const q = $("q"); let cur = [];
    q.addEventListener("input", () => { cur = search(q.value); showSugg(cur); });
    q.addEventListener("keydown", (e) => { if (e.key === "Enter" && cur[0]) { e.preventDefault(); pick(cur[0]); } });
    q.addEventListener("blur", () => setTimeout(() => ($("sugg").hidden = true), 150));
    q.addEventListener("focus", () => { if (q.value) showSugg(search(q.value)); });
    $("mcfilter").addEventListener("click", (e) => {
      const b = e.target.closest("button"); if (!b) return;
      minMc = +b.dataset.min; document.querySelectorAll("#mcfilter button").forEach((x) => x.classList.toggle("on", x === b)); renderRisky();
    });
    const slug = new URLSearchParams(location.search).get("coin");
    if (slug && bySlug[slug]) { renderCard(bySlug[slug]); window.scrollTo(0, 0); }
  }
  init();
})();
