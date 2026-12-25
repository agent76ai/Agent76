"""Automatic milestone burns from Muse-controlled burn wallet.

DISABLED pre-launch: no AGENT76_TOKEN_CONTRACT env = no polling/burning.
Sustained definition: market cap (DexScreener exact-base top pair, GeckoTerminal
fallback) at/above milestone in EVERY sample for a full 60 minutes, polling
every 5 minutes (>=10 samples, no gap >15 min). One milestone per burn,
sequential, minimum 60 minutes between burns. A wick cannot trigger.
Double-burn guard: milestone is claimed as 'pending' in durable D1 state
BEFORE signing; pending/unknown/done milestones are never re-burned.
Kill switch: BURN_WALLET_KILL=1 (also AUTO_BURN_KILL=1)."""
import datetime, json, os, time
MILESTONES = [(50_000, 1_000_000), (100_000, 2_000_000), (250_000, 3_000_000),
              (500_000, 5_000_000), (1_000_000, 9_000_000)]
TOTAL_SUPPLY = 1_000_000_000
BURN_WALLET = "Dd2ZaxZZV9WdbgpBLXSnKDxYdRNvueifhh5gdVSYjZZ"
CHANNEL = -1005954004112
POLL_SECONDS = 300
SUSTAIN_SECONDS = 3600
MIN_SAMPLES = 10
MAX_GAP = 900
MIN_BETWEEN_BURNS = 3600
STATE_FILE = os.path.join(os.path.dirname(__file__), "auto_burn_state.json")

def config(env=None):
    env = os.environ if env is None else env
    return {"contract": (env.get("AGENT76_TOKEN_CONTRACT") or "").strip(),
            "kill": env.get("BURN_WALLET_KILL") == "1" or env.get("AUTO_BURN_KILL") == "1"}
def active(env=None):
    c = config(env); return bool(c["contract"] and not c["kill"])

def _default_state():
    return {"samples": [], "milestones": {}, "burns": [], "alerts": {}}
def load_state():
    try:
        import groupbot
        groupbot._d1_query("CREATE TABLE IF NOT EXISTS kv (k TEXT PRIMARY KEY, v TEXT)")
        rows = groupbot._d1_query("SELECT v FROM kv WHERE k='auto_burn'")
        if rows: return {**_default_state(), **json.loads(rows[0]["v"])}
    except Exception:
        pass
    try:
        with open(STATE_FILE) as f: return {**_default_state(), **json.load(f)}
    except Exception:
        return _default_state()
def save_state(state):
    blob = json.dumps(state)
    try:
        import groupbot
        groupbot._d1_query("CREATE TABLE IF NOT EXISTS kv (k TEXT PRIMARY KEY, v TEXT)")
        groupbot._d1_query("INSERT INTO kv(k,v) VALUES('auto_burn',?) "
                           "ON CONFLICT(k) DO UPDATE SET v=excluded.v", [blob])
    except Exception:
        pass
    try:
        with open(STATE_FILE, "w") as f: f.write(blob)
    except Exception:
        pass

def fetch_mcap(contract):
    import agent76_monitor as mon
    pair = mon.best_pair(mon.fetch_dexscreener_pairs(contract), contract) \
        or mon.fetch_geckoterminal_pair(contract) or {}
    mcap = pair.get("marketCap") or pair.get("fdv")
    return (float(mcap) if mcap else None), (pair.get("dexId") or "DexScreener")

def sustained(samples, milestone, now):
    """True only if every sample in last hour >= milestone, covering full hour."""
    recent = sorted((float(t), float(m)) for t, m in samples
                    if now - SUSTAIN_SECONDS - POLL_SECONDS <= float(t) <= now)
    if len(recent) < MIN_SAMPLES: return False
    if recent[0][0] > now - SUSTAIN_SECONDS + POLL_SECONDS: return False
    if any(b[0] - a[0] > MAX_GAP for a, b in zip(recent, recent[1:])): return False
    return all(m >= milestone for _, m in recent)

def next_milestone(state):
    for mcap, tokens in MILESTONES:
        rec = state["milestones"].get(str(mcap)) or {}
        if rec.get("status") not in ("done",):
            return mcap, tokens, rec
    return None

def public_ledger(state=None, env=None):
    state = load_state() if state is None else state
    burned = sum(int(b["tokens_burned"]) for b in state.get("burns", []))
    return {"token": config(env)["contract"] or None, "total_supply": TOTAL_SUPPLY,
            "burned_total": burned, "remaining": TOTAL_SUPPLY - burned,
            "burn_wallet": BURN_WALLET, "burns": state.get("burns", []),
            "auto_burn": {"enabled": active(env), "contract_set": bool(config(env)["contract"]),
                          "kill_switch": config(env)["kill"],
                          "sustained": "mcap >= milestone every 5-min sample for full 60 minutes",
                          "milestones": [{"mcap": m, "tokens": t,
                                           "status": (state["milestones"].get(str(m)) or {}).get("status", "pending")}
                                          for m, t in MILESTONES]}}

def burn_text(entry, link=False):
    tx = entry["tx"]
    proof = f"https://solscan.io/tx/{tx}" if link else f"Tx {tx[:8]}…{tx[-8:]}"
    return (f"🔥 Agent 76 burn executed automatically\n"
            f"Burned {entry['tokens_burned']:,} tokens at ${entry['market_cap_usd']:,.0f} mcap "
            f"(sustained 60 min)\nRemaining supply {entry['remaining_after']:,}\n{proof}\n"
            "Agent 76. No hype. Just checks.")

def _post_pending(state, send_tg=None, post_x=None):
    changed = False
    for entry in state.get("burns", []):
        if not entry.get("posted_telegram"):
            try:
                if send_tg: ok = send_tg(CHANNEL, burn_text(entry, link=True))
                else:
                    import groupbot; ok = groupbot.send(CHANNEL, burn_text(entry, link=True)).get("ok")
                entry["posted_telegram"] = bool(ok); changed = changed or bool(ok)
            except Exception as e: print("auto_burn telegram post error", e, flush=True)
        if not entry.get("posted_x"):
            try:
                if post_x: post_x(burn_text(entry))
                else:
                    import xpost; xpost.post(burn_text(entry))
                entry["posted_x"] = True; changed = True
            except Exception as e: print("auto_burn x post error", e, flush=True)
    return changed

def _alert(state, key, text, send_tg=None):
    if state["alerts"].get(key): return
    state["alerts"][key] = int(time.time())
    try:
        if send_tg: send_tg(CHANNEL, text)
        else:
            import groupbot; groupbot.send(CHANNEL, text)
    except Exception: pass

def _token_info(contract):
    """(decimals, burn-wallet token balance raw, SOL lamports) via RPC."""
    import wallet
    supply = wallet.rpc("getTokenSupply", [contract])["value"]
    decimals = int(supply["decimals"])
    accts = wallet.rpc("getTokenAccountsByOwner",
                       [BURN_WALLET, {"mint": contract}, {"encoding": "jsonParsed"}])["value"]
    raw = sum(int(a["account"]["data"]["parsed"]["info"]["tokenAmount"]["amount"])
              for a in accts)
    sol = wallet.rpc("getBalance", [BURN_WALLET])["value"]
    return decimals, raw, sol

def _confirm(sig, rpc=None, tries=12):
    import wallet
    rpc = rpc or wallet.rpc
    for _ in range(tries):
        st = (rpc("getSignatureStatuses", [[sig]])["value"] or [None])[0]
        if st:
            if st.get("err"): return False
            if st.get("confirmationStatus") in ("confirmed", "finalized"): return True
        time.sleep(5)
    return False

def _github_ledger(state, env=None):
    """Best-effort burns.json commit if a GitHub token env is ever set on Render.
    Website reads /burns.json from this service regardless, so ledger is live
    even without it."""
    env = os.environ if env is None else env
    tok = env.get("GITHUB_TOKEN") or env.get("GH_TOKEN")
    if not tok: return False
    import base64, urllib.request
    url = "https://api.github.com/repos/agent76ai/Agent76/contents/burns.json"
    hdr = {"Authorization": "Bearer " + tok, "Accept": "application/vnd.github+json"}
    try:
        with urllib.request.urlopen(urllib.request.Request(url, headers=hdr), timeout=30) as r:
            sha = json.load(r)["sha"]
        body = json.dumps({"message": "auto-burn ledger update",
                           "content": base64.b64encode(
                               json.dumps(public_ledger(state, env)).encode()).decode(),
                           "sha": sha}).encode()
        req = urllib.request.Request(url, data=body, method="PUT", headers=hdr)
        urllib.request.urlopen(req, timeout=30).read(); return True
    except Exception as e:
        print("auto_burn github ledger error", e, flush=True); return False

def check_once(env=None, now=None, mcap=None, state=None, burn_fn=None,
               token_info=None, confirm=None, send_tg=None, post_x=None, save=None):
    now = time.time() if now is None else now
    state = load_state() if state is None else state
    save = save or save_state
    if not active(env):
        return {"active": False, "reason": "disabled: no contract env or kill switch"}
    contract = config(env)["contract"]
    if _post_pending(state, send_tg, post_x): save(state)
    nxt = next_milestone(state)
    if not nxt: return {"active": True, "reason": "all milestones done"}
    milestone, tokens, rec = nxt
    if rec.get("status") in ("pending", "unknown"):
        return {"active": True, "reason": f"milestone {milestone} {rec['status']} - double-burn guard, no retry"}
    if rec.get("retry_after", 0) > now:
        return {"active": True, "reason": "retry cooldown"}
    last_burn = max([b.get("ts", 0) for b in state.get("burns", [])] or [0])
    source = "injected"
    if mcap is None: mcap, source = fetch_mcap(contract)
    if not mcap:
        return {"active": True, "reason": "mcap unavailable, no sample"}
    state["samples"] = [s for s in state["samples"] if s[0] >= now - 7200]
    state["samples"].append([now, mcap]); save(state)
    if now - last_burn < MIN_BETWEEN_BURNS:
        return {"active": True, "mcap": mcap, "reason": "min time between burns"}
    if not sustained(state["samples"], milestone, now):
        return {"active": True, "mcap": mcap, "source": source,
                "reason": f"not sustained 60m at ${milestone:,}"}
    # Pre-flight: wallet identity, token balance, gas. Never burn wrong/short.
    import wallet
    kp = wallet.burn_keypair()
    if kp is None or str(kp.pubkey()) != BURN_WALLET:
        _alert(state, f"wallet-{milestone}", "⚠️ Auto-burn blocked: burn wallet not configured/mismatch.")
        save(state); return {"active": True, "reason": "burn wallet mismatch/not configured"}
    decimals, raw_bal, sol = (token_info or _token_info)(contract)
    need_raw = tokens * (10 ** decimals)
    if raw_bal < need_raw or sol < 2_000_000:
        _alert(state, f"funds-{milestone}-{int(now)//86400}",
               f"⚠️ Auto-burn milestone ${milestone:,} reached but burn wallet short "
               f"(tokens/gas). No burn sent.")
        save(state); return {"active": True, "reason": "insufficient burn tokens/gas"}
    # Claim BEFORE signing: durable double-burn guard.
    state["milestones"][str(milestone)] = {"status": "pending", "claimed_at": int(now),
                                           "tokens": tokens, "mcap": mcap}
    save(state)
    try:
        if burn_fn: result = burn_fn(contract, need_raw, decimals)
        else:
            import burn as burnmod; result = burnmod.burn_tokens(contract, need_raw, decimals)
        sig = result["signature"]
    except Exception as e:
        # Send outcome may be ambiguous: never auto-retry this milestone.
        state["milestones"][str(milestone)].update(status="unknown", error=str(e)[:300])
        _alert(state, f"unknown-{milestone}",
               f"⚠️ Auto-burn ${milestone:,} send outcome unknown - guard locked, "
               "manual reconciliation needed before any retry.")
        save(state); return {"active": True, "reason": f"burn unknown, locked: {e}"}
    state["milestones"][str(milestone)].update(signature=sig); save(state)
    if not (confirm or _confirm)(sig):
        state["milestones"][str(milestone)].update(status="unknown")
        _alert(state, f"unconfirmed-{milestone}",
               f"⚠️ Auto-burn tx {sig} not confirmed in time - guard locked, check Solscan.")
        save(state); return {"active": True, "reason": "unconfirmed, locked", "signature": sig}
    try:
        from zoneinfo import ZoneInfo
        date_central = datetime.datetime.now(ZoneInfo("America/Chicago")).strftime("%Y-%m-%d %H:%M CT")
    except Exception:
        date_central = datetime.datetime.utcnow().strftime("%Y-%m-%d %H:%M UTC")
    burned_before = sum(int(b["tokens_burned"]) for b in state["burns"])
    entry = {"date_central": date_central, "ts": int(now), "milestone_mcap": milestone,
             "tokens_burned": tokens, "market_cap_usd": round(mcap),
             "remaining_after": TOTAL_SUPPLY - burned_before - tokens, "tx": sig,
             "posted_telegram": False, "posted_x": False}
    state["burns"].append(entry)
    state["milestones"][str(milestone)].update(status="done", done_at=int(now))
    save(state)
    _github_ledger(state, env)
    _post_pending(state, send_tg, post_x); save(state)
    return {"active": True, "burned": tokens, "milestone": milestone, "signature": sig}

def loop(interval=POLL_SECONDS):
    while True:
        try: print("auto_burn", check_once(), flush=True)
        except Exception as e: print("auto_burn error", e, flush=True)
        time.sleep(interval)
