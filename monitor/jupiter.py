"""Jupiter swaps for hot wallet. Quote read-only; swap signs with HOT_WALLET_SECRET."""
import base64, json, os, time, urllib.request, urllib.parse, urllib.error
SOL = "So11111111111111111111111111111111111111112"
API = os.environ.get("JUPITER_API") or (
    "https://api.jup.ag/swap/v1" if os.environ.get("JUPITER_API_KEY")
    else "https://lite-api.jup.ag/swap/v1")
def _get(path, params):
    url = API + path + "?" + urllib.parse.urlencode(params)
    req = urllib.request.Request(url, headers={"Accept":"application/json"})
    if os.environ.get("JUPITER_API_KEY"): req.add_header("x-api-key", os.environ["JUPITER_API_KEY"])
    for attempt in range(4):
        try:
            with urllib.request.urlopen(req, timeout=30) as r: return json.load(r)
        except urllib.error.HTTPError as e:
            if e.code != 429 or attempt == 3: raise
            time.sleep(2 ** attempt)
def quote(input_mint, output_mint, amount_lamports, slippage_bps=100):
    if slippage_bps > 300: raise ValueError("slippage cap 3%")
    return _get("/quote", {"inputMint":input_mint,"outputMint":output_mint,
                           "amount":amount_lamports,"slippageBps":slippage_bps})
def swap(input_mint, output_mint, amount_lamports, slippage_bps=100):
    if os.environ.get("HOT_WALLET_KILL") == "1": raise RuntimeError("kill switch on")
    import wallet
    kp = wallet.keypair()
    if kp is None: raise RuntimeError("hot wallet not configured")
    q = quote(input_mint, output_mint, amount_lamports, slippage_bps)
    body = json.dumps({"quoteResponse":q,"userPublicKey":str(kp.pubkey()),
                       "wrapAndUnwrapSol":True,"dynamicComputeUnitLimit":True}).encode()
    req = urllib.request.Request(API+"/swap", data=body, method="POST",
        headers={"Content-Type":"application/json"})
    if os.environ.get("JUPITER_API_KEY"): req.add_header("x-api-key", os.environ["JUPITER_API_KEY"])
    with urllib.request.urlopen(req, timeout=30) as r: d = json.load(r)
    from solders.transaction import VersionedTransaction
    tx = VersionedTransaction.from_bytes(base64.b64decode(d["swapTransaction"]))
    signed = VersionedTransaction(tx.message, [kp])
    sig = wallet.rpc("sendTransaction", [base64.b64encode(bytes(signed)).decode(),
                                         {"encoding":"base64","skipPreflight":False}])
    return {"signature":sig,"in":amount_lamports,"out":q.get("outAmount"),
            "price_impact_pct":q.get("priceImpactPct")}
