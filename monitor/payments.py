"""Premium/trending/button-ad payments: split at source 70% hot (50 ops+20 bounty) / 30% vault reserve.
Both exact legs verified on-chain before activation. Unique leg amounts = fingerprint."""
import os, time, random, secrets
VAULT = "GQ43FNMZkGmYSW9HmEu2aMHa9VRyMRPJuw3nWHfcUV7T"
HOT = "EqN9UHL6YPpcUhMkUebkgV5s7kCwNh3ic5S9SddEbQpL"
SPLIT = {"hot_pct": 70, "ops_pct": 50, "bounty_pct": 20, "vault_pct": 30}
BOUNTY = {"daily_cap_sol": 0.05, "per_day": 1, "start_after_revenue_hours": 24}
PRICES = {  # product: (lamports, duration_seconds, label)
    "premium":  (100_000_000, 30*86400, "Premium (30 days)"),
    "trending": (250_000_000, 86400,    "Trending slot (24h)"),
    "ad":       (50_000_000,  86400,    "Button ad (24h)"),
}
INVOICE_TTL = 1800

def _open_invoices(state):
    return [i for i in state.get("invoices", []) if isinstance(i, dict) and i.get("status") == "open"]

def make_invoice(state, chat_id, product, detail="", uid=None):
    """One open invoice per product per chat: reuse the existing open one
    (expiring an open invoice for the same product on another chain).
    Hot AND vault leg amounts are unique across all open invoices so a
    leg payment can only ever match its own invoice."""
    base, dur, label = PRICES[product]
    now = time.time()
    for inv in _open_invoices(state):
        if inv.get("chat_id") == chat_id and inv.get("product") == product:
            if inv.get("expires", 0) <= now:
                inv["status"] = "expired"
            elif not inv.get("chain"):
                return inv
            else:
                inv["status"] = "expired"  # superseded by SOL invoice
    taken = set()
    for inv in _open_invoices(state):
        for k in ("lamports", "hot_lamports", "vault_lamports"):
            if inv.get(k):
                taken.add(inv[k])
    amt = None
    start = random.randint(1, 9999)
    for n in range(100000):
        cand = base + 1 + ((start + n) % 99999)
        hot = cand * 70 // 100
        if cand not in taken and hot not in taken and (cand - hot) not in taken:
            amt = cand
            break
    if amt is None:
        raise RuntimeError("could not allocate unique invoice amounts")
    hot = amt * 70 // 100
    inv = {"id": secrets.token_hex(8), "chat_id": chat_id, "payer_uid": uid,
           "product": product, "detail": detail, "lamports": amt, "duration": dur,
           "hot_lamports": hot, "vault_lamports": amt - hot, "split": dict(SPLIT),
           "hot_tx": None, "vault_tx": None,
           "status": "open", "created": now, "expires": now + INVOICE_TTL,
           "tx": None}
    state.setdefault("invoices", []).append(inv)
    return inv

def invoice_text(inv):
    return (f"🧾 {PRICES[inv['product']][2]} — split payment, send BOTH exact amounts:\n"
            f"1) {inv['hot_lamports']/1e9:.9f} SOL (70% ops/bounty) to hot wallet:\n{HOT}\n"
            f"2) {inv['vault_lamports']/1e9:.9f} SOL (30% reserve) to vault:\n{VAULT}\n"
            f"Both legs must verify on-chain before activation — wrong/missing leg won't activate. "
            f"Don't send from an exchange (amount changes). Invoice expires in 30 min.")

def _rpc(method, params):
    import wallet
    return wallet.rpc(method, params)

def flag_payment_alert(state, send, inv, kind, detail=""):
    """Surface partial/near-miss payments: state flag + log + owner DM once."""
    alerts = state.setdefault("payment_alerts", [])
    if any(a.get("invoice_id") == inv.get("id") and a.get("kind") == kind for a in alerts):
        return False
    alerts.append({"invoice_id": inv.get("id"), "kind": kind,
                   "chat_id": inv.get("chat_id"), "product": inv.get("product"),
                   "detail": detail, "at": int(time.time()), "resolved": False})
    print(f"payment alert {kind} invoice={inv.get('id')} chat={inv.get('chat_id')} {detail}", flush=True)
    owner = os.environ.get("AD_OWNER_ID")
    if owner and send:
        try:
            send(int(owner), f"⚠️ Payment alert ({kind}): {inv.get('product')} invoice "
                             f"{inv.get('id')} chat {inv.get('chat_id')}. {detail} "
                             f"Manual review/refund decision needed.")
        except Exception:
            pass
    return True

def _expire_open(state, send, open_invs, now):
    live = []
    for inv in open_invs:
        try:
            expired = now > float(inv.get("expires") or 0)
        except (TypeError, ValueError):
            expired = True
        if expired:
            inv["status"] = "expired"
            if bool(inv.get("hot_tx")) != bool(inv.get("vault_tx")):
                flag_payment_alert(state, send, inv, "partial_leg_expired",
                                   "One SOL leg paid, invoice expired before the other leg.")
        else:
            live.append(inv)
    return live

def poll(state, g, send, save):
    """Check hot+vault for invoice payments. Returns activated invoices.
    Paginates signatures (5 pages x 50) so busy periods/downtime/dust
    cannot push a real leg out of view. Malformed invoices are skipped."""
    now = time.time(); activated = []
    open_invs = [i for i in _open_invoices(state) if not i.get("chain")]
    open_invs = _expire_open(state, send, open_invs, now)
    if not open_invs:
        return activated
    seen = {t for i in state.get("invoices", []) if isinstance(i, dict)
            for t in (i.get("tx"), i.get("hot_tx"), i.get("vault_tx")) if t}
    try:
        oldest = min(float(i.get("created") or now) for i in open_invs)
    except (TypeError, ValueError):
        oldest = now
    for addr, leg, field in ((HOT, "hot_tx", "hot_lamports"), (VAULT, "vault_tx", "vault_lamports")):
        sigs, before = [], None
        for _page in range(5):
            opts = {"limit": 50}
            if before:
                opts["before"] = before
            try:
                page = _rpc("getSignaturesForAddress", [addr, opts]) or []
            except Exception:
                break
            if not page:
                break
            sigs.extend(page)
            before = page[-1].get("signature") if isinstance(page[-1], dict) else None
            oldest_bt = min((s.get("blockTime") or now) for s in page if isinstance(s, dict)) if page else now
            if len(page) < 50 or oldest_bt < oldest - 120 or not before:
                break
        for sg in sigs:
            if not isinstance(sg, dict) or sg.get("err") or not sg.get("signature"):
                continue
            if sg["signature"] in seen:
                continue
            if (sg.get("blockTime") or 0) < oldest - 120:
                continue
            try:
                tx = _rpc("getTransaction", [sg["signature"],
                          {"maxSupportedTransactionVersion": 1, "commitment": "finalized"}])
                keys = [k if isinstance(k, str) else k.get("pubkey")
                        for k in tx["transaction"]["message"]["accountKeys"]]
                if addr not in keys:
                    continue
                idx = keys.index(addr)
                delta = tx["meta"]["postBalances"][idx] - tx["meta"]["preBalances"][idx]
            except Exception:
                continue
            matched = False
            for inv in open_invs:
                want = inv.get(field)
                if want is None and leg == "vault_tx" and not inv.get("hot_lamports"):
                    want = inv.get("lamports")  # legacy pre-split invoice
                if want is not None and delta == want and not inv.get(leg):
                    inv[leg] = sg["signature"]; seen.add(sg["signature"])
                    matched = True
                    break
            if not matched and delta > 0:
                for inv in open_invs:
                    want = inv.get(field)
                    if want and not inv.get(leg) and abs(delta - want) <= max(10000, want // 50):
                        flag_payment_alert(state, send, inv, "near_miss",
                                           f"Received {delta} lamports to {leg[:-3]} wallet, "
                                           f"expected {want}. Tx {sg['signature']}")
                        break
    for inv in list(open_invs):
        both = (inv.get("hot_tx") and inv.get("vault_tx")) or \
               (not inv.get("hot_lamports") and inv.get("vault_tx"))
        if both and activate(state, g, send, inv, inv.get("vault_tx"),
                             f"https://solscan.io/tx/{inv.get('vault_tx')}"):
            activated.append(inv)
    if activated:
        save(force=True)
    return activated

def activate(state, g, send, inv, tx, tx_url):
    """Activate a paid invoice exactly once. Returns True if activated."""
    if not isinstance(inv, dict) or inv.get("status") != "open":
        return False
    now = time.time()
    inv["status"] = "paid"; inv["tx"] = tx; inv["paid_at"] = now
    grp = g(inv["chat_id"]); until = now + inv.get("duration", 86400)
    if inv["product"] == "premium":
        grp["premium"] = True; grp["premium_paid"] = True
        grp["premium_until"] = (grp["premium_until"] + inv.get("duration", 86400)
            if grp.get("premium_until", 0) > now else until)
    elif inv["product"] in ("trending", "ad"):
        if inv["product"] == "trending":
            grp["trending"] = True; grp["trending_until"] = until
        import ads as _ads
        grp.setdefault("ads", []).append(
            _ads.new_slot(inv["product"], inv.get("detail", ""), until,
                          inv.get("id"), payer_uid=inv.get("payer_uid")))
    extra = ("\nSubmit your logo ad: send a photo with caption "
             "/adlogo Your Name | https://t.me/yourchannel — goes live after approval."
             if inv["product"] in ("trending", "ad") else "")
    send(inv["chat_id"],
         f"✅ Payment verified on-chain. {PRICES[inv['product']][2]} active.\n"
         f"Tx: {tx_url}{extra}\nAgent 76. No hype. Just checks.")
    return True

def expire(state, send):
    now = time.time()
    for chat_id, grp in list(state.get("groups", {}).items()):
        if not isinstance(grp, dict):
            continue
        if grp.get("premium") and grp.get("premium_until") and now > grp["premium_until"]:
            grp["premium"] = False
            send(int(chat_id), "🛰️ Founding trial ended. Keep premium for "
                               "0.1 SOL / 30 days: /premium (SOL or ETH). "
                               "Agent 76. No hype. Just checks."
                 if grp.get("trial_claimed_at") and not grp.get("premium_paid") else "Premium expired. Renew: /premium")
        if grp.get("trending") and grp.get("trending_until") and now > grp["trending_until"]:
            grp["trending"] = False
        grp["ads"] = [a for a in grp.get("ads", []) if not isinstance(a, dict) or a.get("until", now + 1) > now]
