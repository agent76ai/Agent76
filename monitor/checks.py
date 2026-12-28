"""Bundle / sniper / fake-volume / creator-history checks.
Defensive: missing data returns None fields, never invented numbers."""
import os, time
import wallet

def early_buyers(mint, limit=50, max_pages=None, page_size=1000):
    """Earliest signatures for a mint, paging backwards from newest.

    Returns (sigs, slots, reached_launch). reached_launch is False when
    the token has more history than max_pages*page_size signatures, in
    which case launch-window bundle/sniper data was NOT measured and
    must not be guessed from recent transactions.
    """
    if max_pages is None:
        max_pages = 200 if os.environ.get("HELIUS_API_KEY") else 3
    deadline = time.time() + (60 if os.environ.get("HELIUS_API_KEY") else 25)
    sigs = []
    before = None
    try:
        for _ in range(max_pages):
            if time.time() > deadline:
                return [], [], False
            opts = {"limit": page_size}
            if before:
                opts["before"] = before
            page = wallet.rpc("getSignaturesForAddress", [mint, opts]) or []
            if not page:
                break
            sigs.extend(page)
            if len(page) < page_size:
                earliest = list(reversed(sigs))[:limit]
                return earliest, [x.get("slot") for x in earliest if x.get("slot")], True
            before = page[-1].get("signature")
            if not before:
                break
    except Exception:
        return [], [], False
    return [], [], False

def bundle_sniper(mint):
    sigs, slots, reached = early_buyers(mint)
    if not reached or not slots:
        return {"bundle_wallets": None, "sniper_wallets": None,
                "bundle_tx_count": None, "sniper_tx_count": None,
                "checked_txs": 0, "measured": False,
                "note": "launch window not measured (established token / too much history)"}
    first = min(slots)
    from collections import Counter
    counts = Counter(slots)
    bundle_slots = {s: c for s, c in counts.items() if c >= 3}
    snipers = sum(1 for s in slots if s - first <= 2)
    return {"bundle_slots": bundle_slots, "bundle_tx_count": sum(bundle_slots.values()),
            "sniper_tx_count": snipers, "checked_txs": len(slots),
            "first_slot": first, "measured": True}

def fake_volume(pair):
    if not pair: return {"wash_score": None}
    txns = (pair.get("txns") or {}).get("h24") or {}
    buys, sells = txns.get("buys"), txns.get("sellers") or txns.get("sells")
    vol = (pair.get("volume") or {}).get("h24")
    liq = (pair.get("liquidity") or {}).get("usd")
    makers = txns.get("makers") or txns.get("uniqueMakers")
    flags = []
    if vol and liq and liq > 0 and vol / liq > 20: flags.append("volume_over_20x_liquidity")
    if buys and sells and sells > 0 and buys / sells > 5: flags.append("buys_over_5x_sells")
    if vol and makers and makers > 0 and vol / makers > 5000: flags.append("high_volume_per_maker")
    return {"wash_flags": flags, "volume_24h": vol, "liquidity_usd": liq,
            "buys_24h": buys, "sells_24h": sells, "makers_24h": makers}

def creator_history(report):
    if not report: return {"creator": None, "risks": None}
    risks = [r.get("name") for r in (report.get("risks") or []) if isinstance(r, dict)]
    return {"creator": report.get("creator"), "risks": risks,
            "score": report.get("score"), "rugged": report.get("rugged")}

def full_check(mint, pair=None, report=None):
    return {"mint": mint, "bundle_sniper": bundle_sniper(mint),
            "fake_volume": fake_volume(pair), "creator_history": creator_history(report)}

def extra_checks(report, pair, mint=None):
    """Token-2022 / metadata / LP / ratio / boosts from data already fetched.

    Returns dict with display lines, fail reasons, warnings. Missing data
    yields no line and no verdict change (never invented)."""
    out = {"lines": [], "fails": [], "warnings": [], "fee_pct": 0.0, "mutable": None,
           "lp_locked_pct": None, "liq_ratio": None, "boosts": 0, "traps": []}
    report = report or {}
    ext = report.get("token_extensions") or {}
    tf = report.get("transferFee") or {}
    # 1. Token-2022 traps
    if ext.get("permanentDelegate"):
        out["fails"].append("permanent delegate LIVE (can seize/burn holder tokens)"); out["traps"].append("permanent delegate LIVE")
    if ext.get("transferHook"):
        out["fails"].append("transfer hook LIVE (sells can be blocked)"); out["traps"].append("transfer hook LIVE")
    if ext.get("nonTransferable"):
        out["fails"].append("non-transferable token (cannot sell)"); out["traps"].append("non-transferable")
    try:
        fee_pct = float(tf.get("pct") or 0)
    except (TypeError, ValueError):
        fee_pct = 0.0
    out["fee_pct"] = fee_pct
    if fee_pct > 10:
        out["fails"].append(f"transfer fee {fee_pct:g}% on every move")
    elif fee_pct > 0:
        out["warnings"].append(f"transfer fee {fee_pct:g}%")
    if ext or tf:
        out["lines"].append(
            f"Token-2022: fee {fee_pct:g}% | delegate "
            f"{'LIVE' if ext.get('permanentDelegate') else 'none'} | hook "
            f"{'LIVE' if ext.get('transferHook') else 'none'}")
    # 2. Mutable metadata
    meta = report.get("tokenMeta") or {}
    if meta:
        out["mutable"] = bool(meta.get("mutable"))
        if meta.get("mutable"):
            out["warnings"].append("mutable metadata (name/links can change)")
            out["lines"].append("Metadata: MUTABLE (update authority live)")
        else:
            out["lines"].append("Metadata: immutable")
    # 3. LP locked % on the deepest market
    markets = [x for x in (report.get("markets") or []) if isinstance(x, dict)]
    best = None
    for mk in markets:
        lp = mk.get("lp") or {}
        usd = (lp.get("baseUSD") or 0) + (lp.get("quoteUSD") or 0)
        if best is None or usd > best[0]:
            best = (usd, lp.get("lpLockedPct"), mk.get("marketType"))
    if best and best[1] is not None:
        out["lp_locked_pct"] = best[1]
        out["lines"].append(f"LP locked/burned: {best[1]:g}% (deepest market, RugCheck)")
        if best[1] < 50:
            out["warnings"].append(f"LP only {best[1]:g}% locked/burned")
    # 4. Liquidity-to-mcap ratio + 6. boosts (DexScreener pair)
    if pair:
        liq = (pair.get("liquidity") or {}).get("usd")
        mcap = pair.get("marketCap") or pair.get("fdv")
        if liq and mcap:
            ratio = liq / mcap * 100
            out["liq_ratio"] = ratio
            out["lines"].append(f"Liquidity/mcap: {ratio:.2f}%")
            if ratio < 1:
                out["warnings"].append(f"paper cap: liquidity only {ratio:.2f}% of mcap")
        boosts = (pair.get("boosts") or {}).get("active")
        out["boosts"] = boosts or 0
        if boosts:
            out["lines"].append(f"DEX boosts active: {boosts} (paid visibility, not safety)")
    return out

def sell_simulation(mint, pair, report, timeout=6):
    """Jupiter quote selling ~0.1 SOL worth back to SOL. Quote only.

    Returns dict or None when it cannot be measured (never guessed)."""
    try:
        if isinstance(pair, list):
            sol_pairs=[x for x in pair if ((x.get("quoteToken") or {}).get("address")=="So11111111111111111111111111111111111111112" and ((x.get("baseToken") or {}).get("address")==mint))]
            pair=max(sol_pairs, key=lambda x:(x.get("liquidity") or {}).get("usd") or 0) if sol_pairs else None
        if ((pair or {}).get("quoteToken") or {}).get("address") != "So11111111111111111111111111111111111111112":
            return None
        price_native = float((pair or {}).get("priceNative") or 0)
        decimals = int(((report or {}).get("token") or {}).get("decimals") or 6)
        if price_native <= 0:
            return None
        amount = int(0.1 / price_native * (10 ** decimals))
        if amount <= 0:
            return None
        import concurrent.futures, jupiter
        with concurrent.futures.ThreadPoolExecutor(max_workers=1) as ex:
            q = ex.submit(jupiter.quote, mint, jupiter.SOL, amount, 300).result(timeout=timeout)
        impact = float(q.get("priceImpactPct") or 0)
        return {"impact_pct": impact, "out_lamports": int(q.get("outAmount") or 0)}
    except Exception:
        return None

def trust_score(deductions, caps):
    """0-100 Trust Score from measured checks only.

    deductions: [(label, points)] measured red flags.
    caps: [(label, cap)] missing data — caps the score, never boosts it.
    Hard traps pass a cap of 10 so no clean checks can farm points back."""
    score = 100 - sum(p for _, p in deductions)
    cap = min([c for _, c in caps], default=100)
    score = max(0, min(100, score, cap))
    band = ("Strong" if score >= 80 else "Watch" if score >= 60
            else "Risky" if score >= 40 else "Avoid")
    dot = {"Strong": "🟢", "Watch": "🟡", "Risky": "🟠", "Avoid": "🔴"}[band]
    sq = {"Strong": "🟩", "Watch": "🟨", "Risky": "🟧", "Avoid": "🟥"}[band]
    bar = sq * max(1, round(score / 20))
    parts = [f"{label} -{p}" for label, p in deductions if p]
    parts += [(f"{label} (hard trap, capped at {c})" if c <= 10 else f"{label} (capped at {c})" if label.startswith("verdict") else f"{label} not measured (cap {c})") for label, c in caps if c < 100]
    return {"score": score, "band": band,
            "line": f"{dot} Trust Score: {score}/100 ({band}) {bar}",
            "breakdown": "; ".join(parts) if parts else "all measured checks clean"}
