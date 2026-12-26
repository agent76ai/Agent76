"""Real-time buy alerts for exact contract watched per group.
Polls signatures for the mint, parses token-balance deltas: a buy is a
wallet whose balance of the exact mint increased. Never guesses: if a
transaction cannot be parsed as a buy, no alert is posted."""
import time
import wallet, agent76_monitor as mon

_cache = {}
DEFAULT_BUY_IMAGE = "https://agent76.agent76ai.workers.dev/assets/agent76-new-buy.webp"
_default_file_id = [None]  # learned from first sendPhoto; URL fetch per alert is slow
_img_cache = {}
_card_cache = {}
_slot_cache = {}
def send_ad_slot(api, chat_id, slot, buttons):
    """Second message: big sponsored slot image + Visit/Chart/Buy/Check."""
    import groupbot, adcard, ads as _ads
    btns = {"inline_keyboard": [_ads.slot_button_row(slot)] + buttons["inline_keyboard"]}
    key = (slot.get("id"), slot.get("name"), slot.get("link"), slot.get("logo_file_id"))
    jpeg = _slot_cache.get(key)
    if jpeg is None:
        logo = _fetch_image(f"logo:{slot.get('logo_file_id')}",
                            lambda: groupbot.download_file(slot["logo_file_id"]))
        jpeg = adcard.render_slot(slot, logo)
        _slot_cache.clear(); _slot_cache[key] = jpeg
    r = groupbot.api_photo_bytes(int(chat_id), jpeg, "", btns)
    if r.get("ok"):
        return r
    return api("sendMessage", {"chat_id": int(chat_id), "text": _ads.slot_block(slot).strip(),
                               "parse_mode": "HTML", "reply_markup": btns})
def send_default_video(api, chat_id, text, buttons):
    """Exact money-throw video on top, caption below. file_id cached."""
    if _default_file_id[0]:
        payload = {"chat_id": int(chat_id), "video": _default_file_id[0],
                   "caption": text, "parse_mode": "HTML"}
        if buttons: payload["reply_markup"] = buttons
        return api("sendVideo", payload)
    import groupbot as _gb, os as _os
    _vp = _os.path.join(_os.path.dirname(__file__), "assets", "buyvideo.mp4")
    r = _gb.api_video_bytes(int(chat_id), open(_vp, "rb").read(), text, buttons)
    _vid = (r.get("result") or {}).get("video") or {}
    if _vid.get("file_id"):
        _default_file_id[0] = _vid["file_id"]
    return r
def _fetch_image(key, loader):
    if key not in _img_cache:
        try:
            import io as _io
            from PIL import Image as _Image
            data = loader()
            _img_cache[key] = _Image.open(_io.BytesIO(data)).convert("RGB") if data else None
        except Exception as e:
            DIAG["card_error"] = f"fetch {key}: {type(e).__name__}: {e}"[:250]
            print("image fetch error", key, e, flush=True)
            _img_cache[key] = None
    return _img_cache[key]
def send_card(chat_id, grp, text, buttons, slot):
    """Render + send the mockup-v2 card. Returns Telegram result or None to
    fall back to the embedded-text layout."""
    return None  # classic layout at Will's order Dec 26: video top, caption below
    try:
        import groupbot, adcard, ads as _ads, urllib.request as _u
        media, mtype = grp.get("buy_media"), grp.get("buy_media_type")
        if media and mtype != "photo":
            return None  # custom video/GIF keeps the classic layout
        if media:
            top = _fetch_image(f"top:{media}", lambda: groupbot.download_file(media))
        else:
            def _default_bytes():
                import os as _os
                p = _os.path.join(_os.path.dirname(__file__), "assets", "agent76-new-buy.webp")
                if _os.path.exists(p):
                    return open(p, "rb").read()
                req = _u.Request(DEFAULT_BUY_IMAGE, headers={"User-Agent": "Agent76Bot/1.0"})
                return _u.urlopen(req, timeout=30).read()
            top = _fetch_image("top:default", _default_bytes)
        logo = (_fetch_image(f"logo:{slot.get('logo_file_id')}",
                            lambda: groupbot.download_file(slot["logo_file_id"]))
                if slot else None)
        if top is None:
            DIAG["card_error"] = "top image fetch failed"
            return None
        lines = adcard.plain_lines(text)
        if not media:  # default top = money-throw NEW BUY video (Will, Dec 26)
            btns = ({"inline_keyboard": [_ads.slot_button_row(slot)] + buttons["inline_keyboard"]}
                    if slot else buttons)
            _ck = (text, (slot or {}).get("id"), (slot or {}).get("name"))
            mp4 = _card_cache.get(_ck)
            if mp4 is None:
                mp4 = adcard.render_mp4(lines, slot, logo)
                if mp4:
                    _card_cache.clear(); _card_cache[_ck] = mp4
            if mp4:
                r = groupbot.api_video_bytes(chat_id, mp4, "", btns)
                if r.get("ok"):
                    return r
                DIAG["card_error"] = f"sendVideo: {r}"[:250]
            gif = adcard.render_gif(lines, slot, logo)
            if gif:
                btns = ({"inline_keyboard": [_ads.slot_button_row(slot)] + buttons["inline_keyboard"]}
                        if slot else buttons)
                r = groupbot.api_animation_bytes(chat_id, gif, "", btns)
                if r.get("ok"):
                    return r
                DIAG["card_error"] = f"sendAnimation: {r}"[:250]
        jpeg = adcard.render(top, lines, slot, logo)
        caption = ""  # contract already in card info above the ad (Will, Dec 26)
        btns = ({"inline_keyboard": [_ads.slot_button_row(slot)] + buttons["inline_keyboard"]}
                if slot else buttons)
        r = groupbot.api_photo_bytes(chat_id, jpeg, caption, btns)
        if not r.get("ok"):
            DIAG["card_error"] = f"sendPhoto: {r}"[:250]
        return r if r.get("ok") else None
    except Exception as e:
        DIAG["card_error"] = f"{type(e).__name__}: {e}"[:250]
        print("card send error", e, flush=True)
        return None
DIAG = {"last_poll": None, "watching": [], "sent_total": 0, "last_error": None, "last_sent": None, "fresh": 0, "parsed_buys": 0, "below_min": 0, "send_fail": 0, "sigs": 0, "ad_shown": 0, "ad_capped_or_none": 0, "ad_last_reason": None, "card_shown": 0, "card_fallback": 0, "card_error": None}

def parse_buy(tx, mint, exclude_owners=()):
    if not tx or (tx.get("meta") or {}).get("err"):
        return None
    meta = tx["meta"]
    def balances(key):
        out = {}
        for b in meta.get(key) or []:
            if b.get("mint") != mint:
                continue
            amt = ((b.get("uiTokenAmount") or {}).get("uiAmount")) or 0
            out[b.get("owner")] = out.get(b.get("owner"), 0) + amt
        return out
    pre, post = balances("preTokenBalances"), balances("postTokenBalances")
    signers = {k.get("pubkey") for k in
               ((tx.get("transaction") or {}).get("message") or {}).get("accountKeys") or []
               if isinstance(k, dict) and k.get("signer")}
    best = None
    for owner, after in post.items():
        if owner in exclude_owners or (signers and owner not in signers):
            continue
        delta = after - pre.get(owner, 0)
        if delta > 0 and (best is None or delta > best["amount"]):
            best = {"buyer": owner, "amount": delta, "holding_after": after}
    if not best:
        return None
    # Spent: other-token decrease by same owner, else SOL decrease of signer
    def other(key):
        out = {}
        for b in meta.get(key) or []:
            if b.get("mint") == mint or b.get("owner") != best["buyer"]:
                continue
            amt = ((b.get("uiTokenAmount") or {}).get("uiAmount")) or 0
            out[b["mint"]] = out.get(b["mint"], 0) + amt
        return out
    opre, opost = other("preTokenBalances"), other("postTokenBalances")
    spent = None
    for m, before in opre.items():
        d = before - opost.get(m, 0)
        if d > 0 and (spent is None or d > spent[1]):
            spent = (m, d)
    best["spent_mint"] = spent[0] if spent else None
    best["spent_amount"] = spent[1] if spent else None
    keys = [k.get("pubkey") if isinstance(k, dict) else k
            for k in ((tx.get("transaction") or {}).get("message") or {}).get("accountKeys") or []]
    if best["buyer"] in keys:
        i = keys.index(best["buyer"])
        pre_bal = (meta.get("preBalances") or [0] * (i + 1))[i]
        post_bal = (meta.get("postBalances") or [0] * (i + 1))[i]
        sol = (pre_bal - post_bal) / 1e9
        if sol > 0.001:
            best["spent_sol"] = sol
    return best

def market(mint):
    now = time.time()
    hit = _cache.get(mint)
    if hit and now - hit[0] < 60:
        return hit[1]
    pairs = mon.fetch_dexscreener_pairs(mint)
    pair = mon.best_pair(pairs, mint) or mon.fetch_geckoterminal_pair(mint)
    pools = {x.get("pairAddress") for x in (pairs or [])
             if ((x.get("baseToken") or {}).get("address") == mint)}
    _cache[mint] = (now, (pair, pools))
    return pair, pools

def alert_text(mint, sig, buy, pair, socials=None):
    bt = (pair or {}).get("baseToken") or {}
    symbol = bt.get("symbol") or "TOKEN"
    price = float((pair or {}).get("priceUsd") or 0)
    usd = buy["amount"] * price
    heads = "🕵️" * max(1, min(10, int(usd // 50) + 1))
    spent = ""
    if buy.get("spent_sol"):
        spent = f"💰 {buy['spent_sol']:.4f} SOL (${usd:,.2f})\n"
    elif buy.get("spent_amount"):
        sym = {"EPjFWdd5AufqSSqeM2qN1xzybapC8G4wEGGkZwyTDt1v": "USDC",
               "So11111111111111111111111111111111111111112": "SOL"}.get(
                   buy.get("spent_mint"), "tokens")
        spent = f"💰 {buy['spent_amount']:,.4f} {sym} (${usd:,.2f})\n"
    else:
        spent = f"💰 ${usd:,.2f}\n"
    mcap = (pair or {}).get("marketCap") or (pair or {}).get("fdv")
    liq = ((pair or {}).get("liquidity") or {}).get("usd")
    text = (f"🛰️ NEW | {symbol} BUY!\nby @Agent76AIBot\n\n{heads}\n{spent}"
            f"🪙 {symbol} {buy['amount']:,.2f} "
            f"(<a href=\"https://solscan.io/tx/{sig}\">Tx</a>)\n"
            f"👛 Buyer holds {buy['holding_after']:,.2f} "
            f"(<a href=\"https://solscan.io/account/{buy['buyer']}\">Wallet</a>)\n")
    if mcap: text += f"📈 MCap: ${mcap:,.0f}\n"
    if liq: text += f"💧 Liquidity (top pair): ${liq:,.0f}\n"
    if socials:
        links = " | ".join(f'<a href="{v}">{k}</a>' for k, v in socials.items() if v)
        if links: text += f"\n📣 Socials: {links}"
    text += f"\n🔎 Contract: <code>{mint}</code>"
    buttons = {"inline_keyboard": [[
        {"text": "📊 Chart", "url": f"https://dexscreener.com/solana/{mint}"},
        {"text": "💵 Buy", "url": f"https://jup.ag/swap/SOL-{mint}"},
        {"text": "🛰️ Check", "url": "https://t.me/Agent76AIBot"},
    ]]}
    return text, buttons, usd

def poll_once(state, api):
    """One poll pass: each distinct watched mint polled once, alerts fanned
    out to every group watching it. Per-group last_sigs/socials/min-buy/media
    preserved. Returns alerts sent."""
    sent = 0
    DIAG["last_poll"] = int(time.time())
    watchers = {}
    for chat_id, grp in list(state["groups"].items()):
        for mint in (grp.get("tokens") or ([grp["token"]] if grp.get("token") else [])):
            watchers.setdefault(mint, []).append((chat_id, grp))
    DIAG["fresh"] = DIAG["parsed_buys"] = DIAG["below_min"] = DIAG["sigs"] = 0
    DIAG["watching"] = [{"mint": m[:8] + "…" + m[-4:], "groups": len(gs)} for m, gs in watchers.items()]
    for mint, groups in watchers.items():
        try:
            sigs = wallet.rpc("getSignaturesForAddress", [mint, {"limit": 100}]) or []
            DIAG["sigs"] += len(sigs)
        except Exception as e:
            DIAG["last_error"] = f"signatures {mint[:8]}: {e}"[:200]
            continue
        if not sigs:
            continue
        newest = sigs[0].get("signature")
        # Per-group fresh lists from the single signatures fetch.
        per_group = []
        for chat_id, grp in groups:
            grp.setdefault("last_sigs", {})
            if not grp["last_sigs"].get(mint):
                grp["last_sigs"][mint] = newest
                continue
            fresh = []
            for s in sigs:
                if s.get("signature") == grp["last_sigs"][mint]:
                    break
                if not s.get("err"):
                    fresh.append(s.get("signature"))
            grp["last_sigs"][mint] = newest
            DIAG["fresh"] += len(fresh)
            if fresh:
                per_group.append((chat_id, grp, list(reversed(fresh[:10]))))
        if not per_group:
            continue
        pair, pools = market(mint)
        tx_cache, buy_cache = {}, {}
        for chat_id, grp, fresh in per_group:
            for sig in fresh:
                if sig not in tx_cache:
                    try:
                        tx_cache[sig] = wallet.rpc("getTransaction", [sig, {
                            "encoding": "jsonParsed",
                            "maxSupportedTransactionVersion": 1}])
                    except Exception:
                        tx_cache[sig] = None
                    buy_cache[sig] = (parse_buy(tx_cache[sig], mint,
                                                 exclude_owners=pools)
                                       if tx_cache[sig] else None)
                buy = buy_cache[sig]
                if not buy:
                    continue
                DIAG["parsed_buys"] += 1
                text, buttons, usd = alert_text(mint, sig, buy, pair,
                                                grp.get('socials'))
                if usd < float(grp.get("buy_min_usd") or 10):
                    DIAG["below_min"] += 1
                    continue
                try:
                    import ads as _ads
                    _slot = _ads.pick_capped(int(chat_id), grp, groups=state["groups"], cap=0)  # ad on every buy (Will, Dec 26)
                except Exception as e:
                    _slot = None; print("buy ad pick error", e, flush=True)
                _card_r = None
                _first_buttons = None if _slot else buttons
                media, mtype = grp.get("buy_media"), grp.get("buy_media_type")
                if _card_r:
                    r = _card_r
                elif not media:
                    r = send_default_video(api, chat_id, text, _first_buttons)
                elif media and mtype in ("photo", "video", "animation"):
                    method = {"photo": "sendPhoto", "video": "sendVideo",
                              "animation": "sendAnimation"}[mtype]
                    r = api(method, {"chat_id": int(chat_id), mtype: media,
                                     "caption": text, "parse_mode": "HTML",
                                     "reply_markup": _first_buttons})
                else:
                    r = api("sendMessage", {"chat_id": int(chat_id),
                                            "text": text, "parse_mode": "HTML",
                                            "link_preview_options": {"is_disabled": True},
                                            "reply_markup": buttons})
                if not r.get("ok"):
                    r = api("sendMessage", {"chat_id": int(chat_id), "text": text,
                                            "parse_mode": "HTML",
                                            "link_preview_options": {"is_disabled": True},
                                            "reply_markup": _first_buttons})
                if not r.get("ok"):
                    DIAG["send_fail"] += 1; DIAG["last_error"] = f"send: {r}"[:200]
                if r.get("ok") and _slot:
                    send_ad_slot(api, chat_id, _slot, buttons)
                if r.get("ok"):
                    sent += 1; DIAG["sent_total"] += 1; DIAG["last_sent"] = int(time.time())
                    photos = (r.get("result") or {}).get("photo") or []
                    if photos and media == DEFAULT_BUY_IMAGE:
                        _default_file_id[0] = photos[-1].get("file_id")
                    if _slot:
                        DIAG["ad_shown"] += 1
                        DIAG["card_shown" if _card_r else "card_fallback"] += 1
                    else:
                        DIAG["ad_capped_or_none"] += 1
                    DIAG["ad_last_reason"] = _ads.LAST_REASON[0]
    return sent

def loop(state, api, interval=15):
    while True:
        try:
            poll_once(state, api)
        except Exception as e:
            print("buybot poll error", e, flush=True)
        time.sleep(interval)
