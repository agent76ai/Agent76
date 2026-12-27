"""Logo ads: sponsored photo slots for button-ad/trending products.
Pending approval before live; expiry enforced on read + sweep."""
import re, time, secrets
MAX_LOGO_BYTES = 5 * 1024 * 1024
def valid_link(link):
    link = (link or "").strip()
    if len(link) > 200 or any(c in link for c in " \t\n<>\"'"):
        return None
    if link.startswith("https://t.me/"):
        return link if re.fullmatch(r"https://t\.me/[A-Za-z0-9_]{3,64}", link) else None
    if re.fullmatch(r"https://[A-Za-z0-9.-]+\.[A-Za-z]{2,}(/[^\s]*)?", link):
        return link
    return None
def valid_name(name):
    name = " ".join((name or "").split())
    return name if 2 <= len(name) <= 60 else None
def pick_logo(photo):
    """Telegram photo sizes -> largest file_id within limits, or (None, why)."""
    if not photo:
        return None, "Send a photo (not a file/document)."
    best = max(photo, key=lambda p: p.get("file_size") or 0)
    if (best.get("file_size") or 0) > MAX_LOGO_BYTES:
        return None, "Logo too large — max 5MB."
    if min(best.get("width") or 0, best.get("height") or 0) < 100:
        return None, "Logo too small — at least 100x100."
    return best["file_id"], None
def new_slot(product, detail, until, inv_id="", payer_uid=None):
    return {"id": secrets.token_hex(8), "invoice_id": str(inv_id or ""),
            "payer_uid": payer_uid, "product": product,
            "text": detail or "", "name": "", "link": "", "logo_file_id": None,
            "until": until, "approved": False, "status": "awaiting_logo"}
def submit(slot, logo_file_id, name, link):
    name, link = valid_name(name), valid_link(link)
    if not logo_file_id: return "Logo photo required."
    if not name: return "Name must be 2-60 characters."
    if not link: return "Link must be https://… or https://t.me/username."
    slot.update(logo_file_id=logo_file_id, name=name, link=link,
                approved=False, status="pending_approval")
    return None
def live(slot, now=None):
    now = time.time() if now is None else now
    return bool(slot.get("approved") and slot.get("logo_file_id")
                and slot.get("until", 0) > now)
def live_ads(grp, now=None):
    return [a for a in grp.get("ads", []) if isinstance(a, dict) and live(a, now)]
def caption(slot):
    return f"— Sponsored —\n{slot['name']}\n{slot['link']}"
def button(slot):
    return {"inline_keyboard": [[{"text": f"Visit {slot['name']}"[:60],
                                  "url": slot["link"]}]]}
def show(api, chat_id, grp, now=None, groups=None, record=False):
    """Display one approved sponsored logo ad from the network (never the
    viewer's own group). Premium groups see no ads."""
    test_grp = bool(grp.get("trial_test"))  # Agent 76 Test groups see everything
    if grp.get("premium") and not test_grp:
        return False
    if groups:
        ads = [a for cid, other in groups.items()
               if test_grp or str(cid) != str(chat_id)
               for a in live_ads(other, now)]
    else:
        ads = live_ads(grp, now)
    if not ads:
        return False
    slot = ads[int(now or time.time()) // 60 % len(ads)]
    api("sendPhoto", {"chat_id": chat_id, "photo": slot["logo_file_id"],
                      "caption": caption(slot), "reply_markup": button(slot)})
    if record:
        grp["last_ad_at"] = now or time.time()
    return True
LAST_REASON = [None]
def show_capped(api, chat_id, grp, groups=None, now=None, cap=600):
    """Sponsored logo under buy alerts: max 1 per group per cap seconds
    (/check ads do not consume the buy-alert cap). Premium ad-free,
    never the advertiser's own group (enforced in show)."""
    now = time.time() if now is None else now
    if now - float(grp.get("last_ad_at") or 0) < cap:
        LAST_REASON[0] = "capped"
        return False
    if grp.get("premium") and not grp.get("trial_test"):
        LAST_REASON[0] = "premium"
        return False
    ok = show(api, chat_id, grp, now=now, groups=groups, record=True)
    LAST_REASON[0] = "shown" if ok else "no_live_network_ad"
    return ok
CHANNEL_ID = -1005954004112
def trending_public(groups, now=None):
    """Live approved trending slots, web-safe fields only (no logo file_id)."""
    out = []
    for grp in (groups or {}).values():
        for a in live_ads(grp, now):
            if a.get("product") == "trending" and a.get("name") and a.get("link"):
                out.append({"name": a["name"], "link": a["link"],
                            "until": int(a["until"]), "sponsored": True})
    return sorted(out, key=lambda x: x["until"])
def announce_trending(api, slot, now=None):
    """Post approved trending slot to channel once. Returns True if posted."""
    if slot.get("product") != "trending" or slot.get("channel_posted") or not live(slot, now):
        return False
    import datetime
    exp = datetime.datetime.fromtimestamp(slot["until"], datetime.timezone.utc)
    cap = (f"🔥 TRENDING — Sponsored\n{slot['name']}\n{slot['link']}\n"
           f"Trending until {exp:%Y-%m-%d %H:%M UTC}. Sponsored placement, "
           "approved by Agent 76 — not an endorsement. DYOR.")
    r = api("sendPhoto", {"chat_id": CHANNEL_ID, "photo": slot["logo_file_id"],
                          "caption": cap, "reply_markup": button(slot)})
    if isinstance(r, dict) and r.get("ok"):
        slot["channel_posted"] = True
        slot["channel_message_id"] = (r.get("result") or {}).get("message_id")
        return True
    return False

def pick_capped(chat_id, grp, groups=None, now=None, cap=600):
    """Pick a sponsored slot to embed inside a buy alert (between info and
    buttons). Max 1 per group per cap seconds; premium ad-free; never own
    group; Agent 76 Test groups see everything. Records cap on pick."""
    now = time.time() if now is None else now
    if now - float(grp.get("last_ad_at") or 0) < cap:
        LAST_REASON[0] = "capped"; return None
    test_grp = bool(grp.get("trial_test"))
    if grp.get("premium") and not test_grp:
        LAST_REASON[0] = "premium"; return None
    if groups:
        pool = [a for cid, other in groups.items()
                if test_grp or str(cid) != str(chat_id)
                for a in live_ads(other, now)]
    else:
        pool = live_ads(grp, now)
    if not pool:
        LAST_REASON[0] = "no_live_network_ad"; return None
    grp["last_ad_at"] = now
    LAST_REASON[0] = "shown"
    return pool[int(now) // 60 % len(pool)]
def slot_block(slot):
    import html as _h
    return (f"\n\n— Sponsored —\n<b>{_h.escape(slot['name'])}</b>\n"
            f'<a href="{slot["link"]}">{slot["link"]}</a>')
def slot_button_row(slot):
    return [{"text": f"📣 Visit {slot['name']}"[:60], "url": slot["link"]}]
