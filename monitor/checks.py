"""Bundle / sniper / fake-volume / creator-history checks.
Defensive: missing data returns None fields, never invented numbers."""
import wallet

def early_buyers(mint, limit=50):
    try:
        sigs = wallet.rpc("getSignaturesForAddress", [mint, {"limit": limit}]) or []
    except Exception:
        sigs = []
    slots = [s.get("slot") for s in sigs if s.get("slot")]
    return sigs, slots

def bundle_sniper(mint):
    sigs, slots = early_buyers(mint)
    if not slots:
        return {"bundle_wallets": None, "sniper_wallets": None, "checked_txs": 0}
    first = min(slots)
    from collections import Counter
    counts = Counter(slots)
    bundle_slots = {s: c for s, c in counts.items() if c >= 3}
    snipers = sum(1 for s in slots if s - first <= 2)
    return {"bundle_slots": bundle_slots, "bundle_tx_count": sum(bundle_slots.values()),
            "sniper_tx_count": snipers, "checked_txs": len(slots), "first_slot": first}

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
