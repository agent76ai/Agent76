#!/usr/bin/env python3
"""Agent 76 monitor web service: health/status only, read-only, no keys."""
import json, os, hmac
import sys
sys.path.insert(0, os.path.dirname(__file__))
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
PROTECTED = ("/jupiter/quote", "/check", "/x/me", "/evmcheck", "/burn-post-queue",
             "/reports.json", "/reports/fix")
_trending_cache = {}
_stats_cache = {}
def authorized(headers, env=None):
    """Shared-secret check for public endpoints. Fail-closed: no env secret
    configured = no access. Accepts X-Agent76-Secret or Bearer token."""
    secret = (env if env is not None else os.environ).get("AGENT76_API_SECRET") or ""
    if not secret:
        return False
    given = headers.get("X-Agent76-Secret") or ""
    if not given:
        auth = headers.get("Authorization") or ""
        given = auth[7:] if auth.startswith("Bearer ") else ""
    return bool(given) and hmac.compare_digest(given, secret)
class H(BaseHTTPRequestHandler):
    def _json(self, code, out, headers=None):
        body = json.dumps(out).encode()
        self.send_response(code); self.send_header("Content-Type", "application/json")
        for k, v in (headers or {}).items(): self.send_header(k, v)
        self.send_header("Content-Length", str(len(body))); self.end_headers()
        self.wfile.write(body)
    def do_GET(self):
        if self.path.startswith(PROTECTED) and not authorized(self.headers):
            self._json(401, {"error": "unauthorized"}); return
        if self.path.startswith("/jupiter/quote"):
            import jupiter
            try:
                q=jupiter.quote(jupiter.SOL,"EPjFWdd5AufqSSqeM2qN1xzybapC8G4wEGGkZwyTDt1v",100000000)
                out={"keyed":bool(__import__("os").environ.get("JUPITER_API_KEY")),"out":q.get("outAmount")}
            except Exception as e: out={"error":str(e)}
            body=json.dumps(out).encode()
            self.send_response(200); self.send_header("Content-Type","application/json")
            self.send_header("Content-Length",str(len(body))); self.end_headers(); self.wfile.write(body); return
        if self.path.startswith("/check"):
            import checks, urllib.parse
            mint=urllib.parse.parse_qs(urllib.parse.urlparse(self.path).query).get("mint",[""])[0]
            try: out=checks.bundle_sniper(mint) if mint else {"error":"mint required"}
            except Exception as e: out={"error":str(e)}
            body=json.dumps(out).encode()
            self.send_response(200); self.send_header("Content-Type","application/json")
            self.send_header("Content-Length",str(len(body))); self.end_headers(); self.wfile.write(body); return
        if self.path.startswith("/x/me"):
            import xpost
            try: out=xpost.me()
            except Exception as e: out={"error":str(e)}
            body=json.dumps(out).encode()
            self.send_response(200); self.send_header("Content-Type","application/json")
            self.send_header("Content-Length",str(len(body))); self.end_headers(); self.wfile.write(body); return
        if self.path.startswith("/x/status"):
            import xpost
            body=json.dumps(xpost.configured()).encode()
            self.send_response(200); self.send_header("Content-Type","application/json")
            self.send_header("Content-Length",str(len(body))); self.end_headers(); self.wfile.write(body); return
        if self.path.startswith("/trending.json"):
            import groupbot, ads, time
            now = time.time()
            if now - _trending_cache.get("at", 0) > 60:
                _trending_cache.update(at=now, rows=ads.trending_public(groupbot.state.get("groups", {}), now))
            self._json(200, _trending_cache["rows"], {
                "Access-Control-Allow-Origin": "*",
                "Cache-Control": "public, max-age=60"})
            return
        if self.path.startswith("/stats.json"):
            import daily_stats, time
            now = time.time()
            if now - _stats_cache.get("at", 0) > 60:
                try: rows = daily_stats.public_stats()
                except Exception: rows = {"live": False, "message": "Stats unavailable"}
                _stats_cache.update(at=now, rows=rows)
            self._json(200, _stats_cache["rows"], {
                "Access-Control-Allow-Origin": "*",
                "Cache-Control": "public, max-age=60"})
            return
        if self.path.startswith("/traffic.json"):
            import traffic
            try: out = traffic.public()
            except Exception as e: out = {"error": str(e)}
            self._json(200, out, {
                "Access-Control-Allow-Origin": "*",
                "Cache-Control": "public, max-age=30"})
            return
        if self.path.startswith("/reports/count.json"):
            import reports
            self._json(200, reports.counts(), {
                "Access-Control-Allow-Origin": "*",
                "Cache-Control": "public, max-age=60"})
            return
        if self.path.startswith("/reports.json"):
            import reports, urllib.parse
            status = urllib.parse.parse_qs(
                urllib.parse.urlparse(self.path).query).get("status", ["open"])[0]
            self._json(200, reports.list_reports(status))
            return
        if self.path.startswith("/burns.json"):
            import auto_burn
            self._json(200, auto_burn.public_ledger(), {
                "Access-Control-Allow-Origin": "*",
                "Cache-Control": "public, max-age=60"})
            return
        if self.path.startswith("/burn-post-queue"):
            import auto_burn
            st = auto_burn.load_state()
            self._json(200, {"handle": auto_burn.TIKTOK_HANDLE,
                             "queue": auto_burn.tiktok_queue(st)})
            return
        if self.path.startswith("/botusers.json"):
            import groupbot
            self._json(200, groupbot.bot_users(), {
                "Access-Control-Allow-Origin": "*",
                "Cache-Control": "public, max-age=60"})
            return
        if self.path.startswith("/state/status"):
            import groupbot, daily_stats, auto_burn, reports, buyalerts, os as _os
            body=json.dumps({**groupbot.storage_status(),
                "reports": {**reports.counts(), "owner_set": bool(_os.environ.get("AD_OWNER_ID"))},
                "daily_stats": {"enabled": daily_stats.active(), "interval_seconds": daily_stats.INTERVAL,
                                 "contract_set": bool(daily_stats.config()["contract"])},
                "payment_split": {"sol_hot_pct": 70, "sol_vault_pct": 30, "eth_vault_pct": 100, "hot_wallet": "SOL only", "sweep": "daily 18:00 America/Chicago, keep 0.5 SOL",
                                  "bounty": {"daily_cap_sol": 0.05, "per_day": 1, "start_after_revenue_hours": 24}},
                "buybot": buyalerts.DIAG,
                "auto_burn": auto_burn.public_ledger()["auto_burn"]}).encode()
            self.send_response(200); self.send_header("Content-Type","application/json")
            self.send_header("Content-Length",str(len(body))); self.end_headers(); self.wfile.write(body); return
        if self.path.startswith("/evmcheck"):
            import evm, time as _t, urllib.parse as _u
            ca = (_u.parse_qs(_u.urlparse(self.path).query).get("ca") or [""])[0]
            t0 = _t.time()
            try: out = {"secs": round(_t.time()-t0,2), "text": evm.check(ca)}
            except Exception as e: out = {"secs": round(_t.time()-t0,2), "error": str(e)}
            out["secs"] = round(_t.time()-t0,2)
            body=json.dumps(out).encode()
            self.send_response(200); self.send_header("Content-Type","application/json")
            self.send_header("Content-Length",str(len(body))); self.end_headers(); self.wfile.write(body); return
        if self.path.startswith("/lastcheck"):
            import groupbot
            body=json.dumps(groupbot.state.get("last_check") or {}).encode()
            self.send_response(200); self.send_header("Content-Type","application/json")
            self.send_header("Content-Length",str(len(body))); self.end_headers(); self.wfile.write(body); return
        if self.path.startswith("/wallet"):
            try:
                import wallet
                out = wallet.status()
            except Exception as e:
                out = {"configured": False, "error": str(e)}
            body = json.dumps(out).encode()
            self.send_response(200); self.send_header("Content-Type","application/json")
            self.send_header("Content-Length",str(len(body))); self.end_headers(); self.wfile.write(body); return
        body = json.dumps({
            "service": "agent76-monitor",
            "status": "ok",
            "mode": "read-only",
            "token": None,
            "note": "Pre-launch. No token or contract exists yet.",
            "creator_wallet": "GQ43FNMZkGmYSW9HmEu2aMHa9VRyMRPJuw3nWHfcUV7T",
        }).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)
    def do_OPTIONS(self):
        self.send_response(204)
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Methods", "POST, GET, OPTIONS")
        self.send_header("Access-Control-Allow-Headers", "Content-Type")
        self.send_header("Content-Length", "0"); self.end_headers()
    def do_POST(self):
        if self.path.startswith("/reports/fix"):
            if not authorized(self.headers):
                self._json(401, {"error": "unauthorized"}); return
            import reports
            n = int(self.headers.get("Content-Length", 0) or 0)
            raw = self.rfile.read(min(n, 4096)) if n else b""
            try: body = json.loads(raw or b"{}")
            except Exception: body = {}
            out = reports.mark_fixed(body.get("id", 0))
            self._json(200 if out.get("ok") else 404, out)
            return
        if self.path.startswith("/traffic/view"):
            import traffic
            n = int(self.headers.get("Content-Length", 0) or 0)
            raw = self.rfile.read(min(n, 4096)) if n else b""
            try: body = json.loads(raw or b"{}")
            except Exception: body = {}
            ip = (self.headers.get("X-Forwarded-For") or "").split(",")[0].strip() \
                or self.client_address[0]
            out = traffic.record(ip, self.headers.get("User-Agent", ""),
                                 body.get("ref", ""), body.get("path", "/"))
            self._json(200, out, {"Access-Control-Allow-Origin": "*"})
            return
        if self.path.startswith("/burn-post-queue/"):
            if not authorized(self.headers):
                self._json(401, {"error": "unauthorized"}); return
            import auto_burn
            n=int(self.headers.get("Content-Length",0)); raw=self.rfile.read(n)
            try: body=json.loads(raw or b"{}")
            except Exception: body={}
            st=auto_burn.load_state(); tx=body.get("tx") or body.get("id") or ""
            action=self.path.rstrip("/").rsplit("/",1)[-1]
            if action=="claim": out=auto_burn.claim_tiktok(st,tx)
            elif action=="complete": out=auto_burn.complete_tiktok(st,tx,body.get("url") or "")
            elif action=="fail": out=auto_burn.fail_tiktok(st,tx,body.get("error") or "")
            else: out={"ok":False,"error":"unknown action"}
            if out.get("ok"): auto_burn.save_state(st)
            self._json(200 if out.get("ok") else 409, out); return
        if self.path.startswith("/tg/webhook"):
            import groupbot
            n=int(self.headers.get("Content-Length",0)); raw=self.rfile.read(n)
            try: out=groupbot.handle(json.loads(raw or b"{}"))
            except Exception as e: out={"ok":False,"error":str(e)}
            body=json.dumps(out).encode()
            self.send_response(200); self.send_header("Content-Type","application/json")
            self.send_header("Content-Length",str(len(body))); self.end_headers(); self.wfile.write(body); return
        self.send_response(404); self.end_headers()
    def log_message(self, *args):
        pass
def _sweep_loop():
    """Daily 6:00 PM America/Chicago: sweep hot excess over 0.5 SOL to vault."""
    import threading, time, datetime
    try:
        from zoneinfo import ZoneInfo; tz = ZoneInfo("America/Chicago")
    except Exception:
        tz = datetime.timezone(datetime.timedelta(hours=-6))
    def run():
        last = None
        while True:
            now = datetime.datetime.now(tz)
            if now.hour == 18 and last != now.date():
                last = now.date()
                try:
                    import wallet
                    print("evening sweep 6PM CT", wallet.sweep_excess(), flush=True)
                except Exception as e:
                    print("evening sweep error", e, flush=True)
            time.sleep(60)
    threading.Thread(target=run, daemon=True).start()
def _buybot_loop():
    import threading
    def run():
        import groupbot, buyalerts, threading, time
        def sweeper():
            while True:
                try: groupbot.sweep()
                except Exception as e: print("sweep error", e, flush=True)
                time.sleep(60)
        threading.Thread(target=sweeper, daemon=True).start()
        def paypoll():
            import payments, evm
            while True:
                try:
                    payments.poll(groupbot.state, groupbot.g, groupbot.send, groupbot._save)
                    evm.poll_payments(groupbot.state, groupbot.g, groupbot.send, groupbot._save)
                    evm.poll_buys(groupbot.state, groupbot.api)
                except Exception as e: print("paypoll error", e, flush=True)
                time.sleep(15)
            while False:
                try: payments.poll(groupbot.state, groupbot.g, groupbot.send, groupbot._save)
                except Exception as e: print("paypoll error", e, flush=True)
                time.sleep(15)
        threading.Thread(target=paypoll, daemon=True).start()
        buyalerts.loop(groupbot.state, groupbot.api, interval=15)
    threading.Thread(target=run, daemon=True).start()
if __name__ == "__main__":
    _sweep_loop()
    _buybot_loop()
    import threading, daily_stats
    threading.Thread(target=daily_stats.loop, daemon=True).start()
    import auto_burn
    threading.Thread(target=auto_burn.loop, daemon=True).start()
    ThreadingHTTPServer(("0.0.0.0", int(os.environ.get("PORT", "10000"))), H).serve_forever()
