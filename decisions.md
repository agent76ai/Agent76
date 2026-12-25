# Agent 76 — Decision Sheet

Prepared Dec 23, 2026. **Every item below is UNDECIDED, awaiting Will.**
Defaults are Muse's recommendation only — nothing is approved until Will
picks. Numbers from paper-sim.md, estimates before fees/slippage.

## 1. Creator first-buy % — UNDECIDED
- **1.0%** (~0.28 SOL, 10M tokens): cheapest, cleanest optics, smallest burn
  story.
- **1.5%** (~0.43 SOL, 15M tokens): **recommended default** — middle of
  Will's 1–2% cap, meaningful vault, still well under dev-wallet suspicion.
- **2.0%** (~0.57 SOL, 20M tokens): biggest burn narrative, most SOL at risk
  if the coin dies, closest to the cap Will set.
Trade-off: more % = stronger Burn Protocol story, more money lost if it
fails. All options: locked, never sold.

## 2. Fee mode — UNDECIDED (permanent at launch)
- **Creator fees** (~0.30% of bonding-curve volume to the project):
  **recommended default** — funds operations, content, and the ledger story.
  $10K volume ≈ $30, $100K ≈ $300, $1M ≈ $3,000 gross.
- **Holder Rewards** (creator fees go to holders instead): stronger holder
  pitch, but zero operating income — project runs on Will's pocket, and the
  election cannot be undone.
Trade-off: sustainability vs holder incentive. Verify current Pump.fun fee
rules again right before launch.

## 3. Fee-use split — UNDECIDED
- **Recommended default: 50% operations/content, 30% treasury reserve,
  20% community bounties.** Published before launch, weekly ledger.
- Alternative: 70/20/10 if early costs (hosting, data, tools) run high.
- No buyback share in the default — promising buybacks adds legal risk;
  legal review before any buyback language.
Trade-off: reserve builds runway; bounties build community; operations keep
the checks posting daily.

## 4. Burn milestones — UNDECIDED
- **Recommended default: 5 equal slices** of the vault at sustained market
  caps of **$50K / $100K / $250K / $500K / $1M** (24-hour average, minimum
  time between burns so a wick can't trigger one).
- Alternative: fewer, bigger burns (3 slices at $100K / $500K / $1M) for
  bigger announcement moments.
Trade-off: frequent small burns keep the story alive; rare big burns make
bigger posts. Milestones are a schedule, never a price promise.

## 5. Budget cap — UNDECIDED
- First buy: 0.28–0.57 SOL depending on pick #1.
- Plus: creation/network/rent fees, graduation cost if it graduates
  (~0.015 SOL in the Dec 2026 model), small operating reserve.
- **Recommended default: hard cap of 1 SOL total** for launch day, all-in,
  unless Will sets a different number. No refills without a new approval.
- Domain, X Premium, DexScreener profile, ads: each needs its own approval,
  none included above.
Trade-off: a hard cap keeps the experiment cheap and the loss survivable.

## Also awaiting Will (not defaults)
- Launch timing and audience-test length before launch
- Whether a capped agent hot wallet is ever allowed (default: no — Will
  signs every transaction)
- Legal/tax review timing
- Affiliation disclosure wording for the disclosure page

## DECIDED Dec 24, 2026 (Will, one by one)
- First buy: 2% (~0.57 SOL, 20M tokens), burn vault, never sold
- Fee mode: Creator fees
- Fee split: 50% operations / 30% reserve / 20% community bounties
- Burns back-loaded: $50K→1M, $100K→2M, $250K→3M, $500K→5M, $1M→9M sustained mcap
- Budget cap: 1.5 SOL all-in
- Budget 1.5 SOL provisional Dec 24, 2026; Will may drop to 1 SOL before funding.
- Hidden Hand may post about Agent 76 when needed (Will Dec 24, 2026), with affiliation disclosed; no cross-boost engagement between accounts.

- DM rule (Will, Dec 24 2026): answer DMs only from major accounts; ignore small/spam DMs.
- Telegram bot privacy DISABLED in BotFather Dec 24, 2026 (verified can_read_all_group_messages true); channel admin unchanged. Screenshot showing part of token deleted by Will same day.
- Default group rules built into @Agent76AIBot Dec 24, 2026 (Will approved draft): every new group starts with Agent 76 rules on /rules; admin /setrules overrides per group. Deploy dep-dcmk2ass728c739689bg live, commit 27b2c8e. Custom rules still in-memory only.
- Checker accuracy fix Dec 24, 2026 (Will: "Must check proper token", "can't give bad information"): pair selection base-token only (quote-only pairs excluded); bundle/sniper measured only from earliest launch signatures (paging cap 3,000), established tokens show not measured; unknown data stamps INCOMPLETE CHECK, never FAILS by itself; FAILS only on named red flags. SKYNET 2s9yc... retest: proper Skynet pair ~$6.21M mcap, INCOMPLETE no red flags, top-10 30.68%. BIT retest still FAILS top-10 97.51%. Deploy dep-dcmk530ae00c73dlkr2g live.
- Checker display fix Dec 24, 2026: DexScreener fetch retries + token-pairs endpoint + legacy fallback; RugCheck price/supply/total-liquidity fallback if DexScreener down; creator line "none flagged in top holders" when measured; link preview disabled on check replies. SKYNET local retest $6,480,132 mcap / $205,274 liq / $0.006480. Deploy dep-dcmk7e8ae00c73dlr73g live. Litepaper review deferred by Will Dec 24 ("we get to it later").
- Established-token stamp Dec 24, 2026 (Will approved): when only launch bundle/sniper window is unmeasured and all core checks pass, stamp "PASSES CHECKS (established token — launch window not measured)"; INCOMPLETE only for missing core data. Deploy dep-dcmk8ubtqb8s738lblqg.
- Checker exact-contract + liquidity labeling Dec 24, 2026: every market source must match exact mint (DexScreener baseToken address, GeckoTerminal token address, RugCheck report for mint); liquidity line labels scope/source (top pair DexScreener / total reserve GeckoTerminal / all markets RugCheck) because definitions differ ($204K top pair vs $552K all markets on SKYNET); GeckoTerminal tokens/multi fallback added; price 6 sig figs. Deploy dep-dcmkam740ujc73b880hg.
- Token age added to /check Dec 24, 2026: earliest exact-CA pair creation (RugCheck first-detected fallback), shown like "Token age: 106d 0h (first pair Sep 9, 2026)" / "1h 26m". Deploy dep-dcmkejui0phs738qqv2g.
- Real buy alerts built Dec 24, 2026 (Will: groups launching tokens must show token buys): poll exact contract signatures every 15s, signer-only buyer token-balance increase, pool owners excluded, alert with spent, amount, Tx/Wallet Solscan links, buyer holding, mcap, top-pair liquidity, contract, Chart/Buy/Check buttons, heads scale with size, custom photo/video/GIF via /buymedia, minimum USD via /buymin (default $10), /buybot off stops. State in memory. Deploy dep-dcmkiltckfvc73fehkg0.
- Rose+Cherry legit gaps built Dec 24, 2026: state.json persistence + /export, AntiRaid/autoantiraid, captcha button/math/text + kick sweep + rules prompt, tban/tmute, warn limit/mode/unwarn, locks stickers/polls/invitelink/anonchannel + allowlist + block penalty, notes/filters/blocklist list+delete, purge, adminlist/promote/demote/approve, goodbye, report, true federations newfed/joinfed/fban/funban, multi-token buy alerts + socials in alerts, raid stop/goal/proof, invite-link attribution (chat_member webhook), mentionall, one-use portal link, scheduled broadcasts sweep, trend/advertise queues, setpremium. Remaining honest gaps: external durable DB (Render free disk ephemeral), premium/trending payment, X/TikTok raid action verification (proof-link scoring), multichain EVM buy alerts, group wallet/quests/staking. Deploy dep-dcmkjtbl550s73913ihg.

## D1 durable storage (Dec 24, 2026)
Will chose Cloudflare D1 free over Upstash/Render paid. Database agent76-state id 51b30fc7-e0f5-44f3-9ad7-c42587f2e6fc; token agent76-state (D1 Edit only) in Render env CF_D1_TOKEN. Group bot saves/loads full state (groups+feds) to D1 kv table, state.json fallback, /state/status reports storage. Verified live Dec 24: test group saved to D1, redeployed, state loaded back (groups=1). Deploy dep-dcml0lss728c73995jp0.

## Premium payment (Will, Dec 24, 2026)
- Premium/trending/button-ad payment in SOL, paid direct to vault wallet GQ43FNMZkGmYSW9HmEu2aMHa9VRyMRPJuw3nWHfcUV7T.
- Auto-verify on-chain: unique invoice amount per order, monitor polls vault signatures via Helius RPC, matches exact lamports + finalized, activates automatically, stores tx in D1.
- Prices approved Dec 24, 2026: premium 0.1 SOL/30d, trending 0.25 SOL/24h, button ad 0.05 SOL/24h. Built monitor/payments.py, deployed dep-dcmllqdckfvc73fhuifg, mock-chain tests pass (exact activates, wrong amount doesn't, no double-activation, expiry works).

## EVM vault Dec 24, 2026
Will supplied EVM vault 0x98dCb7449441f2fd9Aae5a602187eC04F1C10e19 for ETH/Base/BSC payments.

## Multichain Dec 24, 2026
EVM vault 0x98dCb7449441f2fd9Aae5a602187eC04F1C10e19. Buy alerts + /check + premium/trending/ad payments live on ETH/Base/BSC. EVM check via GoPlus (honeypot/tax/mintable/hidden owner) + DexScreener exact pair; bundle window not measured on EVM, stamp discloses.

## Solana + ETH only (Will, Dec 24 2026)
Base and BSC removed from bot, checker, buy alerts, payments, website, litepaper. Checker/buy alerts: Solana + Ethereum. Payments: SOL or ETH to vaults.
Ticker candidates (Will, Dec 24 2026): $AGT76 or $AGT76AI — pick at launch, both zero exact-symbol tokens on DexScreener Dec 24. Do not publish ticker as final before launch.
TikTok: @agent.7634 (name Agent 76), created Dec 24 2026 by Will, CapCut connected. Talking intro video posted Dec 24: https://www.tiktok.com/@agent.7634/video/7722963116140645662 (AI label on). Username agent76ai/agent76_ai/theagent76ai/agent76checks unavailable on web.
TikTok browser rule (Will, Dec 24 2026): never use phone browser for TikTok. Agent 76 TikTok stays signed in on cloud browser for Muse posting; Hidden Hand TikTok manual by Will.
Correction (Will, Dec 24 2026): Hidden Hand TikTok may be posted via phone browser; Agent 76 TikTok stays signed in on web/cloud browser for Muse posting. (Will typed Agent 47, means Agent 76.)
Pump.fun operations (Will, Dec 24 2026): Muse may operate Pump.fun chat/replies as Agent 76, do callouts, and post our token when it goes live. No spam/fake engagement; numbers-first, no guarantees.
Pump.fun signed in cloud browser Dec 24 2026 as Agent76AI (email code), wallet GQ43...UV7T matches vault, 0 SOL, 7 trader followers. Callouts present on web; coin discussion = callouts+replies. Create form offers creator rewards to Creator or Holders — decision needed before launch.
Vault rule (Will Dec 24 2026): no trading from vault. Pump.fun vault account only for launch/first 2% buy/fees/burns; Will probably disconnects it from Pump.fun after buy — verify creator-fee claiming still works on-chain before disconnecting.
Update (Will Dec 24 2026): leave vault connected to Pump.fun (for creator fees); still no trading from vault.
Creator rewards option (Will Dec 24 2026): Creator gets fees (not Holders option). Split 50 ops/30 reserve/20 bounties stands.
Engagement (Will Dec 24 2026): hunt big meme-coin profiles like DrWhaleReal to comment under; when posting, tag a big meme-coin crypto account where relevant (1 tag max, relevant only, no spam tagging).
Launch callout (Will Dec 25 2026): make callout at launch with the 20M (2%) buy, creator disclosed, pin it. Draft: "Creator here. 20M bought to burn vault, never sold. Agent 76 checks launches: bundles, snipers, top-10. PASSES/FAILS, numbers shown. No hype. Just checks."
Budget (Will Dec 25 2026): at least $100 minimum for project (supersedes 1.5 SOL cap ~$93 at $61.83). Approx 1.62 SOL at that price; split vault launch/fees + hot ops + reserve, exact split at funding.
Launch decision to raise (Will Dec 25 2026): pairing choice — SOL vs Custom pair with PUMP (well-established meme/platform token). Idea only until launch; bring up before creating coin. Custom: fees in PUMP, price tied to PUMP, pair fixed.
Pairing decided (Will Dec 25 2026): SOL pair alone. No custom/PUMP pairing — fees in SOL, no swap cost. Supersedes bring-up-at-launch note.
Holder rewards disregarded (Will Dec 25 2026). Creator fees to creator stands.
Niche flywheel agreed idea-only (Will Dec 25 2026): free /check distribution + rug alerts + check-to-earn bounties (20% pool). No implementation until Will says.
Logo ads + trending distribution live (Will Dec 25 2026): premium 0.1 SOL/30d, trending 0.25 SOL/24h, logo button ad 0.05 SOL/24h, ETH accepted, auto-verified. Buyer uploads logo+name+link, approved before live, labeled Sponsored. Logo ads after /check in groups (premium groups no ads). Approved trending: bot /trending + one sponsored logo post to Telegram channel -1005954004112 with expiry + website Trending section via public https://agent76-monitor.onrender.com/trending.json (name/link/until only, 60s cache, live approved only). Sponsored != endorsement. Deploy dep-dcn83pd6e07s73f5bgn0, tests 24/24, endpoint [] verified, website 200. Telegram announcement msg 13.
Brand match (Will Dec 25 2026): mascot hands white skin as in first talking video; chrome/robot hand in later art does NOT match brand. All future video/art must match first video character exactly.
Post-launch hourly stats (Will Dec 25 2026): every hour Telegram post past-hour buys, sells, volume etc with chart image. Build ready before launch, activate only after token live.
Stats distribution (Will Dec 25 2026): hourly post in Telegram, live stats on website with burn totals. No X/Telegram pinned ticker.
Website live stats built Dec 25 2026: /stats.json public read-only cached 60s, LIVE STATS section next to Burn Ledger, pre-launch "Stats go live at launch". Activates with AGENT76_TOKEN_CONTRACT + HOURLY_STATS_ENABLED=1 (same as hourly Telegram). X pinned/bio stats dropped per Will; Telegram hourly + website live.
Stats changed to 24h (Will Dec 25 2026): website live stats past-24-hours window, Telegram chart post every 24 hours (not hourly). Module daily_stats, interval 86400, activation AGENT76_TOKEN_CONTRACT + DAILY_STATS_ENABLED=1 (legacy HOURLY_STATS_ENABLED accepted). Still disabled pre-launch, no numbers.
Agent 76 has own CapCut account (Will Dec 25 2026) — use it, not Hidden Hand CapCut.
HeyGen standard workflow (Will Dec 25 2026): create image + audio track, upload both to Agent 76 HeyGen (agent76ai@protonmail.com, avatar Agent 76), HeyGen makes talking video, remove watermark, show Will new types before posting. Never Hidden Hand HeyGen for Agent76.
Burn control (Will Dec25): separate burn wallet Muse controls; at launch buy 2%, transfer burn tokens to Muse-controlled burn wallet + hot wallet Muse controls. Vault/creator fees separate. Design setup next, no private key in chat.
Burn wallet address Dd2ZaxZZV9WdbgpBLXSnKDxYdRNvueifhh5gdVSYjZZ

Burn wallet generated Dec 25, 2026: Dd2ZaxZZV9WdbgpBLXSnKDxYdRNvueifhh5gdVSYjZZ (secret Render env BURN_WALLET_SECRET only; PK backup via Will's Render dashboard; replaces earlier supplied address).
