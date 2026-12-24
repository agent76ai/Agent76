#!/usr/bin/env python3
"""Agent 76 monitor web service: health/status only, read-only, no keys."""
import json, os
import sys
sys.path.insert(0, os.path.dirname(__file__))
from http.server import BaseHTTPRequestHandler, HTTPServer
class H(BaseHTTPRequestHandler):
    def do_GET(self):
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
    def log_message(self, *args):
        pass
if __name__ == "__main__":
    HTTPServer(("0.0.0.0", int(os.environ.get("PORT", "10000"))), H).serve_forever()
