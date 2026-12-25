# Agent 76 wallets (public addresses only)

- Creator wallet: `GQ43FNMZkGmYSW9HmEu2aMHa9VRyMRPJuw3nWHfcUV7T`
  - Created by Will in Phantom Dec 23, 2026. Seed backed up by Will offline; Muse never receives it.
  - Verified on Solana mainnet Dec 23, 2026: 0 SOL, no transaction history, account not yet initialized. Clean dedicated wallet.
  - Role: Pump.fun creator, 1-2% max first buy into burn vault, creator-fee claims. Will signs every transaction.
- Treasury wallet: not created yet.
- Burn vault: lock arrangement to be set at launch; first-buy tokens locked, never sold, burned in slices.

## Hot ops wallet (Muse-operated, capped)
- Public address: EqN9UHL6YPpcUhMkUebkgV5s7kCwNh3ic5S9SddEbQpL
- Created by Will Dec 23, 2026; seed backed up by Will only.
- Cap 0.5 SOL; sweep excess to vault twice daily; withdrawals vault-only; kill switch HOT_WALLET_KILL.
- Private key goes in Render env HOT_WALLET_SECRET, entered by Will only, never chat/memory.
## Vault wallet
- GQ43FNMZkGmYSW9HmEu2aMHa9VRyMRPJuw3nWHfcUV7T (creator wallet, Will approves spends)

## EVM vault (ETH/Base/BSC)
- Address: 0x98dCb7449441f2fd9Aae5a602187eC04F1C10e19
- Supplied by Will Dec 24, 2026. Verified 0 balance / 0 txs on ETH + BSC; Base check pending RPC retry.
- Receives EVM premium/trending/ad payments. Will holds key; Muse never sees it.
## Burn wallet (Muse-controlled, generated Dec 25, 2026)
- Public address: Dd2ZaxZZV9WdbgpBLXSnKDxYdRNvueifhh5gdVSYjZZ
- Secret only in Render env BURN_WALLET_SECRET; Will retrieves PK backup from Render dashboard env vars himself (never chat/files). Verified 0 SOL / no txs Dec 25, 2026.
- Receives 2% first-buy tokens at launch; burns only, kill switch BURN_WALLET_KILL.
