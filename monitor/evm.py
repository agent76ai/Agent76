"""EVM chains (ETH/Base/BSC): buy alerts + native-coin payments to vault.
Read-only RPC, exact contract only. Buy = ERC20 Transfer from the top
DexScreener pair to a buyer. Payment = exact wei amount to EVM vault."""
import json, time, urllib.request
import agent76_monitor as mon

VAULT = "0x98dCb7449441f2fd9Aae5a602187eC04F1C10e19"
CHAINS = {
    "ethereum": {"rpc": "https://ethereum-rpc.publicnode.com", "sym": "ETH",
                 "scan": "https://etherscan.io", "cg": "ethereum", "dex": "ethereum"},
    "base":     {"rpc": "https://base.gateway.tenderly.co", "sym": "ETH",
                 "scan": "https://basescan.org", "cg": "ethereum", "dex": "base"},
    "bsc":      {"rpc": "https://bsc-rpc.publicnode.com", "sym": "BNB",
                 "scan": "https://bscscan.com", "cg": "binancecoin", "dex": "bsc"},
}
TRANSFER = "0xddf252ad1be2c89b69c2b068fc378daa952ba7f163c4a11628f55a4df523b3ef"
USD_PRICES = {"premium": 10, "trending": 25, "ad": 5}
_cache = {}

FALLBACKS = {"ethereum": ["https://eth.llamarpc.com"],
             "base": ["https://base-mainnet.public.blastapi.io", "https://mainnet.base.org"],
             "bsc": ["https://bsc-dataseed.binance.org"]}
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
    return isinstance(addr, str) and len(addr) == 42 and addr.startswith("0x")

def detect_chain(contract):
    """DexScreener pairs for exact contract; return (chain, top pair)."""
    pairs = mon.fetch_dexscreener_pairs(contract) or []
    best = None
    for p in pairs:
        if ((p.get("baseToken") or {}).get("address") or "").lower() != contract.lower():
            continue
        if p.get("chainId") not in CHAINS: continue
        liq = ((p.get("liquidity") or {}).get("usd")) or 0
        if best is None or liq > best[0]: best = (liq, p["chainId"], p)
    return (best[1], best[2]) if best else (None, None)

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
            try: sent += _poll_watch(chat_id, grp, watch, api)
            except Exception as e: print("evm buy poll", e, flush=True)
    return sent

def _poll_watch(chat_id, grp, watch, api):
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
        "address": contract, "topics": [TRANSFER]}]) or []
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
        media, mtype = grp.get("buy_media"), grp.get("buy_media_type")
        if media and mtype in ("photo", "video", "animation"):
            method = {"photo": "sendPhoto", "video": "sendVideo", "animation": "sendAnimation"}[mtype]
            r = api(method, {"chat_id": int(chat_id), mtype: media, "caption": text,
                             "parse_mode": "HTML", "reply_markup": buttons})
        else:
            r = api("sendMessage", {"chat_id": int(chat_id), "text": text, "parse_mode": "HTML",
                                    "link_preview_options": {"is_disabled": True},
                                    "reply_markup": buttons})
        if r.get("ok"): sent += 1
    return sent

def make_invoice(state, chat_id, product, chain, detail=""):
    import random
    usd = USD_PRICES[product]; price = native_usd(chain)
    base_wei = int(usd / price * 1e18)
    open_amounts = {i.get("wei") for i in state.get("invoices", []) if i["status"] == "open"}
    for _ in range(100):
        wei = base_wei + random.randint(1, 999_999)
        if wei not in open_amounts: break
    dur = {"premium": 30*86400, "trending": 86400, "ad": 86400}[product]
    inv = {"id": f"{int(time.time())}-{random.randint(1000,9999)}", "chat_id": chat_id,
           "product": product, "detail": detail, "chain": chain, "wei": wei,
           "lamports": 0, "duration": dur, "status": "open",
           "created": time.time(), "expires": time.time() + 1800, "tx": None}
    state.setdefault("invoices", []).append(inv)
    return inv

def invoice_text(inv):
    sym = CHAINS[inv["chain"]]["sym"]
    return (f"🧾 {inv['product'].title()} ({inv['chain'].upper()}) — send EXACTLY "
            f"{inv['wei']/1e18:.12f} {sym}\nTo vault:\n{VAULT}\n"
            f"Exact amount matches your payment — wrong amount won't activate. "
            f"Don't send from an exchange. Expires in 30 min. Activation is automatic.")

def poll_payments(state, g, send, save):
    """Scan recent blocks per chain for exact-wei transfers to vault."""
    import payments
    now = time.time(); activated = []
    open_invs = [i for i in state.get("invoices", [])
                 if i["status"] == "open" and i.get("chain") in CHAINS]
    for i in open_invs:
        if now > i["expires"]: i["status"] = "expired"
    open_invs = [i for i in open_invs if i["status"] == "open"]
    if not open_invs: return activated
    seen = {i.get("tx") for i in state.get("invoices", []) if i.get("tx")}
    for chain in {i["chain"] for i in open_invs}:
        try: latest = int(rpc(chain, "eth_blockNumber", []), 16)
        except Exception: continue
        for b in range(max(0, latest - 30), latest + 1):
            try: block = rpc(chain, "eth_getBlockByNumber", [hex(b), True])
            except Exception: continue
            for tx in (block or {}).get("transactions") or []:
                if (tx.get("to") or "").lower() != VAULT.lower(): continue
                if tx["hash"] in seen: continue
                value = int(tx.get("value") or "0x0", 16)
                for inv in list(open_invs):
                    if inv["chain"] == chain and value == inv["wei"]:
                        payments.activate(state, g, send, inv, tx["hash"],
                                          f"{CHAINS[chain]['scan']}/tx/{tx['hash']}")
                        activated.append(inv); open_invs.remove(inv); seen.add(tx["hash"])
    if activated: save(force=True)
    return activated
