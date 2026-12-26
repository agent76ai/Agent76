"""Premium/trending/button-ad payments: split at source 70% hot (50 ops+20 bounty) / 30% vault reserve.
Both exact legs verified on-chain before activation. Unique lamport total = fingerprint."""
import os, time, random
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
def make_invoice(state, chat_id, product, detail=""):
    base, dur, label = PRICES[product]
    open_amounts = {i["lamports"] for i in state.get("invoices", []) if i["status"] == "open"}
    for _ in range(100):
        amt = base + random.randint(1, 9999)
        if amt not in open_amounts: break
    hot = amt * 70 // 100
    inv = {"id": f"{int(time.time())}-{random.randint(1000,9999)}", "chat_id": chat_id,
           "product": product, "detail": detail, "lamports": amt, "duration": dur,
           "hot_lamports": hot, "vault_lamports": amt - hot, "split": dict(SPLIT),
           "hot_tx": None, "vault_tx": None,
           "status": "open", "created": time.time(), "expires": time.time() + INVOICE_TTL,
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
def poll(state, g, send, save):
    """Check vault for invoice payments. Returns list of activated invoices."""
    now = time.time(); activated = []
    open_invs = [i for i in state.get("invoices", []) if i["status"] == "open"]
    for i in open_invs:
        if now > i["expires"]: i["status"] = "expired"
    open_invs = [i for i in open_invs if i["status"] == "open"]
    if not open_invs: return activated
    seen = {t for i in state.get("invoices", []) for t in (i.get("tx"), i.get("hot_tx"), i.get("vault_tx")) if t}
    for addr, leg, field in ((HOT, "hot_tx", "hot_lamports"), (VAULT, "vault_tx", "vault_lamports")):
        try: sigs = _rpc("getSignaturesForAddress", [addr, {"limit": 50}])
        except Exception: continue
        for sg in sigs or []:
            if sg.get("err") or sg["signature"] in seen: continue
            if (sg.get("blockTime") or 0) < min(i["created"] for i in open_invs) - 120: continue
            try: tx = _rpc("getTransaction", [sg["signature"], {"maxSupportedTransactionVersion": 1, "commitment": "finalized"}])
            except Exception: continue
            if not tx: continue
            keys = [k if isinstance(k, str) else k.get("pubkey") for k in tx["transaction"]["message"]["accountKeys"]]
            if addr not in keys: continue
            idx = keys.index(addr)
            delta = tx["meta"]["postBalances"][idx] - tx["meta"]["preBalances"][idx]
            for inv in open_invs:
                # legacy invoices (pre-split): full amount to vault activates
                want = inv.get(field, inv["lamports"] if leg == "vault_tx" else None)
                if want is not None and delta == want and not inv.get(leg) and not inv.get("chain"):
                    inv[leg] = sg["signature"]; seen.add(sg["signature"]); break
    for inv in list(open_invs):
        both = (inv.get("hot_tx") and inv.get("vault_tx")) or (not inv.get("hot_lamports") and inv.get("vault_tx"))
        if both:
            activate(state, g, send, inv, inv.get("vault_tx"), f"https://solscan.io/tx/{inv.get('vault_tx')}")
            activated.append(inv)
    if activated: save(force=True)
    return activated
def activate(state, g, send, inv, tx, tx_url):
    now = time.time()
    inv["status"] = "paid"; inv["tx"] = tx; inv["paid_at"] = now
    grp = g(inv["chat_id"]); until = now + inv["duration"]
    if inv["product"] == "premium":
        grp["premium"] = True; grp["premium_paid"] = True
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
            grp["premium"] = False
            send(int(chat_id), "🛰️ Founding trial ended. Keep premium for "
                               "0.1 SOL / 30 days: /premium (SOL or ETH). "
                               "Agent 76. No hype. Just checks."
                 if grp.get("trial_claimed_at") and not grp.get("premium_paid") else "Premium expired. Renew: /premium")
        if grp.get("trending") and grp.get("trending_until") and now > grp["trending_until"]:
            grp["trending"] = False
        grp["ads"] = [a for a in grp.get("ads", []) if not isinstance(a, dict) or a.get("until", now + 1) > now]
