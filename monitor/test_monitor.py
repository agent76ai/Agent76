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


class TestLogoAds(unittest.TestCase):
    def test_link_and_name_validation(self):
        import ads
        self.assertEqual(ads.valid_link("https://t.me/johnscrypto"), "https://t.me/johnscrypto")
        self.assertTrue(ads.valid_link("https://example.com/x"))
        for bad in ("http://example.com", "javascript:alert(1)", "t.me/john", "https://t.me/+invite"):
            self.assertIsNone(ads.valid_link(bad), bad)
        self.assertIsNone(ads.valid_name("x")); self.assertEqual(ads.valid_name(" John's  House "), "John's House")
    def test_logo_limits(self):
        import ads
        self.assertEqual(ads.pick_logo([{"file_id":"a","file_size":1000,"width":512,"height":512}])[0], "a")
        self.assertIsNone(ads.pick_logo([{"file_id":"a","file_size":6*1024*1024,"width":512,"height":512}])[0])
        self.assertIsNone(ads.pick_logo([{"file_id":"a","file_size":1000,"width":50,"height":512}])[0])
        self.assertIsNone(ads.pick_logo([])[0])
    def test_pending_not_live_until_approved_and_expiry(self):
        import ads, time
        slot = ads.new_slot("ad", "", time.time()+3600, "inv1")
        self.assertIsNone(ads.submit(slot, "logo1", "John's Crypto House", "https://t.me/johnscrypto"))
        self.assertEqual(slot["status"], "pending_approval"); self.assertFalse(ads.live(slot))
        slot["approved"] = True; self.assertTrue(ads.live(slot))
        self.assertFalse(ads.live(slot, now=slot["until"]+1))
        self.assertIn("Sponsored", ads.caption(slot))
        self.assertEqual(ads.button(slot)["inline_keyboard"][0][0]["url"], "https://t.me/johnscrypto")
    def test_show_skips_premium_and_unapproved(self):
        import ads, time
        slot = ads.new_slot("trending", "", time.time()+3600, "inv2")
        ads.submit(slot, "logo2", "House", "https://t.me/house")
        calls = []
        self.assertFalse(ads.show(lambda m,p: calls.append((m,p)), 1, {"ads":[slot]}))
        slot["approved"] = True
        self.assertFalse(ads.show(lambda m,p: calls.append((m,p)), 1, {"ads":[slot],"premium":True}))
        self.assertTrue(ads.show(lambda m,p: calls.append((m,p)), 1, {"ads":[slot]}))
        self.assertEqual(calls[0][0], "sendPhoto"); self.assertEqual(calls[0][1]["photo"], "logo2")
    def test_payment_activation_creates_awaiting_slot(self):
        import payments, time
        grp = {"ads": [], "premium": False}
        state = {"groups": {}, "invoices": []}
        sent = []
        inv = {"id":"inv3","chat_id":1,"product":"ad","detail":"x","duration":86400,"status":"open"}
        payments.activate(state, lambda cid: grp, lambda cid,txt: sent.append(txt), inv, "tx", "url")
        self.assertEqual(grp["ads"][0]["status"], "awaiting_logo")
        self.assertIn("/adlogo", sent[0])

class TestBuyAlertDedupe(unittest.TestCase):
    def _tx(self):
        return {"meta": {"err": None, "preBalances": [2000000000],
                         "postBalances": [1000000000],
                         "preTokenBalances": [],
                         "postTokenBalances": [{"mint": "MintX", "owner": "Buyer1",
                                                "uiTokenAmount": {"uiAmount": 100000}}]},
                "transaction": {"message": {"accountKeys": [
                    {"pubkey": "Buyer1", "signer": True}]}}}
    def test_same_mint_multiple_groups_one_signatures_call(self):
        import buyalerts
        calls, sent = [], []
        def rpc(method, params):
            calls.append(method)
            if method == "getSignaturesForAddress":
                return [{"signature": "sig2"}, {"signature": "sig1"}]
            return self._tx()
        pair = {"priceUsd": "0.001", "marketCap": 50000,
                "liquidity": {"usd": 9000}, "baseToken": {"symbol": "TOK"}}
        state = {"groups": {
            "111": {"tokens": ["MintX"], "last_sigs": {"MintX": "sig1"},
                    "socials": {"X": "https://x.com/a"}},
            "222": {"tokens": ["MintX"], "last_sigs": {"MintX": "sig1"},
                    "buy_min_usd": 1000},  # $100 buy below min: no alert
            "333": {"token": "MintX", "last_sigs": {"MintX": "sig1"}}}}
        buyalerts._default_file_id[0] = "vid123"
        with patch.object(buyalerts.wallet, "rpc", side_effect=rpc), \
             patch.object(buyalerts, "market", return_value=(pair, set())):
            n = buyalerts.poll_once(state, lambda m, p: sent.append((m, p)) or {"ok": True})
        self.assertEqual(calls.count("getSignaturesForAddress"), 1)
        self.assertEqual(calls.count("getTransaction"), 1)
        self.assertEqual(n, 2)
        self.assertEqual(sorted(p["chat_id"] for _, p in sent), [111, 333])
        self.assertEqual(sent[0][0], "sendVideo")  # exact money-throw video on top
        self.assertEqual(sent[0][1]["video"], "vid123")
        self.assertIn("x.com/a", sent[0][1]["caption"])
        for g in state["groups"].values():
            self.assertEqual(g["last_sigs"]["MintX"], "sig2")
    def test_first_poll_sets_last_sig_no_alert(self):
        import buyalerts
        state = {"groups": {"111": {"tokens": ["MintX"]},
                            "222": {"tokens": ["MintX"]}}}
        with patch.object(buyalerts.wallet, "rpc",
                          return_value=[{"signature": "sig9"}]) as rpc:
            n = buyalerts.poll_once(state, lambda m, p: {"ok": True})
        self.assertEqual((n, rpc.call_count), (0, 1))
        self.assertEqual(state["groups"]["222"]["last_sigs"]["MintX"], "sig9")

class TestEndpointSecret(unittest.TestCase):
    def test_no_or_wrong_secret_rejected_correct_works(self):
        import server
        env = {"AGENT76_API_SECRET": "s3cret-test"}
        self.assertFalse(server.authorized({}, env))
        self.assertFalse(server.authorized({"X-Agent76-Secret": "wrong"}, env))
        self.assertTrue(server.authorized({"X-Agent76-Secret": "s3cret-test"}, env))
        self.assertTrue(server.authorized({"Authorization": "Bearer s3cret-test"}, env))
        self.assertFalse(server.authorized({"X-Agent76-Secret": "s3cret-test"}, {}))
    def test_protected_paths_exclude_webhook_and_status(self):
        import server
        for p in ("/check", "/evmcheck", "/x/me", "/jupiter/quote"):
            self.assertTrue(p.startswith(server.PROTECTED), p)
        for p in ("/tg/webhook", "/state/status", "/"):
            self.assertFalse(p.startswith(server.PROTECTED), p)

class TestTrendingDistribution(unittest.TestCase):
    def _slot(self, product="trending", approved=True, until=None):
        import ads, time
        slot = ads.new_slot(product, "", until or time.time()+3600, "invT")
        ads.submit(slot, "logoT", "John's Crypto House", "https://t.me/johnscrypto")
        slot["approved"] = approved
        if approved: slot["status"] = "live"
        return slot
    def test_channel_post_once_sponsored_with_expiry(self):
        import ads
        slot = self._slot(); calls = []
        api = lambda m, p: calls.append((m, p)) or {"ok": True, "result": {"message_id": 99}}
        self.assertTrue(ads.announce_trending(api, slot))
        self.assertFalse(ads.announce_trending(api, slot))  # once only
        self.assertEqual(len(calls), 1)
        m, p = calls[0]
        self.assertEqual((m, p["chat_id"], p["photo"]), ("sendPhoto", -1005954004112, "logoT"))
        self.assertIn("Sponsored", p["caption"]); self.assertIn("Trending until", p["caption"])
        self.assertIn("not an endorsement", p["caption"])
        self.assertEqual(slot["channel_message_id"], 99)
    def test_no_channel_post_unapproved_expired_or_button_ad(self):
        import ads, time
        calls = []; api = lambda m, p: calls.append((m, p)) or {"ok": True}
        self.assertFalse(ads.announce_trending(api, self._slot(approved=False)))
        self.assertFalse(ads.announce_trending(api, self._slot(until=time.time()-10)))
        self.assertFalse(ads.announce_trending(api, self._slot(product="ad")))
        self.assertEqual(calls, [])
    def test_trending_public_live_only_web_safe(self):
        import ads, time
        groups = {"1": {"ads": [self._slot(), self._slot(product="ad"),
                                self._slot(approved=False),
                                self._slot(until=time.time()-5)]}}
        rows = ads.trending_public(groups)
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["name"], "John's Crypto House")
        self.assertTrue(rows[0]["sponsored"])
        self.assertNotIn("logo_file_id", rows[0])
        self.assertEqual(ads.trending_public({}), [])
    def test_trending_endpoint_public_not_protected(self):
        import server
        self.assertFalse("/trending.json".startswith(server.PROTECTED))

class TestDailyStats(unittest.TestCase):
    def test_disabled_without_contract_or_flag(self):
        import daily_stats as h
        self.assertFalse(h.active({}))
        self.assertFalse(h.active({"AGENT76_TOKEN_CONTRACT": "Mint123"}))
        self.assertFalse(h.active({"DAILY_STATS_ENABLED": "1"}))
        self.assertTrue(h.active({"AGENT76_TOKEN_CONTRACT": "Mint123",
                                  "DAILY_STATS_ENABLED": "1"}))
        calls = []
        self.assertFalse(h.post_once({}, api_send=lambda *a: calls.append(a)))
        self.assertEqual(calls, [])
    def test_render_and_caption_mock(self):
        import daily_stats as h
        png = h.render(h.EXAMPLE)
        self.assertTrue(png.startswith(b"\x89PNG")); self.assertGreater(len(png), 5000)
        cap = h.caption(h.EXAMPLE)
        for x in ("Buys 142", "Sells 87", "$27,730", "+12.4%", "DYOR"):
            self.assertIn(x, cap)
    def test_post_once_enabled_uses_channel(self):
        import daily_stats as h; calls = []
        env = {"AGENT76_TOKEN_CONTRACT": "Mint123", "DAILY_STATS_ENABLED": "1"}
        ok = h.post_once(env, stats=h.EXAMPLE,
                         api_send=lambda c, p, cap: calls.append((c, p[:4], cap)) or True)
        self.assertTrue(ok); self.assertEqual(calls[0][0], -1005954004112)

    def test_public_stats_disabled_and_live(self):
        import daily_stats as h, server
        self.assertEqual(h.public_stats({}),
                         {"live": False, "message": "Stats go live at launch"})
        env = {"AGENT76_TOKEN_CONTRACT": "Mint123", "DAILY_STATS_ENABLED": "1"}
        out = h.public_stats(env, fetch=lambda c: h.EXAMPLE)
        self.assertTrue(out["live"]); self.assertEqual(out["buys"], 142)
        self.assertEqual(out["holders"], 312); self.assertNotIn("prices", out)
        self.assertFalse("/stats.json".startswith(server.PROTECTED))
        self.assertEqual(h.INTERVAL, 86400); self.assertEqual(out["window"], "past 24 hours")
        self.assertIn("past 24 hours", h.caption(h.EXAMPLE))

if __name__ == "__main__":
    unittest.main()

class TestPaymentSplit(unittest.TestCase):
    def test_sol_split_70_30_both_legs_required(self):
        import payments
        st={"invoices":[]}; inv=payments.make_invoice(st,1,"premium")
        self.assertEqual(inv["hot_lamports"]+inv["vault_lamports"],inv["lamports"])
        self.assertAlmostEqual(inv["hot_lamports"]/inv["lamports"],0.7,places=3)
        txt=payments.invoice_text(inv); self.assertIn(payments.HOT,txt); self.assertIn(payments.VAULT,txt)
        self.assertEqual(payments.BOUNTY,{"daily_cap_sol":0.05,"per_day":1,"start_after_revenue_hours":24})
    def test_evm_no_split_full_to_vault(self):
        import evm
        self.assertFalse(hasattr(evm,"HOT"))
        inv={"product":"premium","chain":"ethereum","wei":100,"vault_wei":100}
        txt=evm.invoice_text(inv); self.assertIn(evm.VAULT,txt); self.assertIn("100% to vault",txt)

class TestAutoBurn(unittest.TestCase):
    def _state(self, now, mcap=60000):
        import auto_burn as ab
        st = ab._default_state()
        st["samples"] = [[now-3600+i*300, mcap] for i in range(12)]
        return st
    def test_disabled_prelaunch_and_kill(self):
        import auto_burn as ab
        self.assertFalse(ab.active({}))
        self.assertFalse(ab.active({"AGENT76_TOKEN_CONTRACT":"Mint","BURN_WALLET_KILL":"1"}))
        self.assertTrue(ab.active({"AGENT76_TOKEN_CONTRACT":"Mint"}))
        self.assertFalse(ab.check_once(env={}, state=ab._default_state())["active"])
    def test_sustained_requires_full_hour_all_samples(self):
        import auto_burn as ab
        now=100000
        self.assertTrue(ab.sustained(self._state(now)["samples"],50000,now))
        wick=self._state(now); wick["samples"][5][1]=40000
        self.assertFalse(ab.sustained(wick["samples"],50000,now))
        short=[[now-600,90000],[now,90000]]
        self.assertFalse(ab.sustained(short,50000,now))
    def test_burn_once_double_guard_and_ledger(self):
        import auto_burn as ab, wallet
        now=200000; st=self._state(now); sent=[]; posted=[]
        orig=wallet.burn_keypair
        # monkeypatch identity check by stubbing wallet.burn_keypair to expected pub via fake
        class FakeKP:
            def pubkey(self): return ab.BURN_WALLET
        wallet.burn_keypair=lambda: FakeKP()
        try:
            out=ab.check_once(env={"AGENT76_TOKEN_CONTRACT":"Mint"},now=now,mcap=60000,state=st,
                burn_fn=lambda m,a,d: sent.append((m,a,d)) or {"signature":"Sig123456789"},
                token_info=lambda c:(6,20_000_000*10**6,10_000_000),
                confirm=lambda s: True, send_tg=lambda c,t: posted.append(t) or True,
                post_x=lambda t: posted.append(t), save=lambda s: None)
        finally: wallet.burn_keypair=orig
        self.assertEqual(out["burned"],1000000); self.assertEqual(len(sent),1)
        self.assertEqual(sent[0][1],1000000*10**6)
        led=ab.public_ledger(st,{"AGENT76_TOKEN_CONTRACT":"Mint"})
        self.assertEqual(led["burned_total"],1000000); self.assertEqual(led["remaining"],999000000)
        self.assertTrue(st["burns"][0]["posted_telegram"]); self.assertTrue(st["burns"][0]["posted_x"])
        self.assertIn("https://solscan.io/tx/Sig123456789", ab.burn_text(st["burns"][0], link=True))
        self.assertTrue(any("solscan.io/tx/Sig123456789" in t for t in posted))
        # TikTok queued (browser worker), exact tx link + AI label, deduped
        self.assertFalse(st["burns"][0]["posted_tiktok"])
        q=ab.tiktok_queue(st, now=now); self.assertEqual(len(q),1)
        self.assertEqual(q[0]["handle"],"@agent.7634"); self.assertTrue(q[0]["ai_label"])
        self.assertIn("https://solscan.io/tx/Sig123456789", q[0]["caption"])
        self.assertIn("AI-generated image", q[0]["caption"])
        self.assertTrue(any("queued for TikTok" in t for t in posted))
        # second check same hour: min-between / next milestone not sustained at 100k
        out2=ab.check_once(env={"AGENT76_TOKEN_CONTRACT":"Mint"},now=now+300,mcap=60000,state=st,
            burn_fn=lambda *a: sent.append(a), token_info=lambda c:(6,10**15,10**7),
            confirm=lambda s: True, send_tg=lambda c,t: True, post_x=lambda t: None, save=lambda s: None)
        self.assertEqual(len(sent),1)
    def test_pending_unknown_never_reburns(self):
        import auto_burn as ab
        now=300000; st=self._state(now,200000)
        st["milestones"]["50000"]={"status":"unknown"}
        out=ab.check_once(env={"AGENT76_TOKEN_CONTRACT":"Mint"},now=now,mcap=200000,state=st,
            burn_fn=lambda *a: (_ for _ in ()).throw(AssertionError("must not burn")),
            save=lambda s: None)
        self.assertIn("double-burn guard",out["reason"])


class TestBurnTikTokQueue(unittest.TestCase):
    def _st(self):
        import auto_burn as ab
        st=ab._default_state()
        st["burns"]=[{"tx":"TxABC","tokens_burned":2000000,"market_cap_usd":100000,
                      "remaining_after":997000000,"posted_telegram":True,"posted_x":True}]
        return st
    def test_claim_complete_dedupe(self):
        import auto_burn as ab
        st=self._st(); now=500000
        self.assertTrue(ab.claim_tiktok(st,"TxABC",now=now)["ok"])
        self.assertFalse(ab.claim_tiktok(st,"TxABC",now=now+60)["ok"])  # lease
        url="https://www.tiktok.com/@agent.7634/video/123"
        self.assertTrue(ab.complete_tiktok(st,"TxABC",url,now=now+120)["ok"])
        self.assertTrue(ab.complete_tiktok(st,"TxABC",url,now=now+180)["deduped"])
        self.assertEqual(ab.tiktok_queue(st,now=now+180),[])
        self.assertFalse(ab.claim_tiktok(st,"TxABC",now=now+99999)["ok"])
    def test_fail_backoff_and_wrong_handle_rejected(self):
        import auto_burn as ab
        st=self._st(); now=600000
        self.assertFalse(ab.complete_tiktok(st,"TxABC",
            "https://www.tiktok.com/@thehiddenhand76/video/1",now=now)["ok"])
        ab.claim_tiktok(st,"TxABC",now=now)
        out=ab.fail_tiktok(st,"TxABC","browser unavailable",now=now)
        self.assertEqual(out["next_retry"], now+300)
        self.assertFalse(ab.tiktok_queue(st,now=now+60)[0]["ready"])
        self.assertTrue(ab.tiktok_queue(st,now=now+300)[0]["ready"])
    def test_queue_endpoint_protected(self):
        import server
        self.assertTrue("/burn-post-queue".startswith(server.PROTECTED))


class TestTraffic(unittest.TestCase):
    def setUp(self):
        import traffic
        traffic._mem = {"days": {}, "visitors": {}, "refs": {}}
        traffic._tables_ready[0] = False
        self._orig = traffic._query
        traffic._query = lambda *a, **k: (_ for _ in ()).throw(RuntimeError("no d1"))
    def tearDown(self):
        import traffic
        traffic._query = self._orig
    def test_counts_views_visitors_sources_bots_excluded(self):
        import traffic, time
        now = time.time()
        self.assertTrue(traffic.record("1.2.3.4", "Mozilla/5.0", "https://x.com/a", "/", now)["counted"])
        self.assertTrue(traffic.record("1.2.3.4", "Mozilla/5.0", "https://t.me/agent76ai", "/", now)["counted"])
        self.assertTrue(traffic.record("5.6.7.8", "Mozilla/5.0", "", "/", now)["counted"])
        self.assertFalse(traffic.record("9.9.9.9", "Googlebot/2.1", "", "/", now)["counted"])
        out = traffic.public(now)
        self.assertEqual(out["today"], {"views": 3, "visitors": 2})
        self.assertEqual(out["total"], {"views": 3, "visitors": 2})
        self.assertEqual(out["last_7_days"]["views"], 3)
        self.assertEqual({r["source"] for r in out["top_sources_7d"]},
                         {"X", "Telegram", "Direct / unknown"})
        self.assertEqual(len(out["daily"]), 14)


class TestReports(unittest.TestCase):
    def setUp(self):
        import reports
        reports._mem = []; reports._next_id[0] = 1; reports._tables_ready[0] = False
        self._orig = reports._query
        reports._query = lambda *a, **k: (_ for _ in ()).throw(RuntimeError("no d1"))
    def tearDown(self):
        import reports
        reports._query = self._orig
    def test_submit_rate_limit_fix_counts(self):
        import reports, time
        now = int(time.time())
        out = reports.submit(111, "tester", 111, "private", "check showed wrong liquidity", now)
        self.assertTrue(out["ok"]); self.assertEqual(out["id"], 1)
        again = reports.submit(111, "tester", 111, "private", "another problem here", now + 60)
        self.assertEqual(again["error"], "rate_limited")
        self.assertEqual(reports.counts(), {"open": 1, "total": 1, "storage": "memory"})
        self.assertTrue(reports.mark_fixed(1, now + 120)["ok"])
        self.assertEqual(reports.counts()["open"], 0)
        self.assertEqual(reports.list_reports("open")["reports"], [])
    def test_bot_report_command_and_button(self):
        import groupbot
        sent = []
        orig_send = groupbot.send
        groupbot.send = lambda cid, text, **kw: sent.append((cid, text, kw)) or {"ok": True}
        try:
            groupbot.handle({"message": {"chat": {"id": 222, "type": "private"},
                "from": {"id": 222, "username": "willtest", "first_name": "T"},
                "text": "/start report", "message_id": 1}})
            self.assertIn("Describe the problem", sent[-1][1])
            groupbot.handle({"message": {"chat": {"id": 222, "type": "private"},
                "from": {"id": 222, "username": "willtest", "first_name": "T"},
                "text": "the checker hung on my contract", "message_id": 2}})
            self.assertIn("Report #1 received", sent[-1][1])
            groupbot.handle({"message": {"chat": {"id": 222, "type": "private"},
                "from": {"id": 222, "username": "willtest", "first_name": "T"},
                "text": "/help", "message_id": 3}})
            self.assertIn("/report <problem>", sent[-1][1])
            self.assertEqual(sent[-1][2]["reply_markup"], groupbot.REPORT_BUTTON)
        finally:
            groupbot.send = orig_send


class TestFoundingTrial(unittest.TestCase):
    def _state(self):
        return {"groups": {}}
    def test_claim_grants_premium_and_logo_slot(self):
        import trial, time
        st = self._state(); grp = {"ads": []}; st["groups"]["-100"] = grp
        now = time.time()
        ok, msg = trial.claim(st, grp, -100, 42, 500, True, now)
        self.assertTrue(ok); self.assertIn("FOUNDING TRIAL ACTIVE", msg)
        self.assertTrue(grp["premium"])
        self.assertAlmostEqual(grp["premium_until"] - now, 14 * 86400, delta=2)
        self.assertEqual(len(grp["ads"]), 1)
        self.assertTrue(grp["ads"][0]["founding_trial"])
        self.assertEqual(grp["ads"][0]["status"], "awaiting_logo")
    def test_one_per_group_owner_cap_and_gates(self):
        import trial, time
        now = time.time(); st = self._state()
        g1 = {"ads": []}; st["groups"]["-1"] = g1
        self.assertTrue(trial.claim(st, g1, -1, 42, 500, True, now)[0])
        self.assertFalse(trial.claim(st, g1, -1, 42, 500, True, now)[0])  # same group
        g2 = {"ads": []}; st["groups"]["-2"] = g2
        ok, msg = trial.claim(st, g2, -2, 42, 500, True, now)  # same owner
        self.assertFalse(ok); self.assertIn("One per owner", msg)
        g3 = {"ads": []}; st["groups"]["-3"] = g3
        self.assertIn("admin", trial.claim(st, g3, -3, 43, 500, False, now)[1])
        self.assertIn("25 members", trial.claim(st, g3, -3, 43, 5, True, now)[1])
        for i in range(19):
            st["groups"][f"-9{i}"] = {"trial_claimed_at": now, "ads": []}
        ok, msg = trial.claim(st, g3, -3, 43, 500, True, now)
        self.assertFalse(ok); self.assertIn("spots are taken", msg)
    def test_network_ad_never_own_group(self):
        import ads, time
        now = time.time()
        slot = ads.new_slot("ad", "", now + 3600, "trial--1")
        slot.update(approved=True, status="live", logo_file_id="logo",
                    name="Founding", link="https://t.me/founding")
        groups = {"-1": {"ads": [slot]}, "-2": {"ads": []}}
        calls = []
        api = lambda m, p: calls.append((m, p)) or {"ok": True}
        self.assertFalse(ads.show(api, -1, groups["-1"], now, groups))  # own group
        self.assertTrue(ads.show(api, -2, groups["-2"], now, groups))   # other group
        self.assertFalse(ads.show(api, -2, {"ads": [], "premium": True}, now, groups))

class BuyAlertAdCapTest(unittest.TestCase):
    def test_capped_one_per_10min(self):
        import ads, time
        now = time.time()
        slot = ads.new_slot("ad", "", now + 3600, "trial--1")
        slot.update(approved=True, status="live", logo_file_id="logo",
                    name="Founding", link="https://t.me/founding")
        groups = {"-1": {"ads": [slot]}, "-2": {"ads": []}}
        calls = []
        api = lambda m, p: calls.append((m, p)) or {"ok": True}
        # first buy alert in other group: ad shows
        self.assertTrue(ads.show_capped(api, -2, groups["-2"], groups, now))
        # second buy 60s later: capped
        self.assertFalse(ads.show_capped(api, -2, groups["-2"], groups, now + 60))
        # 10 min later: shows again
        self.assertTrue(ads.show_capped(api, -2, groups["-2"], groups, now + 601))
        # own group never, premium never
        self.assertFalse(ads.show_capped(api, -1, groups["-1"], groups, now + 5000))
        self.assertFalse(ads.show_capped(api, -2, {"ads": [], "premium": True}, groups, now + 5000))
        self.assertEqual(len(calls), 2)

class CheckAdDoesNotBlockBuyAdTest(unittest.TestCase):
    def test_check_then_buy_both_show(self):
        import ads, time
        now = time.time()
        slot = ads.new_slot("ad", "", now + 3600, "trial--1")
        slot.update(approved=True, status="live", logo_file_id="logo",
                    name="Founding", link="https://t.me/founding")
        groups = {"-1": {"ads": [slot]}, "-2": {"ads": []}}
        calls = []
        api = lambda m, p: calls.append((m, p)) or {"ok": True}
        self.assertTrue(ads.show(api, -2, groups["-2"], now, groups))       # /check ad
        self.assertTrue(ads.show_capped(api, -2, groups["-2"], groups, now + 30))  # buy ad
        self.assertFalse(ads.show_capped(api, -2, groups["-2"], groups, now + 90)) # capped
        self.assertEqual(len(calls), 2)

class TestGroupSeesAdsTest(unittest.TestCase):
    def test_trial_test_group_sees_own_ad_despite_premium(self):
        import ads, time
        now = time.time()
        slot = ads.new_slot("ad", "", now + 3600, "trial--1")
        slot.update(approved=True, status="live", logo_file_id="logo",
                    name="Founding", link="https://t.me/founding")
        grp = {"ads": [slot], "premium": True, "trial_test": True}
        groups = {"-1": grp}
        calls = []
        api = lambda m, p: calls.append((m, p)) or {"ok": True}
        self.assertTrue(ads.show_capped(api, -1, grp, groups, now))
        self.assertEqual(len(calls), 1)

class EmbeddedAdSlotTest(unittest.TestCase):
    def test_pick_capped_rules_and_block(self):
        import ads, time
        now = time.time()
        slot = ads.new_slot("ad", "", now + 3600, "trial--1")
        slot.update(approved=True, status="live", logo_file_id="logo",
                    name="Founding <b>", link="https://t.me/founding")
        groups = {"-1": {"ads": [slot]}, "-2": {"ads": []},
                  "-3": {"ads": [], "premium": True},
                  "-4": {"ads": [], "premium": True, "trial_test": True}}
        self.assertIsNone(ads.pick_capped(-1, groups["-1"], groups, now))       # own
        picked = ads.pick_capped(-2, groups["-2"], groups, now)
        self.assertIs(picked, slot)
        self.assertIsNone(ads.pick_capped(-2, groups["-2"], groups, now + 60))  # capped
        self.assertIsNone(ads.pick_capped(-3, groups["-3"], groups, now))       # premium
        self.assertIs(ads.pick_capped(-4, groups["-4"], groups, now), slot)     # test sees all
        block = ads.slot_block(slot)
        self.assertIn("Sponsored", block); self.assertIn("&lt;b&gt;", block)
        self.assertEqual(ads.slot_button_row(slot)[0]["url"], "https://t.me/founding")

class AdCardTest(unittest.TestCase):
    def test_render_card_jpeg(self):
        import adcard
        from PIL import Image
        top = Image.new("RGB", (800, 800), (20, 20, 60))
        logo = Image.new("RGB", (400, 400), (60, 20, 60))
        lines = adcard.plain_lines("🛰️ NEW | Freenet BUY!\nby @Agent76AIBot\n💰 0.25 SOL ($14.50)\n🔎 Contract: <code>abc</code>")
        self.assertEqual(lines[0], "NEW | Freenet BUY!")
        jpeg = adcard.render(top, lines, {"name": "Agent 76 Test", "link": "https://t.me/agent76ai"}, logo)
        self.assertTrue(jpeg[:2] == b"\xff\xd8" and len(jpeg) > 5000)

class CardOnlyTest(unittest.TestCase):
    def test_render_without_slot(self):
        import adcard
        from PIL import Image
        jpeg = adcard.render(Image.new("RGB", (800, 800), (10, 10, 40)),
                             ["NEW | Freenet BUY!", "MCap: $1"], None, None)
        self.assertTrue(jpeg[:2] == b"\xff\xd8")

class ExtraChecksTests(unittest.TestCase):
    def test_token2022_traps_fail(self):
        import checks
        r = {"token_extensions": {"permanentDelegate": {"delegate": "x"}, "transferHook": {"programId": "y"}},
             "transferFee": {"pct": 80}, "tokenMeta": {"mutable": True}, "markets": []}
        ex = checks.extra_checks(r, None)
        self.assertEqual(len(ex["fails"]), 3)
        self.assertTrue(any("mutable" in w for w in ex["warnings"]))
    def test_clean_token_no_fails(self):
        import checks
        r = {"token_extensions": {"permanentDelegate": None, "transferHook": None},
             "transferFee": {"pct": 0}, "tokenMeta": {"mutable": False},
             "markets": [{"marketType": "pump_fun_amm", "lp": {"baseUSD": 5000, "quoteUSD": 5000, "lpLockedPct": 100}}]}
        pair = {"liquidity": {"usd": 10000}, "marketCap": 50000, "boosts": {"active": 10}}
        ex = checks.extra_checks(r, pair)
        self.assertEqual(ex["fails"], []); self.assertEqual(ex["warnings"], [])
        self.assertTrue(any("LP locked" in l for l in ex["lines"]))
    def test_missing_data_never_invents(self):
        import checks
        ex = checks.extra_checks({}, None)
        self.assertEqual(ex, {"lines": [], "fails": [], "warnings": []})
        self.assertIsNone(checks.sell_simulation("x", None, {}))
    def test_paper_cap_and_unlocked_lp_warn(self):
        import checks
        r = {"markets": [{"lp": {"baseUSD": 4000, "quoteUSD": 4000, "lpLockedPct": 15}}]}
        pair = {"liquidity": {"usd": 8000}, "marketCap": 10000000}
        ex = checks.extra_checks(r, pair)
        self.assertTrue(any("paper cap" in w for w in ex["warnings"]))
        self.assertTrue(any("LP only 15%" in w for w in ex["warnings"]))
