"""Клієнт публічного API steamtools.games: пошук і генерація lua + key.vdf."""
import json
import urllib.parse
import urllib.request

BASE = "https://steamtools.games"
UA = "Nebula/1.0 (+linux)"


def _get(url, timeout=25):
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read()


def _post_json(url, payload, timeout=30):
    data = json.dumps(payload).encode()
    req = urllib.request.Request(
        url, data=data, method="POST",
        headers={"User-Agent": UA, "Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read().decode())


def search(query):
    """-> [{'id': '3240220', 'name': '...', 'image': '...'}]"""
    q = urllib.parse.quote(str(query).strip())
    raw = _get("%s/api/search?query=%s" % (BASE, q))
    data = json.loads(raw.decode())
    if data.get("code") != 0:
        raise RuntimeError(data.get("message") or "пошук не вдався")
    return data.get("data", {}).get("results", []) or []


def generate(appid, branch="public"):
    """-> {'gameName','luaUrl','keyVdfUrl','branches', ...}"""
    data = _post_json("%s/api/generate" % BASE,
                      {"appId": str(appid), "branch": branch})
    if data.get("code") != 0:
        raise RuntimeError(data.get("message") or "генерація не вдалася")
    return data.get("data", {})


def fetch_lua(appid):
    return _get("%s/api/files/%s/lua" % (BASE, appid)).decode("utf-8", "replace")


def fetch_key_vdf(appid):
    return _get("%s/api/files/%s/key" % (BASE, appid)).decode("utf-8", "replace")


def fetch_capsule(url, dest):
    """Завантажує картинку-обкладинку у локальний кеш."""
    try:
        blob = _get(url, timeout=20)
    except Exception:
        return None
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_bytes(blob)
    return dest
