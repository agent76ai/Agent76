"""Agent 76 hot ops wallet. Key only from HOT_WALLET_SECRET env (Render secret).
Rules: 0.5 SOL cap, sweep excess to vault, withdrawals vault-only, kill switch env."""
import base64, json, os, urllib.request
VAULT = "GQ43FNMZkGmYSW9HmEu2aMHa9VRyMRPJuw3nWHfcUV7T"
CAP_LAMPORTS = 500_000_000
RPC = os.environ.get("SOLANA_RPC", "https://api.mainnet-beta.solana.com")
def rpc_url():
    key = os.environ.get("HELIUS_API_KEY")
    return f"https://mainnet.helius-rpc.com/?api-key={key}" if key else RPC
def rpc(method, params):
    req = urllib.request.Request(rpc_url(), data=json.dumps({"jsonrpc":"2.0","id":1,"method":method,"params":params}).encode(), headers={"Content-Type":"application/json"})
    with urllib.request.urlopen(req, timeout=30) as r:
        d = json.load(r)
    if "error" in d: raise RuntimeError(str(d["error"]))
    return d["result"]
def _keypair_from_env(name):
    from solders.keypair import Keypair
    secret = os.environ.get(name, "").strip()
    if not secret: return None
    if secret.startswith("["):
        return Keypair.from_bytes(bytes(json.loads(secret)))
    return Keypair.from_base58_string(secret)
def keypair():
    return _keypair_from_env("HOT_WALLET_SECRET")
def burn_keypair():
    """Burn wallet keypair; secret only from BURN_WALLET_SECRET Render env."""
    return _keypair_from_env("BURN_WALLET_SECRET")
def burn_status():
    kp = burn_keypair()
    if kp is None:
        return {"burn_wallet": None, "configured": False}
    pub = str(kp.pubkey())
    bal = rpc("getBalance", [pub])["value"]
    return {"burn_wallet": pub, "configured": True, "balance_sol": bal/1e9}
def status():
    kp = keypair()
    if kp is None:
        return {"hot_wallet": None, "configured": False, "cap_sol": 0.5, "vault": VAULT}
    pub = str(kp.pubkey())
    bal = rpc("getBalance", [pub])["value"]
    return {"hot_wallet": pub, "configured": True, "balance_sol": bal/1e9,
            "cap_sol": 0.5, "excess_sol": max(0, bal-CAP_LAMPORTS)/1e9,
            "vault": VAULT, "kill_switch": os.environ.get("HOT_WALLET_KILL") == "1"}
def sweep_excess():
    """Send balance above cap to vault. Vault is the only allowed destination."""
    if os.environ.get("HOT_WALLET_KILL") == "1":
        return {"swept": False, "reason": "kill switch on"}
    kp = keypair()
    if kp is None: return {"swept": False, "reason": "not configured"}
    from solders.pubkey import Pubkey
    from solders.system_program import transfer, TransferParams
    from solders.transaction import Transaction
    from solders.hash import Hash
    bal = rpc("getBalance", [str(kp.pubkey())])["value"]
    excess = bal - CAP_LAMPORTS - 5000  # leave fee room
    if excess <= 0: return {"swept": False, "reason": "at or under cap", "balance_sol": bal/1e9}
    bh = rpc("getLatestBlockhash", [])["value"]["blockhash"]
    ix = transfer(TransferParams(from_pubkey=kp.pubkey(), to_pubkey=Pubkey.from_string(VAULT), lamports=excess))
    tx = Transaction.new_signed_with_payer([ix], kp.pubkey(), [kp], Hash.from_string(bh))
    sig = rpc("sendTransaction", [base64.b64encode(bytes(tx)).decode(), {"encoding": "base64"}])
    return {"swept": True, "sol": excess/1e9, "to": VAULT, "signature": sig}
