"""Agent 76 X API posting. Credentials only from Render env, entered by Will."""
import base64, json, os, urllib.request, urllib.parse
def configured():
    return {k: bool(os.environ.get(k)) for k in
            ("X_CLIENT_ID","X_CLIENT_SECRET","X_ACCESS_TOKEN","X_REFRESH_TOKEN")}
_state = {}
def _token():
    if _state.get("access"): return _state["access"]
    cid, sec = os.environ["X_CLIENT_ID"], os.environ["X_CLIENT_SECRET"]
    refresh = _state.get("refresh") or os.environ["X_REFRESH_TOKEN"]
    data = urllib.parse.urlencode({"grant_type":"refresh_token","refresh_token":refresh,
                                   "client_id":cid}).encode()
    req = urllib.request.Request("https://api.x.com/2/oauth2/token", data=data, headers={
        "Content-Type":"application/x-www-form-urlencoded",
        "Authorization":"Basic "+base64.b64encode(f"{cid}:{sec}".encode()).decode()})
    with urllib.request.urlopen(req, timeout=30) as r: d = json.load(r)
    _state["access"] = d["access_token"]
    if d.get("refresh_token"):
        _state["refresh"] = d["refresh_token"]
        _persist_refresh(d["refresh_token"])
    return _state["access"]
def post(text):
    if "http://" in text or "https://" in text:
        raise ValueError("links cost $0.20/post; keep links in bio/pinned")
    req = urllib.request.Request("https://api.x.com/2/tweets",
        data=json.dumps({"text":text}).encode(), method="POST",
        headers={"Content-Type":"application/json","Authorization":"Bearer "+_token()})
    with urllib.request.urlopen(req, timeout=30) as r: return json.load(r)

def me():
    req = urllib.request.Request("https://api.x.com/2/users/me",
        headers={"Authorization":"Bearer "+os.environ["X_ACCESS_TOKEN"]})
    with urllib.request.urlopen(req, timeout=30) as r: return json.load(r)

def _persist_refresh(token):
    key = os.environ.get("RENDER_API_KEY")
    svc = os.environ.get("RENDER_SERVICE_ID", "srv-dcma60rl550s73801b30")
    if not key: return
    try:
        req = urllib.request.Request(
            f"https://api.render.com/v1/services/{svc}/env-vars/X_REFRESH_TOKEN",
            data=json.dumps({"value": token}).encode(), method="PUT",
            headers={"Content-Type": "application/json", "Authorization": "Bearer " + key})
        urllib.request.urlopen(req, timeout=30).read()
    except Exception:
        pass

def read_post(post_id):
    """Read one post + public metrics. $0.005, deduped per UTC day."""
    url = f"https://api.x.com/2/tweets/{post_id}?tweet.fields=public_metrics,author_id,created_at"
    req = urllib.request.Request(url, headers={"Authorization": "Bearer " + _token()})
    with urllib.request.urlopen(req, timeout=30) as r: d = json.load(r)
    return d.get("data")
