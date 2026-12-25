"""Premium/trending/button-ad payments: SOL direct to vault, auto-verified on-chain.
Unique lamport amount per invoice = fingerprint. No custody, no processor."""
import os, time, random
VAULT = "GQ43FNMZkGmYSW9HmEu2aMHa9VRyMRPJuw3nWHfcUV7T"
PRICES = {  # product: (lamports, duration_seconds, label)
    "premium":  (100_000_000, 30*86400, "Premium (30 days)"),
    "trending": (250_000_000, 86400,    "Trending slot (24h)"),
    "ad":       (50_000_000,  86400,    "Button ad (24h)"),
}
INVOICE_TTL = 1800
def make_invoice(state, chat_id, product, detail=""):
    base, dur, label = PRICES[product]
    open_amounts = {i["lamports"] for i in state.get("invoices", []) if i["status"] == "open"}
    for _ in range(100):
        amt = base + random.randint(1, 9999)
        if amt not in open_amounts: break
    inv = {"id": f"{int(time.time())}-{random.randint(1000,9999)}", "chat_id": chat_id,
           "product": product, "detail": detail, "lamports": amt, "duration": dur,
           "status": "open", "created": time.time(), "expires": time.time() + INVOICE_TTL,
           "tx": None}
    state.setdefault("invoices", []).append(inv)
    return inv
def invoice_text(inv):
    sol = inv["lamports"] / 1e9
    return (f"🧾 {PRICES[inv['product']][2]} — send EXACTLY {sol:.9f} SOL\n"
            f"To vault:\n{VAULT}\n"
            f"Exact amount is how we match your payment — wrong amount won't activate. "
            f"Don't send from an exchange (amount changes). Invoice expires in 30 min. "
            f"Activation is automatic once finalized on-chain.")
def _rpc(method, params):
    import wallet
    return wallet.rpc(method, params)
def poll(state, g, send, save):
    """Check vault for invoice payments. Returns list of activated invoices."""
    now = time.time(); activated = []
    open_invs = [i for i in state.get("invoices", []) if i["status"] == "open"]
    for i in open_invs:
        if now > i["expires"]: i["status"] = "expired"
    open_invs = [i for i in open_invs if i["status"] == "open"]
    if not open_invs: return activated
    try:
        sigs = _rpc("getSignaturesForAddress", [VAULT, {"limit": 50}])
    except Exception:
        return activated
    seen = {i.get("tx") for i in state.get("invoices", []) if i.get("tx")}
    for s in sigs or []:
        if s.get("err") or s["signature"] in seen: continue
        if (s.get("blockTime") or 0) < min(i["created"] for i in open_invs) - 120: continue
        try:
            tx = _rpc("getTransaction", [s["signature"],
                {"maxSupportedTransactionVersion": 1, "commitment": "finalized"}])
        except Exception:
            continue
        if not tx: continue
        keys = [k if isinstance(k, str) else k.get("pubkey")
                for k in tx["transaction"]["message"]["accountKeys"]]
        if VAULT not in keys: continue
        idx = keys.index(VAULT)
        delta = tx["meta"]["postBalances"][idx] - tx["meta"]["preBalances"][idx]
        for inv in list(open_invs):
            if delta == inv["lamports"] and not inv.get("chain"):
                activate(state, g, send, inv, s["signature"],
                         f"https://solscan.io/tx/{s['signature']}")
                activated.append(inv); open_invs.remove(inv)
                break
    if activated: save(force=True)
    return activated
def activate(state, g, send, inv, tx, tx_url):
    now = time.time()
    inv["status"] = "paid"; inv["tx"] = tx; inv["paid_at"] = now
    grp = g(inv["chat_id"]); until = now + inv["duration"]
    if inv["product"] == "premium":
        grp["premium"] = True
        grp["premium_until"] = (grp["premium_until"] + inv["duration"]
            if grp.get("premium_until", 0) > now else until)
    elif inv["product"] in ("trending", "ad"):
        if inv["product"] == "trending":
            grp["trending"] = True; grp["trending_until"] = until
        import ads as _ads
        grp["ads"].append(_ads.new_slot(inv["product"], inv.get("detail", ""), until, inv.get("id")))
    extra = ("\nSubmit your logo ad: send a photo with caption "
             "/adlogo Your Name | https://t.me/yourchannel — goes live after approval."
             if inv["product"] in ("trending", "ad") else "")
    send(inv["chat_id"],
         f"✅ Payment verified on-chain. {PRICES[inv['product']][2]} active.\n"
         f"Tx: {tx_url}{extra}\nAgent 76. No hype. Just checks.")
def expire(state, send):
    now = time.time()
    for chat_id, grp in list(state["groups"].items()):
        if grp.get("premium") and grp.get("premium_until") and now > grp["premium_until"]:
            grp["premium"] = False; send(int(chat_id), "Premium expired. Renew: /premium")
        if grp.get("trending") and grp.get("trending_until") and now > grp["trending_until"]:
            grp["trending"] = False
        grp["ads"] = [a for a in grp.get("ads", []) if not isinstance(a, dict) or a.get("until", now + 1) > now]
