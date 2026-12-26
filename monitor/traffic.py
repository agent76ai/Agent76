"""Agent 76 website traffic counter.

Counts pageviews of agent76.agent76ai.workers.dev so Will can see whether
the launch funnel is getting attention. Stored in Cloudflare D1
(agent76-state) with an in-memory fallback. Privacy: no cookies, no raw
IP addresses stored — a visitor is a salted hash of IP + user agent.
Known bots/crawlers are not counted.
"""
import hashlib, os, re, time
from datetime import datetime, timedelta
try:
    from zoneinfo import ZoneInfo
    TZ = ZoneInfo("America/Chicago")
except Exception:
    from datetime import timezone
    TZ = timezone(timedelta(hours=-6))

BOT_RE = re.compile(
    r"bot|crawl|spider|slurp|preview|headless|curl|wget|python|"
    r"facebookexternalhit|telegrambot|discordbot|whatsapp|"
    r"google-inspectiontool|lighthouse|pingdom|uptimerobot", re.I)

_mem = {"days": {}, "visitors": {}, "refs": {}}  # fallback only
_tables_ready = [False]


def _query(sql, params=None):
    import groupbot
    return groupbot._d1_query(sql, params)


def _ensure_tables():
    if _tables_ready[0]:
        return
    _query("CREATE TABLE IF NOT EXISTS traffic_days "
           "(day TEXT PRIMARY KEY, views INTEGER NOT NULL DEFAULT 0)")
    _query("CREATE TABLE IF NOT EXISTS traffic_visitors "
           "(day TEXT NOT NULL, visitor TEXT NOT NULL, PRIMARY KEY(day, visitor))")
    _query("CREATE TABLE IF NOT EXISTS traffic_refs "
           "(day TEXT NOT NULL, ref TEXT NOT NULL, views INTEGER NOT NULL DEFAULT 0, "
           "PRIMARY KEY(day, ref))")
    _tables_ready[0] = True


def _day(now=None):
    return datetime.fromtimestamp(now or time.time(), TZ).date()


def _visitor(ip, ua):
    salt = os.environ.get("AGENT76_API_SECRET") or "agent76-traffic"
    return hashlib.sha256(f"{salt}|{ip}|{ua}".encode()).hexdigest()[:24]


def _ref_bucket(ref):
    ref = (ref or "").lower()
    if not ref:
        return "Direct / unknown"
    if "x.com" in ref or "twitter" in ref or "t.co" in ref:
        return "X"
    if "t.me" in ref or "telegram" in ref:
        return "Telegram"
    if "tiktok" in ref:
        return "TikTok"
    if "google" in ref:
        return "Google"
    if "pump.fun" in ref:
        return "Pump.fun"
    if "agent76.agent76ai.workers.dev" in ref:
        return "Direct / unknown"
    return "Other sites"


def record(ip, ua, ref="", path="/", now=None):
    """Count one pageview. Returns {ok, counted, reason?}."""
    ua = ua or ""
    if BOT_RE.search(ua):
        return {"ok": True, "counted": False, "reason": "bot"}
    if path not in ("/", "/index.html", ""):
        return {"ok": True, "counted": False, "reason": "path"}
    day = _day(now).isoformat()
    visitor = _visitor(ip or "unknown", ua)
    bucket = _ref_bucket(ref)
    try:
        _ensure_tables()
        _query("INSERT INTO traffic_days(day, views) VALUES(?, 1) "
               "ON CONFLICT(day) DO UPDATE SET views = views + 1", [day])
        _query("INSERT OR IGNORE INTO traffic_visitors(day, visitor) VALUES(?, ?)",
               [day, visitor])
        _query("INSERT INTO traffic_refs(day, ref, views) VALUES(?, ?, 1) "
               "ON CONFLICT(day, ref) DO UPDATE SET views = views + 1",
               [day, bucket])
        return {"ok": True, "counted": True, "storage": "d1"}
    except Exception:
        _mem["days"][day] = _mem["days"].get(day, 0) + 1
        _mem["visitors"].setdefault(day, set()).add(visitor)
        key = (day, bucket)
        _mem["refs"][key] = _mem["refs"].get(key, 0) + 1
        return {"ok": True, "counted": True, "storage": "memory"}


def _rows_to_days(rows):
    return {r["day"]: int(r["views"]) for r in rows or []}


def public(now=None):
    """Dashboard-ready traffic summary. Never guesses: zeros before the
    counter existed, counting_since = first day with a counted view."""
    today = _day(now)
    days, visitors, refs, storage = {}, {}, [], "d1"
    try:
        _ensure_tables()
        days = _rows_to_days(_query("SELECT day, views FROM traffic_days"))
        for r in _query("SELECT day, COUNT(*) AS n FROM traffic_visitors GROUP BY day"):
            visitors[r["day"]] = int(r["n"])
        since7 = (today - timedelta(days=6)).isoformat()
        refs = [{"source": r["ref"], "views": int(r["views"])} for r in _query(
            "SELECT ref, SUM(views) AS views FROM traffic_refs WHERE day >= ? "
            "GROUP BY ref ORDER BY views DESC", [since7])]
        total_visitors = _query(
            "SELECT COUNT(DISTINCT visitor) AS n FROM traffic_visitors")[0]["n"]
        uniq = {}
        for span in (7, 30):
            since = (today - timedelta(days=span - 1)).isoformat()
            uniq[span] = int(_query(
                "SELECT COUNT(DISTINCT visitor) AS n FROM traffic_visitors "
                "WHERE day >= ?", [since])[0]["n"])
    except Exception:
        storage = "memory"
        days = dict(_mem["days"])
        visitors = {d: len(v) for d, v in _mem["visitors"].items()}
        all_v = set()
        for v in _mem["visitors"].values():
            all_v |= v
        total_visitors = len(all_v)
        uniq = {}
        for span in (7, 30):
            since = (today - timedelta(days=span - 1)).isoformat()
            s = set()
            for d, v in _mem["visitors"].items():
                if d >= since:
                    s |= v
            uniq[span] = len(s)
        since7 = (today - timedelta(days=6)).isoformat()
        agg = {}
        for (d, ref), n in _mem["refs"].items():
            if d >= since7:
                agg[ref] = agg.get(ref, 0) + n
        refs = [{"source": k, "views": v} for k, v in
                sorted(agg.items(), key=lambda kv: -kv[1])]

    def span_views(n):
        return sum(days.get((today - timedelta(days=i)).isoformat(), 0)
                   for i in range(n))

    series = []
    for i in range(13, -1, -1):
        d = today - timedelta(days=i)
        series.append({"day": d.isoformat(),
                       "views": days.get(d.isoformat(), 0),
                       "visitors": visitors.get(d.isoformat(), 0)})
    counted_days = sorted(d for d, v in days.items() if v > 0)
    return {
        "site": "agent76.agent76ai.workers.dev",
        "today": {"views": days.get(today.isoformat(), 0),
                  "visitors": visitors.get(today.isoformat(), 0)},
        "yesterday": {"views": days.get((today - timedelta(days=1)).isoformat(), 0),
                      "visitors": visitors.get((today - timedelta(days=1)).isoformat(), 0)},
        "last_7_days": {"views": span_views(7), "visitors": uniq[7]},
        "last_30_days": {"views": span_views(30), "visitors": uniq[30]},
        "total": {"views": sum(days.values()), "visitors": int(total_visitors)},
        "daily": series,
        "top_sources_7d": refs,
        "counting_since": counted_days[0] if counted_days else None,
        "storage": storage,
        "updated_at": int(now or time.time()),
        "note": "Pageviews counted from Dec 26, 2026 funnel launch; "
                "known bots excluded; visitors = unique hashed browsers, no cookies.",
    }
