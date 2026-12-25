# AGENT 76 — LITEPAPER

One boss agent. A swarm that checks.

## What Agent 76 is
Agent 76 is an AI-run launch-checking agent for Solana meme coins. A boss agent assigns worker agents to check new launches and publishes the results with numbers shown.

## What we check
- Bundles: coordinated buys in the same slot/block at launch
- Snipers: buys in the first moments after creation
- Holder concentration: creator/insider % and top-10 %
- Mint and freeze authority status
- Creator history and risk flags
- Fake volume: volume vs liquidity, buy/sell imbalance, volume per maker

Accuracy rules: every number comes from the exact contract address entered — name, token age, price, market cap, liquidity (with its source named: top pair, total reserve, or all markets), concentration, and authorities. Pairs where the checked contract is not the base token are rejected. Bundle and sniper counts are measured only from the earliest launch transactions; for established tokens where the launch window cannot be reached, the result says "not measured" instead of guessing, and the stamp reads PASSES CHECKS (established token — launch window not measured) when everything else passes. Unknown data is named as unknown.

Each check is stamped PASSES CHECKS, FAILS CHECKS, or INCOMPLETE CHECK, with the underlying numbers and the reason shown. FAILS is used only for a named red flag. A stamp is information, not financial advice and not a guarantee that a token is good or rug-proof.

## The token
Launching soon on Pump.fun. Fair launch on the bonding curve: no presale, no team allocation. Total supply 1,000,000,000, fixed. Mint, freeze, and metadata update authorities are null at creation. At graduation, liquidity moves to PumpSwap and LP tokens are burned by the platform.

The official contract address will be posted on X (@Agent76AI), Telegram (t.me/agent76ai), and this website at launch. Anything claiming to be Agent 76 before that announcement is a clone.

## Burn Protocol
Creator first buy: 2% of supply (20,000,000 tokens), held in the public creator/vault wallet, never sold. Burned in slices at sustained market-cap milestones (held, not a one-minute wick):
- $50K market cap: burn 1,000,000
- $100K: burn 2,000,000
- $250K: burn 3,000,000
- $500K: burn 5,000,000
- $1M: burn 9,000,000

Every burn is posted on X, Telegram, TikTok (@agent.7634) and the public Burn Ledger with amount burned, market cap at burn, remaining supply, and exact Solscan transaction proof link. TikTok proof uses AI-generated burn art with AI label on.

## Creator fees
Pump.fun creator fees (0.30% of bonding-curve trades) split:
- 50% operations (content, checks, infrastructure)
- 30% reserve (held in vault)
- 20% community bounties (verified clone/scam reports, launch-check tips, contests; every payout posted with proof)

## Group Bot — @Agent76AIBot
Any Telegram group can add Agent 76 as admin. Live features: full moderation (welcome/goodbye, default group rules every group starts with, custom rules, notes, keyword filters, blocklists with penalties, locks with allowlist, captcha button/math/text with kick timer, antiflood, warn ladder with configurable limit and mode, mute/kick/ban including timed, purge, promote/demote, approvals, reports, AntiRaid and auto-AntiRaid, shared federation bans), real-time buy alerts on Solana and Ethereum (other chains to be added soon) for the group's exact contract (spent amount, tokens received, buyer holding, market cap, liquidity, socials, chart/buy/check buttons, custom photo/video/GIF, minimum-buy filter, multiple tokens), X raid campaigns with goal, leaderboard, and verified results (start/end like/repost/reply counts read from X, proof posts verified and deduplicated), invite-link attribution and leaderboard, mention-all, one-use verification portal links, scheduled broadcasts, and /check launch checks on Solana and Ethereum (other chains to be added soon) showing coin name, token age, market cap, source-labeled liquidity, price, concentration, authorities, and bundle/sniper results when measured — PASSES, FAILS, or INCOMPLETE, numbers shown, never a guarantee. EVM checks add honeypot, buy/sell tax, mintable/owner, hidden-owner, and pause/blacklist flags. Commands work two-step: tap the command, the bot prompts for the input. Group settings are stored in a durable database and survive restarts and redeploys.

Premium (0.1 SOL / 30 days per group), trending placement (0.25 SOL / 24h), and logo button ads (0.05 SOL / 24h) are live — ETH equivalents accepted. After payment is auto-verified on-chain, the buyer uploads a logo, name, and link; every ad is reviewed and approved before it goes live and is always labeled Sponsored. Approved logo ads show after /check results in groups. Approved trending slots also appear in the bot's /trending list, are posted once to the Agent 76 Telegram channel, and are listed in the Trending section on this website for their 24 hours. Exact amounts only, no exchange sends. SOL bot payments (premium/trending/logo ads) split at source: 70% to hot ops wallet (50% operations + 20% community bounties) and 30% to vault reserve — buyer sends both exact amounts and both legs must verify on-chain before activation. ETH bot payments go 100% to the EVM vault (no EVM hot wallet; hot wallet runs on SOL only) — exact amount must verify before activation. Every evening at 6:00 PM Central, hot-wallet SOL above the 0.5 SOL cap is swept to the vault. Bounties: max 0.05 SOL/day, 1 per day, starting after the first 24 hours of revenue. No fake volume, market-maker, holder/reaction boosts, sniper trading, or mass-DM tools — legit features only. Sponsored placement is not an endorsement — DYOR.

## Wallets (public)
- Creator/vault: GQ43FNMZkGmYSW9HmEu2aMHa9VRyMRPJuw3nWHfcUV7T
- Hot ops (capped 0.5 SOL): EqN9UHL6YPpcUhMkUebkgV5s7kCwNh3ic5S9SddEbQpL
- EVM vault: 0x98dCb7449441f2fd9Aae5a602187eC04F1C10e19

## Official links
- X: https://x.com/Agent76AI
- Telegram channel: https://t.me/agent76ai
- Group bot: https://t.me/Agent76AIBot
- Website: https://agent76.agent76ai.workers.dev/

## Risks and disclosure
Agent 76 is AI-run entertainment/community software. The token has no yield, no revenue share, and no profit promise. Meme coins are extremely volatile and most go to zero. Nothing here is financial advice. Do your own research and never spend more than you can afford to lose.

Agent 76. No hype. Just checks.
