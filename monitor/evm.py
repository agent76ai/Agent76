"""Ethereum:  buy alerts + native-coin payments to vault.
Read-only RPC, exact contract only. Buy = ERC20 Transfer from the top
DexScreener pair to a buyer. Payment = exact wei amount to EVM vault."""
import json, time, urllib.request, urllib.parse, html, secrets
import agent76_monitor as mon

VAULT = "0x98dCb7449441f2fd9Aae5a602187eC04F1C10e19"
CHAINS = {
    "ethereum": {"rpc": "https://ethereum-rpc.publicnode.com", "sym": "ETH",
                 "scan": "https://etherscan.io", "cg": "ethereum", "dex": "ethereum"},
}
TRANSFER = "0xddf252ad1be2c89b69c2b068fc378daa952ba7f163c4a11628f55a4df523b3ef"
USD_PRICES = {"premium": 10, "trending": 25, "ad": 5}
_cache = {}
_pair_cache = {}

FALLBACKS = {"ethereum": ["https://eth.llamarpc.com"]}
def rpc(chain, method, params):
    last = None
    for url in [CHAINS[chain]["rpc"]] + FALLBACKS.get(chain, []):
        for _ in range(2):
            try:
                req = urllib.request.Request(url, data=json.dumps(
                    {"jsonrpc": "2.0", "id": 1, "method": method, "params": params}).encode(),
                    headers={"Content-Type": "application/json", "User-Agent": "Agent76/1.0"})
                r = json.load(urllib.request.urlopen(req, timeout=20))
                if r.get("error"): raise RuntimeError(str(r["error"])[:120])
                return r["result"]
            except Exception as e:
                last = e; time.sleep(1)
    raise last

def is_evm(addr):
    return mon.is_evm_address(addr)

def detect_chain(contract):
    """DexScreener pairs for exact contract; return (chain, top pair)."""
    pairs = []
    for _round in range(3):
        for ch in ("ethereum",):
            d = mon.fetch_json(f"https://api.dexscreener.com/token-pairs/v1/{ch}/{urllib.parse.quote(contract, safe='')}",
                               timeout=8, retries=1)
            if isinstance(d, list) and d:
                pairs = d; break
        if pairs: break
    # no legacy endpoint: it retries 3x20s and hangs the webhook
    best = None
    for p in pairs:
        if ((p.get("baseToken") or {}).get("address") or "").lower() != contract.lower():
            continue
        if p.get("chainId") not in CHAINS: continue
        liq = ((p.get("liquidity") or {}).get("usd")) or 0
        if best is None or liq > best[0]: best = (liq, p["chainId"], p)
    if best:
        _pair_cache[contract.lower()] = (time.time(), best[1], best[2])
        return best[1], best[2]
    # DexScreener miss (intermittent from Render): GeckoTerminal fallback,
    # exact address match required, liquidity = total reserve (labeled).
    for chain, net in [("ethereum", "eth")]:
        try:
            d = mon.fetch_json(f"https://api.geckoterminal.com/api/v2/networks/{net}"
                               f"/tokens/multi/{urllib.parse.quote(contract, safe='')}", timeout=5, retries=1)
            for item in (d or {}).get("data") or []:
                a = item.get("attributes") or {}
                if (a.get("address") or "").lower() != contract.lower(): continue
                pools = ((item.get("relationships") or {}).get("top_pools") or {}).get("data") or []
                pair_addr = pools[0]["id"].split("_", 1)[-1] if pools else None
                pair = {"chainId": chain, "pairAddress": pair_addr,
                        "baseToken": {"address": contract, "name": a.get("name"),
                                      "symbol": a.get("symbol")},
                        "priceUsd": a.get("price_usd"), "fdv": float(a["fdv_usd"]) if a.get("fdv_usd") else None,
                        "marketCap": float(a["market_cap_usd"]) if a.get("market_cap_usd") else None,
                        "liquidity": {"usd": float(a["total_reserve_in_usd"]) if a.get("total_reserve_in_usd") else None},
                        "_liq_label": "total reserve, GeckoTerminal"}
                _pair_cache[contract.lower()] = (time.time(), chain, pair)
                return chain, pair
        except Exception:
            continue
    hit = _pair_cache.get(contract.lower())
    if hit and time.time() - hit[0] < 3600:
        return hit[1], hit[2]
    return None, None

def native_usd(chain):
    cg = CHAINS[chain]["cg"]; now = time.time()
    hit = _cache.get(cg)
    if hit and now - hit[0] < 300: return hit[1]
    d = mon.fetch_json(f"https://api.coingecko.com/api/v3/simple/price?ids={cg}&vs_currencies=usd")
    price = float(d[cg]["usd"]); _cache[cg] = (now, price); return price

def decimals(chain, contract):
    r = rpc(chain, "eth_call", [{"to": contract, "data": "0x313ce567"}, "latest"])
    return int(r, 16)

def balance_of(chain, contract, owner, dec):
    data = "0x70a08231" + owner[2:].lower().rjust(64, "0")
    return int(rpc(chain, "eth_call", [{"to": contract, "data": data}, "latest"]), 16) / 10**dec

def poll_buys(state, api):
    sent = 0
    for chat_id, grp in list(state["groups"].items()):
        for watch in grp.get("evm_tokens") or []:
            try: sent += _poll_watch(chat_id, grp, watch, api, state["groups"])
            except Exception as e: print("evm buy poll", e, flush=True)
    return sent

def _poll_watch(chat_id, grp, watch, api, groups=None):
    chain, contract = watch["chain"], watch["contract"]
    latest = int(rpc(chain, "eth_blockNumber", []), 16)
    if not watch.get("last_block"):
        watch["last_block"] = latest; return 0
    if latest <= watch["last_block"]: return 0
    _, pair = detect_chain(contract)
    if not pair: watch["last_block"] = latest; return 0
    pair_addr = (pair.get("pairAddress") or "").lower()
    dec = watch.get("decimals") or decimals(chain, contract)
    watch["decimals"] = dec
    logs = rpc(chain, "eth_getLogs", [{
        "fromBlock": hex(max(watch["last_block"] + 1, latest - 49)), "toBlock": hex(latest),
        "address": contract, "topics": [TRANSFER, "0x" + pair_addr[2:].rjust(64, "0")]}]) or []
    watch["last_block"] = latest
    bt = pair.get("baseToken") or {}; symbol = bt.get("symbol") or "TOKEN"
    price = float(pair.get("priceUsd") or 0)
    sent = 0
    for log in logs[-20:]:
        topics = log.get("topics") or []
        if len(topics) < 3: continue
        frm = "0x" + topics[1][-40:]; to = "0x" + topics[2][-40:]
        if frm.lower() != pair_addr or to.lower() == pair_addr: continue
        amount = int(log["data"], 16) / 10**dec
        usd = amount * price
        if usd < float(grp.get("buy_min_usd") or 10): continue
        try: holding = balance_of(chain, contract, to, dec)
        except Exception: holding = amount
        heads = "🕵️" * max(1, min(10, int(usd // 50) + 1))
        scan = CHAINS[chain]["scan"]
        text = (f"🛰️ NEW | {symbol} BUY! ({chain.upper()})\nby @Agent76AIBot\n\n{heads}\n"
                f"💰 ${usd:,.2f}\n🪙 {symbol} {amount:,.2f} "
                f"(<a href=\"{scan}/tx/{log['transactionHash']}\">Tx</a>)\n"
                f"👛 Buyer holds {holding:,.2f} "
                f"(<a href=\"{scan}/address/{to}\">Wallet</a>)\n")
        mcap = pair.get("marketCap") or pair.get("fdv")
        liq = ((pair.get("liquidity") or {}).get("usd"))
        if mcap: text += f"📈 MCap: ${mcap:,.0f}\n"
        if liq: text += f"💧 Liquidity (top pair): ${liq:,.0f}\n"
        text += f"🔎 Contract: <code>{contract}</code>"
        buttons = {"inline_keyboard": [[
            {"text": "📊 Chart", "url": f"https://dexscreener.com/{CHAINS[chain]['dex']}/{contract}"},
            {"text": "🛰️ Check", "url": "https://t.me/Agent76AIBot"}]]}
        try:
            import ads as _ads
            _slot = _ads.pick_capped(int(chat_id), grp, groups=groups, cap=0)
        except Exception as e:
            _slot = None; print("evm buy ad pick error", e, flush=True)
        _card_r = None
        _first_buttons = None if _slot else buttons
        media, mtype = grp.get("buy_media"), grp.get("buy_media_type")
        _default_video = not media
        if not media:
            import buyalerts as _ba
            media, mtype = None, "video"
        if _card_r:
            r = _card_r
        elif _default_video:
            import buyalerts as _ba3
            r = _ba3.send_default_video(api, chat_id, text, _first_buttons)
        elif media and mtype in ("photo", "video", "animation"):
            method = {"photo": "sendPhoto", "video": "sendVideo", "animation": "sendAnimation"}[mtype]
            r = api(method, {"chat_id": int(chat_id), mtype: media, "caption": text,
                             "parse_mode": "HTML", "reply_markup": _first_buttons})
        else:
            r = api("sendMessage", {"chat_id": int(chat_id), "text": text, "parse_mode": "HTML",
                                    "link_preview_options": {"is_disabled": True},
                                    "reply_markup": _first_buttons})
        if r.get("ok") and _slot:
            import buyalerts as _ba4
            _ba4.send_ad_slot(api, chat_id, _slot, buttons)
        if r.get("ok"):
            sent += 1
            pass
    return sent

def make_invoice(state, chat_id, product, chain, detail="", uid=None):
    """One open invoice per product per chat (reuse; supersede other chain)."""
    import random
    now = time.time()
    for inv in state.get("invoices", []):
        if isinstance(inv, dict) and inv.get("status") == "open" \
                and inv.get("chat_id") == chat_id and inv.get("product") == product:
            if inv.get("expires", 0) <= now:
                inv["status"] = "expired"
            elif inv.get("chain") == chain:
                return inv
            else:
                inv["status"] = "expired"  # superseded by ETH invoice
    usd = USD_PRICES[product]; price = native_usd(chain)
    base_wei = int(usd / price * 1e18)
    open_amounts = {i.get("wei") for i in state.get("invoices", [])
                    if isinstance(i, dict) and i.get("status") == "open"}
    wei = None
    start = random.randint(1, 999_999)
    for n in range(2_000_000):
        cand = base_wei + 1 + ((start + n) % 999_999)
        if cand not in open_amounts:
            wei = cand; break
    if wei is None:
        raise RuntimeError("could not allocate unique invoice amount")
    dur = {"premium": 30*86400, "trending": 86400, "ad": 86400}[product]
    try:
        created_block = int(rpc(chain, "eth_blockNumber", []), 16)
    except Exception:
        created_block = None
    inv = {"id": secrets.token_hex(8), "chat_id": chat_id, "payer_uid": uid,
           "product": product, "detail": detail, "chain": chain, "wei": wei,
           "vault_wei": wei, "vault_tx": None, "created_block": created_block,
           "lamports": 0, "duration": dur, "status": "open",
           "created": now, "expires": now + 1800, "tx": None}
    state.setdefault("invoices", []).append(inv)
    return inv

def invoice_text(inv):
    sym = CHAINS[inv["chain"]]["sym"]
    amt = inv.get("vault_wei", inv["wei"])
    return (f"🧾 {inv['product'].title()} ({inv['chain'].upper()}) — send exact amount:\n"
            f"{amt // 10**18}.{amt % 10**18:018d} {sym} (100% to vault) to vault:\n{VAULT}\n"
            f"Exact amount must verify before activation. "
            f"Don't send from an exchange. Expires in 30 min.")

def poll_payments(state, g, send, save):
    """Scan blocks from a persistent per-chain cursor (seeded at the
    oldest open invoice's creation block) for exact-wei vault transfers,
    so downtime cannot skip a payment. Malformed invoices are skipped."""
    import payments
    now = time.time(); activated = []
    open_invs = [i for i in state.get("invoices", [])
                 if isinstance(i, dict) and i.get("status") == "open"
                 and i.get("chain") in CHAINS]
    live = []
    for inv in open_invs:
        try:
            expired = now > float(inv.get("expires") or 0)
        except (TypeError, ValueError):
            expired = True
        if expired:
            inv["status"] = "expired"
            if inv.get("near_miss_tx"):
                payments.flag_payment_alert(
                    state, send, inv, "near_miss_expired",
                    f"Near-miss ETH payment {inv['near_miss_tx']} never matched exact wei.")
        else:
            live.append(inv)
    open_invs = live
    if not open_invs:
        return activated
    seen = {t for i in state.get("invoices", []) if isinstance(i, dict)
            for t in (i.get("tx"), i.get("vault_tx")) if t}
    cursors = state.setdefault("evm_pay_cursor", {})
    for chain in {i["chain"] for i in open_invs}:
        try:
            latest = int(rpc(chain, "eth_blockNumber", []), 16)
        except Exception:
            continue
        starts = [i["created_block"] for i in open_invs
                  if i["chain"] == chain and isinstance(i.get("created_block"), int)]
        seed = (min(starts) - 1) if starts else latest - 500
        cursor = cursors.get(chain)
        if not isinstance(cursor, int) or cursor < seed or cursor > latest:
            cursor = seed
        # Cap work per poll; cursor persists so the rest is scanned next poll.
        end_block = min(latest, cursor + 500)
        for b in range(max(0, cursor + 1), end_block + 1):
            try:
                block = rpc(chain, "eth_getBlockByNumber", [hex(b), True])
            except Exception:
                break
            for tx in (block or {}).get("transactions") or []:
                if not isinstance(tx, dict):
                    continue
                if (tx.get("to") or "").lower() != VAULT.lower():
                    continue
                if not tx.get("hash") or tx["hash"] in seen:
                    continue
                try:
                    value = int(tx.get("value") or "0x0", 16)
                except (TypeError, ValueError):
                    continue
                matched = False
                for inv in open_invs:
                    want = inv.get("vault_wei", inv.get("wei"))
                    if inv["chain"] == chain and want is not None \
                            and value == want and not inv.get("vault_tx"):
                        inv["vault_tx"] = tx["hash"]; seen.add(tx["hash"])
                        matched = True; break
                if not matched and value > 0:
                    for inv in open_invs:
                        want = inv.get("vault_wei", inv.get("wei"))
                        if inv["chain"] == chain and want and not inv.get("vault_tx") \
                                and abs(value - want) <= max(10**12, want // 50):
                            inv["near_miss_tx"] = tx["hash"]
                            payments.flag_payment_alert(
                                state, send, inv, "near_miss",
                                f"Received {value} wei, expected {want}. Tx {tx['hash']}")
                            break
            cursors[chain] = b
    for inv in list(open_invs):
        if inv.get("vault_tx") and payments.activate(
                state, g, send, inv, inv["vault_tx"],
                f"{CHAINS[inv['chain']]['scan']}/tx/{inv['vault_tx']}"):
            activated.append(inv)
    if activated:
        save(force=True)
    return activated

CHAIN_IDS = {"ethereum": 1}
def check(contract):
    """Full EVM verdict for exact contract. Returns formatted text."""
    chain, pair = detect_chain(contract)
    if not chain:
        return ("⚠️ INCOMPLETE CHECK\nChecker covers Solana + Ethereum only. No Ethereum pair found for that exact contract.\n"
                "Not a guarantee. Not financial advice. DYOR.")
    gp = {}
    try:
        d = mon.fetch_json(f"https://api.gopluslabs.io/api/v1/token_security/"
                           f"{CHAIN_IDS[chain]}?contract_addresses={urllib.parse.quote(contract.lower(), safe='')}",
                           timeout=5, retries=1)
        gp = (d.get("result") or {}).get(contract.lower()) or {}
    except Exception:
        gp = {}
    bt = pair.get("baseToken") or {}
    name, symbol = bt.get("name") or "unknown", bt.get("symbol") or "?"
    mcap = pair.get("marketCap") or pair.get("fdv")
    liq = ((pair.get("liquidity") or {}).get("usd"))
    price = pair.get("priceUsd")
    holders = gp.get("holders") or []
    burn = {"0x000000000000000000000000000000000000dead",
            "0x0000000000000000000000000000000000000000"}
    wallets = [h for h in holders if isinstance(h, dict) and not h.get("is_contract")
               and (h.get("address") or "").lower() not in burn]
    def _pct(h):
        try: return float(h.get("percent") or 0)
        except (TypeError, ValueError): return 0.0
    wallets.sort(key=_pct, reverse=True)
    top10 = round(sum(float(h.get("percent") or 0) for h in wallets[:10]) * 100, 2) if wallets else None
    creator_pct = round(float(gp["creator_percent"]) * 100, 2) if gp.get("creator_percent") not in (None, "") else None
    def flag(k): return str(gp.get(k)) == "1"
    reasons, missing = [], []
    if flag("is_honeypot"): reasons.append("HONEYPOT")
    for k, label in [("buy_tax", "buy tax"), ("sell_tax", "sell tax")]:
        try:
            t = float(gp.get(k) or 0) * 100
            if t > 10: reasons.append(f"{label} {t:.1f}%")
        except (TypeError, ValueError): pass
    if flag("is_mintable") and str(gp.get("owner_address") or "").strip("0x0"):
        reasons.append("mintable, owner not renounced")
    if flag("can_take_back_ownership"): reasons.append("ownership can be taken back")
    if flag("hidden_owner"): reasons.append("hidden owner")
    if flag("selfdestruct"): reasons.append("self-destruct in contract")
    if flag("transfer_pausable"): reasons.append("transfers can be paused")
    if top10 is not None and top10 > 40: reasons.append(f"top-10 concentration {top10}%")
    if creator_pct is not None and creator_pct > 5: reasons.append(f"creator holds {creator_pct}%")
    if not gp: missing.append("GoPlus security data")
    try:
        if gp and int(gp.get("holder_count") or 0) < 10:
            missing.append("holder data (GoPlus reports <10 holders, likely incomplete)")
            reasons = [r for r in reasons if not r.startswith("top-10")]
    except (TypeError, ValueError): pass
    if top10 is None: missing.append("holder concentration")
    try:
        if gp and int(gp.get("holder_count") or 0) > len(holders) and len(wallets) < 10:
            missing.append("holder concentration (partial holder list)")
    except (TypeError, ValueError): pass
    # Established token (>1y pair): concentration alone is not a fail.
    age_days = (time.time() - pair["pairCreatedAt"] / 1000) / 86400 if pair.get("pairCreatedAt") else 0
    if age_days > 365:
        reasons = [r for r in reasons if not r.startswith("top-10")]
    if reasons: stamp = "⛔ FAILS CHECKS"
    elif not missing: stamp = "✅ PASSES CHECKS (EVM — bundle/sniper window not measured)"
    else: stamp = "⚠️ INCOMPLETE CHECK — no red flags in measured data"
    import checks as _checks
    _ded, _caps = [], [("bundle/sniper window", 90)]
    if flag("is_honeypot"): _caps.append(("HONEYPOT", 10))
    for _k, _label in [("buy_tax", "buy tax"), ("sell_tax", "sell tax")]:
        try:
            _t = float(gp.get(_k) or 0) * 100
            if _t > 10: _ded.append((f"{_label} {_t:.1f}%", 30))
            elif _t > 0: _ded.append((f"{_label} {_t:.1f}%", 5))
        except (TypeError, ValueError): pass
    if flag("is_mintable") and str(gp.get("owner_address") or "").strip("0x0"): _ded.append(("mintable, owner not renounced", 25))
    if flag("can_take_back_ownership"): _ded.append(("ownership can be taken back", 25))
    if flag("hidden_owner"): _ded.append(("hidden owner", 20))
    if flag("selfdestruct"): _ded.append(("self-destruct in contract", 30))
    if flag("transfer_pausable"): _ded.append(("transfers can be paused", 20))
    if top10 is not None and top10 > 40 and age_days <= 365: _ded.append((f"top-10 {top10}%", 25))
    elif top10 is not None and top10 > 30: _ded.append((f"top-10 {top10}%", 10))
    elif top10 is not None and top10 > 20: _ded.append((f"top-10 {top10}%", 5))
    if creator_pct is not None and creator_pct > 5: _ded.append((f"creator {creator_pct}%", 30 if creator_pct > 20 else 20))
    if not gp: _caps.append(("GoPlus security data", 69))
    if top10 is None: _caps.append(("holder concentration", 69))
    if any("partial" in m or "<10 holders" in m for m in missing): _caps.append(("holder concentration", 79))
    if reasons: _caps.append(("verdict FAILS", 59))
    ts = _checks.trust_score(_ded, _caps)
    import datetime as _dt
    age_line = "Token age: unknown"
    if pair.get("pairCreatedAt"):
        secs = max(0, int(time.time() - pair["pairCreatedAt"] / 1000))
        age = (f"{max(1, secs // 60)}m" if secs < 3600 else
               f"{secs // 3600}h {(secs % 3600) // 60}m" if secs < 86400 else
               f"{secs // 86400}d {(secs % 86400) // 3600}h")
        born = _dt.datetime.fromtimestamp(pair["pairCreatedAt"] / 1000, _dt.timezone.utc).strftime("%b %-d, %Y")
        age_line = f"Token age: {age} (first pair {born})"
    def money(v): return f"${v:,.0f}" if isinstance(v, (int, float)) else "unknown"
    try: price_line = f"${float(price):.6g}" if price else "unknown"
    except (TypeError, ValueError): price_line = "unknown"
    tax = ""
    if gp.get("buy_tax") not in (None, ""):
        tax = f"\nBuy/sell tax: {float(gp.get('buy_tax') or 0)*100:.1f}% / {float(gp.get('sell_tax') or 0)*100:.1f}%"
    why = "; ".join(reasons) if reasons else "no red flags found in measured data"
    if top10 is not None and top10 > 40:
        why += (f" | Note: supply concentrated in top-10 wallets ({top10}%) — red flag on a fresh "
                "launch, normal on older tokens with exchange/treasury wallets")
    if missing: why += " | not measured: " + ", ".join(missing)
    return (f"🛰️ <a href=\"https://agent76.agent76ai.workers.dev\">Agent 76 check</a> ({chain.upper()})\n"
            f"<code>{html.escape(str(contract))}</code>\n{stamp}\n<b>{ts["line"]}</b>\n\n{html.escape(str(name))} (${html.escape(str(symbol))})\n{age_line}\n"
            f"Market cap: {money(mcap)}\nLiquidity ({pair.get(chr(95)+"liq_label", "top pair, DexScreener")}): {money(liq)}\n"
            f"Price: {price_line}\n"
            f"Creator: {str(creator_pct) + '%' if creator_pct is not None else 'unknown'}\n"
            f"Top-10 wallets (excl. contracts/burn): {str(top10) + '%' if top10 is not None else 'unknown'}\n"
            f"Holders: {html.escape(str(gp.get('holder_count') or 'unknown'))}{tax}\n"
            f"Score: {html.escape(ts["breakdown"])}\nWhy: {html.escape(why)}\nNot a guarantee. Not financial advice. DYOR.")
