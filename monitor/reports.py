"""Agent 76 problem reports from bot users (/report + report button).

Stored in Cloudflare D1 (agent76-state) with in-memory fallback.
Rate limit: 1 report per user per hour. Reports are read by Muse via the
secret-protected /reports.json endpoint; only counts are public.
"""
import time

RATE_LIMIT_SECS = 3600
MAX_LEN = 500
_mem = []
_tables_ready = [False]
_next_id = [1]


def _query(sql, params=None):
    import groupbot
    return groupbot._d1_query(sql, params)


def _ensure():
    if _tables_ready[0]:
        return
    _query("CREATE TABLE IF NOT EXISTS reports ("
           "id INTEGER PRIMARY KEY AUTOINCREMENT, ts INTEGER NOT NULL, "
           "user_id INTEGER, username TEXT, chat_id INTEGER, chat_type TEXT, "
           "text TEXT NOT NULL, status TEXT NOT NULL DEFAULT 'open', fixed_at INTEGER)")
    _tables_ready[0] = True


def submit(user_id, username, chat_id, chat_type, text, now=None):
    """Returns {ok, id} or {ok: False, error, retry_in_mins}."""
    now = int(now or time.time())
    text = (text or "").strip()[:MAX_LEN]
    if len(text) < 3:
        return {"ok": False, "error": "too_short"}
    try:
        _ensure()
        rows = _query("SELECT MAX(ts) AS last FROM reports WHERE user_id = ?",
                      [user_id])
        last = (rows[0].get("last") if rows else None) or 0
        if now - last < RATE_LIMIT_SECS:
            return {"ok": False, "error": "rate_limited",
                    "retry_in_mins": max(1, (RATE_LIMIT_SECS - (now - last) + 59) // 60)}
        _query("INSERT INTO reports(ts, user_id, username, chat_id, chat_type, text) "
               "VALUES(?, ?, ?, ?, ?, ?)",
               [now, user_id, username or "", chat_id, chat_type or "", text])
        rid = _query("SELECT MAX(id) AS id FROM reports")[0]["id"]
        return {"ok": True, "id": int(rid), "storage": "d1"}
    except Exception:
        last = max([r["ts"] for r in _mem if r["user_id"] == user_id] or [0])
        if now - last < RATE_LIMIT_SECS:
            return {"ok": False, "error": "rate_limited",
                    "retry_in_mins": max(1, (RATE_LIMIT_SECS - (now - last) + 59) // 60)}
        rid = _next_id[0]; _next_id[0] += 1
        _mem.append({"id": rid, "ts": now, "user_id": user_id,
                     "username": username or "", "chat_id": chat_id,
                     "chat_type": chat_type or "", "text": text,
                     "status": "open", "fixed_at": None})
        return {"ok": True, "id": rid, "storage": "memory"}


def list_reports(status="open", limit=50):
    try:
        _ensure()
        rows = _query("SELECT id, ts, user_id, username, chat_id, chat_type, text, "
                      "status, fixed_at FROM reports WHERE status = ? "
                      "ORDER BY id DESC LIMIT ?", [status, int(limit)])
        return {"reports": rows, "storage": "d1"}
    except Exception:
        rows = [r for r in reversed(_mem) if r["status"] == status][:limit]
        return {"reports": rows, "storage": "memory"}


def mark_fixed(report_id, now=None):
    now = int(now or time.time())
    try:
        _ensure()
        _query("UPDATE reports SET status = 'fixed', fixed_at = ? WHERE id = ?",
               [now, int(report_id)])
        rows = _query("SELECT id, status FROM reports WHERE id = ?", [int(report_id)])
        return {"ok": bool(rows) and rows[0]["status"] == "fixed", "id": int(report_id)}
    except Exception:
        for r in _mem:
            if r["id"] == int(report_id):
                r["status"] = "fixed"; r["fixed_at"] = now
                return {"ok": True, "id": int(report_id)}
        return {"ok": False, "id": int(report_id)}


def counts():
    try:
        _ensure()
        row = _query("SELECT SUM(CASE WHEN status='open' THEN 1 ELSE 0 END) AS open_n, "
                     "COUNT(*) AS total FROM reports")[0]
        return {"open": int(row.get("open_n") or 0), "total": int(row.get("total") or 0),
                "storage": "d1"}
    except Exception:
        return {"open": sum(1 for r in _mem if r["status"] == "open"),
                "total": len(_mem), "storage": "memory"}
