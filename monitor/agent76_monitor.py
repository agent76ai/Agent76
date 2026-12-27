#!/usr/bin/env python3
"""Agent 76 read-only launch monitor (skeleton).

Read-only by design: no keys, no signing, no trading, no posting.
Fetches public DexScreener pair data and a RugCheck report for a Solana mint,
scores holder concentration and authority flags defensively from whatever the
APIs actually return, and prints a plain report.

Stdlib only. Configure MINT / WALLETS below (or pass a mint as argv[1])
once Agent 76 has a real contract and published wallets. Until then the
placeholders make main() print setup guidance instead of guessing.
"""

import json
import sys
import urllib.error
import http.client
import urllib.request
import urllib.parse
import re

# --- Config placeholders: fill in only with published, verified values. ---
MINT = ""  # Official Agent 76 contract address. Empty until launch.
WALLETS = {
    "creator": "GQ43FNMZkGmYSW9HmEu2aMHa9VRyMRPJuw3nWHfcUV7T",  # Creator wallet, public only.
    "treasury": "",    # Published treasury wallet.
    "burn_vault": "Dd2ZaxZZV9WdbgpBLXSnKDxYdRNvueifhh5gdVSYjZZ",  # Muse-controlled burn wallet, published Dec 25, 2026.
}

DEXSCREENER_URL = "https://api.dexscreener.com/latest/dex/tokens/{mint}"
RUGCHECK_URL = "https://api.rugcheck.xyz/v1/tokens/{mint}/report"
TIMEOUT_SECONDS = 8
USER_AGENT = "agent76-monitor/0.1 (read-only)"
_SOLANA_RE = re.compile(r"^[1-9A-HJ-NP-Za-km-z]{32,44}$")
_EVM_RE = re.compile(r"^0x[0-9a-fA-F]{40}$")
def is_solana_address(addr):
    return isinstance(addr, str) and bool(_SOLANA_RE.match(addr))
def is_evm_address(addr):
    return isinstance(addr, str) and bool(_EVM_RE.match(addr))


def fetch_json(url, timeout=TIMEOUT_SECONDS, retries=2):
    """GET a URL and return parsed JSON, or None after retries."""
    for _ in range(retries):
        request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
        try:
            with urllib.request.urlopen(request, timeout=timeout) as response:
                return json.loads(response.read().decode("utf-8"))
        except (urllib.error.URLError, TimeoutError, ValueError, OSError, http.client.HTTPException):
            continue
    return None


def fetch_dexscreener_pairs(mint):
    """Return DexScreener pairs for a mint ([] if unavailable).

    Tries the token-pairs endpoint first, then the legacy tokens
    endpoint; each fetch retries, so one transient failure does not
    turn market cap / liquidity / price into "unknown".
    """
    data = fetch_json(
        f"https://api.dexscreener.com/token-pairs/v1/solana/{urllib.parse.quote(mint, safe='')}", timeout=6, retries=2)
    if isinstance(data, list) and data:
        return data
    data = fetch_json(DEXSCREENER_URL.format(mint=urllib.parse.quote(mint, safe='')), timeout=6, retries=2)
    if isinstance(data, dict):
        pairs = data.get("pairs")
        if isinstance(pairs, list):
            return pairs
    return data if isinstance(data, list) else []


def fetch_rugcheck_report(mint):
    """Return the RugCheck report dict for a mint ({} if unavailable)."""
    data = fetch_json(RUGCHECK_URL.format(mint=urllib.parse.quote(mint, safe='')), timeout=6, retries=2)
    if not isinstance(data, dict):
        return {}
    # Exact-contract guard: report must name this exact mint.
    if data.get("mint") != mint:
        return {}
    return data


def best_pair(pairs, mint=None):
    """Pick highest-liquidity pair where mint is the BASE token.

    Pairs where the mint is only the quote token describe the other
    token's name/price/market cap and must never be used for this mint.
    """
    def liquidity(pair):
        if not isinstance(pair, dict):
            return 0.0
        liq = pair.get("liquidity")
        if isinstance(liq, dict):
            try:
                return float(liq.get("usd") or 0)
            except (TypeError, ValueError):
                return 0.0
        return 0.0

    valid = [p for p in pairs if isinstance(p, dict)]
    if mint:
        valid = [p for p in valid
                 if ((p.get("baseToken") or {}).get("address") == mint)]
    return max(valid, key=liquidity) if valid else None


def holder_concentration(report):
    """Return (creator_pct, top10_pct) from a RugCheck report.

    Either value is None when the report doesn't carry usable data —
    unknown is reported as unknown, never as a pass.
    """
    holders = report.get("topHolders") if isinstance(report, dict) else None
    if not isinstance(holders, list) or not holders:
        return None, None

    pcts = []
    creator_pct = None
    for holder in holders:
        if not isinstance(holder, dict):
            continue
        try:
            pct = float(holder.get("pct"))
        except (TypeError, ValueError):
            continue
        pcts.append(pct)
        creator = report.get("creator")
        if holder.get("insider") or (creator and holder.get("owner") == creator):
            creator_pct = pct if creator_pct is None else creator_pct + pct

    if not pcts:
        return None, None
    pcts.sort(reverse=True)
    total = report.get("totalHolders")
    if isinstance(total, (int, float)) and total > len(pcts) and len(pcts) < 10:
        # Partial holder list: top-10 would understate concentration.
        return (round(creator_pct, 2) if creator_pct is not None else None), None
    return (round(creator_pct, 2) if creator_pct is not None else None), round(sum(pcts[:10]), 2)


def authority_flags(report):
    """Return dict of authority/risk flags from a RugCheck report.

    Values are True/False when known, None when the field is absent.
    """
    if not isinstance(report, dict) or not report:
        return {"mint_authority_live": None, "freeze_authority_live": None,
                "rugged": None, "risks": []}

    def live(key):
        # Key absent = unknown. Key present but null/empty = revoked/none
        # (RugCheck reports a revoked authority as null). Truthy = live.
        if key not in report:
            return None
        return bool(report.get(key))

    risks = report.get("risks")
    risk_names = []
    if isinstance(risks, list):
        for risk in risks:
            if isinstance(risk, dict) and risk.get("name"):
                risk_names.append(str(risk["name"]))

    return {
        "mint_authority_live": live("mintAuthority"),
        "freeze_authority_live": live("freezeAuthority"),
        "rugged": live("rugged"),
        "risks": risk_names,
    }


def verdict(creator_pct, top10_pct, flags):
    """VERIFIED / REJECTED / UNKNOWN from measured values only."""
    if flags.get("rugged"):
        return "REJECTED"
    if flags.get("mint_authority_live") or flags.get("freeze_authority_live"):
        return "REJECTED"
    if creator_pct is not None and creator_pct > 5:
        return "REJECTED"
    if top10_pct is not None and top10_pct > 40:
        return "REJECTED"
    if creator_pct is None or top10_pct is None:
        return "UNKNOWN"
    if flags.get("mint_authority_live") is None:
        return "UNKNOWN"
    if flags.get("freeze_authority_live") is None:
        return "UNKNOWN"
    return "VERIFIED"


def build_report(mint, pairs=None, report=None):
    """Build the report text. Fetches live data unless data is injected."""
    if pairs is None:
        pairs = fetch_dexscreener_pairs(mint)
    if report is None:
        report = fetch_rugcheck_report(mint)

    pair = best_pair(pairs, mint)
    creator_pct, top10_pct = holder_concentration(report)
    flags = authority_flags(report)
    result = verdict(creator_pct, top10_pct, flags)

    def fmt_pct(value):
        return "unknown" if value is None else f"{value:.2f}%"

    def fmt_flag(value):
        return "unknown" if value is None else ("LIVE" if value else "revoked/none")

    lines = [
        f"AGENT 76 CHECK — {mint}",
        f"Verdict: {result} (measured data only; not financial advice)",
    ]
    if pair:
        liq = (pair.get("liquidity") or {}).get("usd")
        lines.append(
            f"Pair: {pair.get('dexId', '?')} liquidity=${liq} "
            f"price=${pair.get('priceUsd', '?')} "
            f"mcap=${pair.get('marketCap', pair.get('fdv', '?'))}"
        )
    else:
        lines.append("Pair: no DexScreener pair data returned")
    lines.append(f"Creator/insider holding: {fmt_pct(creator_pct)}")
    lines.append(f"Top-10 concentration: {fmt_pct(top10_pct)}")
    lines.append(f"Mint authority: {fmt_flag(flags['mint_authority_live'])}")
    lines.append(f"Freeze authority: {fmt_flag(flags['freeze_authority_live'])}")
    if flags["risks"]:
        lines.append("RugCheck risks: " + "; ".join(flags["risks"]))
    lines.append("Agent 76. No hype. Just checks.")
    return "\n".join(lines)


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    mint = argv[0] if argv else MINT
    if not mint:
        print("No mint configured yet. Agent 76 is pre-launch: set MINT in "
              "agent76_monitor.py after launch, or pass a mint to check:")
        print("  python3 agent76_monitor.py <MINT_ADDRESS>")
        return 0
    print(build_report(mint))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())


def fetch_geckoterminal_pair(mint):
    """GeckoTerminal token data as a pair dict (fallback market source).

    Uses tokens/multi (small response): price, FDV, and total reserve
    across pools. Address must match the checked mint exactly.
    """
    data = fetch_json(
        f"https://api.geckoterminal.com/api/v2/networks/solana/tokens/multi/{urllib.parse.quote(mint, safe='')}", timeout=6, retries=2)
    rows = (data or {}).get("data") if isinstance(data, dict) else None
    if not isinstance(rows, list) or not rows:
        return None
    attrs = (rows[0] or {}).get("attributes") or {}
    if attrs.get("address") != mint:
        return None
    try:
        reserve = float(attrs.get("total_reserve_in_usd") or 0)
    except (TypeError, ValueError):
        reserve = 0
    return {
        "dexId": "geckoterminal",
        "baseToken": {"address": mint, "name": attrs.get("name"),
                      "symbol": attrs.get("symbol")},
        "priceUsd": attrs.get("price_usd"),
        "marketCap": float(attrs["fdv_usd"]) if attrs.get("fdv_usd") else None,
        "liquidity": {"usd": reserve},
        "volume": {"h24": float((attrs.get("volume_usd") or {}).get("h24") or 0)},
        "txns": {"h24": {"buys": None, "sells": None}},
    }
