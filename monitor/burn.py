"""Burn execution for tokens held in hot wallet + ledger record builder.
Vault-held burn tokens are burned by Will signing; ledger entry is identical."""
import base64, json, os, wallet
TOKEN_PROGRAM = "TokenkegQfeZyiNwAJbNbGKPFXCWuBvf9Ss623VQ5DA"
def burn_hot(mint, amount_raw, decimals):
    if os.environ.get("HOT_WALLET_KILL") == "1": raise RuntimeError("kill switch on")
    kp = wallet.keypair()
    if kp is None: raise RuntimeError("hot wallet not configured")
    from solders.pubkey import Pubkey
    from solders.instruction import Instruction, AccountMeta
    from solders.transaction import Transaction
    from solders.hash import Hash
    # ATA derivation
    ata, _ = Pubkey.find_program_address(
        [bytes(kp.pubkey()), bytes(Pubkey.from_string(TOKEN_PROGRAM)),
         bytes(Pubkey.from_string(mint))],
        Pubkey.from_string("ATokenGPvbdGVxr1b2hvZbsiqW5xWH25efTNsLJA8knL"))
    data = bytes([8]) + amount_raw.to_bytes(8, "little") + bytes([decimals])  # BurnChecked
    ix = Instruction(Pubkey.from_string(TOKEN_PROGRAM), data, [
        AccountMeta(ata, False, True),
        AccountMeta(Pubkey.from_string(mint), False, True),
        AccountMeta(kp.pubkey(), True, False)])
    bh = wallet.rpc("getLatestBlockhash", [])["value"]["blockhash"]
    tx = Transaction.new_signed_with_payer([ix], kp.pubkey(), [kp], Hash.from_string(bh))
    sig = wallet.rpc("sendTransaction", [base64.b64encode(bytes(tx)).decode(), {"encoding": "base64"}])
    return {"signature": sig, "mint": mint, "amount_raw": amount_raw}
def ledger_entry(date_central, tokens_burned, market_cap_usd, remaining_after, tx):
    return {"date_central": date_central, "tokens_burned": tokens_burned,
            "market_cap_usd": market_cap_usd, "remaining_after": remaining_after, "tx": tx}
