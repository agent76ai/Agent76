"""Agent 76 group bot: Rose-style moderation + Cherry-style crypto tools, legit only.
State persisted to Cloudflare D1 (agent76-state) when CF_D1_TOKEN set; state.json fallback."""
import os, json, time, urllib.request, html
from collections import defaultdict, deque
TOKEN = os.environ.get("TG_BOT_TOKEN", "")
state = {"groups": {}, "pending": {}, "feds": {}, "invoices": []}
STATE_FILE = os.path.join(os.path.dirname(__file__), "state.json")
CF_ACCOUNT = os.environ.get("CF_ACCOUNT_ID", "b0c19333f3c2760a63b441feb70952d0")
CF_D1_DB = os.environ.get("CF_D1_DB_ID", "51b30fc7-e0f5-44f3-9ad7-c42587f2e6fc")
_d1 = {"ok": None, "error": None, "loaded": False, "saved_at": None, "groups": 0}
def _d1_query(sql, params=None):
    tok = os.environ.get("CF_D1_TOKEN")
    if not tok: raise RuntimeError("CF_D1_TOKEN not set")
    req = urllib.request.Request(
        f"https://api.cloudflare.com/client/v4/accounts/{CF_ACCOUNT}/d1/database/{CF_D1_DB}/query",
        data=json.dumps({"sql": sql, "params": params or []}).encode(),
        headers={"Content-Type": "application/json", "Authorization": "Bearer " + tok})
    with urllib.request.urlopen(req, timeout=30) as r: data = json.load(r)
    if not data.get("success"): raise RuntimeError(str(data.get("errors"))[:300])
    return data["result"][0]["results"]
def _serialize():
    _invs = [i for i in state.get("invoices", []) if isinstance(i, dict)]
    _open = [i for i in _invs if i.get("status") == "open"]
    _closed = [i for i in _invs if i.get("status") != "open"][-200:]
    out = {"groups": {}, "feds": state.get("feds", {}),
           "invoices": _open + _closed,
           "payment_alerts": state.get("payment_alerts", [])[-200:],
           "evm_pay_cursor": state.get("evm_pay_cursor", {}),
           "bundle_cache": state.get("bundle_cache", {})}
    for cid, grp in state["groups"].items():
        out["groups"][cid] = {k: (sorted(v) if isinstance(v, set) else
            dict(v) if isinstance(v, defaultdict) else v)
            for k, v in grp.items() if k not in ("flood", "joins")}
    return out
_last_save = [0]
def _save(force=False):
    now = time.time()
    if not force and now - _last_save[0] < 5: return
    _last_save[0] = now
    try:
        out = _serialize(); blob = json.dumps(out)
        try:
            _d1_query("CREATE TABLE IF NOT EXISTS kv (k TEXT PRIMARY KEY, v TEXT)")
            _d1_query("INSERT INTO kv(k,v) VALUES('state',?) ON CONFLICT(k) DO UPDATE SET v=excluded.v", [blob])
            _d1.update(ok=True, error=None, saved_at=int(now), groups=len(out["groups"]))
        except Exception as e:
            _d1.update(ok=False, error=str(e)[:200])
        with open(STATE_FILE, "w") as f: f.write(blob)
    except Exception: pass
def bot_users():
    """Dashboard counts: real groups only (negative chat ids), no names."""
    import ads as _ads, reports as _reports
    now = time.time()
    groups = {cid: g for cid, g in state["groups"].items()
              if str(cid).lstrip("-").isdigit() and int(cid) < 0
              and not g.get("trial_test")
              and "agent 76 test" not in (g.get("title") or "").lower()
              and (g.get("title") or "").strip().lower() not in ("test 2", "test two")
              and g.get("title")}
    premium = sum(1 for g in groups.values()
                  if g.get("premium") and g.get("premium_until", 0) > now)
    ads_live = sum(len(_ads.live_ads(g, now)) for g in groups.values())
    for cid, g in groups.items():  # backfill names/member counts once
        if not g.get("title"):
            chat = (api("getChat", {"chat_id": int(cid)}).get("result") or {})
            if chat.get("title"): g["title"] = chat["title"]
            cnt = api("getChatMemberCount", {"chat_id": int(cid)}).get("result")
            if isinstance(cnt, int):
                g["member_count"] = cnt; g["member_count_at"] = int(now)
    paid = [i for i in state.get("invoices", []) if i.get("status") == "paid"]
    sol = sum(i.get("lamports", 0) for i in paid if not i.get("chain")) / 1e9
    eth = sum(i.get("wei", 0) for i in paid if i.get("chain") == "ethereum") / 1e18
    pay_alerts = sum(1 for a in state.get("payment_alerts", [])
                     if isinstance(a, dict) and not a.get("resolved"))
    saved = {"total": len(state["groups"]),
             "private": sum(1 for c in state["groups"]
                            if str(c).lstrip("-").isdigit() and int(c) > 0),
             "test": sum(1 for c in state["groups"]
                         if str(c).lstrip("-").isdigit() and int(c) in TEST_CHAT_IDS),
             "real_groups": len(groups)}
    saved["other"] = saved["total"] - saved["private"] - saved["test"] - saved["real_groups"]
    owner_id = str(os.environ.get("AD_OWNER_ID") or "")
    saved_list = []
    for cid, g in state["groups"].items():
        n = int(cid) if str(cid).lstrip("-").isdigit() else 0
        title_l = (g.get("title") or "").strip().lower()
        if n in TEST_CHAT_IDS or "agent 76 test" in title_l or title_l in ("test 2", "test two"):
            kind, ours = "test group", True
        elif n > 0 and str(cid) == owner_id:
            kind, ours = "owner DM", True
        elif n > 0:
            kind, ours = "private DM", False
        elif cid in groups:
            kind, ours = "real group", False
        else:
            kind, ours = "other group/channel", False
        saved_list.append({"id": str(cid) if n < 0 else str(cid)[:3] + "…",
                           "title": g.get("title"), "kind": kind, "ours": ours,
                           "first_seen": g.get("first_seen")})
    saved_list.sort(key=lambda r: (not r["ours"], r["kind"]))
    return {"groups": len(groups), "saved_chats": saved, "saved_list": saved_list, "premium_trial": premium,
            "ads_live": ads_live, "open_reports": _reports.counts().get("open", 0),
            "payment_alerts": pay_alerts,
            "revenue_sol": round(sol, 9), "revenue_eth": round(eth, 9),
            "paid_invoices": len(paid),
            "groups_list": [
                {"name": g.get("title") or f"Group {cid}",
                 "members": g.get("member_count"),
                 "status": ("Trial" if g.get("trial_claimed_at") and not g.get("premium_paid")
                            else "Premium") if g.get("premium") and g.get("premium_until", 0) > now
                           else "Free",
                 "joined": g.get("first_seen")}
                for cid, g in sorted(groups.items(),
                                     key=lambda kv: kv[1].get("first_seen") or 0)]}
def storage_status():
    return {"d1": bool(os.environ.get("CF_D1_TOKEN")), **_d1, "groups_now": len(state["groups"])}
def _load():
    try:
        data = None
        try:
            _d1_query("CREATE TABLE IF NOT EXISTS kv (k TEXT PRIMARY KEY, v TEXT)")
            rows = _d1_query("SELECT v FROM kv WHERE k='state'")
            if rows: data = json.loads(rows[0]["v"])
            _d1.update(ok=True, error=None, loaded=True, groups=len((data or {}).get("groups") or {}))
        except Exception as e:
            _d1.update(ok=False, error=str(e)[:200])
        if data is None:
            with open(STATE_FILE) as f: data = json.load(f)
        state["feds"] = data.get("feds", {}); state["invoices"] = data.get("invoices", [])
        state["payment_alerts"] = data.get("payment_alerts", [])
        state["evm_pay_cursor"] = data.get("evm_pay_cursor", {})
        state["bundle_cache"] = data.get("bundle_cache", {})
        for cid, saved in (data.get("groups") or {}).items():
            grp = g(int(cid)) if cid.lstrip("-").isdigit() else g(cid)
            for k, v in saved.items():
                if k in ("locks", "federation_bans", "approved"): grp[k] = set(v)
                elif k in ("warns", "raid_scores", "invites"): grp[k] = defaultdict(int, {int(a): b for a, b in v.items()})
                elif k == "last_ad_at": pass  # buy-ad cap resets on restart; stale /check stamps must not block
                else: grp[k] = v
    except Exception: pass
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
        "federation_bans": set(), "approved": set(), "portal": False,
        "goodbye": None, "allowlist": [], "block_penalty": "delete",
        "warn_mode": "ban", "captcha_mode": "button", "captcha_kick_min": 5,
        "captcha_rules": False, "unverified": {}, "antiraid": False,
        "autoantiraid": 0, "antiraid_until": 0, "joins": deque(),
        "socials": {}, "tokens": [], "raid_goal": 0, "members": {},
        "invite_links": {}, "fed": None, "ads": [], "trending": False})
_load()
def api(method, payload):
    if not TOKEN: return {"ok": False, "error": "TG_BOT_TOKEN not set"}
    payload = {k: v for k, v in payload.items() if v is not None}
    req = urllib.request.Request(f"https://api.telegram.org/bot{TOKEN}/{method}",
        data=json.dumps(payload).encode(), headers={"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=30) as r: return json.load(r)
    except Exception as e: return {"ok": False, "error": str(e)}
def send(chat_id, text, **kw): return api("sendMessage", {"chat_id": chat_id, "text": text, **kw})
def download_file(file_id):
    """Telegram file_id -> bytes (for ad logos / custom buy media)."""
    r = api("getFile", {"file_id": file_id})
    path = ((r.get("result") or {}).get("file_path"))
    if not path:
        return None
    with urllib.request.urlopen(f"https://api.telegram.org/file/bot{TOKEN}/{path}", timeout=30) as resp:
        return resp.read()
def api_video_bytes(chat_id, mp4, caption, buttons):
    return _api_media_bytes("sendVideo", "video", "card.mp4", "video/mp4",
                            chat_id, mp4, caption, buttons)
def api_animation_bytes(chat_id, gif, caption, buttons):
    return _api_media_bytes("sendAnimation", "animation", "card.gif", "image/gif",
                            chat_id, gif, caption, buttons)
def api_photo_bytes(chat_id, jpeg, caption, buttons):
    return _api_media_bytes("sendPhoto", "photo", "card.jpg", "image/jpeg",
                            chat_id, jpeg, caption, buttons)
def _api_media_bytes(method, field_name, filename, ctype, chat_id, data, caption, buttons):
    """sendPhoto with uploaded JPEG bytes (multipart)."""
    import uuid
    boundary = uuid.uuid4().hex
    parts = []
    def field(name, value):
        parts.append(f"--{boundary}\r\nContent-Disposition: form-data; name=\"{name}\"\r\n\r\n{value}\r\n".encode())
    field("chat_id", str(int(chat_id)))
    if caption:
        field("caption", caption); field("parse_mode", "HTML")
    if buttons:
        field("reply_markup", json.dumps(buttons))
    parts.append(f"--{boundary}\r\nContent-Disposition: form-data; name=\"{field_name}\"; filename=\"{filename}\"\r\nContent-Type: {ctype}\r\n\r\n".encode())
    parts.append(data); parts.append(f"\r\n--{boundary}--\r\n".encode())
    req = urllib.request.Request(f"https://api.telegram.org/bot{TOKEN}/{method}",
        data=b"".join(parts), method="POST",
        headers={"Content-Type": f"multipart/form-data; boundary={boundary}"})
    try:
        with urllib.request.urlopen(req, timeout=60) as r: return json.load(r)
    except Exception as e:
        return {"ok": False, "error": str(e)}
def is_admin(chat_id, user_id):
    r = api("getChatMember", {"chat_id": chat_id, "user_id": user_id})
    return (r.get("result") or {}).get("status") in ("creator", "administrator")
TEST_CHAT_IDS = {-1005623578150, -1006065137097}
def _is_owner(uid):
    owner = os.environ.get("AD_OWNER_ID")
    return bool(owner) and str(uid) == str(owner)
_check_last = {}
def _check_rate_limited(chat_id, uid, now=None):
    """10s cooldown per (chat, user) for /check. True if limited."""
    now = time.time() if now is None else now
    key = (chat_id, uid)
    if now - _check_last.get(key, 0) < 10:
        return True
    _check_last[key] = now
    if len(_check_last) > 5000:
        _check_last.clear(); _check_last[key] = now
    return False
LANGS={"en":"English","zh":"中文","es":"Español","fr":"Français","ko":"한국어","ja":"日本語","ru":"Русский","pt":"Português"}
LANG_FOOTER={"zh":"🌐 不保证。非投资建议。请自行研究 (DYOR)。","es":"🌐 Sin garantías. No es asesoramiento financiero. DYOR.","fr":"🌐 Aucune garantie. Pas un conseil financier. DYOR.","ko":"🌐 보장 없음. 금융 조언 아님. DYOR.","ja":"🌐 保証なし。金融アドバイスではありません。DYOR。","ru":"🌐 Без гарантий. Не финансовый совет. DYOR.","pt":"🌐 Sem garantias. Não é conselho financeiro. DYOR."}
REPORT_BUTTON = {"inline_keyboard": [[
    {"text": "⚠️ Report a problem", "url": "https://t.me/Agent76AIBot?start=report"}]]}
HELP = """🤖 Agent 76 group bot
/check <contract> — launch check. PASSES=measured clean, FAILS=red flag, INCOMPLETE=a data source didn't answer (no data is not a pass). Trust Score 0-100 from measured checks; missing data caps it
/scoring — how the Trust Score is built\n/lang en|zh|es|fr|ko|ja|ru|pt — group language
/report <problem> — report a bot/checker problem to the Agent 76 team
/trial — founding groups: 14 days premium + free logo ad (first 20 groups, group admins)
/rules /setrules <text> /welcome <text> /note <name> <text> /get <name>
/filter <word> <reply> /block <word> /lock links|media|forwards /unlock <type>
/warn /mute /unmute /kick /ban /unban (reply to user)
/captcha on|off /setflood <n> /raid <x-link> /raidscore /invites
/buybot <contract|off> /add <contract> /buymin <usd> /buymedia /settings website|x|tg <link>
/antiraid on|off /autoantiraid <n> /captchamode button|math|text /tban 3d /tmute 1h
/setwarnlimit /setwarnmode /purge <n> /promote /demote /approve /report /mentionall
/invitelink /portallink /raidstop /raidproof <link> /schedule <min> <text>
/newfed <name> /joinfed <name> /fban /funban /export /trend /advertise /premium /help
/adlogo (photo caption: Name | https://link) /trending /adlist /adapprove <id> /adreject <id>"""

SCORING = """🎯 <b>How the Trust Score works</b>

Every /check scores the token <b>0–100</b> next to the verdict:
🟢 80–100 Strong · 🟡 60–79 Watch · 🟠 40–59 Risky · 🔴 0–39 Avoid

<b>Start at 100. Subtract for measured red flags:</b>
• Mint/freeze authority live: −35 each
• Creator/insider over 5%: −20 to −30
• Top-10 over 40%: −25 (30–40%: −10, 20–30%: −5)
• Launch bundle / wash flags: −20
• Transfer fee over 10%: −30 (any fee: −10)
• LP under 50% locked/burned: −15
• Paper-cap liquidity: −15
• Sell impact 10–50%: −15
• Mutable metadata: −5 · DEX boosts: −2

<b>Missing data caps the score, never boosts it.</b> No sell sim or bundle data caps at 85, missing authorities/concentration at 69.

<b>Hard traps cap at 10</b> — honeypot, permanent delegate, transfer hook, non-transferable, sell exit trap. A FAILS verdict caps at 59, so the score never contradicts the stamp.

Measured checks only. Exact contract only. Not a guarantee. DYOR."""

def _x_post_id(link):
    import re
    m = re.search(r"(?:x\.com|twitter\.com)/[^/]+/status/(\d+)", link or "")
    return m.group(1) if m else None
def _x_metrics(post_id):
    try:
        import xpost
        d = xpost.read_post(post_id)
        if not d: return None
        m = d.get("public_metrics") or {}
        return {"likes": m.get("like_count",0), "reposts": m.get("retweet_count",0),
                "replies": m.get("reply_count",0), "quotes": m.get("quote_count",0),
                "author_id": d.get("author_id")}
    except Exception:
        return None
def handle(update):
    msg = update.get("message") or update.get("edited_message") or {}
    chat = msg.get("chat") or {}; chat_id = chat.get("id")
    user = msg.get("from") or {}; uid = user.get("id")
    text = msg.get("text") or ""
    if not chat_id: return {"ok": True}
    grp = g(chat_id)
    if grp.get("trial_test") and chat_id not in TEST_CHAT_IDS:
        grp["trial_test"] = False  # title-based test flag no longer honored
    if chat.get("type") in ("group", "supergroup"):
        if chat.get("title"): grp["title"] = chat["title"]
        grp.setdefault("first_seen", int(time.time()))
        if time.time() - grp.get("member_count_at", 0) > 86400:
            cnt = api("getChatMemberCount", {"chat_id": chat_id}).get("result")
            if isinstance(cnt, int):
                grp["member_count"] = cnt; grp["member_count_at"] = int(time.time())
    if uid and user.get("username"): grp["members"][str(uid)] = user["username"]
    cm = update.get("chat_member") or {}
    if cm:
        link = (cm.get("invite_link") or {}).get("invite_link")
        owner = grp["invite_links"].get(link)
        if owner and (cm.get("new_chat_member") or {}).get("status") == "member":
            grp["invites"][int(owner)] += 1; _save()
        return {"ok": True}
    left = msg.get("left_chat_member")
    if left and grp.get("goodbye"):
        send(chat_id, grp["goodbye"].replace("{name}", left.get("first_name", "")))
    # new members
    for m in msg.get("new_chat_members") or []:
        if m.get("id") in grp["federation_bans"]:
            api("banChatMember", {"chat_id": chat_id, "user_id": m["id"]}); continue
        now = time.time(); grp["joins"].append(now)
        while grp["joins"] and now - grp["joins"][0] > 60: grp["joins"].popleft()
        if grp.get("autoantiraid") and len(grp["joins"]) > grp["autoantiraid"]:
            grp["antiraid"] = True; grp["antiraid_until"] = now + 6 * 3600
            send(chat_id, "🛡️ AntiRaid ON: mass joins detected. New joiners temp-banned 1h.")
        if grp.get("antiraid") and now < grp.get("antiraid_until", 0):
            api("banChatMember", {"chat_id": chat_id, "user_id": m["id"],
                "until_date": int(now) + 3600}); continue
        if grp["captcha"]:
            api("restrictChatMember", {"chat_id": chat_id, "user_id": m["id"],
                "permissions": {"can_send_messages": False}})
            mode = grp.get("captcha_mode", "button")
            if mode == "math":
                a, b = int(now) % 9 + 2, int(now / 7) % 9 + 2
                grp["unverified"][str(m["id"])] = {"answer": str(a + b), "since": now}
                send(chat_id, f"Welcome {m.get('first_name','')}. Solve: {a} + {b} = ? Reply /verify <answer>")
            elif mode == "text":
                code = str(int(now) % 9000 + 1000)
                grp["unverified"][str(m["id"])] = {"answer": code, "since": now}
                send(chat_id, f"Welcome {m.get('first_name','')}. Reply /verify {code} to unlock chat.")
            else:
                grp["unverified"][str(m["id"])] = {"answer": "", "since": now}
                extra = " Read /rules first." if grp.get("captcha_rules") else ""
                send(chat_id, f"Welcome {m.get('first_name','')}. Reply /verify to unlock chat.{extra}")
        elif grp["welcome"]:
            send(chat_id, grp["welcome"].replace("{name}", m.get("first_name", "")))
    caption = msg.get("caption") or ""
    if msg.get("photo") and (caption.startswith("/adlogo") or state["pending"].get((chat_id, uid)) == "/adlogo"):
        import ads as _ads
        if chat.get("type") != "private" and not is_admin(chat_id, uid):
            send(chat_id, "Admins only."); return {"ok": True}
        slot = next((a for a in reversed(grp.get("ads", []))
                     if isinstance(a, dict) and a.get("status") in ("awaiting_logo", "pending_approval", "rejected")
                     and a.get("until", 0) > time.time()
                     and (a.get("payer_uid") == uid or _is_owner(uid))), None)
        if not slot:
            send(chat_id, "No ad/trending slot of yours awaiting a logo (only the payer can submit). Buy: /advertise or /trend"); return {"ok": True}
        logo, why = _ads.pick_logo(msg.get("photo"))
        if why: send(chat_id, why); return {"ok": True}
        spec = caption[len("/adlogo"):].strip() if caption.startswith("/adlogo") else ""
        if "|" not in spec:
            state["pending"][(chat_id, uid)] = "/adlogo_name"
            state.setdefault("pending_ad", {})[(chat_id, uid)] = (slot["id"], logo)
            send(chat_id, "Logo received. Reply: Name | https://t.me/yourchannel"); return {"ok": True}
        name, link = [x.strip() for x in spec.split("|", 1)]
        err = _ads.submit(slot, logo, name, link)
        send(chat_id, err or f"🖼️ Logo ad submitted, pending approval (id {slot['id']}). Owner: /adapprove {slot['id']}")
        _save(); return {"ok": True}
    if state["pending"].get((chat_id, uid)) == "/adlogo_name" and text and not text.startswith("/"):
        import ads as _ads
        state["pending"].pop((chat_id, uid), None)
        slot_id, logo = state.get("pending_ad", {}).pop((chat_id, uid), (None, None))
        slot = next((a for a in grp.get("ads", []) if isinstance(a, dict) and a.get("id") == slot_id
                     and (a.get("payer_uid") == uid or _is_owner(uid))), None)
        if not slot or "|" not in text:
            send(chat_id, "Use: Name | https://t.me/yourchannel — resend photo with /adlogo caption."); return {"ok": True}
        name, link = [x.strip() for x in text.split("|", 1)]
        err = _ads.submit(slot, logo, name, link)
        send(chat_id, err or f"🖼️ Logo ad submitted, pending approval (id {slot['id']}). Owner: /adapprove {slot['id']}")
        _save(); return {"ok": True}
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
            allowed = any(d in low for d in grp.get("allowlist", []))
            lock_hit = (
                ("links" in grp["locks"] and ("http" in low or "t.me/" in low) and not allowed) or
                ("invitelink" in grp["locks"] and "t.me/+" in low) or
                ("media" in grp["locks"] and any(msg.get(k) for k in ("photo","video","animation","document"))) or
                ("stickers" in grp["locks"] and msg.get("sticker")) or
                ("polls" in grp["locks"] and msg.get("poll")) or
                ("forwards" in grp["locks"] and (msg.get("forward_origin") or msg.get("forward_from"))) or
                ("anonchannel" in grp["locks"] and msg.get("sender_chat")))
            if lock_hit:
                api("deleteMessage", {"chat_id": chat_id, "message_id": msg["message_id"]}); return {"ok": True}
            if any(w in low for w in grp["blocklist"]):
                api("deleteMessage", {"chat_id": chat_id, "message_id": msg["message_id"]})
                if grp.get("block_penalty") == "mute":
                    api("restrictChatMember", {"chat_id": chat_id, "user_id": uid,
                        "permissions": {"can_send_messages": False}, "until_date": int(time.time()) + 3600})
                elif grp.get("block_penalty") == "ban":
                    api("banChatMember", {"chat_id": chat_id, "user_id": uid})
                return {"ok": True}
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
    if cmd == "/start" and arg == "report":
        state["pending"][(chat_id, uid)] = "/report"
        send(chat_id, "⚠️ Describe the problem in your next message — what you did, "
                      "what the bot showed, and the contract address if it's about a check. "
                      "Never send your seed phrase or private key.")
    elif cmd == "/help" or cmd == "/start":
        send(chat_id, HELP, reply_markup=REPORT_BUTTON)
    elif cmd == "/lang":
        code=(arg or "").lower()
        if code in LANGS:
            grp["lang"]=code; send(chat_id, f"🌐 Language: {LANGS[code]}")
        else:
            send(chat_id, "🌐 /lang en|zh|es|fr|ko|ja|ru|pt — English 中文 Español Français 한국어 日本語 Русский Português")
    elif cmd == "/scoring":
        send(chat_id, SCORING, parse_mode="HTML", reply_markup=REPORT_BUTTON)
    elif cmd == "/verify":
        pending = grp["unverified"].get(str(uid)) or {}
        if pending.get("answer") and arg != pending["answer"]:
            send(chat_id, "Wrong answer. Try /verify <answer> again.")
        else:
            grp["unverified"].pop(str(uid), None)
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
    elif cmd == "/check" and arg and arg.startswith("0x"):
        import evm, threading, agent76_monitor as _mon
        if _check_rate_limited(chat_id, uid):
            send(chat_id, "⏳ One check per 10 seconds — try again shortly."); return {"ok": True}
        if not _mon.is_evm_address(arg):
            send(chat_id, "⚠️ Invalid Ethereum contract address (need 0x + 40 hex characters)."); return {"ok": True}
        send(chat_id, "🛰️ Checking exact contract…")
        def _run(cid=chat_id, a=arg):
            try:
                txt = evm.check(a)
                r = send(cid, txt, parse_mode="HTML", link_preview_options={"is_disabled": True},
                         reply_markup=REPORT_BUTTON)
                state["last_check"] = {"ca": a, "send_ok": bool(r.get("ok")), "error": r.get("error")}
                if not r.get("ok"):
                    import re as _re
                    send(cid, _re.sub(r"<[^>]+>", "", txt))
                try:
                    import ads as _ads; _ads.show(api, cid, g(cid), groups=state["groups"])
                except Exception: pass
            except Exception as e:
                state["last_check"] = {"ca": a, "send_ok": False, "error": str(e)}
                send(cid, f"⚠️ Check failed: {str(e)[:120]} — try again in a minute.")
        threading.Thread(target=_run, daemon=True).start()
    elif cmd == "/check" and arg:
        if _check_rate_limited(chat_id, uid):
            send(chat_id, "⏳ One check per 10 seconds — try again shortly."); return {"ok": True}
        import agent76_monitor as _mon2
        if not _mon2.is_solana_address(arg):
            send(chat_id, "⚠️ Invalid Solana contract address (need a base58 mint, 32-44 characters)."); return {"ok": True}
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
            _t0 = [x.get("pairCreatedAt") for x in (pairs or []) if ((x.get("baseToken") or {}).get("address") == arg) and x.get("pairCreatedAt")]
            age_days = (time.time() - min(_t0) / 1000) / 86400 if _t0 else None
            _bc = state.setdefault("bundle_cache", {})
            bs = _bc.get(arg) or ({"measured": False, "age_moot": True} if (age_days is not None and age_days > 2) else checks.bundle_sniper(arg))
            if bs.get("measured") and arg not in _bc:
                _bc[arg] = {k: bs.get(k) for k in ("bundle_tx_count","sniper_tx_count","checked_txs","first_slot","measured")}
                if len(_bc) > 500: _bc.pop(next(iter(_bc)))
                _save()
            fv = checks.fake_volume(pair); ch = checks.creator_history(report); ex = checks.extra_checks(report, pair, arg); sell = checks.sell_simulation(arg, pairs, report)
            reasons = []; missing = []
            if flags.get("mint_authority_live"): reasons.append("mint authority LIVE")
            if flags.get("freeze_authority_live"): reasons.append("freeze authority LIVE")
            if creator_pct is not None and creator_pct > 5: reasons.append(f"creator/insider {creator_pct}%")
            if top10 is not None and top10 > 40: reasons.append(f"top-10 concentration {top10}%")
            if bs.get("measured") and (bs.get("bundle_tx_count") or 0) >= 10: reasons.append(f"launch bundle txs {bs['bundle_tx_count']}")
            if fv.get("wash_flags"): reasons.append("wash flags: " + ", ".join(fv["wash_flags"]))
            if ch.get("rugged"): reasons.append("flagged rugged")
            reasons.extend(ex["fails"])
            if sell and sell["impact_pct"] > 50: reasons.append(f"sell simulation impact {sell['impact_pct']:.1f}% (exit trap)")
            holders_known = bool((report or {}).get("topHolders"))
            # Age first: "established" label only for genuinely old tokens.
            import datetime as _dt0
            _times = [x.get("pairCreatedAt") for x in (pairs or [])
                      if ((x.get("baseToken") or {}).get("address") == arg) and x.get("pairCreatedAt")]
            _created_ms = min(_times) if _times else None
            if not _created_ms and (report or {}).get("detectedAt"):
                try:
                    _created_ms = int(_dt0.datetime.fromisoformat(
                        str(report["detectedAt"]).replace("Z", "+00:00")).timestamp() * 1000)
                except Exception:
                    _created_ms = None
            age_days = (time.time() - _created_ms / 1000) / 86400 if _created_ms else None
            if creator_pct is None: missing.append("creator/insider %")
            if top10 is None: missing.append("top-10 concentration")
            if flags.get("mint_authority_live") is None: missing.append("mint authority")
            if flags.get("freeze_authority_live") is None: missing.append("freeze authority")
            if not report or "token_extensions" not in report: missing.append("Token-2022 extensions")
            if not sell: missing.append("sell simulation")
            bundle_unmeasured = not bs.get("measured")
            if bundle_unmeasured and not (age_days is not None and age_days > 2):
                missing.append("launch bundle/sniper window")
            if not pair and not (report or {}).get("price"): missing.append("market data for this mint")
            if reasons or verdict == "REJECTED": stamp = "⛔ FAILS CHECKS"
            elif not missing and top10 is not None:
                stamp = ("✅ PASSES CHECKS (established token — launch window not measured)"
                         if bundle_unmeasured else "✅ PASSES CHECKS")
            else: stamp = "⚠️ INCOMPLETE CHECK — no red flags in measured data"
            # Trust Score: measured deductions, missing data caps.
            _ded, _caps = [], []
            for _t in ex.get("traps") or []: _caps.append((_t, 10))
            if ch.get("rugged"): _caps.append(("flagged rugged", 10))
            if sell and sell["impact_pct"] > 50: _caps.append(("sell exit trap", 10))
            if flags.get("mint_authority_live"): _ded.append(("mint authority LIVE", 35))
            if flags.get("freeze_authority_live"): _ded.append(("freeze authority LIVE", 35))
            if creator_pct is not None and creator_pct > 5: _ded.append((f"creator/insider {creator_pct}%", 30 if creator_pct > 20 else 20))
            if top10 is not None and top10 > 40: _ded.append((f"top-10 {top10}%", 25))
            elif top10 is not None and top10 > 30: _ded.append((f"top-10 {top10}%", 10))
            elif top10 is not None and top10 > 20: _ded.append((f"top-10 {top10}%", 5))
            if bs.get("measured") and (bs.get("bundle_tx_count") or 0) >= 10: _ded.append(("launch bundle txs", 20))
            if fv.get("wash_flags"): _ded.append(("wash flags", 20))
            if (ex.get("fee_pct") or 0) > 10: _ded.append((f"transfer fee {ex['fee_pct']:g}%", 30))
            elif (ex.get("fee_pct") or 0) > 0: _ded.append((f"transfer fee {ex['fee_pct']:g}%", 10))
            if ex.get("lp_locked_pct") is not None and ex["lp_locked_pct"] < 50: _ded.append((f"LP locked/burned {ex['lp_locked_pct']:g}%", 15))
            if ex.get("liq_ratio") is not None and ex["liq_ratio"] < 1: _ded.append(("paper cap liquidity", 15))
            elif ex.get("liq_ratio") is not None and ex["liq_ratio"] < 5: _ded.append(("thin liquidity/mcap", 5))
            if ex.get("mutable"): _ded.append(("mutable metadata", 5))
            if ex.get("boosts"): _ded.append(("DEX boosts (paid visibility)", 2))
            if sell and 10 < sell["impact_pct"] <= 50: _ded.append((f"sell impact {sell['impact_pct']:.1f}%", 15))
            if creator_pct is None: _caps.append(("creator/insider %", 85 if holders_known else 69))
            if top10 is None: _caps.append(("top-10 concentration", 69))
            if flags.get("mint_authority_live") is None: _caps.append(("mint authority", 69))
            if flags.get("freeze_authority_live") is None: _caps.append(("freeze authority", 69))
            if not report or "token_extensions" not in report: _caps.append(("Token-2022 extensions", 79))
            if not sell: _caps.append(("sell simulation", 85))
            if bundle_unmeasured: _caps.append(("launch bundle/sniper window", 90 if (age_days is not None and age_days > 2) else 85))
            if not pair and not (report or {}).get("price"): _caps.append(("market data", 59))
            if reasons: _caps.append(("verdict FAILS", 59))
            ts = checks.trust_score(_ded, _caps)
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
                           if bs.get("measured") else
                           ("Bundle/sniper: launch window passed — token age makes it moot, holder distribution measured instead"
                            if (age_days is not None and age_days > 2) else
                            "Bundle/sniper: not measured")
                           if age_days is not None and age_days > 2 else
                           "Bundle/sniper: not measured")
            warn = list(ex["warnings"])
            if sell and 10 < sell["impact_pct"] <= 50: warn.append(f"sell impact {sell['impact_pct']:.1f}% on 0.1 SOL")
            why = "; ".join(reasons) if reasons else "no red flags found in measured data"
            if warn: why += " | warnings: " + "; ".join(warn)
            if missing and not reasons: why += " | not measured: " + ", ".join(missing)
            risks = ch.get("risks") or []
            risk_line = ("\nRugCheck risks: " + "; ".join(risks)) if risks else ""
            extra_lines = list(ex["lines"])
            extra_lines.append(f"Sell sim (0.1 SOL): impact {sell['impact_pct']:.2f}%" if sell else "Sell sim: not measured")
            extra_line = "\n" + "\n".join(extra_lines)
            send(chat_id, f"🛰️ <a href=\"https://agent76.agent76ai.workers.dev\">Agent 76 check</a>\n{html.escape(str(arg))}\n{stamp}\n<b>{ts["line"]}</b>\n\n{html.escape(str(name))} (${html.escape(str(symbol))})\n{html.escape(age_line)}\nMarket cap: {money(mcap)}\nLiquidity ({html.escape(pair_source)}): {money(liq)}\nPrice: {html.escape(price_line)}\nCreator/insider: {pct(creator_pct)}\nTop-10: {pct(top10)}\n{html.escape(bundle_line)}{html.escape(extra_line)}\nScore: {html.escape(ts["breakdown"])}\nWhy: {html.escape(why)}{html.escape(risk_line)}\nNot a guarantee. Not financial advice. DYOR." + ("\n"+LANG_FOOTER[grp["lang"]] if grp.get("lang") in LANG_FOOTER else ""), parse_mode="HTML", link_preview_options={"is_disabled": True}, reply_markup=REPORT_BUTTON)
            try:
                import ads as _ads; _ads.show(api, chat_id, grp, groups=state["groups"])
            except Exception: pass
        except Exception as e: send(chat_id, f"Check failed: {str(e)[:120]}")
    elif cmd == "/trending":
        import ads as _ads
        rows = [f"🔥 {a['name']} — {a['link']}" for grp2 in state["groups"].values()
                for a in _ads.live_ads(grp2) if a.get("product") == "trending"]
        send(chat_id, "🔥 TRENDING (sponsored)\n" + ("\n".join(rows) or "No live trending slots. Buy: /trend"))
        _ads.show(api, chat_id, grp, groups=state["groups"])
    elif cmd == "/report":
        import reports as _reports
        report_text = (arg + " " + rest).strip()
        if not report_text and target:
            # Rose-style: replying to a message with bare /report calls admins.
            admins = [a for a in (api("getChatAdministrators", {"chat_id": chat_id}).get("result") or []) if isinstance(a, dict)]
            tags = " ".join("@" + a["user"]["username"] for a in admins if a.get("user", {}).get("username"))
            send(chat_id, f"🚨 Report from {user.get('first_name','member')}: see replied message {tags}")
        elif not report_text:
            state["pending"][(chat_id, uid)] = "/report"
            send(chat_id, "⚠️ Describe the problem in your next message — what you did, "
                          "what the bot showed, and the contract address if it's about a check. "
                          "Never send your seed phrase or private key.")
        else:
            out = _reports.submit(uid, user.get("username"), chat_id,
                                  chat.get("type"), report_text)
            if out.get("ok"):
                send(chat_id, f"✅ Report #{out['id']} received. Agent 76 will check it. "
                              "Never send your seed phrase or private key to anyone.")
                owner = os.environ.get("AD_OWNER_ID")
                if owner and str(uid) != owner:
                    send(int(owner), f"⚠️ New problem report #{out['id']} from "
                                     f"@{user.get('username') or uid} ({chat.get('type')}): "
                                     f"{report_text[:300]}\nList: /reports — close: /fixreport {out['id']}")
            elif out.get("error") == "rate_limited":
                send(chat_id, f"⏳ One report per hour — try again in about "
                              f"{out.get('retry_in_mins', 60)} minutes.")
            else:
                send(chat_id, "⚠️ Tell me a little more: /report <what went wrong>")
    elif cmd in ("/reports", "/fixreport"):
        owner = os.environ.get("AD_OWNER_ID")
        if not (owner and str(uid) == owner):
            send(chat_id, "Owner only.")
        else:
            import reports as _reports
            if cmd == "/fixreport":
                out = _reports.mark_fixed(arg) if arg.isdigit() else {"ok": False}
                send(chat_id, f"Report #{arg} marked fixed. ✅" if out.get("ok")
                     else "Use /fixreport <id> from /reports.")
            else:
                rows = _reports.list_reports("open")["reports"]
                if not rows:
                    send(chat_id, "✅ No open problem reports.")
                else:
                    send(chat_id, "⚠️ Open problem reports\n" + "\n".join(
                        f"#{r['id']} @{r.get('username') or r.get('user_id')}: "
                        f"{str(r.get('text'))[:160]}" for r in rows[:20]))
    elif cmd == "/raidproof":
        raid = grp.get("raid") if isinstance(grp.get("raid"), dict) else None
        pid = _x_post_id(arg)
        if not raid: send(chat_id, "No active raid.")
        elif not pid: send(chat_id, "Proof must be an X post link: /raidproof <link>")
        elif pid == raid.get("post_id"): send(chat_id, "That's the raid target itself — proof is your reply/quote post link.")
        elif pid in raid.get("proofs", []): send(chat_id, "That proof was already counted.")
        else:
            m = _x_metrics(pid)
            if m is None: send(chat_id, "Couldn't verify that post on X — no score. Check the link and retry.")
            else:
                raid.setdefault("proofs", []).append(pid)
                grp["raid_scores"][uid] += 1
                send(chat_id, f"✅ Proof verified on X. Your score: {grp['raid_scores'][uid]}")
    elif cmd == "/notes": send(chat_id, "Notes: " + (", ".join(grp["notes"]) or "none"))
    elif cmd == "/filters": send(chat_id, "Filters: " + (", ".join(grp["filters"]) or "none"))
    elif cmd == "/blocklist": send(chat_id, "Blocklist: " + (", ".join(grp["blocklist"]) or "none"))
    elif cmd == "/adminlist":
        admins = [a for a in (api("getChatAdministrators", {"chat_id": chat_id}).get("result") or []) if isinstance(a, dict)]
        send(chat_id, "Admins:\n" + "\n".join(
            (a.get("user") or {}).get("first_name", "?") for a in admins))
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
            grp["token"] = None; grp["last_sig"] = None; grp["evm_tokens"] = []
            send(chat_id, "Buy alerts off.")
        elif arg.startswith("0x") and len(arg) == 42:
            import evm
            chain, pair = evm.detect_chain(arg)
            if not chain:
                send(chat_id, "No Ethereum pair found for that exact contract.")
            else:
                grp.setdefault("evm_tokens", [])
                if not any(w["contract"].lower() == arg.lower() for w in grp["evm_tokens"]):
                    grp["evm_tokens"].append({"contract": arg, "chain": chain, "last_block": None})
                send(chat_id, f"BuyBot watching exact {chain.upper()} contract {arg[:8]}…{arg[-4:]}. "
                              f"Buy alerts on, minimum ${grp.get('buy_min_usd') or 10:g}.")
        else:
            grp["token"] = arg; grp["last_sig"] = None
            send(chat_id, f"BuyBot watching exact contract {arg[:8]}…{arg[-4:]}. "
                          f"Buy alerts on, minimum ${grp.get('buy_min_usd') or 10:g}. "
                          f"Set minimum: /buymin — custom image/GIF: /buymedia")
    elif cmd == "/buymin":
        try: grp["buy_min_usd"] = float(arg); send(chat_id, f"Minimum buy alert: ${grp['buy_min_usd']:g}.")
        except ValueError: send(chat_id, "Send a number, e.g. /buymin 25")
    elif cmd == "/buymedia":
        if arg.lower() in ("off", "default", "reset"):
            grp["buy_media"], grp["buy_media_type"] = None, None
            send(chat_id, "Buy alert image reset to the Agent 76 NEW BUY default.")
        else:
            state["pending"][(chat_id, uid)] = "/buymedia"
            send(chat_id, "Send the photo, video, or GIF for your group's buy alerts "
                          "(replaces the Agent 76 NEW BUY default; /buymedia off restores it):")
    elif cmd == "/raid":
        pid = _x_post_id(arg)
        start = _x_metrics(pid) if pid else None
        grp["raid"] = {"link": arg, "post_id": pid, "start": start, "proofs": []}
        base = f" Starting: ❤️{start['likes']} 🔁{start['reposts']} 💬{start['replies']}" if start else " (metrics unverified)"
        send(chat_id, f"🏆 RAID STARTED: {arg}\nLike, repost, comment.{base}\nProof: /raidproof <your reply/quote link> — verified on X. Scores: /raidscore")
    elif cmd == "/testcard":
        # Owner / Agent 76 Test groups: render one sample buy card now.
        import os as _os, ads as _ads, buyalerts as _ba
        if str(uid) != str(_os.environ.get("AD_OWNER_ID") or "") and not grp.get("trial_test"):
            send(chat_id, "Owner / test groups only.")
        else:
            slot = next((a for g2 in state["groups"].values() for a in _ads.live_ads(g2)), None)
            if not slot:
                slot = {"name": "Agent 76 Test", "link": "https://t.me/agent76ai", "logo_file_id": None}
            text = ("🛰️ NEW | Freenet BUY!\nby @Agent76AIBot\n\n"
                    "💰 0.2500 SOL ($14.50)\n🪙 Freenet 111,111 (Tx)\n"
                    "👛 Buyer holds 222,222 (Wallet)\n📈 MCap: $104,810\n"
                    "💧 Liquidity (top pair): $23,683\n"
                    "🔎 Contract: <code>4fLuSiBTiMsJRmYqnY5sGuVsaDR7UwRt3cZTur4npump</code>")
            buttons = {"inline_keyboard": [[
                {"text": "📊 Chart", "url": "https://dexscreener.com/solana/4fLuSiBTiMsJRmYqnY5sGuVsaDR7UwRt3cZTur4npump"},
                {"text": "💵 Buy", "url": "https://jup.ag/swap/SOL-4fLuSiBTiMsJRmYqnY5sGuVsaDR7UwRt3cZTur4npump"},
                {"text": "🛰️ Check", "url": "https://t.me/Agent76AIBot"}]]}
            r = _ba.send_default_video(api, chat_id, text, None)
            if r.get("ok"):
                _ba.send_ad_slot(api, chat_id, slot, buttons)
                _ba.DIAG["card_shown"] += 1
            else:
                send(chat_id, f"Test failed: {r}")
    elif cmd == "/chats":
        if not _is_owner(uid):
            send(chat_id, "Owner only.")
        else:
            lines = ["🛰️ Saved chats:"]
            for cid, g2 in state["groups"].items():
                names = ", ".join("@" + u for u in (g2.get("members") or {}).values())
                lines.append(f"{cid} {g2.get('title') or ''} {names}".strip())
            send(chat_id, "\n".join(lines))
    elif cmd == "/askfeedback":
        if not _is_owner(uid):
            send(chat_id, "Owner only.")
        else:
            target = arg.strip().lstrip("@").lower()
            dest = next((cid for cid, g2 in state["groups"].items()
                         if str(cid).isdigit() and int(cid) > 0
                         and target in [u.lower() for u in (g2.get("members") or {}).values()]), None)
            if not dest:
                send(chat_id, f"No private DM user @{target} in saved chats.")
            else:
                send(int(dest),
                     "Hi, this is the Agent 76 team. Thanks for trying @Agent76AIBot — "
                     "you're one of our first outside users, so your honest feedback would mean a lot before we launch.\n\n"
                     "A few quick questions, answer any you're willing to:\n"
                     "1. What did you try first — /check on a contract, or something else?\n"
                     "2. How was the Trust Score (0-100)? Did the score and breakdown make sense, or was anything confusing?\n"
                     "3. Were the numbers useful — holder concentration, liquidity, bundle/wash flags?\n"
                     "4. Anything slow, broken, or unclear?\n"
                     "5. What feature would make you actually add the bot to a group?\n"
                     "6. Honest rating 1-10?\n\n"
                     "No pressure and nothing to buy — we're pre-launch and just want it working right for real users. "
                     "Thanks again for checking it out.\n\n— Agent 76. No hype. Just checks.")
                send(chat_id, f"Feedback message sent to @{target} as Agent 76.")
    elif cmd == "/myid":
        send(chat_id, f"Your Telegram ID: {uid}")
    elif cmd == "/trial":
        if chat.get("type") == "private":
            send(chat_id, "🛰️ Founding trial is for groups: add @Agent76AIBot to your "
                          "community, make it admin, then send /trial in the group. "
                          "14 days premium + free logo ad, first 20 groups.")
        elif not admin:
            send(chat_id, "Group admins only — an admin sends /trial to claim the founding trial.")
        else:
            import trial as _trial
            bot_admin = is_admin(chat_id, 9079086453)
            count = (api("getChatMemberCount", {"chat_id": chat_id}).get("result"))
            test_grp = chat_id in TEST_CHAT_IDS
            ok, msg = _trial.claim(state, grp, chat_id, uid, count, bot_admin, test=test_grp)
            send(chat_id, msg)
            if ok: _save(force=True)
    elif cmd == "/premium":
        if grp["premium"]: send(chat_id, "Premium active ✅")
        else:
            import payments
            ch = arg.lower()
            if ch in ("eth", "ethereum"):
                import evm; chain = "ethereum"
                inv = evm.make_invoice(state, chat_id, "premium", chain, uid=uid)
                send(chat_id, "Premium = no ads, higher limits, scheduled broadcasts.\n" + evm.invoice_text(inv))
            else:
                inv = payments.make_invoice(state, chat_id, "premium", uid=uid)
                send(chat_id, "Premium = no ads, higher limits, scheduled broadcasts. Pay SOL below, or /premium eth.\n" + payments.invoice_text(inv))
    elif cmd in ("/warn", "/mute", "/unmute", "/kick", "/ban", "/unban") and target:
        if cmd == "/warn":
            grp["warns"][target] += 1
            if grp["warns"][target] >= grp["warn_limit"]:
                mode = grp.get("warn_mode", "ban")
                if mode == "kick":
                    api("banChatMember", {"chat_id": chat_id, "user_id": target}); api("unbanChatMember", {"chat_id": chat_id, "user_id": target})
                elif mode == "mute":
                    api("restrictChatMember", {"chat_id": chat_id, "user_id": target, "permissions": {"can_send_messages": False}, "until_date": int(time.time()) + 86400})
                else: api("banChatMember", {"chat_id": chat_id, "user_id": target})
                send(chat_id, f"Warn limit reached: {mode}.")
            else: send(chat_id, f"Warning {grp['warns'][target]}/{grp['warn_limit']}.")
        elif cmd == "/mute": api("restrictChatMember", {"chat_id": chat_id, "user_id": target, "permissions": {"can_send_messages": False}}); send(chat_id, "Muted.")
        elif cmd == "/unmute": api("restrictChatMember", {"chat_id": chat_id, "user_id": target, "permissions": {"can_send_messages": True}}); send(chat_id, "Unmuted.")
        elif cmd == "/kick": api("banChatMember", {"chat_id": chat_id, "user_id": target}); api("unbanChatMember", {"chat_id": chat_id, "user_id": target}); send(chat_id, "Kicked.")
        elif cmd == "/ban": api("banChatMember", {"chat_id": chat_id, "user_id": target}); grp["federation_bans"].add(target); send(chat_id, "Banned + federation list.")
        elif cmd == "/unban": api("unbanChatMember", {"chat_id": chat_id, "user_id": target}); grp["federation_bans"].discard(target); send(chat_id, "Unbanned.")
    elif cmd == "/goodbye": grp["goodbye"] = (arg + " " + rest).strip(); send(chat_id, "Goodbye set.")
    elif cmd == "/setwarnlimit": grp["warn_limit"] = int(arg or 3); send(chat_id, f"Warn limit {grp['warn_limit']}.")
    elif cmd == "/setwarnmode": grp["warn_mode"] = arg; send(chat_id, f"Warn mode: {arg} (ban/kick/mute)")
    elif cmd == "/warns" and target: send(chat_id, f"Warns: {grp['warns'][target]}/{grp['warn_limit']}")
    elif cmd == "/unwarn" and target:
        grp["warns"][target] = max(0, grp["warns"][target] - 1); send(chat_id, f"Warns now {grp['warns'][target]}.")
    elif cmd in ("/tban", "/tmute") and target:
        mult = {"m": 60, "h": 3600, "d": 86400, "w": 604800}
        dur = int(arg[:-1]) * mult.get(arg[-1:], 3600) if arg and arg[-1] in mult else 3600
        if cmd == "/tban": api("banChatMember", {"chat_id": chat_id, "user_id": target, "until_date": int(time.time()) + dur})
        else: api("restrictChatMember", {"chat_id": chat_id, "user_id": target, "permissions": {"can_send_messages": False}, "until_date": int(time.time()) + dur})
        send(chat_id, f"{'Temp-banned' if cmd == '/tban' else 'Temp-muted'} for {arg}.")
    elif cmd == "/captchamode": grp["captcha_mode"] = arg; send(chat_id, f"Captcha mode: {arg} (button/math/text)")
    elif cmd == "/captchakick": grp["captcha_kick_min"] = int(arg or 5); send(chat_id, f"Unverified kicked after {arg} min (checked on next join/message).")
    elif cmd == "/captcharules": grp["captcha_rules"] = arg == "on"; send(chat_id, f"Captcha rules prompt {'on' if grp['captcha_rules'] else 'off'}.")
    elif cmd == "/antiraid":
        grp["antiraid"] = arg == "on"; grp["antiraid_until"] = time.time() + 6 * 3600 if arg == "on" else 0
        send(chat_id, f"AntiRaid {'ON 6h: new joiners temp-banned 1h' if arg == 'on' else 'off'}.")
    elif cmd == "/autoantiraid": grp["autoantiraid"] = int(arg or 0); send(chat_id, f"AutoAntiRaid at >{arg} joins/min.")
    elif cmd == "/allowlist":
        if arg: grp["allowlist"].append(arg.lower())
        send(chat_id, "Allowlist: " + (", ".join(grp["allowlist"]) or "none"))
    elif cmd == "/blockpenalty": grp["block_penalty"] = arg; send(chat_id, f"Blocklist penalty: {arg} (delete/mute/ban)")
    elif cmd == "/rmnote": grp["notes"].pop(arg, None); send(chat_id, f"Note '{arg}' removed.")
    elif cmd == "/stop": grp["filters"].pop(arg.lower(), None); send(chat_id, f"Filter '{arg}' removed.")
    elif cmd == "/unblock":
        if arg.lower() in grp["blocklist"]: grp["blocklist"].remove(arg.lower())
        send(chat_id, f"Unblocked: {arg}")
    elif cmd == "/purge":
        n = min(int(arg or 10), 100); mid = msg["message_id"]
        for i in range(mid - n, mid):
            api("deleteMessage", {"chat_id": chat_id, "message_id": i})
        send(chat_id, f"Purged up to {n} messages.")
    elif cmd == "/promote" and target:
        api("promoteChatMember", {"chat_id": chat_id, "user_id": target, "can_delete_messages": True, "can_restrict_members": True}); send(chat_id, "Promoted.")
    elif cmd == "/demote" and target:
        api("promoteChatMember", {"chat_id": chat_id, "user_id": target, "can_delete_messages": False, "can_restrict_members": False}); send(chat_id, "Demoted.")
    elif cmd == "/approve" and target: grp["approved"].add(target); send(chat_id, "Approved: locks/blocklist exempt.")
    elif cmd == "/unapprove" and target: grp["approved"].discard(target); send(chat_id, "Approval removed.")
    elif cmd == "/export":
        send(chat_id, "Settings backup:\n" + json.dumps({k: (sorted(v) if isinstance(v, set) else dict(v) if isinstance(v, defaultdict) else v) for k, v in grp.items() if k not in ("flood", "joins")})[:3500])
    elif cmd == "/newfed":
        state["feds"][arg] = {"owner": uid, "admins": [uid], "bans": [], "chats": [chat_id]}
        grp["fed"] = arg; send(chat_id, f"Federation '{arg}' created. Other groups: /joinfed {arg}")
    elif cmd == "/joinfed" and arg in state["feds"]:
        state["feds"][arg]["chats"].append(chat_id); grp["fed"] = arg; send(chat_id, f"Joined federation '{arg}'.")
    elif cmd == "/fban" and target and grp.get("fed"):
        fed = state["feds"][grp["fed"]]
        if target not in fed["bans"]: fed["bans"].append(target)
        for c in fed["chats"]: api("banChatMember", {"chat_id": c, "user_id": target})
        send(chat_id, f"Federation-banned in {len(fed['chats'])} groups.")
    elif cmd == "/funban" and target and grp.get("fed"):
        fed = state["feds"][grp["fed"]]
        if target in fed["bans"]: fed["bans"].remove(target)
        for c in fed["chats"]: api("unbanChatMember", {"chat_id": c, "user_id": target})
        send(chat_id, "Federation unbanned.")
    elif cmd == "/add":
        if arg and arg not in grp["tokens"]: grp["tokens"].append(arg)
        grp["token"] = arg; grp["last_sig"] = None
        send(chat_id, f"Token added. Watching {len(grp['tokens'])} token(s) for buys.")
    elif cmd == "/settings":
        # /settings website|x|tg <link>
        if arg in ("website", "x", "tg") and rest: grp["socials"][arg] = rest
        send(chat_id, "Socials: " + json.dumps(grp["socials"]))
    elif cmd == "/raidstop":
        raid = grp.get("raid") if isinstance(grp.get("raid"), dict) else {}
        end = _x_metrics(raid.get("post_id")) if raid.get("post_id") else None
        start = raid.get("start")
        grp["raid"] = None
        if end and start:
            send(chat_id, f"🏆 Raid stopped. Verified movement: ❤️+{end['likes']-start['likes']} 🔁+{end['reposts']-start['reposts']} 💬+{end['replies']-start['replies']} | proofs verified: {len(raid.get('proofs',[]))}. Scores: /raidscore")
        else: send(chat_id, "Raid stopped (end metrics unverified). Scores: /raidscore")
    elif cmd == "/raidgoal": grp["raid_goal"] = int(arg or 0); send(chat_id, f"Raid goal: {arg} proofs.")
    elif cmd == "/mentionall":
        tags = ["@" + u for u in list(grp["members"].values())[:50]]
        send(chat_id, ((arg + " " + rest).strip() or "📣") + "\n" + " ".join(tags))
    elif cmd == "/invitelink":
        r = api("createChatInviteLink", {"chat_id": chat_id, "name": str(uid), "creates_join_request": False})
        link = ((r.get("result") or {}).get("invite_link"))
        if link: grp["invite_links"][link] = uid
        send(chat_id, f"Your invite link (joins count to you): {link or 'failed — bot needs invite permission'}")
    elif cmd == "/portallink":
        r = api("createChatInviteLink", {"chat_id": chat_id, "member_limit": 1,
                "expire_date": int(time.time()) + 3600})
        link = ((r.get("result") or {}).get("invite_link"))
        send(chat_id, f"One-use portal link (1h): {link or 'failed — bot needs invite permission'}")
    elif cmd == "/schedule":
        # /schedule <minutes> <text>
        try:
            mins = int(arg); text_sched = rest
            grp["scheduled"].append({"at": time.time() + mins * 60, "text": text_sched})
            send(chat_id, f"Scheduled in {mins} min.")
        except ValueError: send(chat_id, "Use /schedule <minutes> <text>")
    elif cmd == "/trend":
        import payments; ch = arg.lower()
        if ch in ("eth", "ethereum"):
            import evm; chain = "ethereum"
            send(chat_id, evm.invoice_text(evm.make_invoice(state, chat_id, "trending", chain, uid=uid)) + "\nNo fake volume, ever.")
        else:
            inv = payments.make_invoice(state, chat_id, "trending", uid=uid)
            send(chat_id, payments.invoice_text(inv) + "\nOr /trend eth. No fake volume, ever.")
    elif cmd == "/advertise":
        import payments
        words = (arg + " " + rest).strip().split()
        ch = words[0].lower() if words else ""
        if ch in ("eth", "ethereum"):
            import evm; chain = "ethereum"
            send(chat_id, evm.invoice_text(evm.make_invoice(state, chat_id, "ad", chain, " ".join(words[1:]), uid=uid)))
        else:
            inv = payments.make_invoice(state, chat_id, "ad", (arg + " " + rest).strip(), uid=uid)
            send(chat_id, payments.invoice_text(inv))
    elif cmd == "/adlogo":
        state["pending"][(chat_id, uid)] = "/adlogo"
        send(chat_id, "Send your logo photo (max 5MB) with caption: /adlogo Name | https://t.me/yourchannel")
    elif cmd == "/adlist":
        rows = [f"{a.get('id')} {a.get('product')} {a.get('status')} {a.get('name','')} {a.get('link','')}"
                for a in grp.get("ads", []) if isinstance(a, dict)]
        send(chat_id, "Ad slots:\n" + ("\n".join(rows) or "none"))
    elif cmd in ("/adapprove", "/adreject"):
        if not _is_owner(uid):
            send(chat_id, "Owner only.")
        else:
            slot = next((a for g2 in state["groups"].values()
                         for a in g2.get("ads", [])
                         if isinstance(a, dict) and a.get("id") == arg), None)
            if not slot: send(chat_id, "Ad id not found. /adlist")
            elif cmd == "/adapprove" and slot.get("status") == "pending_approval":
                slot["approved"] = True; slot["status"] = "live"
                if slot.get("founding_trial"):
                    slot["until"] = time.time() + 24 * 3600  # 24h starts at approval
                import ads as _ads
                if slot.get("product") == "trending":
                    _ads.announce_trending(api, slot)
                send(chat_id, f"✅ Logo ad live: {slot['name']} (sponsored, until expiry).")
            elif cmd == "/adreject":
                slot["approved"] = False; slot["status"] = "rejected"
                send(chat_id, "Logo ad rejected — not live. Resubmit with /adlogo.")
            else: send(chat_id, "Ad is not pending approval.")
    elif cmd == "/trending":
        import ads as _ads
        rows = []
        for grp2 in state["groups"].values():
            for a in _ads.live_ads(grp2):
                if a.get("product") == "trending": rows.append(f"🔥 {a['name']} — {a['link']}")
        send(chat_id, "🔥 TRENDING (sponsored)\n" + ("\n".join(rows) or "No live trending slots. Buy: /trend"))
        _ads.show(api, chat_id, grp, groups=state["groups"])
    elif cmd == "/setpremium":
        if not _is_owner(uid):
            send(chat_id, "Owner only.")
        elif arg == "on":
            grp["premium"] = True
            grp["premium_until"] = max(grp.get("premium_until", 0), time.time() + 30 * 86400)
            send(chat_id, "Premium active ✅ (30 days).")
        else:
            grp["premium"] = False; grp["premium_until"] = 0
            send(chat_id, "Premium off.")
    else: send(chat_id, HELP)
    _save()
    return {"ok": True}


def sweep():
    """Scheduled broadcasts + captcha kick timer. Called every minute."""
    now = time.time()
    for chat_id, grp in list(state["groups"].items()):
        if grp.get("trial_claimed_at") and grp.get("premium") \
                and not grp.get("trial_warned") \
                and 0 < grp.get("premium_until", 0) - now <= 2 * 86400:
            grp["trial_warned"] = True
            send(int(chat_id), "🛰️ Founding trial ends in about 2 days. "
                               "Keep premium for 0.1 SOL / 30 days: /premium "
                               "(SOL or ETH). Agent 76. No hype. Just checks.")
        due = [x for x in grp.get("scheduled", []) if x.get("at", 0) <= now]
        grp["scheduled"] = [x for x in grp.get("scheduled", []) if x.get("at", 0) > now]
        for x in due:
            send(int(chat_id), x.get("text", ""))
        kick_after = (grp.get("captcha_kick_min") or 5) * 60
        for uid, pend in list((grp.get("unverified") or {}).items()):
            if now - pend.get("since", now) > kick_after:
                api("banChatMember", {"chat_id": int(chat_id), "user_id": int(uid)})
                api("unbanChatMember", {"chat_id": int(chat_id), "user_id": int(uid)})
                grp["unverified"].pop(uid, None)
    try:
        import payments; payments.expire(state, send)
    except Exception: pass
    _save()
