#!/usr/bin/env python3
"""Stdlib unittest suite for agent76_monitor. Network is always mocked."""

import unittest
from unittest.mock import patch

import agent76_monitor as mon

CLEAN_REPORT = {
    "creator": "CreatorWallet111",
    "mintAuthority": None,
    "freezeAuthority": None,
    "rugged": False,
    "risks": [],
    "topHolders": [
        {"owner": "CreatorWallet111", "pct": 1.5},
        {"owner": "HolderA", "pct": 3.0},
        {"owner": "HolderB", "pct": 2.0},
    ],
}

RISKY_REPORT = {
    "creator": "CreatorWallet222",
    "mintAuthority": "SomeAuthority",
    "freezeAuthority": None,
    "rugged": False,
    "risks": [{"name": "Mint authority still enabled"}],
    "topHolders": [
        {"owner": "CreatorWallet222", "pct": 18.0},
        {"owner": "HolderA", "pct": 20.0},
        {"owner": "HolderB", "pct": 15.0},
    ],
}

PAIRS = [
    {"dexId": "pumpswap", "priceUsd": "0.001", "marketCap": 50000,
     "liquidity": {"usd": 9000},
     "baseToken": {"address": "MintX"}, "quoteToken": {"address": "SOL"}},
    {"dexId": "raydium", "priceUsd": "0.0011", "marketCap": 55000,
     "liquidity": {"usd": 20000},
     "baseToken": {"address": "MintX"}, "quoteToken": {"address": "SOL"}},
    # Higher liquidity but MintX is only the QUOTE token: describes the
    # other token and must never be picked for MintX.
    {"dexId": "wrongpair", "priceUsd": "1038", "marketCap": 8000000,
     "liquidity": {"usd": 999999},
     "baseToken": {"address": "OtherMint"}, "quoteToken": {"address": "MintX"}},
]


class TestConcentration(unittest.TestCase):
    def test_clean_report(self):
        creator, top10 = mon.holder_concentration(CLEAN_REPORT)
        self.assertEqual(creator, 1.5)
        self.assertEqual(top10, 6.5)

    def test_empty_report_is_unknown_not_pass(self):
        self.assertEqual(mon.holder_concentration({}), (None, None))
        self.assertEqual(mon.holder_concentration({"topHolders": []}),
                         (None, None))

    def test_malformed_holders_ignored(self):
        report = {"topHolders": [{"pct": "junk"}, "nope", {"pct": 4}]}
        creator, top10 = mon.holder_concentration(report)
        self.assertIsNone(creator)
        self.assertEqual(top10, 4.0)


class TestFlagsAndVerdict(unittest.TestCase):
    def test_clean_is_verified(self):
        flags = mon.authority_flags(CLEAN_REPORT)
        creator, top10 = mon.holder_concentration(CLEAN_REPORT)
        self.assertEqual(mon.verdict(creator, top10, flags), "VERIFIED")

    def test_live_mint_authority_rejected(self):
        flags = mon.authority_flags(RISKY_REPORT)
        creator, top10 = mon.holder_concentration(RISKY_REPORT)
        self.assertTrue(flags["mint_authority_live"])
        self.assertEqual(mon.verdict(creator, top10, flags), "REJECTED")
        self.assertIn("Mint authority still enabled", flags["risks"])

    def test_missing_data_is_unknown(self):
        flags = mon.authority_flags({})
        self.assertEqual(mon.verdict(None, None, flags), "UNKNOWN")


class TestFetchersMocked(unittest.TestCase):
    def test_fetchers_parse_and_fail_soft(self):
        with patch.object(mon, "fetch_json", return_value=PAIRS):
            self.assertEqual(mon.fetch_dexscreener_pairs("MintX"), PAIRS)
        with patch.object(mon, "fetch_json",
                          side_effect=[None, {"pairs": PAIRS}]):
            self.assertEqual(mon.fetch_dexscreener_pairs("MintX"), PAIRS)
        with patch.object(mon, "fetch_json", return_value=None):
            self.assertEqual(mon.fetch_dexscreener_pairs("MintX"), [])
            self.assertEqual(mon.fetch_rugcheck_report("MintX"), {})

    def test_best_pair_picks_highest_liquidity(self):
        self.assertEqual(mon.best_pair(PAIRS, "MintX")["dexId"], "raydium")
        self.assertIsNone(mon.best_pair([], "MintX"))
        # Quote-only pairs are not this token's pair.
        self.assertIsNone(mon.best_pair(PAIRS, "NoSuchMint"))


class TestReport(unittest.TestCase):
    def test_report_with_injected_data(self):
        text = mon.build_report("MintX", pairs=PAIRS, report=CLEAN_REPORT)
        self.assertIn("VERIFIED", text)
        self.assertIn("raydium", text)
        self.assertIn("Agent 76. No hype. Just checks.", text)

    def test_report_fetches_when_not_injected(self):
        with patch.object(mon, "fetch_dexscreener_pairs",
                          return_value=PAIRS), \
             patch.object(mon, "fetch_rugcheck_report",
                          return_value=RISKY_REPORT):
            text = mon.build_report("MintY")
        self.assertIn("REJECTED", text)

    def test_main_without_mint_prints_guidance(self):
        self.assertEqual(mon.main([]), 0)


if __name__ == "__main__":
    unittest.main()
