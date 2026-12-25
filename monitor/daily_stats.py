"""Daily (24h) token stats chart -> Telegram channel every 24 hours. DISABLED until launch:
needs AGENT76_TOKEN_CONTRACT set AND DAILY_STATS_ENABLED=1 (legacy HOURLY_STATS_ENABLED=1 also accepted), else log only."""
import io, os, time, json, urllib.request
CHANNEL = -1005954004112
def config(env=None):
    env = os.environ if env is None else env
    return {"contract": (env.get("AGENT76_TOKEN_CONTRACT") or "").strip(),
            "enabled": env.get("DAILY_STATS_ENABLED") == "1" or env.get("HOURLY_STATS_ENABLED") == "1"}
def active(env=None):
    c = config(env); return bool(c["contract"] and c["enabled"])
def fetch_stats(contract):
    import agent76_monitor as mon
    pair = mon.best_pair(mon.fetch_dexscreener_pairs(contract), contract) \
        or mon.fetch_geckoterminal_pair(contract) or {}
    tx = (pair.get("txns") or {}).get("h24") or {}
    vol = (pair.get("volume") or {}).get("h24")
    chg = (pair.get("priceChange") or {}).get("h24")
    prices = _ohlcv(pair.get("pairAddress"))
    return {"buys": tx.get("buys"), "sells": tx.get("sells"),
            "buy_usd": None, "sell_usd": None, "volume": vol,
            "mcap": pair.get("marketCap") or pair.get("fdv"), "change": chg,
            "holders": None, "liquidity": (pair.get("liquidity") or {}).get("usd"),
            "prices": prices, "source": pair.get("dexId") or "DexScreener"}
def _ohlcv(pool):
    if not pool: return []
    try:
        req = urllib.request.Request(
            f"https://api.geckoterminal.com/api/v2/networks/solana/pools/{pool}"
            "/ohlcv/hour?aggregate=1&limit=24",
            headers={"Accept": "application/json"})
        with urllib.request.urlopen(req, timeout=15) as r:
            rows = json.load(r)["data"]["attributes"]["ohlcv_list"]
        return [float(x[4]) for x in reversed(rows)]
    except Exception:
        return []
def _fmt(v, money=False):
    if v is None: return "n/a"
    return f"${v:,.0f}" if money else f"{v:,}"
def caption(s):
    chg = "n/a" if s.get("change") is None else f"{s['change']:+.1f}%"
    return (f"🛰️ Agent 76 — 24h Stats (past 24 hours)\n"
            f"🟢 Buys {_fmt(s.get('buys'))} • 🔴 Sells {_fmt(s.get('sells'))} • "
            f"Volume {_fmt(s.get('volume'), True)}\n"
            f"MCap {_fmt(s.get('mcap'), True)} ({chg}) • Liq {_fmt(s.get('liquidity'), True)} • "
            f"Holders {_fmt(s.get('holders'))}\n"
            f"Source: {s.get('source','DexScreener')}. Not financial advice. DYOR.\n"
            "Agent 76. No hype. Just checks.")
def render(s):
    from PIL import Image, ImageDraw, ImageFont
    W, H = 880, 620
    img = Image.new("RGB", (W, H), (11, 16, 32)); d = ImageDraw.Draw(img)
    def font(n, bold=False):
        for p in (f"/usr/share/fonts/truetype/dejavu/DejaVuSans{'-Bold' if bold else ''}.ttf",):
            try: return ImageFont.truetype(p, n)
            except Exception: pass
        return ImageFont.load_default()
    d.text((36, 28), "Agent 76 - 24h Stats", font=font(38, True), fill=(232, 236, 255))
    d.text((36, 78), "Past 24 hours", font=font(24), fill=(154, 167, 208))
    chg = s.get("change")
    cards = [("Buys", _fmt(s.get("buys")) + (f"  {_fmt(s['buy_usd'],True)}" if s.get("buy_usd") else ""), (74, 222, 128)),
             ("Sells", _fmt(s.get("sells")) + (f"  {_fmt(s['sell_usd'],True)}" if s.get("sell_usd") else ""), (248, 113, 113)),
             ("Volume", _fmt(s.get("volume"), True), (232, 236, 255)),
             ("MCap", _fmt(s.get("mcap"), True) + ("" if chg is None else f"  {chg:+.1f}%"),
              (74, 222, 128) if (chg or 0) >= 0 else (248, 113, 113))]
    for i, (label, val, col) in enumerate(cards):
        x, y = 36 + (i % 2) * 416, 126 + (i // 2) * 118
        d.rounded_rectangle([x, y, x + 392, y + 100], 18, fill=(21, 28, 56))
        d.text((x + 22, y + 14), label, font=font(24), fill=(154, 167, 208))
        d.text((x + 22, y + 46), val, font=font(34, True), fill=col)
    d.rounded_rectangle([36, 374, 844, 520], 18, fill=(16, 23, 54))
    prices = [p for p in (s.get("prices") or []) if p]
    if len(prices) >= 2:
        lo, hi = min(prices), max(prices); span = (hi - lo) or hi or 1
        pts = [(60 + i * 760 / (len(prices) - 1),
                500 - (p - lo) / span * 100) for i, p in enumerate(prices)]
        d.line(pts, fill=(74, 222, 128), width=4)
    else:
        d.text((60, 430), "Price chart n/a", font=font(24), fill=(154, 167, 208))
    d.text((36, 536), f"Holders {_fmt(s.get('holders'))}   Liquidity {_fmt(s.get('liquidity'), True)}",
           font=font(24), fill=(154, 167, 208))
    d.text((36, 574), "Agent 76. No hype. Just checks.", font=font(24, True), fill=(232, 236, 255))
    buf = io.BytesIO(); img.save(buf, "PNG"); return buf.getvalue()
def post_once(env=None, api_send=None, stats=None):
    if not active(env):
        print("daily_stats disabled (no contract/enable flag), log only", flush=True)
        return False
    s = stats or fetch_stats(config(env)["contract"])
    png, cap = render(s), caption(s)
    if api_send: return bool(api_send(CHANNEL, png, cap))
    import groupbot
    return _send_photo(groupbot.TOKEN, CHANNEL, png, cap)
def _send_photo(token, chat_id, png, cap):
    boundary = "----agent76daily"
    body = (f"--{boundary}\r\nContent-Disposition: form-data; name=\"chat_id\"\r\n\r\n{chat_id}\r\n"
            f"--{boundary}\r\nContent-Disposition: form-data; name=\"caption\"\r\n\r\n{cap}\r\n"
            f"--{boundary}\r\nContent-Disposition: form-data; name=\"photo\"; filename=\"stats.png\"\r\n"
            "Content-Type: image/png\r\n\r\n").encode() + png + f"\r\n--{boundary}--\r\n".encode()
    req = urllib.request.Request(f"https://api.telegram.org/bot{token}/sendPhoto", data=body,
        headers={"Content-Type": f"multipart/form-data; boundary={boundary}"})
    with urllib.request.urlopen(req, timeout=30) as r:
        return bool(json.load(r).get("ok"))
INTERVAL = 86400
def loop(interval=INTERVAL):
    while True:
        try: post_once()
        except Exception as e: print("daily_stats error", e, flush=True)
        time.sleep(interval)
EXAMPLE = {"buys": 142, "sells": 87, "buy_usd": 18420, "sell_usd": 9310,
           "volume": 27730, "mcap": 86400, "change": 12.4, "holders": 312,
           "liquidity": 24900, "source": "example",
           "prices": [10, 10.4, 10.2, 11, 11.3, 12, 11.7, 13, 12.6]}
def public_stats(env=None, fetch=None):
    """Website live stats: disabled pre-launch, never guessed numbers."""
    if not active(env):
        return {"live": False, "message": "Stats go live at launch"}
    s = (fetch or fetch_stats)(config(env)["contract"])
    keys = ("buys", "sells", "buy_usd", "sell_usd", "volume", "mcap",
            "change", "holders", "liquidity", "source")
    return {"live": True, "window": "past 24 hours",
            **{k: s.get(k) for k in keys}}
