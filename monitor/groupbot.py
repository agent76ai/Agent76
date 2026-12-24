"""Agent 76 group bot: Rose-style moderation + Cherry-style crypto tools, legit only.
State in memory (per-group settings, warns, notes, filters, raid scores, premium flags)."""
import os, json, time, urllib.request
from collections import defaultdict, deque
TOKEN = os.environ.get("TG_BOT_TOKEN", "")
state = {"groups": {}, "pending": {}}
DEFAULT_RULES = """🛰️ GROUP RULES
1. No spam, scams, or fake contracts — official contract only from admins
2. No DM soliciting / no “support” impersonators
3. No fake volume, wash trading, or bundle promotion
4. Keep it crypto/market talk, no politics
5. Admins never DM you first asking for money or keys
Agent 76. No hype. Just checks."""
def g(chat_id):
    return state["groups"].setdefault(str(chat_id), {
        "welcome": None, "rules": DEFAULT_RULES, "notes": {}, "filters": {}, "blocklist": [],
        "locks": set(), "warns": defaultdict(int), "warn_limit": 3, "captcha": False,
        "antiflood": 0, "flood": defaultdict(deque), "raid": None, "raid_scores": defaultdict(int),
        "invites": defaultdict(int), "token": None, "buy_min_usd": 10, "buy_media": None,
        "buy_media_type": None, "last_sig": None, "premium": False, "scheduled": [],
        "federation_bans": set(), "approved": set(), "portal": False})
def api(method, payload):
    if not TOKEN: return {"ok": False, "error": "TG_BOT_TOKEN not set"}
    req = urllib.request.Request(f"https://api.telegram.org/bot{TOKEN}/{method}",
        data=json.dumps(payload).encode(), headers={"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=30) as r: return json.load(r)
    except Exception as e: return {"ok": False, "error": str(e)}
def send(chat_id, text, **kw): return api("sendMessage", {"chat_id": chat_id, "text": text, **kw})
def is_admin(chat_id, user_id):
    r = api("getChatMember", {"chat_id": chat_id, "user_id": user_id})
    return (r.get("result") or {}).get("status") in ("creator", "administrator")
HELP = """🤖 Agent 76 group bot
/check <contract> — launch check (bundles, snipers, concentration, authorities)
/rules /setrules <text> /welcome <text> /note <name> <text> /get <name>
/filter <word> <reply> /block <word> /lock links|media|forwards /unlock <type>
/warn /mute /unmute /kick /ban /unban (reply to user)
/captcha on|off /setflood <n> /raid <x-link> /raidscore /invites
/buybot <contract|off> /buymin <usd> /buymedia /portal on|off /premium /help"""
def handle(update):
    msg = update.get("message") or update.get("edited_message") or {}
    chat = msg.get("chat") or {}; chat_id = chat.get("id")
    user = msg.get("from") or {}; uid = user.get("id")
    text = msg.get("text") or ""
    if not chat_id: return {"ok": True}
    grp = g(chat_id)
    # new members
    for m in msg.get("new_chat_members") or []:
        if m.get("id") in grp["federation_bans"]:
            api("banChatMember", {"chat_id": chat_id, "user_id": m["id"]}); continue
        if grp["captcha"]:
            api("restrictChatMember", {"chat_id": chat_id, "user_id": m["id"],
                "permissions": {"can_send_messages": False}})
            send(chat_id, f"Welcome {m.get('first_name','')}. Reply /verify to unlock chat.")
        elif grp["welcome"]:
            send(chat_id, grp["welcome"].replace("{name}", m.get("first_name", "")))
    if state["pending"].get((chat_id, uid)) == "/buymedia":
        media = None; mtype = None
        if msg.get("photo"): media, mtype = msg["photo"][-1]["file_id"], "photo"
        elif msg.get("video"): media, mtype = msg["video"]["file_id"], "video"
        elif msg.get("animation"): media, mtype = msg["animation"]["file_id"], "animation"
        if media:
            state["pending"].pop((chat_id, uid), None)
            grp["buy_media"], grp["buy_media_type"] = media, mtype
            send(chat_id, "Buy alert media set. 🛰️"); return {"ok": True}
    pend = state["pending"].pop((chat_id, uid), None)
    if pend and text and not text.startswith("/"):
        return handle({"message": {**msg, "text": pend + " " + text.strip()}})
    if not text.startswith("/"):
        # locks / blocklist / filters / antiflood
        low = text.lower()
        if uid not in grp["approved"]:
            if "links" in grp["locks"] and ("http" in low or "t.me/" in low):
                api("deleteMessage", {"chat_id": chat_id, "message_id": msg["message_id"]}); return {"ok": True}
            if any(w in low for w in grp["blocklist"]):
                api("deleteMessage", {"chat_id": chat_id, "message_id": msg["message_id"]}); return {"ok": True}
            if grp["antiflood"]:
                dq = grp["flood"][uid]; now = time.time(); dq.append(now)
                while dq and now - dq[0] > 10: dq.popleft()
                if len(dq) > grp["antiflood"]:
                    api("restrictChatMember", {"chat_id": chat_id, "user_id": uid,
                        "permissions": {"can_send_messages": False}, "until_date": int(now) + 3600})
                    send(chat_id, "Flood control: muted 1 hour.")
        for word, reply in grp["filters"].items():
            if word in low: send(chat_id, reply); break
        return {"ok": True}
    parts = text.split(maxsplit=2); cmd = parts[0].split("@")[0].lower()
    arg = parts[1] if len(parts) > 1 else ""; rest = parts[2] if len(parts) > 2 else ""
    PROMPTS = {"/setrules":"Input rules text:","/welcome":"Input welcome text:","/note":"Input note name then text:","/filter":"Input word then reply:","/block":"Input word to block:","/lock":"Input type to lock (links/media/forwards):","/unlock":"Input type to unlock:","/captcha":"Input on or off:","/setflood":"Input max messages per 10 seconds:","/portal":"Input on or off:","/buybot":"Input contract address to watch (or off):","/buymin":"Input minimum buy in USD:","/raid":"Input X post link:"}
    if cmd in PROMPTS and not arg:
        state["pending"][(chat_id, uid)] = cmd; send(chat_id, PROMPTS[cmd]); return {"ok": True}
    admin = is_admin(chat_id, uid) if chat.get("type") != "private" else True
    target = ((msg.get("reply_to_message") or {}).get("from") or {}).get("id")
    if cmd == "/help" or cmd == "/start": send(chat_id, HELP)
    elif cmd == "/verify":
        api("restrictChatMember", {"chat_id": chat_id, "user_id": uid,
            "permissions": {"can_send_messages": True, "can_send_media_messages": True}})
        send(chat_id, "Verified. Welcome in. 🛰️")
    elif cmd == "/rules": send(chat_id, grp["rules"] or "No rules set. Admin: /setrules <text>")
    elif cmd == "/get": send(chat_id, grp["notes"].get(arg, "Note not found."))
    elif cmd == "/raidscore":
        top = sorted(grp["raid_scores"].items(), key=lambda x: -x[1])[:10]
        send(chat_id, "🏆 Raid leaderboard\n" + "\n".join(f"{u}: {s}" for u, s in top) or "No raid scores yet.")
    elif cmd == "/invites":
        top = sorted(grp["invites"].items(), key=lambda x: -x[1])[:10]
        send(chat_id, "Invite leaderboard\n" + "\n".join(f"{u}: {s}" for u, s in top) or "No invites tracked yet.")
    elif cmd == "/check" and not arg:
        state["pending"][(chat_id, uid)] = "/check"; send(chat_id, "Input contract address:")
    elif cmd == "/check" and arg:
        try:
            import checks, agent76_monitor as mon
            pairs = mon.fetch_dexscreener_pairs(arg); pair = mon.best_pair(pairs, arg)
            pair_source = "top pair, DexScreener"
            if not pair:
                pair = mon.fetch_geckoterminal_pair(arg)
                pair_source = "total reserve, GeckoTerminal"
            report = mon.fetch_rugcheck_report(arg)
            creator_pct, top10 = mon.holder_concentration(report)
            flags = mon.authority_flags(report)
            verdict = mon.verdict(creator_pct, top10, flags)
            bs = checks.bundle_sniper(arg); fv = checks.fake_volume(pair); ch = checks.creator_history(report)
            reasons = []; missing = []
            if flags.get("mint_authority_live"): reasons.append("mint authority LIVE")
            if flags.get("freeze_authority_live"): reasons.append("freeze authority LIVE")
            if creator_pct is not None and creator_pct > 5: reasons.append(f"creator/insider {creator_pct}%")
            if top10 is not None and top10 > 40: reasons.append(f"top-10 concentration {top10}%")
            if bs.get("measured") and (bs.get("bundle_tx_count") or 0) >= 10: reasons.append(f"launch bundle txs {bs['bundle_tx_count']}")
            if fv.get("wash_flags"): reasons.append("wash flags: " + ", ".join(fv["wash_flags"]))
            if ch.get("rugged"): reasons.append("flagged rugged")
            holders_known = bool((report or {}).get("topHolders"))
            if creator_pct is None and not holders_known: missing.append("creator/insider %")
            if top10 is None: missing.append("top-10 concentration")
            if flags.get("mint_authority_live") is None: missing.append("mint authority")
            if not bs.get("measured"): missing.append("launch bundle/sniper window")
            if not pair and not (report or {}).get("price"): missing.append("market data for this mint")
            core_missing = [m for m in missing if m != "launch bundle/sniper window"]
            if reasons or verdict == "REJECTED": stamp = "⛔ FAILS CHECKS"
            elif not core_missing and top10 is not None and pair:
                stamp = ("✅ PASSES CHECKS" if not missing else
                         "✅ PASSES CHECKS (established token — launch window not measured)")
            else: stamp = "⚠️ INCOMPLETE CHECK — no red flags in measured data"
            # Token age from earliest exact-CA pair creation; RugCheck
            # first-detected as fallback. Labeled, never guessed.
            import datetime as _dt
            created_ms = None; age_src = "first pair"
            exact_pairs = [x for x in (pairs or []) if ((x.get("baseToken") or {}).get("address") == arg)]
            times = [x.get("pairCreatedAt") for x in exact_pairs if x.get("pairCreatedAt")]
            if times: created_ms = min(times)
            elif (report or {}).get("detectedAt"):
                try:
                    created_ms = int(_dt.datetime.fromisoformat(
                        str(report["detectedAt"]).replace("Z", "+00:00")).timestamp() * 1000)
                    age_src = "first detected"
                except Exception: created_ms = None
            if created_ms:
                secs = max(0, int(time.time() - created_ms / 1000))
                if secs < 3600: age = f"{max(1, secs // 60)}m"
                elif secs < 86400: age = f"{secs // 3600}h {(secs % 3600) // 60}m"
                else: age = f"{secs // 86400}d {(secs % 86400) // 3600}h"
                born = _dt.datetime.fromtimestamp(created_ms / 1000, _dt.timezone.utc).strftime("%b %-d, %Y")
                age_line = f"Token age: {age} ({age_src} {born})"
            else:
                age_line = "Token age: unknown"
            bt = (pair or {}).get("baseToken") or {}
            meta = (report or {}).get("tokenMeta") or {}
            name = bt.get("name") or meta.get("name") or "unknown"
            symbol = bt.get("symbol") or meta.get("symbol") or "?"
            mcap = (pair or {}).get("marketCap") or (pair or {}).get("fdv")
            liq = fv.get("liquidity_usd")
            price = (pair or {}).get("priceUsd")
            if not pair:
                # RugCheck fallback so a DexScreener outage does not
                # blank the whole market section.
                price = (report or {}).get("price")
                tok = (report or {}).get("token") or {}
                if price and tok.get("supply"):
                    mcap = price * tok["supply"] / (10 ** (tok.get("decimals") or 0))
                liq = (report or {}).get("totalMarketLiquidity")
                pair_source = "all markets, RugCheck"
            def money(v): return f"${v:,.0f}" if isinstance(v,(int,float)) else "unknown"
            def pct(v): return f"{v}%" if v is not None else ("none flagged in top holders" if holders_known else "unknown")
            try: price_line = f"${float(price):.6g}" if price else "unknown"
            except (TypeError, ValueError): price_line = f"${price}"
            bundle_line = (f"Bundle txs: {bs.get('bundle_tx_count')} | Sniper txs: {bs.get('sniper_tx_count')}"
                           if bs.get("measured") else "Bundle/sniper: not measured (established token)")
            why = "; ".join(reasons) if reasons else "no red flags found in measured data"
            if missing and not reasons: why += " | not measured: " + ", ".join(missing)
            risks = ch.get("risks") or []
            risk_line = ("\nRugCheck risks: " + "; ".join(risks)) if risks else ""
            send(chat_id, f"🛰️ <a href=\"https://agent76.agent76ai.workers.dev\">Agent 76 check</a>\n{arg}\n{stamp}\n{name} (${symbol})\n{age_line}\nMarket cap: {money(mcap)}\nLiquidity ({pair_source}): {money(liq)}\nPrice: {price_line}\nCreator/insider: {pct(creator_pct)}\nTop-10: {pct(top10)}\n{bundle_line}\nWhy: {why}{risk_line}\nNot a guarantee. Not financial advice. DYOR.", parse_mode="HTML", link_preview_options={"is_disabled": True})
        except Exception as e: send(chat_id, f"Check failed: {e}")
    elif not admin:
        send(chat_id, "Admins only.")
    elif cmd == "/setrules": grp["rules"] = (arg + " " + rest).strip(); send(chat_id, "Rules set.")
    elif cmd == "/welcome": grp["welcome"] = (arg + " " + rest).strip(); send(chat_id, "Welcome set.")
    elif cmd == "/note": grp["notes"][arg] = rest; send(chat_id, f"Note '{arg}' saved.")
    elif cmd == "/filter": grp["filters"][arg.lower()] = rest; send(chat_id, f"Filter '{arg}' set.")
    elif cmd == "/block": grp["blocklist"].append(arg.lower()); send(chat_id, f"Blocked word: {arg}")
    elif cmd == "/lock": grp["locks"].add(arg); send(chat_id, f"Locked: {arg}")
    elif cmd == "/unlock": grp["locks"].discard(arg); send(chat_id, f"Unlocked: {arg}")
    elif cmd == "/captcha": grp["captcha"] = arg == "on"; send(chat_id, f"Captcha {'on' if grp['captcha'] else 'off'}.")
    elif cmd == "/setflood": grp["antiflood"] = int(arg or 0); send(chat_id, f"Antiflood: {grp['antiflood']} msgs/10s.")
    elif cmd == "/portal": grp["portal"] = arg == "on"; send(chat_id, f"Verification portal {'on' if grp['portal'] else 'off'}.")
    elif cmd == "/buybot":
        if arg.lower() == "off":
            grp["token"] = None; grp["last_sig"] = None; send(chat_id, "Buy alerts off.")
        else:
            grp["token"] = arg; grp["last_sig"] = None
            send(chat_id, f"BuyBot watching exact contract {arg[:8]}…{arg[-4:]}. "
                          f"Buy alerts on, minimum ${grp.get('buy_min_usd') or 10:g}. "
                          f"Set minimum: /buymin — custom image/GIF: /buymedia")
    elif cmd == "/buymin":
        try: grp["buy_min_usd"] = float(arg); send(chat_id, f"Minimum buy alert: ${grp['buy_min_usd']:g}.")
        except ValueError: send(chat_id, "Send a number, e.g. /buymin 25")
    elif cmd == "/buymedia":
        state["pending"][(chat_id, uid)] = "/buymedia"
        send(chat_id, "Send the photo, video, or GIF for buy alerts:")
    elif cmd == "/raid": grp["raid"] = arg; send(chat_id, f"🏆 RAID STARTED: {arg}\nLike, repost, comment. Scores: /raidscore")
    elif cmd == "/premium": send(chat_id, "Premium: " + ("active ✅" if grp["premium"] else "not active. Premium = no ads, trending placement, custom button ads, scheduled broadcasts. Contact @Agent76AI."))
    elif cmd in ("/warn", "/mute", "/unmute", "/kick", "/ban", "/unban") and target:
        if cmd == "/warn":
            grp["warns"][target] += 1
            if grp["warns"][target] >= grp["warn_limit"]:
                api("banChatMember", {"chat_id": chat_id, "user_id": target}); send(chat_id, "Warn limit reached: banned.")
            else: send(chat_id, f"Warning {grp['warns'][target]}/{grp['warn_limit']}.")
        elif cmd == "/mute": api("restrictChatMember", {"chat_id": chat_id, "user_id": target, "permissions": {"can_send_messages": False}}); send(chat_id, "Muted.")
        elif cmd == "/unmute": api("restrictChatMember", {"chat_id": chat_id, "user_id": target, "permissions": {"can_send_messages": True}}); send(chat_id, "Unmuted.")
        elif cmd == "/kick": api("banChatMember", {"chat_id": chat_id, "user_id": target}); api("unbanChatMember", {"chat_id": chat_id, "user_id": target}); send(chat_id, "Kicked.")
        elif cmd == "/ban": api("banChatMember", {"chat_id": chat_id, "user_id": target}); grp["federation_bans"].add(target); send(chat_id, "Banned + federation list.")
        elif cmd == "/unban": api("unbanChatMember", {"chat_id": chat_id, "user_id": target}); grp["federation_bans"].discard(target); send(chat_id, "Unbanned.")
    else: send(chat_id, HELP)
    return {"ok": True}
