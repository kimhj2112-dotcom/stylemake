"""stylemake — 내 옷 · 스타일 관리 사이트.

켜기:  python server.py            (PC http://127.0.0.1:8851)
       python server.py --no-browser
폰:    tailscale serve 로 https 8851 → 127.0.0.1:8851 (whatareaidoing/tailscale-serve.sh)

오래 걸리는 일(AI 추천)은 작업(job)으로 돌리고 화면이 결과를 기다린다.
"""

import json
import os
import re
import sys
import threading
import time
import traceback
import uuid
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
except AttributeError:
    pass

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))
from core import ai, features, morning, sources, store  # noqa: E402
import gemini_gate as gate  # noqa: E402

PORT = int(os.environ.get("STYLEMAKE_PORT", "8851"))
HOST = os.environ.get("STYLEMAKE_HOST", "127.0.0.1")
STATIC = ROOT / "static"
MAX_UPLOAD = 20 * 1024 * 1024
TYPES = {".html": "text/html; charset=utf-8", ".css": "text/css; charset=utf-8", ".js": "text/javascript; charset=utf-8",
         ".json": "application/json", ".png": "image/png", ".jpg": "image/jpeg", ".webp": "image/webp",
         ".gif": "image/gif", ".svg": "image/svg+xml", ".webmanifest": "application/manifest+json"}
MAGIC = [(b"\xff\xd8\xff", ".jpg"), (b"\x89PNG", ".png"), (b"GIF8", ".gif")]

# ---------- 작업 ----------

jobs = {}
jobs_lock = threading.Lock()

KINDS = {
    "tag": lambda p: features.tag_item(p["id"]),
    "plan": lambda p: morning.run_today() if not p.get("date") else features.daily_plan(p["date"]),
    "missing": lambda p: features.missing_items(p.get("wish", "")),
    "hair": lambda p: features.hair(p.get("wish", "")),
    "products": lambda p: features.products(p.get("kind", "스킨케어"), p.get("query", "")),
}


def start_job(kind, params):
    jid = uuid.uuid4().hex[:10]
    job = {"id": jid, "kind": kind, "status": "running", "started": time.time(), "result": None, "error": ""}
    with jobs_lock:
        jobs[jid] = job
        for old in sorted(jobs, key=lambda k: jobs[k]["started"])[:-50]:
            jobs.pop(old, None)

    def work():
        try:
            job["result"] = KINDS[kind](params)
            if job["result"] is None:
                raise RuntimeError("이미 만드는 중이에요. 잠시 뒤 다시 보세요.")
            job["status"] = "done"
        except Exception as e:  # noqa: BLE001
            traceback.print_exc()
            job["status"], job["error"] = "error", str(e)[:400]

    threading.Thread(target=work, daemon=True).start()
    return job


def image_ext(data):
    for magic, ext in MAGIC:
        if data.startswith(magic):
            return ext
    if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return ".webp"
    return None


class Handler(BaseHTTPRequestHandler):
    server_version = "stylemake"

    def log_message(self, fmt, *args):
        if "/api/" in (args[0] if args else "") and "GET /api/jobs" not in str(args[0]):
            sys.stderr.write("%s %s\n" % (time.strftime("%H:%M:%S"), fmt % args))

    def send(self, code, body, ctype="application/json; charset=utf-8", extra=None):
        if not isinstance(body, (bytes, bytearray)):
            body = json.dumps(body, ensure_ascii=False).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        for k, v in (extra or {}).items():
            self.send_header(k, v)
        self.end_headers()
        self.wfile.write(body)

    def body(self, limit=1024 * 1024):
        n = int(self.headers.get("Content-Length") or 0)
        if n > limit:
            raise ValueError("너무 커요.")
        return self.rfile.read(n) if n else b""

    def json_body(self):
        raw = self.body()
        return json.loads(raw.decode("utf-8")) if raw else {}

    def same_origin(self):
        """다른 사이트가 이 서버에 요청을 보내지 못하게 (브라우저가 붙이는 Origin 확인)."""
        origin = self.headers.get("Origin")
        if not origin:
            return True
        host = self.headers.get("Host", "")
        return urlparse(origin).netloc == host

    # ----- GET -----
    def do_GET(self):
        u = urlparse(self.path)
        path = u.path
        try:
            if path == "/api/state":
                return self.send(200, {
                    "settings": store.settings(), "items": store.items(), "categories": store.CATEGORIES,
                    "seasons": store.SEASONS, "styles": store.STYLES, "results": store.results(),
                    "today": store.plan(time.strftime("%Y-%m-%d")), "morning": morning.state,
                    "ai": {"claude": ai.claude_available(), "browser": ai.BROWSER_NAME, "free_key": gate.free_key_set(), "model": ai.GEMINI_MODEL,
                           "naver_api": bool(os.environ.get("NAVER_CLIENT_ID") and os.environ.get("NAVER_CLIENT_SECRET")),
                           "ntfy": bool(os.environ.get("NTFY_TOPIC"))},
                })
            if path == "/api/plan":
                d = parse_qs(u.query).get("date", [time.strftime("%Y-%m-%d")])[0]
                return self.send(200, {"plan": store.plan(d)})
            m = re.match(r"^/api/jobs/([a-f0-9]{10})$", path)
            if m:
                job = jobs.get(m[1])
                return self.send(200, job) if job else self.send(404, {"error": "작업이 없어요."})
            m = re.match(r"^/photos/([a-f0-9]{12})$", path)
            if m:
                p = store.photo_path(m[1])
                if not p:
                    return self.send(404, {"error": "사진 없음"})
                return self.send(200, p.read_bytes(), TYPES.get(p.suffix, "application/octet-stream"),
                                 {"Cache-Control": "private, max-age=86400"})
            if path == "/":
                path = "/index.html"
            f = (STATIC / path.lstrip("/")).resolve()
            if STATIC.resolve() in f.parents and f.is_file():
                return self.send(200, f.read_bytes(), TYPES.get(f.suffix, "application/octet-stream"))
            self.send(404, {"error": "없는 주소"})
        except Exception as e:  # noqa: BLE001
            traceback.print_exc()
            self.send(500, {"error": str(e)})

    # ----- POST · PATCH · DELETE -----
    def do_POST(self):
        if not self.same_origin():
            return self.send(403, {"error": "다른 사이트의 요청"})
        path = urlparse(self.path).path
        try:
            if path == "/api/items":  # 몸통 = 사진 바이트 한 장
                data = self.body(MAX_UPLOAD)
                ext = image_ext(data)
                if not ext:
                    return self.send(400, {"error": "JPG · PNG · WEBP · GIF 사진만 올릴 수 있어요. (아이폰 HEIC는 브라우저에서 JPG로 바꿔 올려요)"})
                item = store.add_item(data, ext)
                job = start_job("tag", {"id": item["id"]}) if self.headers.get("X-Auto-Tag") == "1" else None
                return self.send(200, {"item": item, "job": job and job["id"]})
            if path == "/api/settings":
                new = self.json_body()
                if new.get("city") and new.get("city") != store.settings().get("city") and not new.get("lat"):
                    g = sources.geocode(new["city"])
                    if not g:
                        return self.send(400, {"error": "그 도시를 찾지 못했어요."})
                    new.update(g)
                if "notify_time" in new and not re.match(r"^\d{2}:\d{2}$", new["notify_time"]):
                    return self.send(400, {"error": "알림 시각은 07:00 처럼"})
                return self.send(200, {"settings": store.save_settings(new)})
            m = re.match(r"^/api/jobs/(\w+)$", path)
            if m and m[1] in KINDS:
                return self.send(200, start_job(m[1], self.json_body()))
            self.send(404, {"error": "없는 주소"})
        except Exception as e:  # noqa: BLE001
            traceback.print_exc()
            self.send(500, {"error": str(e)})

    def do_PATCH(self):
        if not self.same_origin():
            return self.send(403, {"error": "다른 사이트의 요청"})
        m = re.match(r"^/api/items/([a-f0-9]{12})$", urlparse(self.path).path)
        if not m:
            return self.send(404, {"error": "없는 주소"})
        it = store.update_item(m[1], self.json_body())
        self.send(200, {"item": it}) if it else self.send(404, {"error": "옷이 없어요."})

    def do_DELETE(self):
        if not self.same_origin():
            return self.send(403, {"error": "다른 사이트의 요청"})
        m = re.match(r"^/api/items/([a-f0-9]{12})$", urlparse(self.path).path)
        if not m:
            return self.send(404, {"error": "없는 주소"})
        self.send(200, {"ok": store.delete_item(m[1])})


def main():
    store.DATA.mkdir(parents=True, exist_ok=True)
    morning.start()
    srv = ThreadingHTTPServer((HOST, PORT), Handler)
    url = f"http://127.0.0.1:{PORT}"
    print(f"stylemake 켜짐 — {url}  (아침 알림 {store.settings()['notify_time']}, 데이터 {store.DATA})")
    if "--no-browser" not in sys.argv and not os.environ.get("STYLEMAKE_NO_BROWSER"):
        threading.Timer(0.8, lambda: webbrowser.open(url)).start()
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
