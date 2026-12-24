"""Creator fee monitoring: vault PDA balances both Pump programs.
Claim itself is signed by Will on pump.fun (vault is creator); monitor alerts when claimable."""
import wallet
PUMP = "6EF8rrecthR5Dkzon8Nwu78hRvfCKubJ14M5uBEwF6P"
PUMPSWAP = "pAMMBay6oceH9fJKBRHGP5D4bD4sWpmSwMn52FMfXEA"
def vault_pda(mint, program):
    from solders.pubkey import Pubkey
    pda, _ = Pubkey.find_program_address(
        [b"creator_vault", bytes(Pubkey.from_string(mint))],
        Pubkey.from_string(program))
    return str(pda)
def claimable(mint):
    out = {}
    for name, prog in (("pump", PUMP), ("pumpswap", PUMPSWAP)):
        pda = vault_pda(mint, prog)
        bal = wallet.rpc("getBalance", [pda])["value"]
        out[name] = {"vault": pda, "sol": bal / 1e9}
    out["total_sol"] = out["pump"]["sol"] + out["pumpswap"]["sol"]
    out["worth_claiming"] = out["total_sol"] >= 0.01
    return out
