# Agent 76 Monitor (read-only skeleton)

Dec 23, 2026. Local prep only — not deployed, not scheduled, no accounts.

## What it does
- Fetches public DexScreener pair data and a RugCheck report for a Solana mint.
- Scores creator/insider holding, top-10 holder concentration, and
  mint/freeze authority flags defensively from whatever the APIs return.
- Prints a VERIFIED / REJECTED / UNKNOWN report. Missing data is reported as
  unknown, never as a pass.

## What it never does
No keys, no seed phrases, no signing, no trading, no posting, no wallet
connection. Python standard library only (`urllib`, `json`, `unittest`).

## Run it
```bash
cd ~/workspace/agent76/monitor
python3 agent76_monitor.py <MINT_ADDRESS>   # check any mint, read-only
python3 agent76_monitor.py                  # pre-launch guidance (no mint set)
```

## Test it
```bash
cd ~/workspace/agent76/monitor
python3 -m unittest test_monitor -v
```
Tests mock all network access; they never call the live APIs.

## Configure after launch (only with published, verified values)
In `agent76_monitor.py`: set `MINT` to the official contract and fill the
`WALLETS` public addresses (creator / treasury / burn vault). Public
addresses only — never put a private key or seed phrase in this file, in
chat, or in any repo.

## Later, only inside a Will-approved scope
Helius data, scheduled checks, Telegram/X posting of verdicts, dashboard
feed, Render deployment. None of that is wired up here.
